import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from addon import logger as log_mod


class ClearLogRetryTests(unittest.TestCase):
    def test_clear_retries_handler_creation_once(self):
        """clear_log_file detaches handlers before recreating one; a
        transient failure there must be retried, not leave the session
        logger with no handlers at all."""
        saved_handlers = list(log_mod.logger.handlers)
        tmp = tempfile.mkdtemp()
        log_path = os.path.join(tmp, "ai_hints.log")
        with open(log_path, "w") as f:
            f.write("old log\n")

        import logging
        fake_handler = logging.NullHandler()
        calls = {"n": 0}

        def flaky_build(path):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("boom")
            return fake_handler

        try:
            with patch.object(log_mod, "_log_path", return_value=log_path), \
                 patch.object(log_mod, "_build_file_handler", side_effect=flaky_build):
                log_mod.clear_log_file()
            self.assertEqual(calls["n"], 2)
            self.assertIn(fake_handler, log_mod.logger.handlers)
            self.assertFalse(os.path.exists(log_path))
        finally:
            for h in list(log_mod.logger.handlers):
                log_mod.logger.removeHandler(h)
            for h in saved_handlers:
                log_mod.logger.addHandler(h)


class InfoNotificationTests(unittest.TestCase):
    def test_info_shows_nonmodal_box(self):
        import sys as _sys
        import types as _types
        from unittest.mock import MagicMock as _MM

        instance = _MM()
        fake_qt = _types.ModuleType("aqt.qt")
        fake_qt.QMessageBox = _MM(return_value=instance)
        fake_qt.Qt = _MM()
        fake_aqt = _types.ModuleType("aqt")
        fake_aqt.mw = _MM()
        fake_aqt.qt = fake_qt
        saved = {k: _sys.modules.get(k) for k in ("aqt", "aqt.qt")}
        _sys.modules["aqt"] = fake_aqt
        _sys.modules["aqt.qt"] = fake_qt
        try:
            log_mod.info("hello user")
        finally:
            for k, v in saved.items():
                if v is not None:
                    _sys.modules[k] = v
                else:
                    _sys.modules.pop(k, None)
        instance.setModal.assert_called_once_with(False)
        instance.show.assert_called_once_with()
        instance.setText.assert_called_once_with("hello user")


if __name__ == "__main__":
    unittest.main()
