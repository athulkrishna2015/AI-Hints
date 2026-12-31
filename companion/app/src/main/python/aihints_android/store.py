"""Configuration, data directory and per-card undo history."""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional


def _core_dir() -> str:
    """Locate the core package without assuming a checkout layout.

    In the APK the core is merged next to this package; during development it
    lives in Gradle's generated tree. ``find_spec`` handles both.
    """
    spec = importlib.util.find_spec("ai_hints_core")
    if spec and spec.origin:
        return os.path.dirname(os.path.abspath(spec.origin))
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ai_hints_core")


CORE_DIR = _core_dir()
DEFAULT_CONFIG_PATH = os.path.join(CORE_DIR, "config.json")


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_defaults() -> Dict[str, Any]:
    try:
        with open(DEFAULT_CONFIG_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


class ConfigStore:
    """Add-on config semantics, stored in the app's private data dir.

    The vendored core reads ``AIHINTS_DATA_DIR`` (see ``config_io``), so setting
    that env var here keeps logger/config paths consistent with the add-on.
    """

    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        os.environ["AIHINTS_DATA_DIR"] = data_dir
        self.path = os.path.join(data_dir, "config.json")
        self._lock = threading.RLock()
        self._defaults = load_defaults()
        self._config = self._read()

    def _read(self) -> Dict[str, Any]:
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                saved = json.load(handle)
        except FileNotFoundError:
            saved = {}
        except Exception:
            # Preserve a backup of corrupt config files before falling back to defaults.
            try:
                if os.path.exists(self.path):
                    backup = f"{self.path}.corrupt.{int(time.time())}"
                    shutil.copy2(self.path, backup)
            except Exception:
                pass
            saved = {}
        if not isinstance(saved, dict):
            saved = {}
        return _deep_merge(self._defaults, saved)

    @property
    def defaults(self) -> Dict[str, Any]:
        return copy.deepcopy(self._defaults)

    def get(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._config)

    def replace(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Store a full config object (already merged/validated by the caller)."""
        with self._lock:
            merged = _deep_merge(self._defaults, config or {})
            self._config = merged
            self._write(merged)
            return copy.deepcopy(merged)

    def update(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            self._config = _deep_merge(self._config, patch or {})
            self._write(self._config)
            return copy.deepcopy(self._config)

    def set_value(self, key: str, value: Any) -> Dict[str, Any]:
        return self.update({key: value})

    def reset(self) -> Dict[str, Any]:
        with self._lock:
            self._config = copy.deepcopy(self._defaults)
            self._write(self._config)
            return copy.deepcopy(self._config)

    @staticmethod
    def _atomic_write_json(target_path: str, payload: Any) -> None:
        parent = os.path.dirname(target_path) or "."
        os.makedirs(parent, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, ensure_ascii=False, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, target_path)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def _write(self, config: Dict[str, Any]) -> None:
        self._atomic_write_json(self.path, config)

        # Also write meta.json in the core dir so the vendor's
        # read_meta_config() (which looks for _ADDON_DIR/meta.json) finds
        # the user's actual config instead of falling back to defaults.
        try:
            meta_path = os.path.join(CORE_DIR, "meta.json")
            self._atomic_write_json(meta_path, {"config": config})
        except Exception:
            pass


class UndoStack:
    """Per-note field snapshots. AnkiDroid exposes no collection undo to us."""

    LIMIT = 40

    def __init__(self):
        self._lock = threading.RLock()
        self._undo: Dict[int, List[Dict[str, Any]]] = {}
        self._redo: Dict[int, List[Dict[str, Any]]] = {}

    def push(self, nid: int, snapshot: Dict[str, Any], label: str = "") -> None:
        with self._lock:
            stack = self._undo.setdefault(int(nid), [])
            stack.append({"snapshot": snapshot, "label": label})
            if len(stack) > self.LIMIT:
                del stack[0]
            self._redo[int(nid)] = []

    def peek_undo(self, nid: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            stack = self._undo.get(int(nid)) or []
            if not stack:
                return None
            return stack[-1]

    pop = peek_undo

    def peek_redo(self, nid: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            stack = self._redo.get(int(nid)) or []
            if not stack:
                return None
            return stack[-1]

    def commit_undo(self, nid: int, current: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            stack = self._undo.get(int(nid)) or []
            if not stack:
                return None
            entry = stack.pop()
            self._redo.setdefault(int(nid), []).append(
                {"snapshot": current, "label": entry.get("label", "")}
            )
            return entry

    def commit_redo(self, nid: int, current: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self._lock:
            stack = self._redo.get(int(nid)) or []
            if not stack:
                return None
            entry = stack.pop()
            self._undo.setdefault(int(nid), []).append(
                {"snapshot": current, "label": entry.get("label", "")}
            )
            return entry

    def forget(self, nid: int) -> None:
        with self._lock:
            self._undo.pop(int(nid), None)
            self._redo.pop(int(nid), None)

    def depth(self, nid: int) -> tuple[int, int]:
        with self._lock:
            return (
                len(self._undo.get(int(nid)) or []),
                len(self._redo.get(int(nid)) or []),
            )


class PregenCache:
    """Disk-backed FIFO cache for pre-generated card payloads keyed by (nid, ord).

    Mirrors desktop reviewer_hooks.PregenCache: persists under
    <data_dir>/ai_hints_bin/pregen_cache.json with atomic writes and
    generation-guarded async flushing so older snapshots never overwrite newer ones.
    """

    MAX_ENTRIES = 500

    def __init__(self, data_dir: str):
        self.path = os.path.join(data_dir, "ai_hints_bin", "pregen_cache.json")
        self._lock = threading.RLock()
        self._save_lock = threading.Lock()
        self._save_gen = 0
        self._last_thread: Optional[threading.Thread] = None
        self._data: Dict[str, Dict[str, Any]] = {}
        self.load()

    @staticmethod
    def _key(nid: int, ord_: int) -> str:
        return f"{int(nid)}:{int(ord_)}"

    def load(self) -> None:
        try:
            if os.path.exists(self.path):
                with open(self.path, "r", encoding="utf-8") as handle:
                    raw = json.load(handle)
                if isinstance(raw, dict):
                    with self._lock:
                        self._data = {
                            str(k): v for k, v in raw.items() if isinstance(v, dict)
                        }
        except Exception:
            pass

    def _schedule_save(self) -> None:
        # Assign snapshot and generation atomically under _lock so out-of-order
        # writers can never overwrite a newer snapshot with an older one.
        with self._lock:
            snapshot = copy.deepcopy(self._data)
            self._save_gen += 1
            my_gen = self._save_gen
        path = self.path

        def _write() -> None:
            with self._save_lock:
                with self._lock:
                    if my_gen != self._save_gen:
                        return
                try:
                    parent = os.path.dirname(path) or "."
                    os.makedirs(parent, exist_ok=True)
                    fd, tmp = tempfile.mkstemp(prefix=".pregen_", suffix=".json", dir=parent)
                    try:
                        with os.fdopen(fd, "w", encoding="utf-8") as handle:
                            json.dump(snapshot, handle, ensure_ascii=False)
                            handle.flush()
                            os.fsync(handle.fileno())
                        os.replace(tmp, path)
                    except Exception:
                        try:
                            os.unlink(tmp)
                        except OSError:
                            pass
                        raise
                except Exception:
                    pass

        thread = threading.Thread(target=_write, name="aihints-pregen-save", daemon=True)
        with self._save_lock:
            self._last_thread = thread
        thread.start()

    def flush(self, timeout: float = 1.0) -> None:
        with self._save_lock:
            thread = self._last_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def __contains__(self, item: object) -> bool:
        if isinstance(item, tuple) and len(item) == 2:
            key = self._key(item[0], item[1])
        else:
            key = str(item)
        with self._lock:
            return key in self._data

    def get(self, nid: int, ord_: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            val = self._data.get(self._key(nid, ord_))
            return copy.deepcopy(val) if val is not None else None

    def put(self, nid: int, ord_: int, payload: Dict[str, Any]) -> None:
        key = self._key(nid, ord_)
        with self._lock:
            self._data.pop(key, None)
            self._data[key] = copy.deepcopy(payload)
            while len(self._data) > self.MAX_ENTRIES:
                oldest = next(iter(self._data))
                del self._data[oldest]
        self._schedule_save()

    def pop(self, nid: int, ord_: int) -> Optional[Dict[str, Any]]:
        key = self._key(nid, ord_)
        with self._lock:
            val = self._data.pop(key, None)
        if val is not None:
            self._schedule_save()
            return copy.deepcopy(val)
        return None

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
        self._schedule_save()
