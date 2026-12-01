# -*- coding: utf-8 -*-
"""Regression: inline option edits must not silently change `correct_answer`.

The UI finds the correct option by TEXT (answersMatch), not by position.
Removing or editing a distractor must leave the stored answer alone, even
when that distractor happens to be the first option.
"""
import json
import os
import sys
import unittest
from types import ModuleType
from unittest.mock import MagicMock

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _install_aqt_mocks():
    if "aqt" in sys.modules and getattr(sys.modules["aqt"], "__aih_mocked__", False):
        return
    aqt = ModuleType("aqt")
    aqt.qt = MagicMock()
    aqt.utils = MagicMock()
    aqt.webview = MagicMock()
    aqt.gui_hooks = MagicMock()
    mw = MagicMock()
    mw.pm.profileFolder.return_value = ""
    mw.taskman.run_on_main.side_effect = lambda fn, *a, **k: fn(*a, **k)
    mw.addonManager.getConfig.return_value = {}
    aqt.mw = mw
    sys.modules["aqt"] = aqt
    sys.modules["aqt.qt"] = aqt.qt
    sys.modules["aqt.utils"] = aqt.utils
    sys.modules["aqt.webview"] = aqt.webview
    sys.modules["aqt.gui_hooks"] = aqt.gui_hooks
    sys.modules["anki"] = ModuleType("anki")
    errors = ModuleType("anki.errors")
    errors.NotFoundError = type("NotFoundError", (Exception,), {})
    sys.modules["anki.errors"] = errors
    aqt.__aih_mocked__ = True


_install_aqt_mocks()

from addon import reviewer_hooks as rh  # noqa: E402
from addon.card_parser import CardParser  # noqa: E402

from aqt import mw  # noqa: E402

OPTIONS = ["Brazil (Belem)", "Ethiopia (Addis Ababa)", "South Africa (Durban)", "Morocco (Marrakesh)"]
CORRECT = "Ethiopia (Addis Ababa)"


class _Note:
    def __init__(self, data):
        block = f'<div class="ai-hints-json" style="display:none">{json.dumps(data)}</div>'
        self.fields = ["Front text " + block, "Back text"]
        self._fields = {"Front": self.fields[0], "Back": self.fields[1]}

    def keys(self):
        return list(self._fields)

    def values(self):
        return list(self._fields.values())

    def __getitem__(self, key):
        return self._fields[key]

    def __setitem__(self, key, value):
        self._fields[key] = value
        self.fields = list(self._fields.values())


class _Card:
    def __init__(self, data, card_id=100):
        self.id = card_id
        self.ord = 0
        self._note = _Note({"hints": ["h1"], "options": list(OPTIONS), "correct_answer": CORRECT})
        if data is not None:
            self._note = _Note(data)

    def note(self):
        return self._note


class CorrectAnswerEditTests(unittest.TestCase):
    def setUp(self):
        rh._cached_hints = {}
        rh._generated_hint_cache.clear()
        mw.col = MagicMock()

    def _data(self, card):
        import html
        parser = CardParser()
        block = parser.find_hints_block(card.note(), card)
        raw = html.unescape(block.split(">", 1)[1].rsplit("</div>", 1)[0])
        data = json.loads(raw)
        if "c1" in data and isinstance(data["c1"], dict):
            data = data["c1"]
        return data

    def test_removing_distractor_preserves_correct_answer(self):
        card = _Card(None)
        # Remove "South Africa (Durban)" — index 2, NOT the correct answer.
        rh.edit_item(card, None, "options", 2, "")
        data = self._data(card)
        self.assertEqual(data["options"], [OPTIONS[0], CORRECT, OPTIONS[3]])
        self.assertEqual(data["correct_answer"], CORRECT)

    def test_removing_first_distractor_preserves_correct_answer(self):
        card = _Card(None)
        # Remove the first option (a distractor). The old code promoted
        # "Ethiopia" → "Brazil" because it became items[0].
        rh.edit_item(card, None, "options", 0, "")
        data = self._data(card)
        self.assertEqual(data["correct_answer"], CORRECT)
        self.assertNotIn(OPTIONS[0], data["options"])

    def test_removing_correct_option_does_not_promote_another(self):
        card = _Card(None)
        rh.edit_item(card, None, "options", 1, "")
        data = self._data(card)
        self.assertEqual(data["correct_answer"], CORRECT)
        self.assertNotIn(CORRECT, data["options"])

    def test_editing_distractor_at_index_zero_preserves_correct_answer(self):
        card = _Card(None)
        rh.edit_item(card, None, "options", 0, "New first distractor")
        data = self._data(card)
        self.assertEqual(data["options"][0], "New first distractor")
        self.assertEqual(data["correct_answer"], CORRECT)

    def test_editing_correct_option_updates_answer(self):
        card = _Card(None)
        rh.edit_item(card, None, "options", 1, "Ethiopia (Addis Ababa, Africa)")
        data = self._data(card)
        self.assertEqual(data["correct_answer"], "Ethiopia (Addis Ababa, Africa)")


if __name__ == "__main__":
    unittest.main()
