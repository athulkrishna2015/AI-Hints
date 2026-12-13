"""Unit tests for the PiperTTS bulk-save patch (no live PiperTTS needed).

Regression: the wrapper's blanket except fell back to calling the original
bulk save a second time after a mid-save failure. The original appends
[sound:...] to the note in place, so the retry duplicated the sound tag.
"""
import importlib
import os
import sys
import types
import unittest
from unittest.mock import MagicMock

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class FakeNote:
    def __init__(self, nid, fields):
        self.id = nid
        self._fields = dict(fields)

    def keys(self):
        return list(self._fields.keys())

    def __getitem__(self, key):
        return self._fields[key]

    def __setitem__(self, key, value):
        self._fields[key] = value


HINTS_DIV = '<div class="ai-hints-json">{"c1": {"hints": ["h"]}}</div>'


def _load_patch(fake_bulk_fn):
    """Seed fake PiperTTS modules + stub addon package, import the patcher,
    run setup, and return the patched bulk function."""
    saved = {}
    for name in ("aqt", "addon", "addon.logger", "addon.patches.tts_addon_patch"):
        saved[name] = sys.modules.get(name)

    aqt = types.ModuleType("aqt")
    aqt.mw = MagicMock()
    sys.modules["aqt"] = aqt

    pkg = types.ModuleType("addon")
    pkg.__path__ = [os.path.join(PROJECT_ROOT, "addon")]
    pkg.__package__ = "addon"
    sys.modules["addon"] = pkg

    logger_mod = types.ModuleType("addon.logger")
    logger_mod.logger = MagicMock()
    sys.modules["addon.logger"] = logger_mod

    for name in ("428593773", "428593773.bulk_add_voices"):
        mod = types.ModuleType(name)
        mod.__path__ = []
        sys.modules[name] = mod
    bulk_mod = types.ModuleType("428593773.bulk_add_voices.bulk_to_notes")
    bulk_mod.add_audio_to_card = fake_bulk_fn
    sys.modules["428593773.bulk_add_voices.bulk_to_notes"] = bulk_mod

    try:
        mod = importlib.import_module("addon.patches.tts_addon_patch")
        importlib.reload(mod)
        mod.setup_tts_addon_patch()
        return bulk_mod.add_audio_to_card
    finally:
        for name in ("428593773", "428593773.bulk_add_voices",
                     "428593773.bulk_add_voices.bulk_to_notes",
                     "addon.patches.tts_addon_patch"):
            sys.modules.pop(name, None)
        for name, val in saved.items():
            if val is not None:
                sys.modules[name] = val
            else:
                sys.modules.pop(name, None)


class FakeCol:
    def __init__(self, fresh_fields, fail_get=False):
        self._fresh = fresh_fields
        self._fail_get = fail_get
        self.saved = []

    def get_note(self, nid):
        if self._fail_get:
            raise RuntimeError("db gone")
        return FakeNote(nid, self._fresh)

    def update_note(self, note):
        self.saved.append((note.id, dict(note._fields)))

    def merge_undo_entries(self, undo_id):
        pass


class TtsBulkPatchTests(unittest.TestCase):
    def test_original_failure_is_not_retried(self):
        calls = []

        def fake_original(col, undo_id, note, field, audio):
            calls.append(1)
            note[field] += "[sound:x.mp3]"
            raise RuntimeError("db exploded")

        patched = _load_patch(fake_original)
        note = FakeNote(5, {"Front": "Q" + HINTS_DIV})
        col = FakeCol({"Front": "Q" + HINTS_DIV})
        with self.assertRaises(RuntimeError):
            patched(col, 1, note, "Front", "/tmp/x.mp3")
        self.assertEqual(len(calls), 1)
        self.assertEqual(note["Front"].count("[sound:"), 1)

    def test_prep_failure_still_saves_exactly_once(self):
        calls = []

        def fake_original(col, undo_id, note, field, audio):
            calls.append(1)
            note[field] += "[sound:x.mp3]"
            col.update_note(note)
            return "ok"

        patched = _load_patch(fake_original)
        note = FakeNote(5, {"Front": "Q"})
        col = FakeCol({}, fail_get=True)
        result = patched(col, 1, note, "Front", "/tmp/x.mp3")
        self.assertEqual(result, "ok")
        self.assertEqual(len(calls), 1)
        self.assertEqual(note["Front"].count("[sound:"), 1)

    def test_hints_div_reattached_after_save(self):
        def fake_original(col, undo_id, note, field, audio):
            note[field] += "[sound:x.mp3]"
            col._saved_note = FakeNote(note.id, {"Front": note[field]})
            col.update_note(note)
            return "ok"

        patched = _load_patch(fake_original)
        note = FakeNote(5, {"Front": "Q" + HINTS_DIV})
        col = FakeCol({"Front": "Q" + HINTS_DIV})
        col.get_note = lambda nid: col._saved_note
        result = patched(col, 1, note, "Front", "/tmp/x.mp3")
        self.assertEqual(result, "ok")
        final = col.saved[-1][1]["Front"]
        self.assertIn("[sound:x.mp3]", final)
        self.assertIn("ai-hints-json", final)
        self.assertEqual(final.count("ai-hints-json"), 1)


if __name__ == "__main__":
    unittest.main()
