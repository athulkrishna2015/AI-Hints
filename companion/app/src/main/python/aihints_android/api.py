"""Chaquopy entry points.

Kotlin owns one process-wide instance of this module. Everything crosses the
boundary as JSON strings so the JNI surface stays tiny and versionable.
"""

from __future__ import annotations

from collections import deque
import json
import os
import threading
import traceback
from typing import Any, Dict, Optional

import ai_hints_core
from ai_hints_core import logger as _logger_module
from ai_hints_core.logger import logger

from .batch import BatchRunner
from .engine import Engine
from .store import ConfigStore

_lock = threading.RLock()
_engine: Optional[Engine] = None
_batch: Optional[BatchRunner] = None
_store: Optional[ConfigStore] = None
_port = None
_logger_bound = False


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


def start(config_json: str, data_dir: str, port: Any) -> str:
    """Initialise once per process. Safe to call again after a service restart."""
    global _engine, _batch, _store, _port, _logger_bound
    with _lock:
        if _batch is not None:
            try:
                _batch.cancel()
            except Exception:
                pass
        if _engine is not None:
            try:
                _engine.shutdown()
            except Exception:
                pass
        _port = port
        if hasattr(port, "isNetworkAvailable"):
            try:
                from ai_hints_core import ai_client as _ai_client
                _ai_client.set_network_checker(lambda: bool(_port.isNetworkAvailable()))
            except Exception as exc:
                logger.warning(f"AI-Hints: could not bind Android network checker: {exc}")
        _store = ConfigStore(data_dir)
        if config_json:
            try:
                incoming = json.loads(config_json)
                if isinstance(incoming, dict) and incoming:
                    _store.replace(incoming)
            except Exception as exc:
                logger.warning(f"AI-Hints: ignoring invalid startup config: {exc}")
        if not _logger_bound or getattr(_logger_module, "_log_path", lambda: None)() != os.path.join(data_dir, "ai_hints_bin", "ai_hints.log"):
            try:
                _logger_module.rebind_file_logging()
            except Exception as exc:  # pragma: no cover
                logger.warning(f"AI-Hints: file logging unavailable: {exc}")
            _logger_bound = True
        _engine = Engine(_store, _port)
        _batch = BatchRunner(_engine)
        return _json(
            {
                "ok": True,
                "addonVersion": ai_hints_core.ADDON_VERSION,
                "addonCommit": ai_hints_core.ADDON_COMMIT,
                "dataDir": data_dir,
                "config": _store.get(),
                "defaults": _store.defaults,
            }
        )


def is_ready() -> bool:
    return _engine is not None


def _require() -> Engine:
    if _engine is None:
        raise RuntimeError("engine not started")
    return _engine


def _require_store() -> ConfigStore:
    if _store is None:
        raise RuntimeError("engine not started")
    return _store


def addon_version() -> str:
    return ai_hints_core.ADDON_VERSION


# --------------------------------------------------------------------- config
def get_config() -> str:
    return _json({"ok": True, "config": _store.get() if _store else {}})


def get_defaults() -> str:
    return _json({"ok": True, "config": _store.defaults if _store else {}})


def set_config(config_json: str) -> str:
    try:
        store = _require_store()
        incoming = json.loads(config_json)
        if not isinstance(incoming, dict):
            raise ValueError("config must be a JSON object")
        saved = store.replace(incoming)
        if _engine is not None:
            _engine.invalidate_choices_cache()
        return _json({"ok": True, "config": saved})
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def patch_config(patch_json: str) -> str:
    try:
        store = _require_store()
        patch = json.loads(patch_json)
        if not isinstance(patch, dict):
            raise ValueError("patch must be a JSON object")
        saved = store.update(patch)
        if _engine is not None:
            _engine.invalidate_choices_cache()
        return _json({"ok": True, "config": saved})
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def reset_config() -> str:
    try:
        saved = _require_store().reset()
        if _engine is not None:
            _engine.invalidate_choices_cache()
        return _json({"ok": True, "config": saved})
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def import_config(text: str) -> str:
    """Import an Anki add-on config.

    Accepts either an Anki ``meta.json`` (whose live config lives under the
    ``config`` key) or a bare ``config.json``. Unknown keys are preserved; the
    result is merged over the shipped defaults so new add-on keys get defaults.
    Values are never logged.
    """
    try:
        payload = json.loads(text or "")
    except Exception as exc:
        return _json({"ok": False, "error": f"not valid JSON: {exc}"})
    if not isinstance(payload, dict):
        return _json({"ok": False, "error": "expected a JSON object"})
    incoming = payload.get("config") if isinstance(payload.get("config"), dict) else payload
    if not isinstance(incoming, dict) or not incoming:
        return _json({"ok": False, "error": "no config object found"})

    try:
        store = _require_store()
        before = store.get()
        try:
            from ai_hints_core.config_io import merge_config_preserving_keys
            merged_incoming = merge_config_preserving_keys(before, incoming)
        except Exception as exc:
            logger.warning(f"AI-Hints: merge_config_preserving_keys failed ({exc.__class__.__name__}); using incoming config")
            merged_incoming = incoming
        saved = store.replace(merged_incoming)
        if _engine is not None:
            _engine.invalidate_choices_cache()
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})

    changed = sorted(
        key for key in set(before) | set(saved) if before.get(key) != saved.get(key)
    )
    keys = saved.get("api_keys") if isinstance(saved.get("api_keys"), dict) else {}

    def _has_configured_key(val: Any) -> bool:
        if isinstance(val, str):
            return bool(val.strip())
        if isinstance(val, (list, tuple, set)):
            return any(isinstance(item, str) and item.strip() for item in val)
        return False

    providers_with_keys = sorted(
        str(name) for name, value in keys.items() if _has_configured_key(value)
    )
    global_priority = saved.get("global_model_priority")
    if not isinstance(global_priority, list):
        global_priority = []
    enabled_global_rows = [
        row
        for row in global_priority
        if isinstance(row, (list, tuple)) and len(row) >= 2 and row[0] and row[1]
    ]
    disabled_global = saved.get("disabled_global_model_priority")
    if not isinstance(disabled_global, list):
        disabled_global = []
    return _json(
        {
            "ok": True,
            "imported": len(incoming),
            "changed": changed,
            "providersWithKeys": providers_with_keys,
            "advancedFallbackEnabled": bool(saved.get("use_global_model_priority")),
            "advancedFallbackRows": len(enabled_global_rows),
            "disabledAdvancedFallbackRows": len(disabled_global),
            "config": saved,
        }
    )


