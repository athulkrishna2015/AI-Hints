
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


class TestScheduleGenerationDone(unittest.TestCase):
    def tearDown(self):
        reviewer_hooks.mw.taskman.run_on_main.side_effect = None
        reviewer_hooks._generating_card_ids.discard(4242)
        reviewer_hooks._generating_card_ids.discard(4243)
        reviewer_hooks._generation_tokens.pop(4242, None)
        reviewer_hooks._generation_tokens.pop(4243, None)

    def test_schedule_failure_clears_generating_state(self):
        reviewer_hooks._generating_card_ids.add(4242)
        reviewer_hooks._generation_tokens[4242] = 7
        reviewer_hooks.mw.taskman.run_on_main.side_effect = RuntimeError("no loop")
        reviewer_hooks._schedule_generation_done(4242, lambda r: None, {"hints": []})
        self.assertNotIn(4242, reviewer_hooks._generating_card_ids)
        self.assertNotIn(4242, reviewer_hooks._generation_tokens)

    def test_schedule_failure_stale_token_preserves_newer_attempt(self):
        # A superseded worker whose main-thread scheduling fails must not
        # retire the newer attempt's token/generating flag.
        reviewer_hooks._generating_card_ids.add(4242)
        reviewer_hooks._generation_tokens[4242] = 9  # newer attempt owns the card
        reviewer_hooks.mw.taskman.run_on_main.side_effect = RuntimeError("no loop")
        reviewer_hooks._schedule_generation_done(4242, lambda r: None, {"hints": []}, token=7)
        self.assertIn(4242, reviewer_hooks._generating_card_ids)
        self.assertEqual(reviewer_hooks._generation_tokens[4242], 9)

    def test_schedule_success_delivers_result(self):
        captured = []
        reviewer_hooks.mw.taskman.run_on_main.side_effect = lambda fn: captured.append(fn)
        reviewer_hooks._schedule_generation_done(
            4243, lambda r: captured.append(r), {"hints": ["h"]})
        captured[0]()
        self.assertEqual(captured[1], {"hints": ["h"]})


class TestPregenCacheSaveRace(unittest.TestCase):
    def test_superseded_save_does_not_overwrite_newer(self):
        import json as _json
        import os as _os
        import tempfile as _tf
        from unittest.mock import patch as _patch

        targets = []

        class FakeThread:
            def __init__(self, target=None, daemon=None):
                self._target = target

            def start(self):
                targets.append(self._target)

        with _tf.TemporaryDirectory() as td:
            path = _os.path.join(td, "pregen.json")
            cache = reviewer_hooks.PregenCache(path)
            with _patch("threading.Thread", FakeThread):
                cache[1] = {"v": 1}
                cache[2] = {"v": 2}
            # Run newest writer first, then the superseded older one.
            targets[1]()
            targets[0]()
            with open(path, encoding="utf-8") as f:
                on_disk = _json.load(f)
            self.assertEqual(set(on_disk.keys()), {"1", "2"})

    def test_cache_is_capped(self):
        import os as _os
        import tempfile as _tf
        from unittest.mock import patch as _patch

        with _tf.TemporaryDirectory() as td:
            cache = reviewer_hooks.PregenCache(_os.path.join(td, "pregen.json"))
            with _patch.object(reviewer_hooks.PregenCache, "save", lambda self: None):
                for i in range(505):
                    cache[i] = {"hints": []}
            self.assertLessEqual(len(cache), 500)
            self.assertNotIn(0, cache)
            self.assertIn(504, cache)


class TestRedoNoOp(unittest.TestCase):
    def tearDown(self):
        reviewer_hooks._ai_redo_stack.clear()
        reviewer_hooks._ai_undo_stack.clear()

    def test_redo_noop_repushes_snap_without_polluting_undo(self):
        from types import SimpleNamespace
        from unittest.mock import patch as _patch

        class _Note:
            fields = ["Front", "Back"]
            id = 55

            def values(self):
                return list(self.fields)

        snap = {"card_id": 777, "note_id": 55, "field_idx": 0, "block_html": "<div>x</div>"}
        reviewer_hooks._ai_redo_stack[:] = [snap]
        reviewer_hooks._ai_undo_stack.clear()
        card = SimpleNamespace(id=777, note=lambda: _Note())
        reviewer_hooks.mw.reviewer.card = card
        with _patch.object(reviewer_hooks, "_apply_restore_to_fields",
                           return_value=(["Front", "Back"], "nothing to redo", False)), \
             _patch.object(reviewer_hooks, "_capture_ai_snapshot",
                           return_value={"field_idx": 0, "block_html": "<div>y</div>"}):
            reviewer_hooks.redo_last_ai_update()
        self.assertEqual(reviewer_hooks._ai_redo_stack, [snap])
        self.assertEqual(reviewer_hooks._ai_undo_stack, [])


class TestVersionGate(unittest.TestCase):
    def test_version_less_than_tolerates_suffixes(self):
        vl = reviewer_hooks._version_less_than
        self.assertFalse(vl("9.3.7-beta", "9.3.7"))
        self.assertTrue(vl("9.3.7-beta", "9.3.8"))
        self.assertTrue(vl("", "9.3.7"))
        self.assertFalse(vl("v9.3.7", "9.3.7"))
        self.assertTrue(vl("9.3", "9.3.1"))


    def test_escape_search_quoted(self):
        esc = config_io.escape_search_quoted
        self.assertEqual(esc("Plain Deck"), "Plain Deck")
        self.assertEqual(esc('My "Quoted" Deck'), 'My \\"Quoted\\" Deck')
        self.assertEqual(esc("back\\slash"), "back\\\\slash")


if __name__ == "__main__":
    unittest.main()
