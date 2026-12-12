
import sys
import os
import unittest
from unittest.mock import MagicMock
from types import ModuleType

# Mock aqt and other Anki components before importing reviewer_hooks
mock_aqt = MagicMock()
sys.modules['aqt'] = mock_aqt

mock_qt = ModuleType('aqt.qt')
sys.modules['aqt.qt'] = mock_qt


class DummySignal:
    def connect(self, *args): pass


class Dummy:
    def __init__(self, *args, **kwargs):
        self.triggered = DummySignal()
        self.clicked = DummySignal()
    def setVisible(self, *args): pass
    def setEnabled(self, *args): pass


qt_names = [
    'QDialog', 'QWidget', 'QComboBox', 'QLineEdit', 'QSpinBox', 'QCheckBox',
    'QPushButton', 'QVBoxLayout', 'QHBoxLayout', 'QFormLayout', 'QTabWidget',
    'QGroupBox', 'QLabel', 'QPlainTextEdit', 'QTimer', 'QMessageBox',
    'QMenu', 'QAction', 'QPoint', 'QFontDatabase', 'QApplication', 'QScrollArea',
    'QPixmap', 'QStyledItemDelegate', 'QEvent'
]
for name in qt_names:
    setattr(mock_qt, name, Dummy)
mock_qt.Qt = MagicMock()
mock_qt.Qt.WindowType = MagicMock()

sys.modules['aqt.utils'] = MagicMock()
sys.modules['aqt.gui_hooks'] = MagicMock()
sys.modules['aqt.webview'] = MagicMock()
sys.modules['aqt.webview'].AnkiWebView = Dummy

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from addon import reviewer_hooks, config_io


class FakeMW:
    """Non-Mock mw stand-in: get_cached_config must take the caching path."""
    def __init__(self):
        self.calls = 0
        self.cfg = {"x": 1}
        outer = self

        class FakeAddonManager:
            def getConfig(self, pkg):
                outer.calls += 1
                return dict(outer.cfg)
        self.addonManager = FakeAddonManager()


class TestCachedConfig(unittest.TestCase):
    def setUp(self):
        self._orig_mw = sys.modules['aqt'].mw
        self._orig_addon_dir = config_io._ADDON_DIR
        config_io._config_cache.clear()

    def tearDown(self):
        sys.modules['aqt'].mw = self._orig_mw
        config_io._ADDON_DIR = self._orig_addon_dir
        config_io._config_cache.clear()

    def test_mock_mw_bypasses_cache(self):
        sys.modules['aqt'].mw = MagicMock()
        sys.modules['aqt'].mw.addonManager.getConfig.return_value = {"a": 1}
        self.assertEqual(config_io.get_cached_config("pkg"), {"a": 1})
        sys.modules['aqt'].mw.addonManager.getConfig.return_value = {"a": 2}
        self.assertEqual(config_io.get_cached_config("pkg"), {"a": 2})

    def test_real_mw_caches_until_stat_changes(self):
        import tempfile
        fake = FakeMW()
        sys.modules['aqt'].mw = fake
        with tempfile.TemporaryDirectory() as td:
            config_io._ADDON_DIR = td
            with open(os.path.join(td, "meta.json"), "w") as f:
                f.write("{}")
            with open(os.path.join(td, "config.json"), "w") as f:
                f.write("{}")

            first = config_io.get_cached_config("pkg")
            second = config_io.get_cached_config("pkg")
            self.assertEqual(fake.calls, 1)
            self.assertEqual(first, {"x": 1})
            self.assertEqual(second, {"x": 1})

            # Top-level mutation of a returned copy must not poison the cache.
            second["y"] = 9
            third = config_io.get_cached_config("pkg")
            self.assertNotIn("y", third)
            self.assertEqual(fake.calls, 1)

            # A config save changes meta.json's stat key -> refresh.
            with open(os.path.join(td, "meta.json"), "w") as f:
                f.write('{"config": {"x": 2}}')
            fake.cfg = {"x": 2}
            fourth = config_io.get_cached_config("pkg")
            self.assertEqual(fake.calls, 2)
            self.assertEqual(fourth, {"x": 2})


class FakeNote:
    def __init__(self, nid, fields):
        self.id = nid
        self._fields = fields

    def values(self):
        return self._fields


class FakeParser:
    def __init__(self, result=False):
        self.calls = 0
        self.result = result

    def format_unformatted_blocks_in_note(self, note, card):
        self.calls += 1
        return self.result


class TestFormatBlocksOnce(unittest.TestCase):
    def setUp(self):
        reviewer_hooks._FORMATTED_CHECKED.clear()

    def test_same_content_checked_once(self):
        note = FakeNote(42, ["Front", "Back"])
        parser = FakeParser(result=False)
        self.assertFalse(reviewer_hooks._format_blocks_once(parser, note, None))
        self.assertFalse(reviewer_hooks._format_blocks_once(parser, note, None))
        self.assertEqual(parser.calls, 1)

    def test_changed_content_rechecked_and_change_propagates(self):
        note = FakeNote(42, ["Front", "Back"])
        parser = FakeParser(result=True)
        self.assertTrue(reviewer_hooks._format_blocks_once(parser, note, None))
        note._fields = ["Front edited", "Back"]
        self.assertTrue(reviewer_hooks._format_blocks_once(parser, note, None))
        self.assertEqual(parser.calls, 2)


class TestNoUncachedGetConfigOnHotPaths(unittest.TestCase):
    def test_no_direct_getconfig_assignments(self):
        import re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for rel in ("addon/reviewer_hooks.py", "addon/batch_manager.py", "addon/ai_client.py"):
            src = open(os.path.join(root, rel)).read()
            hits = re.findall(r"=\s*mw\.addonManager\.getConfig\(", src)
            self.assertEqual(hits, [], f"{rel} still reads config uncached: {len(hits)} site(s)")


if __name__ == "__main__":
    unittest.main()