def export_config() -> str:
    return _json({"ok": True, "config": _store.get() if _store else {}})


# ---------------------------------------------------------------------- cards
def resolve_card(deck: str, note_type: str, text: str, ord_: int = 0) -> str:
    try:
        return _json(
            _require().resolve_card(
                str(deck or ""), str(note_type or ""), str(text or ""), int(ord_)
            )
        )
    except Exception as exc:
        logger.error(f"AI-Hints: resolve_card failed: {exc}")
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def resolve_card_id(cid: int) -> str:
    try:
        return _json(_require().resolve_card_id(int(cid)))
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def state(nid: int, ord_: int, is_answer: bool, deck: str = "") -> str:
    try:
        return _json(_require().state(int(nid), int(ord_), bool(is_answer), str(deck or "")))
    except Exception as exc:
        logger.error(f"AI-Hints: state failed: {exc}")
        logger.debug(traceback.format_exc())
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def command(nid: int, ord_: int, command_json: str) -> str:
    """Dispatch one reviewer command. Generation runs off-thread."""
    try:
        payload = json.loads(command_json or "{}")
        if isinstance(payload, str):
            payload = {"action": payload}
        if not isinstance(payload, dict):
            raise ValueError("command must be an object")
        engine = _require()
        nid = int(nid)
        ord_ = int(ord_)
    except Exception as exc:
        return _json({"ok": False, "error": f"bad command: {exc}"})

    action = str(payload.get("action") or "")

    if action == "generate":
        return _spawn_generate(engine, nid, ord_, payload)
    if action == "generate_override":
        return _spawn_generate(
            engine,
            nid,
            ord_,
            payload,
            provider=payload.get("provider"),
            model=payload.get("model"),
            only_this_provider=bool(
                str(payload.get("provider") or "").strip()
                and str(payload.get("model") or "").strip()
            ),
            variant=payload.get("variant"),
        )
    if action == "cancel":
        return _json(engine.cancel(nid, ord_))
    if action == "clear":
        return _json(engine.clear(nid, ord_))
    if action == "skip":
        return _json(engine.skip(nid, ord_))
    if action == "unskip":
        return _json(engine.unskip(nid, ord_))
    if action == "refresh":
        return _json(engine.state(nid, ord_, bool(payload.get("isAnswer"))))
    if action == "edit_item":
        raw_index = payload.get("index")
        if raw_index is None or isinstance(raw_index, bool):
            return _json({"ok": False, "error": "index-required"})
        try:
            idx = int(raw_index)
        except (TypeError, ValueError):
            return _json({"ok": False, "error": "invalid-index"})
        return _json(
            engine.edit_item(
                nid,
                ord_,
                str(payload.get("type") or ""),
                idx,
                str(payload.get("value") or ""),
            )
        )
    if action == "add_item":
        return _json(
            engine.add_item(
                nid,
                ord_,
                str(payload.get("type") or "hints"),
                str(payload.get("value") or ""),
            )
        )
    if action == "remove_warning":
        return _json(engine.remove_warning(nid, ord_))
    if action == "undo":
        return _json(engine.undo_last(nid, ord_))
    if action == "redo":
        return _json(engine.redo_last(nid, ord_))
    if action == "rate_good":
        return _json({"ok": True, "clientAnswer": 3})
    if action == "rate_again":
        return _json({"ok": True, "clientAnswer": 1})
    return _json({"ok": False, "error": f"unknown action: {action}"})


