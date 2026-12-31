"""Automatic model-list refresh for AI-Hints.

Fetches the available models for every configured provider and prunes entries
that the provider no longer returns (or flagged as deprecated) from both the
per-provider fallback lists and the global fallback priority list.

Runs entirely in a background thread and never blocks the UI or interrupts
an in-progress generation/batch.  Throttled by ``last_model_update`` so it
only happens once per day by default.  All Anki-collection / addonManager
writes are marshalled to the main thread.
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any, Dict, List, Set

try:
    from .logger import logger
except Exception:
    import logging
    logger = logging.getLogger("AI-Hints")

try:
    from .ai_client import AIClient, FETCHED_DEPRECATED_MODELS, LAST_FETCH_ERROR
except Exception:
    AIClient = None
    FETCHED_DEPRECATED_MODELS = {}
    LAST_FETCH_ERROR = {}

try:
    from .config_io import read_meta_config, write_pretty_config_preserve_keys
except Exception:
    read_meta_config = None
    write_pretty_config_preserve_keys = None

# Guard against overlapping runs (startup + manual "Update Now" racing).
_RUN_LOCK = threading.Lock()
_RUNNING = {"flag": False}


def _addon_package():
    try:
        from aqt import mw
        if mw is not None and getattr(mw, "addonManager", None) is not None:
            return mw.addonManager.addonFromModule(__name__.split(".")[0]) or __name__.split(".")[0]
    except Exception:
        pass
    return __name__.split(".")[0]


def _providers_to_update(config: Dict[str, Any]) -> List[str]:
    # Respect the same disabled list the generation path uses: a disabled
    # provider is never queried, so refreshing its model list is pointless
    # noise (and can hit offline local endpoints or wrong URLs).
    disabled_raw = config.get("disabled_providers")
    disabled: Set[str] = set(disabled_raw) if isinstance(disabled_raw, list) else set()

    providers: Set[str] = set()
    fb = config.get("model_fallbacks") or {}
    if isinstance(fb, dict):
        providers.update(str(k) for k in fb.keys() if k not in disabled)
    cp = config.get("custom_providers") or {}
    if isinstance(cp, dict):
        providers.update(str(k) for k in cp.keys() if k not in disabled)
    lp = config.get("local_providers") or {}
    if isinstance(lp, dict):
        for name, cfg in lp.items():
            if name in disabled:
                continue
            if isinstance(cfg, dict) and not cfg.get("enabled", True):
                continue
            providers.add(str(name))
    if config.get("local_endpoint") and "local" not in disabled:
        providers.add("local")
    try:
        client = AIClient(config)
        for p in ("anthropic", "openai", "deepseek", "grok", "gemini",
                  "openrouter", "huggingface", "groq", "sambanova", "nvidia",
                  "mistral", "cerebras"):
            if p in disabled:
                continue
            try:
                if client._available_api_keys(p):
                    providers.add(p)
            except Exception:
                pass
    except Exception:
        pass
    return sorted(providers)


def _tooltip_on_main(msg: str):
    """Show a tooltip from any thread without blocking."""
    try:
        from aqt import mw
        if mw is None:
            return
        def _show():
            try:
                from aqt.utils import tooltip
                tooltip(msg)
            except Exception:
                pass
        mw.taskman.run_on_main(_show)
    except Exception:
        pass


def run_auto_update(silent: bool = False) -> Dict[str, Any]:
    """Fetch + prune. Returns a summary dict. Safe to call from any thread.

    ``silent`` suppresses the user-facing tooltip (used by the throttled
    startup run so it never interrupts the user).
    """
    summary = {"changed": False, "removed": 0, "providers": 0, "errors": []}
    if read_meta_config is None or write_pretty_config_preserve_keys is None or AIClient is None:
        return summary
    # Never run (and never hit the network) outside of a live Anki session.
    try:
        from aqt import mw
        if mw is None or getattr(mw, "col", None) is None:
            return summary
    except Exception:
        return summary

    with _RUN_LOCK:
        if _RUNNING["flag"]:
            logger.debug("AI-Hints model updater: already running, skipping.")
            return summary
        _RUNNING["flag"] = True

    try:
        try:
            config = read_meta_config() or {}
        except Exception as e:
            logger.error(f"AI-Hints model updater: could not read config: {e}")
            return summary
        if not config.get("auto_update_models", True):
            return summary

        try:
            client = AIClient(config)
        except Exception as e:
            logger.error(f"AI-Hints model updater: could not build client: {e}")
            return summary

        providers = _providers_to_update(config)
        changed = False
        # Models pruned per provider. The save step applies these removals
        # onto the freshly re-read config instead of copying whole pruned
        # lists over it, so settings saved during the (minutes-long) fetch
        # loop survive for the same keys.
        removed_by_provider = {}
        removed_total = 0
        for provider in providers:
            try:
                fetched = client.fetch_models(provider)
            except Exception as e:
                logger.warning(f"AI-Hints model updater: fetch failed for {provider}: {e}")
                summary["errors"].append(f"{provider}: {e}")
                continue
            if not fetched:
                reason = LAST_FETCH_ERROR.get(provider)
                if reason:
                    logger.warning(f"AI-Hints model updater: {provider} returned no models: {reason}")
                    summary["errors"].append(f"{provider}: {reason}")
                continue
            keep = set(fetched)
            deprecated = FETCHED_DEPRECATED_MODELS.get(provider, set()) or set()
            keep = keep - set(deprecated)

            # Partial-fetch guard: endpoints behind auth churn (e.g. a local
            # proxy re-onboarding accounts) can transiently return only a
            # subset of their catalog. Pruning against that would permanently
            # delete saved models that are merely momentarily unlisted, so
            # skip this provider when the fetch covers less than half of
            # what is saved for it.
            saved_union = set()
            _fb_all = config.get("model_fallbacks")
            if isinstance(_fb_all, dict) and isinstance(_fb_all.get(provider), list):
                saved_union.update(_fb_all[provider])
            _dfb_all = config.get("disabled_fallback_models")
            if isinstance(_dfb_all, dict) and isinstance(_dfb_all.get(provider), list):
                saved_union.update(_dfb_all[provider])
            for _gk in ("global_model_priority", "disabled_global_model_priority"):
                _gl = config.get(_gk)
                if isinstance(_gl, list):
                    saved_union.update(
                        e[1] for e in _gl
                        if isinstance(e, (list, tuple)) and len(e) >= 2 and e[0] == provider)
            if len(saved_union) >= 4 and len(keep & saved_union) < len(saved_union) / 2:
                logger.warning(
                    f"AI-Hints model updater: {provider} returned only "
                    f"{len(keep & saved_union)}/{len(saved_union)} saved models; "
                    f"treating as partial fetch and skipping prune.")
                summary["errors"].append(
                    f"{provider}: partial fetch ({len(keep & saved_union)}/{len(saved_union)} saved models)")
                continue

            # Per-provider fallbacks
            fb = config.get("model_fallbacks")
            if not isinstance(fb, dict):
                fb = {}
            if provider in fb and isinstance(fb[provider], list):
                before = list(fb[provider])
                new_list = [m for m in before if m in keep]
                if new_list != before:
                    fb[provider] = new_list
                    config["model_fallbacks"] = fb
                    changed = True
                    removed_by_provider.setdefault(provider, set()).update(set(before) - set(new_list))
                    removed_total += len(before) - len(new_list)

            # Per-provider disabled fallbacks
            dfb = config.get("disabled_fallback_models")
            if not isinstance(dfb, dict):
                dfb = {}
            if provider in dfb and isinstance(dfb[provider], list):
                before = list(dfb[provider])
                new_list = [m for m in before if m in keep]
                if new_list != before:
                    dfb[provider] = new_list
                    config["disabled_fallback_models"] = dfb
                    changed = True
                    removed_by_provider.setdefault(provider, set()).update(set(before) - set(new_list))
                    removed_total += len(before) - len(new_list)

            # Global fallback priority (list of [provider, model] pairs)
            for key in ("global_model_priority", "disabled_global_model_priority"):
                gl = config.get(key)
                if isinstance(gl, list):
                    before = list(gl)
                    new_list = [
                        entry for entry in before
                        if not (isinstance(entry, (list, tuple)) and len(entry) >= 2
                                and entry[0] == provider and entry[1] not in keep)
                    ]
                    if new_list != before:
                        config[key] = new_list
                        changed = True
                        removed_by_provider.setdefault(provider, set()).update(
                            e[1] for e in before
                            if isinstance(e, (list, tuple)) and len(e) >= 2
                            and e[0] == provider and e[1] not in keep)
                        removed_total += len(before) - len(new_list)

            removed_here = removed_by_provider.get(provider)
            if removed_here:
                logger.info(
                    f"AI-Hints model updater: pruned {len(removed_here)} model(s) "
                    f"for {provider}: {sorted(removed_here)}")
            summary["providers"] += 1

        # A run where every fetch failed must not consume the daily slot.
        if summary["providers"] > 0:
            config["last_model_update"] = time.time()

        # Marshal the write to the main thread so addonManager is never
        # touched from a worker thread.
        write_done = threading.Event()
        write_ok = {"ok": False}
        save_lock = threading.Lock()
        save_timed_out = {"flag": False}

        def _save():
            try:
                # Re-read the on-disk config: this fetch loop can take minutes,
                # and the user may have saved settings while it ran. Apply
                # only this updater's prunings onto the fresh config instead
                # of copying whole stale lists over it, so concurrent edits
                # to the same keys (new models added, other settings) survive.
                fresh = read_meta_config() or {}
                for _provider, _removed in removed_by_provider.items():
                    if not _removed:
                        continue
                    for _key in ("model_fallbacks", "disabled_fallback_models"):
                        _section = fresh.get(_key)
                        if isinstance(_section, dict) and isinstance(_section.get(_provider), list):
                            _section = dict(_section)
                            _section[_provider] = [m for m in _section[_provider] if m not in _removed]
                            fresh[_key] = _section
                    for _key in ("global_model_priority", "disabled_global_model_priority"):
                        _entries = fresh.get(_key)
                        if isinstance(_entries, list):
                            fresh[_key] = [
                                e for e in _entries
                                if not (isinstance(e, (list, tuple)) and len(e) >= 2
                                        and e[0] == _provider and e[1] in _removed)
                            ]
                if "last_model_update" in config:
                    fresh["last_model_update"] = config["last_model_update"]
                with save_lock:
                    if save_timed_out["flag"]:
                        return
                saved = write_pretty_config_preserve_keys(_addon_package(), fresh)
                if saved is False:
                    logger.error("AI-Hints model updater: preserve-merge config write returned False.")
                    summary["errors"].append("save: write returned False")
                else:
                    persisted = read_meta_config() or {}
                    if persisted.get("last_model_update") == config.get("last_model_update"):
                        write_ok["ok"] = True
                    else:
                        logger.error("AI-Hints model updater: save did not persist (last_model_update missing).")
                        summary["errors"].append("save: did not persist")
            except Exception as e:
                logger.error(f"AI-Hints model updater: failed to save config: {e}")
                summary["errors"].append(f"save: {e}")
            finally:
                write_done.set()

        try:
            from aqt import mw
            if mw is not None and getattr(mw, "taskman", None) is not None:
                mw.taskman.run_on_main(_save)
                if not write_done.wait(timeout=30):
                    with save_lock:
                        save_timed_out["flag"] = True
                    summary["errors"].append("save: timed out waiting for main thread")
            else:
                _save()
        except Exception as e:
            logger.error(f"AI-Hints model updater: could not schedule save: {e}")
            summary["errors"].append(f"schedule-save: {e}")

        summary["changed"] = changed and write_ok["ok"]
        summary["removed"] = removed_total if write_ok["ok"] else 0
        if changed and write_ok["ok"]:
            logger.info(f"AI-Hints: auto-updated model lists; pruned {removed_total} deprecated/removed entr{'y' if removed_total == 1 else 'ies'}.")
            if not silent:
                _tooltip_on_main(f"Model lists updated. Pruned {removed_total} deprecated/removed entr{'y' if removed_total == 1 else 'ies'}.")
        elif not changed:
            logger.debug("AI-Hints: auto model update ran; nothing to prune.")
    except Exception as e:
        logger.error(f"AI-Hints model updater: unexpected error: {e}")
        summary["errors"].append(f"unexpected: {e}")
    finally:
        with _RUN_LOCK:
            _RUNNING["flag"] = False
    return summary


def maybe_auto_update():
    """Throttled trigger. Safe to call from the main thread at startup."""
    try:
        from aqt import mw
        if mw is None or getattr(mw, "col", None) is None:
            return
    except Exception:
        return
    try:
        config = read_meta_config() or {}
    except Exception:
        return
    if not config.get("auto_update_models", True):
        return
    try:
        last = float(config.get("last_model_update", 0) or 0)
    except (TypeError, ValueError):
        last = 0.0
    interval = 24 * 3600
    if time.time() - last < interval:
        logger.debug("AI-Hints model updater: last update recent, skipping.")
        return
    threading.Thread(target=run_auto_update, kwargs={"silent": True}, daemon=True,
                     name="ai-hints-model-updater").start()
    logger.info("AI-Hints: scheduled background model-list update.")
