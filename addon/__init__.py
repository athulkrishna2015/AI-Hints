ADDON_PACKAGE = __name__.split(".")[0]

try:
    from aqt import mw
except Exception:
    mw = None

if mw is not None and getattr(mw, "addonManager", None) is not None:
    from .reviewer_hooks import init_hooks
    from .config_ui import init_config_ui
    from aqt import gui_hooks

    def on_profile_loaded():
        from .logger import logger, clear_log_file, rebind_file_logging
        from .mobile_sync import auto_update_mobile_setup, sync_mobile_script
        from aqt.qt import QTimer
        import os
        import shutil

        # Bind the log file handler NOW that the profile (and its data dir) is
        # known, so the file on disk, the Logs tab and Clear Log all share one
        # canonical path instead of splitting across addon-dir/profile files.
        try:
            rebind_file_logging()
        except Exception as e:
            logger.error(f"AI-Hints: Failed to bind log file handler: {e}")

        # Preserve the previous metadata before Anki or the addon can update it.
        # 3-level rotation: .bak, .bak.1, .bak.2
        try:
            from .config_io import _rotate_meta_backups

            addon_dir = os.path.dirname(os.path.abspath(__file__))
            meta_path = os.path.join(addon_dir, "meta.json")
            meta_backup_path = os.path.join(addon_dir, "meta.json.bak")
            if os.path.exists(meta_path):
                _rotate_meta_backups()
                shutil.copyfile(meta_path, meta_backup_path)
        except Exception as e:
            logger.error(f"AI-Hints: Failed to back up meta.json on startup: {e}")
        
        # Clear logs on startup if enabled
        config = mw.addonManager.getConfig(ADDON_PACKAGE) or {}
        if config.get("auto_clear_logs", True):
            clear_log_file()

        # Config migration: bump the stored version whenever we change defaults
        # that existing users should pick up.
        #  v2: auto-show on for options on card load and for hints/options on the back side.
        #  v3: removed the redundant "Do Not Auto-Collapse on Next Card" option.
        #  v4: bumped default request timeouts.
        #  v5: options now render above hints by default ("Show Options Above Hints").
        try:
            stored_version = int(config.get("config_version", 1) or 1)
            # Delta-only write: writing the full merged getConfig() blob
            # would bake every default into meta.json and could clobber a
            # concurrent save. (The v3 obsolete-key removal is local-only;
            # preserve-merge cannot delete keys, and the stale key is
            # ignored by current code.)
            delta = {}
            if stored_version < 2:
                for _k in ("auto_show_hints", "auto_show_options",
                           "auto_show_hints_answer", "auto_show_options_answer"):
                    delta[_k] = True
            if stored_version < 4:
                delta["request_timeout"] = 60
                delta["pregen_request_timeout"] = 120
            if stored_version < 5:
                delta["options_before_hints"] = True
            if delta:
                delta["config_version"] = max(stored_version, 5)
                from .config_io import write_pretty_config_preserve_keys
                if write_pretty_config_preserve_keys(ADDON_PACKAGE, delta):
                    logger.info(f"AI-Hints: Migrated config (config_version {stored_version} -> {delta['config_version']}).")
                else:
                    logger.error("AI-Hints: Config migration write failed.")
            elif stored_version < 5:
                # Only the v3 obsolete-key removal was pending; bump the
                # version marker so migration doesn't re-run every startup.
                from .config_io import write_pretty_config_preserve_keys
                write_pretty_config_preserve_keys(
                    ADDON_PACKAGE, {"config_version": max(stored_version, 5)})
        except Exception as mig_err:
            logger.error(f"AI-Hints: Failed to migrate config: {mig_err}")

        # Dynamically set log level based on user config
        import logging
        if config.get("debug_logging", False):
            logger.setLevel(logging.DEBUG)
        else:
            logger.setLevel(logging.INFO)

        # Migrate batch_state.json to profile folder
        try:
            addon_dir = os.path.dirname(os.path.abspath(__file__))
            profile_dir = mw.pm.profileFolder()
            if profile_dir:
                # 1. Batch state migration
                addon_batch_state = os.path.join(addon_dir, "batch_state.json")
                root_batch_state = os.path.join(profile_dir, "ai_hints_batch_state.json")
                dest_bin_dir = os.path.join(profile_dir, "ai_hints_bin")
                os.makedirs(dest_bin_dir, exist_ok=True)
                dest = os.path.join(dest_bin_dir, "ai_hints_batch_state.json")
                
                if os.path.exists(addon_batch_state):
                    if not os.path.exists(dest):
                        import shutil
                        shutil.move(addon_batch_state, dest)
                        logger.info("AI-Hints: Migrated batch_state.json to profile bin folder.")
                    else:
                        os.remove(addon_batch_state)
                
                if os.path.exists(root_batch_state):
                    if not os.path.exists(dest):
                        import shutil
                        shutil.move(root_batch_state, dest)
                        logger.info("AI-Hints: Migrated root profile batch state to profile bin folder.")
                    else:
                        os.remove(root_batch_state)
        except Exception as e:
            logger.error(f"AI-Hints: Failed to migrate batch_state: {e}")

        # Delay startup tasks to avoid resource contention and potential crashes.
        # This also ensures we don't interfere with Anki's initial startup sync.
        def _delayed_startup():
            if not mw or not mw.col:
                return
            auto_update_mobile_setup()
            
            # Reload batch state once profile folder is fully available, then
            # re-evaluate whether an interrupted queue should auto-resume.
            try:
                from .batch_manager import initialize_batch_manager
                initialize_batch_manager()
            except Exception as e:
                logger.error(f"AI-Hints: Failed to reload batch state on startup: {e}")
            
            # Auto-update model lists (fetch + prune deprecated/non-returned),
            # throttled to once per day. Runs in a background thread.
            try:
                from .model_updater import maybe_auto_update
                maybe_auto_update()
            except Exception as e:
                logger.error(f"AI-Hints: Failed to schedule model auto-update: {e}")

            # Emergency recovery: v8.6.14 wrapped hint payloads in a nested
            # <script>, which Anki's contenteditable editor strips, leaving
            # empty divs and breaking auto-generation. Convert any remaining
            # script-wrapped blocks back to the raw-JSON format.
            try:
                from .config_io import resolve_data_file
                marker = resolve_data_file("script_to_raw_migration_v1.done")
            except Exception:
                marker = ""
            if not marker or not os.path.exists(marker):
                def _recover_worker():
                    from .card_parser import migrate_script_blocks_to_raw
                    col = mw.col
                    if col is None:
                        return 0
                    return migrate_script_blocks_to_raw(col)

                def _recover_done(fut_or_result):
                    try:
                        changed = (
                            fut_or_result.result()
                            if hasattr(fut_or_result, "result")
                            else fut_or_result
                        )
                    except Exception as e:
                        logger.error(f"AI-Hints: Script-to-raw recovery failed: {e}")
                        return
                    logger.info(f"AI-Hints: Recovered {changed} note(s) from script-wrapped hints JSON.")
                    try:
                        if marker:
                            os.makedirs(os.path.dirname(marker), exist_ok=True)
                            with open(marker, "w", encoding="utf-8") as fh:
                                fh.write("done\n")
                    except Exception as e:
                        logger.error(f"AI-Hints: Failed to write recovery marker: {e}")

                try:
                    mw.taskman.run_in_background(_recover_worker, on_done=_recover_done)
                except Exception:
                    _recover_done(_recover_worker())

        QTimer.singleShot(2000, _delayed_startup)

    def on_profile_will_close():
        # Stop and release any active batch/polling timers, workers, and sleep
        # inhibitors to avoid exit-time Qt SEGV or leaked OS wake locks.
        try:
            from .batch_manager import batch_manager
            batch_manager.local_queue_active = False
            with batch_manager._db_lock:
                for job in list(getattr(batch_manager, "local_queue_jobs", []) or []):
                    try:
                        batch_manager._signal_job_abort(job)
                    except Exception:
                        pass
            if batch_manager.timer:
                batch_manager.timer.stop()
                batch_manager.timer = None
            try:
                batch_manager._stop_sleep_inhibitor()
            except Exception:
                pass
        except Exception:
            pass

    gui_hooks.profile_did_open.append(on_profile_loaded)
    gui_hooks.profile_will_close.append(on_profile_will_close)
    init_hooks()
    init_config_ui()

    # Enable Anki Terminator addon support
    try:
        from .patches.anki_terminator_patch import setup_anki_terminator_patch
        setup_anki_terminator_patch()
    except Exception:
        pass

    # Enable PiperTTS addon support
    try:
        from .patches.tts_addon_patch import setup_tts_addon_patch
        setup_tts_addon_patch()
    except Exception:
        pass
