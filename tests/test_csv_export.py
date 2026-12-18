"""CSV export tests: core writer (AI-strip, scopes, field subsets) + dialog
+ AI Hints context-menu entries (browser / sidebar / deck browser)."""
import csv
import os
import re
import sys
import tempfile
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.dont_write_bytecode = True
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

_TMP_DATA = tempfile.mkdtemp(prefix="aihints-csv-export-")
os.environ["AIHINTS_DATA_DIR"] = _TMP_DATA

from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMenu  # noqa: E402

_app = QApplication.instance() or QApplication([])

# Fake aqt backed by the real (offscreen) Qt, mirroring
# test_group_same_models.py. aqt.operations is intentionally absent so the
# dialog exercises its synchronous fallback export path.
from unittest.mock import MagicMock  # noqa: E402

aqt_mod = types.ModuleType("aqt")
aqt_mod.mw = MagicMock()
aqt_mod.gui_hooks = MagicMock()
qt_mod = types.ModuleType("aqt.qt")
for mod in (QtCore, QtGui, QtWidgets):
    for name in dir(mod):
        if not name.startswith("_"):
            setattr(qt_mod, name, getattr(mod, name))
utils_mod = types.ModuleType("aqt.utils")
utils_mod.tooltip = lambda *args, **kwargs: None
utils_mod.askUser = lambda *args, **kwargs: False
utils_mod.showInfo = lambda *args, **kwargs: None
sys.modules["aqt"] = aqt_mod
sys.modules["aqt.qt"] = qt_mod
sys.modules["aqt.utils"] = utils_mod
sys.modules.pop("aqt.operations", None)

pkg = types.ModuleType("addon")
pkg.__path__ = [os.path.join(PROJECT_ROOT, "addon")]
pkg.__package__ = "addon"
sys.modules["addon"] = pkg

from addon.card_parser import CardParser  # noqa: E402
from addon.csv_export import (  # noqa: E402
    ExportOptions,
    card_ids_for_scope,
    clean_field_value,
    discover_fields,
    html_to_text,
    list_deck_names,
    load_export_prefs,
    parse_sidebar_search,
    save_export_prefs,
    write_csv,
)
from addon.config_ui.export_csv import ExportCsvDialog, default_download_dir  # noqa: E402
from addon import reviewer_hooks  # noqa: E402
from addon import csv_export as _csv_export_mod  # noqa: E402
from addon.patches.anki_terminator_patch import (  # noqa: E402
    clean_ai_hints_from_text as _shared_cleaner,
)


class FakeNote(dict):
    def __init__(self, nid, fields, tags=None, model_name="Basic", guid=""):
        super().__init__(fields)
        self.id = nid
        self.tags = tags or []
        self.guid = guid
        self._model_name = model_name

    def model(self):
        return {"name": self._model_name, "tmpls": []}


class FakeCard:
    def __init__(self, cid, nid, did=2, ord_=0):
        self.id = cid
        self.nid = nid
        self.did = did
        self.ord = ord_


class FakeDecks:
    def __init__(self, pairs):
        self._pairs = pairs  # [(name, id), ...]

    def all_names(self):
        return [name for name, _id in self._pairs]

    def name(self, did):
        return {i: n for n, i in self._pairs}[did]

    def get(self, did):
        return {"name": self.name(did)}


class FakeCol:
    def __init__(self):
        self.decks = FakeDecks([("Default", 1), ("Japanese", 2), ("Japanese::Core", 3)])
        self.notes = {}
        self.cards = {}
        self.card_deck = {}

    def add(self, card, note, deck_name):
        self.notes[note.id] = note
        self.cards[card.id] = card
        self.card_deck[card.id] = deck_name

    def get_card(self, cid):
        return self.cards[cid]

    def get_note(self, nid):
        return self.notes[nid]

    def get_tags(self):
        tags = set()
        for note in self.notes.values():
            tags.update(note.tags)
        return sorted(tags)

    def build_search_string(self, node):
        return 'deck:"Japanese"'

    def find_cards(self, query):
        query = (query or "").strip()
        if not query:
            return sorted(self.cards)
        m = re.match(r'^"(deck|tag):(.*)"$', query)
        if m:
            query = f"{m.group(1)}:{m.group(2)}" if m.group(2).startswith('"') else f'{m.group(1)}:"{m.group(2)}"'
        result = None
        for kind, quoted, _k2, unquoted in re.findall(
                r'(deck|tag):"((?:\\.|[^"])*)"|(deck|tag):(\S+)', query):
            val = (quoted or unquoted).replace('\\"', '"').replace("\\\\", "\\")
            if kind == "deck":
                ids = {cid for cid, d in self.card_deck.items()
                       if d == val or d.startswith(val + "::")}
            else:
                ids = {cid for cid, c in self.cards.items()
                       if any(t == val or t.startswith(val + "::")
                              for t in self.notes[c.nid].tags)}
            result = ids if result is None else result & ids
        if result is None:
            result = {cid for cid, c in self.cards.items()
                      if query in str(self.notes[c.nid].get("Front", ""))}
        return sorted(result)