def _spawn_generate(
    engine: Engine,
    nid: int,
    ord_: int,
    payload: Dict[str, Any],
    provider: Optional[str] = None,
    model: Optional[str] = None,
    only_this_provider: bool = False,
    variant: Optional[Dict[str, Any]] = None,
) -> str:
    if provider is None:
        provider = payload.get("provider")
    if model is None:
        model = payload.get("model")
    thread = threading.Thread(
        target=engine.generate,
        kwargs={
            "nid": nid,
            "ord_": ord_,
            "override_provider": provider or None,
            "override_model": model or None,
            "only_this_provider": bool(only_this_provider),
            "override_variant": variant if isinstance(variant, dict) else None,
            "is_pregen": bool(payload.get("isPregen")),
            "is_manual": not bool(payload.get("isPregen")),
        },
        name=f"aihints-gen-{nid}",
        daemon=True,
    )
    thread.start()
    return _json({"ok": True, "started": True})


# ------------------------------------------------------------------- bulk ops
def bulk_action(query: str, action: str, limit: int = 200) -> str:
    try:
        return _json(_require().bulk_action(str(query or ""), str(action or ""), int(limit)))
    except Exception as exc:
        logger.error(f"AI-Hints: bulk {action} failed: {exc}")
        logger.debug(traceback.format_exc())
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def cancel_all() -> str:
    """Desktop's "Stop All": cancel reviewer generations and the batch runner."""
    try:
        engine = _require()
        result = engine.cancel()
        if _batch is not None:
            result["batch"] = _batch.cancel()
        return _json({"ok": True, **result})
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


# ------------------------------------------------------------------ templates
def install_templates(port: int, model_id: int = -1, secret: str = "") -> str:
    try:
        return _json(
            _require().install_templates(int(port), None if int(model_id) < 0 else int(model_id), str(secret))
        )
    except Exception as exc:
        logger.error(f"AI-Hints: install templates failed: {exc}")
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def migrate_templates(port: int, secret: str = "") -> str:
    try:
        return _json(_require().migrate_templates(int(port), str(secret)))
    except Exception as exc:
        logger.error(f"AI-Hints: migrate templates failed: {exc}")
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def remove_templates(model_id: int = -1) -> str:
    try:
        return _json(_require().remove_templates(None if int(model_id) < 0 else int(model_id)))
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def template_status(port: int, secret: str = "") -> str:
    try:
        return _json(_require().template_status(int(port), str(secret)))
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})

# ---------------------------------------------------------------- model tests
def test_provider(provider: str, model: str = "") -> str:
    try:
        return _json(_require().test_provider(provider, model))
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def fetch_models(provider: str) -> str:
    try:
        return _json(_require().fetch_models(provider))
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


# ---------------------------------------------------------------------- batch
def batch_start(payload_json: str) -> str:
    try:
        payload = json.loads(payload_json or "{}")
        if not isinstance(payload, dict):
            payload = {}
        return _json(
            _batch.start(
                str(payload.get("query") or ""),
                int(payload.get("limit") or 50),
                str(payload.get("provider") or ""),
                str(payload.get("model") or ""),
                bool(payload.get("skipExisting", True)),
            )
        )
    except Exception as exc:
        return _json({"ok": False, "error": str(exc) or exc.__class__.__name__})


def batch_pause() -> str:
    return _json(_batch.pause() if _batch else {"ok": False})


def batch_resume() -> str:
    return _json(_batch.resume() if _batch else {"ok": False})


def batch_cancel() -> str:
    return _json(_batch.cancel() if _batch else {"ok": False})


def batch_status() -> str:
    return _json({"ok": True, "state": _batch.status() if _batch else {}})


# ----------------------------------------------------------------------- logs
def _log_path() -> str:
    try:
        path = _logger_module._log_path()
        if path:
            return path
    except Exception:
        pass
    if _store is not None:
        # The vendored add-on's config_io.resolve_data_file() places mutable
        # files under <data_dir>/ai_hints_bin when AIHINTS_DATA_DIR is set.
        # Keep the Logs screen and Clear Log pointed at that same canonical
        # file rather than a sibling path that the logger never writes to.
        return os.path.join(_store.data_dir, "ai_hints_bin", "ai_hints.log")
    return ""


def logs_tail(lines: int = 400) -> str:
    path = _log_path()
    try:
        limit = max(0, int(lines))
        if limit == 0:
            return _json({"ok": True, "path": path, "lines": []})
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            content = list(deque(handle, maxlen=limit))
        return _json({"ok": True, "path": path, "lines": content})
    except FileNotFoundError:
        return _json({"ok": True, "path": path, "lines": []})
    except Exception as exc:
        return _json({"ok": False, "error": str(exc), "lines": []})


def clear_logs() -> str:
    try:
        _logger_module.clear_log_file()
        return _json({"ok": True, "path": _log_path()})
    except Exception as exc:
        return _json({"ok": False, "error": str(exc)})


def shutdown() -> str:
    try:
        if _engine is not None:
            _engine.shutdown()
        if _batch is not None:
            _batch.cancel()
    except Exception:
        pass
    return _json({"ok": True})
