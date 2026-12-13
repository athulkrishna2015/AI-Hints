"""Static guards for the config dialog's load/save attribute contract.

Regression context (v8.6.4): a new method was accidentally inserted into the
middle of ``ConfigDialog.load_config_into_ui``.  The remainder of that method's
body (the block that assigns ``self.model_fallbacks_data`` and friends) became
the body of the new method, so none of those attributes existed at save time:

    Notification: Error saving configuration:
    'ConfigDialog' object has no attribute 'model_fallbacks_data'

These tests are pure AST checks (no Qt, no Anki) and run in milliseconds.
"""
import ast
import os
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIALOG_PATH = os.path.join(PROJECT_ROOT, "addon", "config_ui", "main_dialog.py")

# Attributes that ``save_config`` reads unguarded and that must therefore be
# created by ``load_config_into_ui`` (or ``setup_ui``) before it can run.
LOAD_TARGETS = (
    "model_fallbacks_data",
    "disabled_fallback_models_data",
    "transient_skip_data",
    "global_model_priority_data",
    "disabled_global_model_priority_data",
)


class _ConfigDialogAst:
    def __init__(self, path=DIALOG_PATH):
        with open(path, "r", encoding="utf-8") as fh:
            self.source = fh.read()
        self.tree = ast.parse(self.source)
        self.cls = None
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ClassDef) and node.name == "ConfigDialog":
                self.cls = node
                break
        if self.cls is None:
            raise AssertionError("ConfigDialog class not found in main_dialog.py")

    def method(self, name):
        for node in self.cls.body:
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return node
        raise AssertionError(f"ConfigDialog.{name} not found")

    def assigned_attrs(self, func):
        """``self.foo = ...`` attribute names assigned in a function."""
        out = set()
        for node in ast.walk(func):
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
            elif isinstance(node, ast.AugAssign):
                targets = [node.target]
            for tgt in targets:
                for sub in ast.walk(tgt):
                    if (isinstance(sub, ast.Attribute)
                            and isinstance(sub.value, ast.Name)
                            and sub.value.id == "self"):
                        out.add(sub.attr)
        return out

    def guarded_attrs(self, func):
        """Attributes referenced inside ``hasattr(self, "...")`` tests."""
        out = set()
        for node in ast.walk(func):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if not (isinstance(f, ast.Name) and f.id == "hasattr"):
                continue
            if len(node.args) != 2:
                continue
            owner, attr = node.args
            if (isinstance(owner, ast.Name) and owner.id == "self"
                    and isinstance(attr, ast.Constant)
                    and isinstance(attr.value, str)):
                out.add(attr.value)
        return out

    def read_attrs(self, func):
        """``self.foo`` attribute names read in a function (excluding calls)."""
        assigned = self.assigned_attrs(func)
        called = set()
        for node in ast.walk(func):
            if isinstance(node, ast.Call):
                f = node.func
                if (isinstance(f, ast.Attribute)
                        and isinstance(f.value, ast.Name)
                        and f.value.id == "self"):
                    called.add(f.attr)
        out = set()
        for node in ast.walk(func):
            if (isinstance(node, ast.Attribute)
                    and isinstance(node.value, ast.Name)
                    and node.value.id == "self"):
                out.add(node.attr)
        return out - assigned - called