def make_col():
    col = FakeCol()
    note1 = FakeNote(
        101,
        {"Front": "Q1 <b>bold</b>", "Back": "A1<br>line2, with &quot;comma&quot;"},
        tags=["lang::jp", "marked"],
        guid="guid-abc123",
    )
    card1 = FakeCard(1001, 101, did=2, ord_=0)
    col.add(card1, note1, "Japanese")
    # Faithful AI-Hints payload written by the real parser.
    CardParser().update_note_with_hints(
        note1, {"hints": ["SECRET-HINT"], "options": ["SECRET-OPT"]}, card=card1)

    note2 = FakeNote(
        102,
        {"Front": 'Q2 {"hints": ["NAKED-SECRET"], "options": []}', "Back": "A2"},
        tags=["lang::jp"],
    )
    col.add(FakeCard(1002, 102, did=3, ord_=0), note2, "Japanese::Core")

    # Sibling card of note1 living in the subdeck.
    col.add(FakeCard(1003, 101, did=3, ord_=1), note1, "Japanese::Core")

    note3 = FakeNote(
        103,
        {"Front": "Q3", "Back": "A3", "Extra": "E3"},
        tags=["other"],
        model_name="Reversed",
    )
    col.add(FakeCard(1004, 103, did=1, ord_=0), note3, "Default")
    return col


def read_csv(path):
    # Plain utf-8 (not utf-8-sig): exported files must carry no BOM, so
    # importers that decode as utf-8 first (e.g. CSV Import+) see the
    # first header cell exactly as the field name.
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.reader(fh))


