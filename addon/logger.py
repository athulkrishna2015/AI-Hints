import logging
import os
import threading
from logging.handlers import RotatingFileHandler

log_context = threading.local()

LOG_FILENAME = "ai_hints.log"


_handler_lock = threading.Lock()


class ContextFilter(logging.Filter):
    def filter(self, record):
        source = getattr(log_context, "source", None)
        if source and not getattr(record, "_ai_hints_ctx_applied", False):
            prefix = f"[{source.upper()}] "
            if isinstance(record.msg, str):
                if not record.msg.startswith(prefix):
                    record.msg = prefix + record.msg
            else:
                record.msg = f"{prefix}{record.msg}"
            record._ai_hints_ctx_applied = True
        return True


def _log_path() -> str:
    """Log file lives in the profile data dir so it survives addon updates."""
    try:
        from .config_io import resolve_data_file

        return resolve_data_file(LOG_FILENAME)
    except Exception:
        return os.path.join(os.path.dirname(__file__), LOG_FILENAME)


def _build_file_handler(log_file: str) -> RotatingFileHandler:
    # 3 rotations: ai_hints.log, ai_hints.log.1, ai_hints.log.2, ai_hints.log.3 (4 files total)
    handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    handler.setFormatter(formatter)
    return handler


def _detect_initial_level() -> int:
    try:
        from aqt import mw

        if mw is not None and mw.addonManager is not None:
            addon_package = __name__.split(".")[0]
            config = mw.addonManager.getConfig(addon_package)
            if config and config.get("debug_logging", False):
                return logging.DEBUG
    except Exception:
        pass
    return logging.INFO


def get_logger():
    logger = logging.getLogger("AI-Hints")
    if not logger.handlers:
        logger.setLevel(_detect_initial_level())

        # Check if we are running in a test environment to avoid polluting production logs
        import sys

        is_testing = (
            any("unittest" in m or "pytest" in m for m in sys.modules)
            or (len(sys.argv) > 0 and any(t in sys.argv[0] for t in ["tests", "unittest", "pytest"]))
        )

        if is_testing:
            logger.addHandler(logging.NullHandler())
            _add_context_filter(logger)
            return logger

        # NOTE: no file handler here! At import time the profile is not open
        # yet, so _log_path() would resolve to the addon folder and every log
        # stream (handler vs Logs tab vs Clear button) would split across two
        # different files. The file handler is attached once the profile opens
        # via rebind_file_logging().
        _add_context_filter(logger)

    return logger


def _add_context_filter(log: logging.Logger) -> None:
    if not any(isinstance(f, ContextFilter) for f in log.filters):
        log.addFilter(ContextFilter())


def rebind_file_logging():
    """(Re)attach the rotating file handler at the CURRENT _log_path().

    Called when the profile opens — the earliest moment the profile-scoped
    data directory is known. Closes any previously-bound file handlers (e.g.
    ones created by older builds at import time, or pointing at another
    profile) so the handler, the Logs tab and Clear Log all operate on the
    exact same file. Rolls the previous session's content over so each
    session starts with a fresh ai_hints.log.
    """
    with _handler_lock:
        # Detach existing file handlers first.
        for h in list(logger.handlers):
            if isinstance(h, RotatingFileHandler):
                try:
                    h.close()
                except Exception:
                    pass
                logger.removeHandler(h)
        _add_context_filter(logger)

        log_file = _log_path()
        try:
            parent = os.path.dirname(log_file)
            if parent:
                os.makedirs(parent, exist_ok=True)
        except Exception:
            pass
        try:
            handler = _build_file_handler(log_file)
        except Exception as e:
            logger.error(f"AI-Hints: could not attach file log handler at {log_file}: {e}")
            return log_file
        logger.addHandler(handler)

        # Force a rotation on startup so each Anki session starts with a fresh ai_hints.log
        try:
            if os.path.exists(log_file) and os.path.getsize(log_file) > 0:
                handler.doRollover()
        except Exception:
            pass
        return log_file


logger = get_logger()


class SharedState:
    def __init__(self):
        self.GLOBAL_STOP = False


state = SharedState()


def clear_log_file():
    """Clear only the current log file (called on startup when enabled).

    Startup rotation has already moved the previous current log to ``.1``.
    Keep ``.1`` through ``.3`` as the three session backups instead of
    deleting them when auto-clear is enabled.
    """
    with _handler_lock:
        # Detach file handlers before deleting their files.
        for h in list(logger.handlers):
            if isinstance(h, RotatingFileHandler):
                try:
                    h.close()
                except Exception:
                    pass
                logger.removeHandler(h)

        base = _log_path()
        removed = False
        try:
            if os.path.exists(base):
                os.remove(base)
                removed = True
        except OSError:
            pass

        try:
            logger.addHandler(_build_file_handler(base))
        except Exception:
            # Never leave the logger handler-less (all session logging lost):
            # recreate the data dir and retry once before giving up.
            try:
                parent = os.path.dirname(base)
                if parent:
                    os.makedirs(parent, exist_ok=True)
                logger.addHandler(_build_file_handler(base))
            except Exception:
                pass
    logger.info("New session started. Log cleared." if removed else "New session started. Log rotated.")


def info(msg, parent=None):
    logger.info(f"Notification: {msg}")
    # Non-blocking notification: aqt's showInfo is modal and froze Anki
    # behind every informational popup. Widgets may only be created on
    # the main thread; background callers log only (their user-facing
    # completions are marshalled via taskman at the call site).
    if threading.current_thread() is not threading.main_thread():
        return
    try:
        from aqt import mw
        from aqt.qt import QMessageBox, Qt
        box = QMessageBox(mw)
        box.setWindowTitle("AI-Hints")
        box.setText(msg)
        box.setIcon(QMessageBox.Icon.Information)
        box.setModal(False)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        box.show()
    except Exception:
        try:
            from aqt.utils import showInfo
            showInfo(msg, parent=parent)
        except Exception:
            pass


def tooltip(msg, period=3000):
    from aqt.utils import tooltip as aqt_tooltip

    logger.info(f"Notification: {msg}")
    aqt_tooltip(msg, period=period)