class ConfigDialogLoadSaveContractTests(unittest.TestCase):
    def setUp(self):
        self.ast = _ConfigDialogAst()

    def test_all_config_dialog_methods_present(self):
        """v8.6.4/8.6.5 shipped main_dialog.py missing 21 of 42 methods.

        The packaged artifact still had ``save_config`` but had lost
        ``refresh_custom_list`` and the whole custom-provider management
        surface, so the dialog could not be used. Fail loudly if the class
        shrinks again.
        """
        names = {f.name for f in self.ast.cls.body
                 if isinstance(f, ast.FunctionDef)}
        required = {
            "load_config_into_ui", "save_config", "setup_ui", "on_tab_changed",
            "_on_tab_changed_tracker", "copy_to_clipboard", "refresh_custom_list",
            "on_delete_binary", "on_fetch_all_models", "_local_test_endpoint",
            "on_test_model", "on_test_all_models", "on_fetch_models",
            "_rename_provider", "_save_custom_dialog", "on_add_custom",
            "on_edit_custom", "on_remove_custom", "on_restore_current_tab",
            "on_restore_models_only", "on_restore_general", "on_restore_providers",
            "on_restore_advanced", "stop_migration", "move_provider_row",
            "_update_models_now",
        }
        missing = sorted(required - names)
        self.assertEqual(missing, [], "ConfigDialog is missing method(s): %r" % (missing,))
        self.assertGreaterEqual(
            len(names), 40,
            "ConfigDialog defines only %d methods; the class was truncated." % len(names),
        )

    def test_builtin_provider_edits_do_not_create_duplicate(self):
        """Built-in providers are edited in place; no shadow custom provider."""
        with open(DIALOG_PATH, "r", encoding="utf-8") as fh:
            dialog = fh.read()
        widgets_path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "widgets.py")
        with open(widgets_path, "r", encoding="utf-8") as fh:
            widgets = fh.read()
        providers_path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "tab_providers.py")
        with open(providers_path, "r", encoding="utf-8") as fh:
            providers = fh.read()
        client_path = os.path.join(PROJECT_ROOT, "addon", "ai_client.py")
        with open(client_path, "r", encoding="utf-8") as fh:
            client = fh.read()

        self.assertIn("def _split_provider_configs(", dialog)
        self.assertIn('new_config["provider_overrides"]', dialog)
        self.assertIn('self.parent_dialog.provider_overrides_data[self.provider] = new_data', widgets)
        self.assertIn("Built-in providers cannot be renamed", widgets)
        self.assertIn("Use its pencil button to edit it instead of adding a duplicate", providers)
        self.assertIn("def _builtin_override(self, provider: str)", client)
        self.assertIn("BUILTIN_PROVIDER_NAMES", client)

    def test_model_parameters_live_in_fallback_dialogs(self):
        """Per-model parameters are edited in both fallback dialogs, not a separate tab."""
        with open(DIALOG_PATH, "r", encoding="utf-8") as fh:
            dialog = fh.read()
        provider_path = os.path.join(PROJECT_ROOT, "addon", "config_ui",
                                     "tab_providers.py")
        with open(provider_path, "r", encoding="utf-8") as fh:
            providers = fh.read()
        columns_path = os.path.join(PROJECT_ROOT, "addon", "config_ui",
                                    "variant_columns.py")
        with open(columns_path, "r", encoding="utf-8") as fh:
            columns = fh.read()

        self.assertNotIn('("Model Variants", self._create_model_variants_tab)', dialog)
        self.assertNotIn("ModelVariantsTabMixin", dialog)
        self.assertIn("self.model_variants_data", dialog)
        self.assertIn('new_config["model_variants"] = self.model_variants_data', dialog)
        # Both fallback dialogs install the same parameter columns and expose
        # per-model overrides to the parent on OK.
        self.assertEqual(providers.count("self._init_variant_columns()"), 2)
        self.assertIn("def get_variant_overrides(self):", providers)
        self.assertIn("def harvest_variant_cells(", columns)
        self.assertIn("thinking_budget", columns)
        self.assertIn("prompt_caching", columns)

    def test_fallback_dialogs_have_no_thinking_column(self):
        """Thinking is configured in the embedded panel, not the fallback tables."""
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "tab_providers.py")
        with open(path, "r", encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn('"Thinking Level"', source)
        self.assertNotIn("_g_thinking", source)
        self.assertNotIn("_thinking_levels", source)

    def test_load_config_into_ui_contains_no_nested_methods(self):
        """A nested ``def`` here means a method was spliced into the body."""
        load = self.ast.method("load_config_into_ui")
        nested = [
            n.name for n in ast.walk(load)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n is not load
        ]
        self.assertEqual(
            nested, [],
            "load_config_into_ui contains nested function(s) %r. This is the "
            "v8.6.4 bug shape: a class method was pasted into the middle of "
            "the loader, swallowing the rest of its body." % (nested,),
        )

    def test_load_targets_are_assigned_by_loader(self):
        load_attrs = self.ast.assigned_attrs(self.ast.method("load_config_into_ui"))
        setup_attrs = self.ast.assigned_attrs(self.ast.method("setup_ui"))
        available = load_attrs | setup_attrs
        missing = [n for n in LOAD_TARGETS if n not in available]
        self.assertEqual(
            missing, [],
            "load_config_into_ui no longer assigns %r; save_config reads these "
            "unguarded and will raise AttributeError." % (missing,),
        )

    def test_save_config_reads_are_initialised_before_save(self):
        """Every unguarded ``self.X`` read in save_config must be created early."""
        save = self.ast.method("save_config")
        load_attrs = self.ast.assigned_attrs(self.ast.method("load_config_into_ui"))
        setup_attrs = self.ast.assigned_attrs(self.ast.method("setup_ui"))
        init_attrs = self.ast.assigned_attrs(self.ast.method("__init__"))
        guarded = self.ast.guarded_attrs(save)
        assigned_in_save = self.ast.assigned_attrs(save)
        # Attributes created by widget-construction helpers elsewhere in the
        # package (tab mixins assign self.X during setup_ui).
        pkg_dir = os.path.join(PROJECT_ROOT, "addon", "config_ui")
        mixin_attrs = set()
        for fname in os.listdir(pkg_dir):
            if not fname.endswith(".py") or fname == "main_dialog.py":
                continue
            try:
                with open(os.path.join(pkg_dir, fname), "r", encoding="utf-8") as fh:
                    mod_tree = ast.parse(fh.read())
            except (OSError, SyntaxError):
                continue
            for node in ast.walk(mod_tree):
                if isinstance(node, ast.FunctionDef):
                    mixin_attrs |= self.ast.assigned_attrs(node)
        available = load_attrs | setup_attrs | init_attrs | mixin_attrs | assigned_in_save | guarded

        unsupported = sorted(
            a for a in self.ast.read_attrs(save)
            if a not in available and not a.startswith("__")
        )
        self.assertEqual(
            unsupported, [],
            "save_config reads attribute(s) %r that nothing creates before "
            "save time. Either initialise them in load_config_into_ui/setup_ui "
            "or guard the read with hasattr()." % (unsupported,),
        )


    def test_batch_settings_survive_save_and_reload(self):
        """Batch-tab toggles must be written by save and restored by load.

        Regression (v9.0.2): ``batch_prevent_sleep`` and ``batch_sync_after``
        were read from the checkboxes when a batch started, but ``save_config``
        never wrote them and ``load_config_into_ui`` never restored them.  The
        checkbox looked enabled until the dialog was reopened, then silently
        reverted to its default, so the setting could never be saved.
        """
        keys = (
            "batch_limit",
            "batch_full_scan",
            "batch_sync_after",
            "batch_prevent_sleep",
            "multithread_providers",
        )

        def string_constants(func):
            return {
                n.value for n in ast.walk(func)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
            }

        saved = string_constants(self.ast.method("save_config"))
        loaded = string_constants(self.ast.method("load_config_into_ui"))
        missing_save = [k for k in keys if k not in saved]
        missing_load = [k for k in keys if k not in loaded]
        self.assertEqual(
            missing_save, [],
            "save_config does not persist batch setting(s) %r; toggling them "
            "in the Batch tab is lost when the config dialog reloads." % (missing_save,),
        )
        self.assertEqual(
            missing_load, [],
            "load_config_into_ui does not restore batch setting(s) %r; the "
            "checkbox silently reverts to its default on reopen." % (missing_load,),
        )


class OrphanScanNonBlockingTests(unittest.TestCase):
    """The orphaned-hints scan must not block Anki behind a modal dialog.

    Regression: both entry points ran a synchronous main-thread loop
    behind a WindowModal QProgressDialog (with processEvents pumping),
    so the user could not review/browse while a collection-wide scan
    ran. The scan now lives in _start_orphaned_hints_scan: modeless
    progress, short QTimer slices, all collection access on the main
    thread between slices.
    """

    def setUp(self):
        self.ast = _ConfigDialogAst()

    def _module_function(self, name):
        for node in self.ast.tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == name:
                return node
        raise AssertionError(f"module-level function {name} not found")

    def _segment(self, node):
        return ast.get_source_segment(self.ast.source, node) or ""

    def test_scan_driver_is_modeless_and_chunked(self):
        seg = self._segment(self._module_function("_start_orphaned_hints_scan"))
        self.assertIn("NonModal", seg)
        self.assertIn("QTimer.singleShot", seg)
        self.assertNotIn("WindowModality.WindowModal", seg)
        self.assertNotIn("processEvents", seg)

    def test_no_window_modal_popup_anywhere(self):
        """No add-on popup may block Anki via WindowModal progress dialogs."""
        addon_dir = os.path.join(PROJECT_ROOT, "addon")
        offenders = []
        for root, _dirs, files in os.walk(addon_dir):
            for fname in files:
                if not fname.endswith(".py"):
                    continue
                path = os.path.join(root, fname)
                with open(path, encoding="utf-8") as fh:
                    if "WindowModality.WindowModal" in fh.read():
                        offenders.append(os.path.relpath(path, PROJECT_ROOT))
        self.assertEqual(offenders, [])

    def test_support_tab_loads_kofi_lazily(self):
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "tab_support.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("def showEvent", source)
        self.assertNotIn("support_webview.setHtml", source)

    def test_lifecycle_migration_uses_delta_write(self):
        path = os.path.join(PROJECT_ROOT, "addon", "__init__.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("write_pretty_config_preserve_keys", source)
        self.assertNotIn("mw.addonManager.writeConfig", source)

    def test_fetch_callbacks_guard_deleted_dialogs(self):
        # Background fetch completions run on the main thread and touch
        # widgets; if the dialog was closed mid-fetch those widgets are
        # deleted and touching them raises RuntimeError. Every fetch
        # completion callback must bail out via sip.isdeleted first.
        for rel, minimum in (("widgets.py", 2), ("tab_providers.py", 8)):
            path = os.path.join(PROJECT_ROOT, "addon", "config_ui", rel)
            with open(path, encoding="utf-8") as fh:
                source = fh.read()
            self.assertGreaterEqual(
                source.count("_sip.isdeleted(self)"), minimum, rel)
        # Model-test result callbacks record statuses first, then touch the
        # (possibly deleted) table under a RuntimeError guard.
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "tab_providers.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertGreaterEqual(source.count("dialog/table deleted mid-test"), 2)
        # main_dialog fetch/test callbacks go through the shared _safe_main
        # guard (definition + 6 wrapped callbacks).
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "main_dialog.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertGreaterEqual(source.count("_safe_main("), 7)
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "tab_batch.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("_safe_main(_on_success, self)", source)
        # Deferred focus/scroll QTimer callbacks go through the guarded
        # _safe_timer_call (definition + 4 scheduled callbacks).
        self.assertGreaterEqual(source.count("_safe_timer_call("), 5)

    def test_config_dialog_close_stops_timers_and_reopen_disposes_stale(self):
        # The config dialog is hidden (not deleted) on close: its periodic
        # timers must stop, and reopening must dispose of the stale hidden
        # instance instead of accumulating dialogs under mw.
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "main_dialog.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        start = source.index("    def closeEvent(self, event):")
        seg = source[start:source.index("\n    def ", start + 1)]
        self.assertIn(".stop()", seg)
        self.assertIn("log_timer", seg)
        start = source.index("def on_config_dialog(")
        seg = source[start:source.index("\ndef ", start + 1)]
        self.assertIn("_config_dialog_instance.deleteLater()", seg)

    def test_chunked_done_handlers_report_cancellation(self):
        # Cancelled chunked scans must not log "COMPLETED" or show a success
        # popup with partial counts presented as final results.
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "main_dialog.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertGreaterEqual(source.count("before cancelling"), 3)

    def test_no_static_modal_qmessagebox_calls(self):
        # Static QMessageBox.information/question/warning/critical block the
        # whole application; notices must use _show_info_nonmodal or a
        # status label instead.
        import ast
        bad = []
        for root, _dirs, files in os.walk(os.path.join(PROJECT_ROOT, "addon")):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(root, name)
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), path)
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call):
                        continue
                    fn = node.func
                    if (isinstance(fn, ast.Attribute)
                            and isinstance(fn.value, ast.Name)
                            and fn.value.id == "QMessageBox"
                            and fn.attr in ("information", "question", "warning", "critical")):
                        bad.append(f"{path}:{node.lineno}:{fn.attr}")
        self.assertEqual(bad, [])

    def test_bottom_bar_menu_actions_not_bare_connected(self):
        # QAction.triggered emits a `checked` bool; bare connections land it
        # in the first parameter — skip_ai_for_card(card=False) was a no-op
        # and generate_hints lost its manual semantics. Also guards against
        # resurrecting the dead ResultsPopup (raw HTML into a webview).
        path = os.path.join(PROJECT_ROOT, "addon", "reviewer_hooks.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        self.assertNotIn("triggered.connect(skip_ai_for_card)", source)
        self.assertNotIn("triggered.connect(generate_hints)", source)
        self.assertNotIn("triggered.connect(refresh_current_card)", source)
        self.assertNotIn("class ResultsPopup", source)

    def test_custom_provider_accept_fetch_is_background(self):
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "widgets.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        start = source.index("    def validate_and_accept(self):")
        seg = source[start:source.index("\n    def ", start + 1)]
        self.assertIn("threading.Thread", seg)
        self.assertIn("run_on_main", seg)

    def test_no_modal_askuser_gates(self):
        """Long-operation confirmations must use _confirm_modeless, not askUser."""
        addon_dir = os.path.join(PROJECT_ROOT, "addon")
        offenders = []
        for root, _dirs, files in os.walk(addon_dir):
            for fname in files:
                if not fname.endswith(".py"):
                    continue
                path = os.path.join(root, fname)
                with open(path, encoding="utf-8") as fh:
                    if "askUser(" in fh.read():
                        offenders.append(os.path.relpath(path, PROJECT_ROOT))
        self.assertEqual(offenders, [])

    def test_no_modal_exec_dialogs(self):
        """Editor dialogs must be modeless show()+finished, never exec()."""
        addon_dir = os.path.join(PROJECT_ROOT, "addon")
        offenders = []
        for root, _dirs, files in os.walk(addon_dir):
            for fname in files:
                if not fname.endswith(".py"):
                    continue
                path = os.path.join(root, fname)
                with open(path, encoding="utf-8") as fh:
                    if ".exec()" in fh.read():
                        offenders.append(os.path.relpath(path, PROJECT_ROOT))
        self.assertEqual(offenders, [])

    def test_maintenance_scans_use_chunked_helper(self):
        for name in ("on_convert_unicode_escapes", "on_tag_all_hinted",
                     "on_clean_naked_json"):
            seg = self._segment(self.ast.method(name))
            self.assertIn("_run_chunked_progress", seg, name)
            self.assertNotIn("processEvents", seg, name)
            self.assertNotIn("get_orphaned_hints", seg, name)
            self.assertNotIn("askUser(", seg, name)
            self.assertIn("_confirm_modeless", seg, name)

    def test_mobile_collection_waiter_survives_dialog_close(self):
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "tab_mobile.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        start = source.index("def _run_when_collection_ready")
        seg = source[start:source.index("\n    def ", start + 1)]
        self.assertIn("RuntimeError", seg)
        self.assertIn("_collection_wait_active", seg)

    def test_batch_and_regen_scans_are_chunked(self):
        path = os.path.join(PROJECT_ROOT, "addon", "config_ui", "tab_batch.py")
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        # No synchronous event-pumping scan loops remain in the batch tab.
        self.assertNotIn("QApplication.processEvents()", source)
        self.assertIn("def _fast_scan_gen():", source)
        self.assertIn("def _fallback_scan_gen():", source)
        self.assertIn("QTimer.singleShot(0, _scan_chunk)", source)
        # Regen-by-model drives the generator in slices, not the sync scan.
        self.assertIn("_iter_stored_model_matches", source)
        self.assertNotIn("find_cards_by_stored_model(", source)
        self.assertIn("_confirm_modeless", source)

    def test_both_entry_points_delegate_to_shared_driver(self):
        seg = self._segment(self.ast.method("on_scan_orphans"))
        self.assertIn("_start_orphaned_hints_scan", seg)
        self.assertNotIn("get_orphaned_hints", seg)
        self.assertNotIn("find_notes", seg)

        standalone = self._segment(
            self._module_function("_show_orphans_cleanup_dialog_standalone"))
        self.assertIn("_start_orphaned_hints_scan", standalone)
        self.assertNotIn("get_orphaned_hints", standalone)
        self.assertNotIn("find_notes", standalone)


class FetchNonBlockingTests(unittest.TestCase):
    """Provider fetch buttons must not run network calls on the UI thread."""

    def _segment(self, path, start_marker):
        with open(path, encoding="utf-8") as fh:
            source = fh.read()
        start = source.index(start_marker)
        nxt = source.find("\n    def ", start + 1)
        return source[start:nxt if nxt != -1 else len(source)]

    def test_custom_provider_fetch_runs_in_background(self):
        seg = self._segment(
            os.path.join(PROJECT_ROOT, "addon", "config_ui", "widgets.py"),
            "    def on_fetch(self):")
        self.assertIn("threading.Thread", seg)
        self.assertIn("run_on_main", seg)

    def test_main_fetch_completion_has_no_undefined_last_err(self):
        seg = self._segment(DIALOG_PATH, "    def on_fetch_models(self")
        self.assertNotIn("last_err", seg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