class CsvExportCoreTests(unittest.TestCase):
    def setUp(self):
        self.col = make_col()
        self.tmp = tempfile.mkdtemp(prefix="aihints-csv-out-")

    def out_path(self, name="out.csv"):
        return os.path.join(self.tmp, name)

    def test_ai_hints_stripped_by_default_and_note_untouched(self):
        path = self.out_path()
        stats = write_csv(self.col, [1001], path)
        rows = read_csv(path)
        self.assertEqual(rows[0], ["Front", "Back"])
        self.assertEqual(stats["rows"], 1)
        body = rows[1]
        self.assertEqual(body[0], "Q1 <b>bold</b>")
        self.assertIn("A1", body[1])
        joined = ",".join(body)
        self.assertNotIn("SECRET-HINT", joined)
        self.assertNotIn("ai-hints", joined)
        # Stored note still carries its payload blocks (export is read-only).
        self.assertTrue(
            any("ai-hints-json" in str(v) for v in self.col.notes[101].values()))

    def test_no_bom_first_header_parses_cleanly_as_utf8(self):
        # Regression (CSV Import+ compat): the file must not start with a
        # UTF-8 BOM, or utf-8-first readers pollute the first header cell
        # ("\ufeffFront") and fail to map the first column.
        path = self.out_path()
        write_csv(self.col, [1001], path, ExportOptions(fields=["Front", "Back"]))
        with open(path, "rb") as fh:
            self.assertNotEqual(fh.read(3), b"\xef\xbb\xbf")
        rows = read_csv(path)
        self.assertEqual(rows[0], ["Front", "Back"])

    def test_ai_hints_kept_when_removal_disabled(self):
        path = self.out_path()
        write_csv(self.col, [1001], path, ExportOptions(remove_ai_hints=False))
        joined = ",".join(",".join(r) for r in read_csv(path))
        self.assertIn("SECRET-HINT", joined)

    def test_export_uses_the_shared_browser_terminator_cleaner(self):
        # One cleaner for all three consumers: card-browser preview rows
        # and the AnkiTerminator proxies call
        # patches.anki_terminator_patch.clean_ai_hints_from_text, and the
        # CSV export must bind that very function (not a copy/variant).
        self.assertIs(_csv_export_mod.clean_ai_hints_from_text, _shared_cleaner)

    def test_cloze_user_text_looking_like_ai_json_is_preserved(self):
        # The export reuses the browser-preview/Terminator cleaner
        # (clean_ai_hints_from_text), which skips whole cloze deletions:
        # user text that merely looks like AI JSON inside {{c1::...}}
        # must survive, while a real payload appended after it strips.
        cloze_json = '{{c1::{"hints": ["user text"]}}} keep'
        self.assertEqual(
            clean_field_value(cloze_json, ExportOptions(remove_ai_hints=True)),
            cloze_json,
        )
        col = make_col()
        note = FakeNote(
            104,
            {"Front": cloze_json, "Back": "{{c1::word}} definition"},
            tags=[],
        )
        card = FakeCard(1005, 104, did=1, ord_=0)
        col.add(card, note, "Default")
        CardParser().update_note_with_hints(
            note, {"hints": ["SECRET-HINT"], "options": []}, card=card)
        path = self.out_path("cloze.csv")
        write_csv(col, [1005], path, ExportOptions(fields=["Front", "Back"]))
        rows = read_csv(path)
        self.assertEqual(rows[1][0], cloze_json)
        self.assertEqual(rows[1][1], "{{c1::word}} definition")
        self.assertNotIn("SECRET-HINT", ",".join(rows[1]))

    def test_naked_ai_json_stripped(self):
        path = self.out_path()
        write_csv(self.col, [1002], path, ExportOptions(fields=["Front", "Back"]))
        rows = read_csv(path)
        self.assertEqual(rows[1][0], "Q2")
        self.assertNotIn("NAKED-SECRET", rows[1][0])

    def test_field_subset_and_order(self):
        path = self.out_path()
        write_csv(self.col, [1001], path, ExportOptions(fields=["Back"]))
        rows = read_csv(path)
        self.assertEqual(rows[0], ["Back"])
        self.assertEqual(len(rows[1]), 1)

    def test_per_card_vs_per_note_rows(self):
        p1 = self.out_path("cards.csv")
        write_csv(self.col, [1001, 1003], p1, ExportOptions(per_note=False))
        self.assertEqual(len(read_csv(p1)), 3)  # header + 2 sibling cards

        p2 = self.out_path("notes.csv")
        write_csv(self.col, [1001, 1003], p2, ExportOptions(per_note=True))
        self.assertEqual(len(read_csv(p2)), 2)  # header + 1 deduped note

    def test_plain_text_conversion(self):
        self.assertEqual(
            html_to_text("<b>Bold</b><br>line2 &amp; more<div>block</div>"),
            "Bold\nline2 & more\nblock",
        )
        path = self.out_path()
        write_csv(self.col, [1001], path, ExportOptions(plain_text=True))
        rows = read_csv(path)
        self.assertEqual(rows[1][0], "Q1 bold")
        self.assertIn("line2, with \"comma\"", rows[1][1])
        self.assertNotIn("<br>", rows[1][1])

    def test_meta_columns(self):
        path = self.out_path()
        opts = ExportOptions(include_tags=True, include_deck=True,
                             include_note_type=True, include_card_id=True,
                             include_note_id=True, include_guid=True)
        write_csv(self.col, [1001], path, opts)
        rows = read_csv(path)
        # Importer-oriented order: fields first, metadata after, Tags last
        # (CSV Import+ positional mode reads a trailing column as tags).
        self.assertEqual(
            rows[0],
            ["Front", "Back", "Note Type", "Deck", "Card ID", "Note ID", "GUID", "Tags"])
        self.assertEqual(
            rows[1][2:],
            ["Basic", "Japanese", "1001", "101", "guid-abc123", "lang::jp marked"])

    def test_tags_column_is_last_for_importers(self):
        path = self.out_path()
        write_csv(self.col, [1001], path, ExportOptions(include_tags=True))
        rows = read_csv(path)
        self.assertEqual(rows[0], ["Front", "Back", "Tags"])
        self.assertEqual(rows[1][-1], "lang::jp marked")

    def test_pipe_delimiter_roundtrip(self):
        # Pipe is in both importers' auto-detect sets; commas in cells
        # need no quoting but must still parse back as single cells.
        path = self.out_path()
        write_csv(self.col, [1001], path,
                  ExportOptions(fields=["Front", "Back"], delimiter="|"))
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh, delimiter="|"))
        self.assertEqual(rows[0], ["Front", "Back"])
        self.assertIn("line2, with", rows[1][1])

    def test_csv_quoting_roundtrip(self):
        path = self.out_path()
        write_csv(self.col, [1004], path, ExportOptions(fields=["Front", "Back", "Extra"]))
        rows = read_csv(path)
        self.assertEqual(rows[1], ["Q3", "A3", "E3"])
        # note1 Back contains a comma + quotes and must survive quoting.
        path2 = self.out_path("q.csv")
        write_csv(self.col, [1001], path2, ExportOptions(fields=["Back"], plain_text=True))
        rows2 = read_csv(path2)
        self.assertIn('line2, with "comma"', rows2[1][0])

    def test_no_fields_selected_raises(self):
        with self.assertRaises(ValueError):
            write_csv(self.col, [1001], self.out_path(), ExportOptions(fields=[]))

    def test_deck_scope_includes_subdecks(self):
        ids = card_ids_for_scope(self.col, "deck", "Japanese")
        self.assertEqual(ids, [1001, 1002, 1003])

    def test_tag_scope_matches_hierarchy(self):
        ids = card_ids_for_scope(self.col, "tag", "lang")
        self.assertEqual(ids, [1001, 1002, 1003])
        ids = card_ids_for_scope(self.col, "tag", "tag:marked")
        self.assertEqual(ids, [1001, 1003])

    def test_discover_fields_unions_models(self):
        fields = discover_fields(self.col, [1001, 1004])
        self.assertEqual(fields, ["Front", "Back", "Extra"])

    def test_parse_sidebar_search(self):
        self.assertEqual(parse_sidebar_search('deck:"Japanese::Core"'),
                         ("deck", "Japanese::Core"))
        self.assertEqual(parse_sidebar_search('deck:"My \\"Deck\\""'),
                         ("deck", 'My "Deck"'))
        self.assertEqual(parse_sidebar_search("tag:marked"), ("tag", "marked"))
        self.assertEqual(parse_sidebar_search("due:today"), (None, None))

    def test_list_deck_names_handles_protobuf_and_legacy_shapes(self):
        # Regression (screenshot): real Anki all_names_and_ids() returns
        # protobuf DeckNameId objects; str() on them is multi-line
        # "id: …\nname: …" proto text that must never reach the combo.
        class ProtoLike:
            def __init__(self, name, did):
                self.name = name
                self.id = did

            def __str__(self):
                return f'id: {self.id}\nname: "{self.name}"'

        class FakeDecks:
            def __init__(self, items):
                self._items = items

            def all_names_and_ids(self):
                return self._items

        col = types.SimpleNamespace(decks=FakeDecks([
            ProtoLike("CAREER :: CA-FOUNDATION", 177248994664),
            ProtoLike("Japanese", 2),
        ]))
        self.assertEqual(
            list_deck_names(col), ["CAREER :: CA-FOUNDATION", "Japanese"])

        col_dicts = types.SimpleNamespace(decks=FakeDecks([
            {"id": 1, "name": "Default"}, {"id": 2, "name": "Deck B"}]))
        self.assertEqual(list_deck_names(col_dicts), ["Default", "Deck B"])

        col_tuples = types.SimpleNamespace(decks=FakeDecks([
            ("Deck A", 1), ("Deck B", 2)]))
        self.assertEqual(list_deck_names(col_tuples), ["Deck A", "Deck B"])

    def test_prefs_roundtrip(self):
        save_export_prefs({"fields": ["Back"], "delimiter": ";", "scope": "tag"})
        loaded = load_export_prefs()
        self.assertEqual(loaded["fields"], ["Back"])
        self.assertEqual(loaded["delimiter"], ";")
        self.assertEqual(loaded["scope"], "tag")
        save_export_prefs({})  # reset for other tests


class CsvExportDialogTests(unittest.TestCase):
    def setUp(self):
        self.col = make_col()
        save_export_prefs({})
        self.tmp = tempfile.mkdtemp(prefix="aihints-csv-dlg-")

    def test_dialog_preselects_selected_cards(self):
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001, 1002])
        try:
            self.assertTrue(dlg.radio_selected.isChecked())
            self.assertEqual(dlg.count_label.text(), "Cards in scope: 2")
            self.assertEqual(list(dlg._field_checks), ["Front", "Back"])
            self.assertTrue(dlg._field_checks["Front"].isChecked())
            self.assertTrue(dlg.chk_remove_ai.isChecked())
            self.assertFalse(dlg.chk_plain.isChecked())
        finally:
            dlg.close()

    def test_dialog_deck_combo_clean_names_no_h_overflow(self):
        # Screenshot regression: protobuf DeckNameId objects stringified
        # into the deck combo (multi-line proto text, huge size hint,
        # horizontal scrollbar over the content).
        class ProtoLike:
            def __init__(self, name, did):
                self.name = name
                self.id = did

            def __str__(self):
                return f'id: {self.id}\nname: "{self.name}"'

        class ProtoDecks:
            def all_names_and_ids(self):
                return [ProtoLike("CAREER :: CA-FOUNDATION", 177248994664),
                        ProtoLike("Japanese", 2)]

            def all_names(self):
                return ["CAREER :: CA-FOUNDATION", "Japanese"]

            def name(self, did):
                return {177248994664: "CAREER :: CA-FOUNDATION", 2: "Japanese"}[did]

        col = make_col()
        col.decks = ProtoDecks()
        dlg = ExportCsvDialog(col=col, scope="deck",
                              scope_value="CAREER :: CA-FOUNDATION")
        try:
            items = [dlg.deck_combo.itemText(i)
                     for i in range(dlg.deck_combo.count())]
            self.assertEqual(items, ["CAREER :: CA-FOUNDATION", "Japanese"])
            self.assertEqual(
                dlg.deck_combo.currentText(), "CAREER :: CA-FOUNDATION")
            expected = QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            self.assertEqual(
                dlg._scroll_area.horizontalScrollBarPolicy(), expected)
        finally:
            dlg.close()

    def test_dialog_content_scrolls_with_scrollbar(self):
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
        try:
            self.assertIsNotNone(dlg._scroll_area.widget())
            dlg.resize(560, 300)
            dlg.show()
            QApplication.processEvents()
            bar = dlg._scroll_area.verticalScrollBar()
            self.assertIsNotNone(bar)
            # Content is taller than the shrunken window -> scrollbar engages.
            self.assertGreater(bar.maximum(), 0)
            # Buttons stay outside the scroll area (always reachable).
            self.assertIsNot(dlg.export_btn, dlg._scroll_area.widget())
        finally:
            dlg.close()

    def test_dialog_auto_filename_defaults_to_downloads(self):
        dlg = ExportCsvDialog(col=self.col, scope="deck", scope_value="Japanese")
        try:
            path = dlg.path_edit.text()
            self.assertEqual(os.path.dirname(path), default_download_dir())
            self.assertRegex(
                os.path.basename(path),
                r"^Japanese_\d{4}-\d{2}-\d{2}_\d{6}\.csv$")
        finally:
            dlg.close()

    def test_dialog_auto_filename_updates_but_preserves_custom_path(self):
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
        try:
            self.assertTrue(
                os.path.basename(dlg.path_edit.text()).startswith("selected_cards_"))
            dlg.radio_deck.setChecked(True)
            dlg.deck_combo.setCurrentIndex(dlg.deck_combo.findText("Japanese"))
            self.assertTrue(
                os.path.basename(dlg.path_edit.text()).startswith("Japanese_"))
            custom = os.path.join(self.tmp, "my_export.csv")
            dlg.path_edit.setText(custom)
            dlg.deck_combo.setCurrentIndex(dlg.deck_combo.findText("Default"))
            self.assertEqual(dlg.path_edit.text(), custom)
        finally:
            dlg.close()

    def test_dialog_persists_last_used_config(self):
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
        try:
            dlg.chk_plain.setChecked(True)
            dlg._field_checks["Back"].setChecked(False)
            dlg._persist_prefs()
            loaded = load_export_prefs()
            self.assertEqual(loaded.get("fields"), ["Front"])
            self.assertTrue(loaded.get("plain_text"))
            self.assertEqual(loaded.get("scope"), "selected")
            self.assertEqual(
                loaded.get("last_dir"),
                os.path.dirname(dlg.path_edit.text()))
        finally:
            dlg.close()
            save_export_prefs({})

    def test_dialog_deck_scope_and_switch(self):
        dlg = ExportCsvDialog(col=self.col, scope="deck", scope_value="Japanese")
        try:
            self.assertTrue(dlg.radio_deck.isChecked())
            self.assertEqual(dlg.deck_combo.currentText(), "Japanese")
            self.assertIn("Cards in scope: 3", dlg.count_label.text())
            idx = dlg.deck_combo.findText("Default")
            dlg.deck_combo.setCurrentIndex(idx)
            self.assertEqual(dlg.count_label.text(), "Cards in scope: 1")
        finally:
            dlg.close()

    def _install_fake_query_op(self, col):
        ops = types.ModuleType("aqt.operations")

        class FakeQueryOp:
            progress_calls = 0

            def __init__(self, parent=None, op=None, success=None):
                self._op = op
                self._success = success

            def with_progress(self, *args):
                type(self).progress_calls += 1
                return self

            def run_in_background(self):
                self._success(self._op(col))

        ops.QueryOp = FakeQueryOp
        sys.modules["aqt.operations"] = ops
        aqt_mod.operations = ops
        return FakeQueryOp

    def test_dialog_is_modeless(self):
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
        try:
            self.assertFalse(dlg.isModal())
            self.assertEqual(
                dlg.windowModality(), QtCore.Qt.WindowModality.NonModal)
        finally:
            dlg.close()

    def test_dialog_export_runs_in_background_without_progress_dialog(self):
        # Regression: QueryOp.with_progress() shows an application-modal
        # progress dialog blocking Anki for the whole export. The dialog
        # must export in the background with NO progress dialog.
        fake_op = self._install_fake_query_op(self.col)
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
        try:
            path = os.path.join(self.tmp, "bg.csv")
            dlg.path_edit.setText(path)
            dlg._on_export()
            self.assertTrue(os.path.exists(path))
            self.assertEqual(fake_op.progress_calls, 0)
            self.assertTrue(dlg.export_btn.isEnabled())
            self.assertNotEqual(dlg.result(), 0)  # accepted
        finally:
            dlg.close()
            sys.modules.pop("aqt.operations", None)

    def test_dialog_export_error_reenables_button_and_stays_open(self):
        self._install_fake_query_op(self.col)
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
        try:
            blocker = os.path.join(self.tmp, "blocker")
            with open(blocker, "w", encoding="utf-8") as fh:
                fh.write("x")
            dlg.path_edit.setText(os.path.join(blocker, "out.csv"))
            dlg._on_export()
            self.assertEqual(dlg.result(), 0)  # still open / not accepted
            self.assertTrue(dlg.export_btn.isEnabled())
        finally:
            dlg.close()
            sys.modules.pop("aqt.operations", None)

    def test_dialog_export_writes_selected_fields_only(self):
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
        try:
            dlg._field_checks["Front"].setChecked(False)  # export Back only
            path = os.path.join(self.tmp, "dlg.csv")
            dlg.path_edit.setText(path)
            dlg._on_export()
            self.assertTrue(os.path.exists(path))
            rows = read_csv(path)
            self.assertEqual(rows[0], ["Back"])
            self.assertEqual(len(rows), 2)
            self.assertNotIn("SECRET-HINT", rows[1][0])
            # Prefs remember the field subset for next time.
            self.assertEqual(load_export_prefs().get("fields"), ["Back"])
        finally:
            dlg.close()
            save_export_prefs({})

    def test_dialog_prefs_preselect_fields(self):
        save_export_prefs({"fields": ["Back"]})
        try:
            dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
            try:
                self.assertFalse(dlg._field_checks["Front"].isChecked())
                self.assertTrue(dlg._field_checks["Back"].isChecked())
            finally:
                dlg.close()
        finally:
            save_export_prefs({})

    def test_dialog_blocks_empty_field_selection(self):
        dlg = ExportCsvDialog(col=self.col, card_ids=[1001])
        try:
            for chk in dlg._field_checks.values():
                chk.setChecked(False)
            path = os.path.join(self.tmp, "blocked.csv")
            dlg.path_edit.setText(path)
            dlg._on_export()
            self.assertFalse(os.path.exists(path))
        finally:
            dlg.close()


def _find_ai_menu(menu):
    for action in menu.actions():
        sub = action.menu()
        if sub is not None and action.text().replace("&", "") == "AI Hints":
            return sub
    return None


def _find_action(menu, text):
    for action in menu.actions():
        if action.text().replace("&", "") == text:
            return action
    return None


class CsvExportMenuTests(unittest.TestCase):
    def setUp(self):
        self.col = make_col()
        self._orig_open = reviewer_hooks._open_csv_export
        self.calls = []
        reviewer_hooks._open_csv_export = (
            lambda card_ids=None, scope=None, scope_value=None, parent=None:
                self.calls.append((list(card_ids or []), scope, scope_value, parent)))

    def tearDown(self):
        reviewer_hooks._open_csv_export = self._orig_open
        sys.modules.pop("aqt.operations", None)

    def test_browser_menu_export_requires_and_uses_selection(self):
        class FakeBrowser:
            def selectedCards(self):
                return [1001, 1002]

        menu = QMenu()
        reviewer_hooks.on_browser_context_menu(FakeBrowser(), menu)
        ai_menu = _find_ai_menu(menu)
        self.assertIsNotNone(ai_menu)
        act = _find_action(ai_menu, "Export Cards as CSV...")
        self.assertIsNotNone(act)
        self.assertTrue(act.isEnabled())
        act.trigger()
        self.assertEqual(self.calls, [([1001, 1002], "selected", None, reviewer_hooks.mw)])

    def test_export_dialog_parent_is_invoking_browser_window(self):
        from PyQt6.QtWidgets import QWidget

        class FakeBrowser(QWidget):
            def selectedCards(self):
                return [1001]

        browser = FakeBrowser()
        try:
            menu = QMenu()
            reviewer_hooks.on_browser_context_menu(browser, menu)
            act = _find_action(_find_ai_menu(menu), "Export Cards as CSV...")
            act.trigger()
            self.assertEqual(self.calls[0][3], browser.window())
        finally:
            browser.close()

    def test_browser_menu_export_disabled_without_selection(self):
        class FakeBrowser:
            def selectedCards(self):
                return []

        menu = QMenu()
        reviewer_hooks.on_browser_context_menu(FakeBrowser(), menu)
        act = _find_action(_find_ai_menu(menu), "Export Cards as CSV...")
        self.assertIsNotNone(act)
        self.assertFalse(act.isEnabled())

    def test_sidebar_menu_export_uses_deck_scope(self):
        class FakeSidebar:
            col = self.col

        menu = QMenu()
        item = types.SimpleNamespace(search_node=object())
        reviewer_hooks.on_sidebar_context_menu(FakeSidebar(), menu, item, None)
        ai_menu = _find_ai_menu(menu)
        self.assertIsNotNone(ai_menu)
        act = _find_action(ai_menu, "Export Cards as CSV...")
        self.assertIsNotNone(act)
        act.trigger()
        self.assertEqual(len(self.calls), 1)
        _ids, scope, value, parent = self.calls[0]
        self.assertEqual((scope, value), ("deck", "Japanese"))
        self.assertIsNotNone(parent)
        self.assertIsNotNone(self.calls[0][3])

    def test_deck_browser_menu_export_uses_deck_scope(self):
        ops = types.ModuleType("aqt.operations")

        class FakeQueryOp:
            def __init__(self, parent=None, op=None, success=None):
                self._op = op
                self._success = success

            def with_progress(self, *args):
                return self

            def run_in_background(self):
                self._success(self._op(self.__dict__.get("_col")))

        col = self.col

        def run(self):
            self._success(self._op(col))

        FakeQueryOp.run_in_background = run
        ops.QueryOp = FakeQueryOp
        sys.modules["aqt.operations"] = ops
        aqt_mod.operations = ops

        menu = QMenu()
        reviewer_hooks.on_deck_browser_context_menu(menu, 2)
        ai_menu = _find_ai_menu(menu)
        self.assertIsNotNone(ai_menu)
        act = _find_action(ai_menu, "Export Cards as CSV...")
        self.assertIsNotNone(act)
        act.trigger()
        self.assertEqual(self.calls, [([], "deck", "Japanese", reviewer_hooks.mw)])


if __name__ == "__main__":
    unittest.main()
