"""Faithful offscreen harness for the chunked batch deck scan + resume prompt.

Drives the real BatchTabMixin.on_start_config_batch with stub widgets and a
fake collection, using a real (offscreen) QApplication so QTimer slice
scheduling and QProgressDialog behave as in Anki. The modeless confirm
dialog factory from main_dialog is replaced with a capturing fake so the
test can invoke Proceed/Cancel continuations directly.
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import unittest
from unittest.mock import MagicMock, patch

if "aqt" not in sys.modules:
    # The gate's .ci-stubs anki stub shadows the real anki/aqt packages,
    # which this harness needs for real Qt timers/widgets.
    sys.path = [p for p in sys.path if ".ci-stubs" not in p]

try:
    from aqt.qt import QApplication, QWidget
    _REAL_QT = callable(getattr(QApplication, "instance", None))
except Exception:
    QApplication = QWidget = None
    _REAL_QT = False

from addon.card_parser import CardParser
from addon.config_ui import tab_batch as tab_batch_mod
from addon.config_ui import main_dialog as main_dialog_mod
from addon import batch_manager as bm_mod


class FakeNote(dict):
    def __init__(self, fields):
        super().__init__(fields)

    def model(self):
        return {"name": "Basic", "tmpls": []}

    def cards(self):
        return []


class StubWidget:
    def __init__(self, text="", checked=False, value=0):
        self._text = text
        self._checked = checked
        self._value = value
        self._enabled = True
        self.set_checked_calls = []

    def isChecked(self):
        return self._checked

    def setEnabled(self, enabled):
        self._enabled = enabled

    def setChecked(self, checked):
        self.set_checked_calls.append(checked)
        self._checked = checked

    def currentText(self):
        return self._text

    def text(self):
        return self._text

    def value(self):
        return self._value


class FakeSelf:
    def _focus_batch_log(self):
        pass


def _hinted_field():
    payload = CardParser().serialize_json_payload(
        {"c1": {"hints": ["h"], "options": ["A"], "correct_answer": "A"}})
    return f'<div class="ai-hints-json">{payload}</div>'


def _skipped_field():
    payload = CardParser().serialize_json_payload(
        {"c1": {"hints": [], "options": [], "_skipped": True}})
    return f'<div class="ai-hints-json">{payload}</div>'


@unittest.skipUnless(_REAL_QT, "requires real Qt (run standalone, not under mocked discover)")
class BatchScanHarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self._orig_mw = tab_batch_mod.mw
        self._orig_info = tab_batch_mod.info
        tab_batch_mod.info = lambda *a, **k: None
        self._orig_confirm = main_dialog_mod._confirm_modeless
        self.confirm_calls = []

        def fake_confirm(parent, title, text, on_proceed, on_cancel=None):
            self.confirm_calls.append({
                "title": title, "text": text,
                "proceed": on_proceed, "cancel": on_cancel,
            })
            return MagicMock()

        main_dialog_mod._confirm_modeless = fake_confirm

        mw = MagicMock()
        mw.col.decks.all_names.return_value = ["TestDeck"]
        mw.col.find_cards.side_effect = (
            lambda q: [101, 102, 103, 104, 105, 106] if "deck" in q else [])
        mw.col.find_notes.return_value = [11, 12, 13, 14, 15, 16]
        mw.col.db.all.side_effect = lambda sql, *cids: [
            (cid, 10 + (cid - 100), 0) for cid in cids]
        notes = {
            11: FakeNote({"Front": "plain question one"}),          # eligible
            12: FakeNote({"Front": _hinted_field()}),               # has hints -> skip
            13: FakeNote({"Front": _skipped_field()}),              # skipped -> exclude
            14: FakeNote({"Front": "plain question four"}),         # eligible
            15: FakeNote({"Front": _hinted_field()}),               # has hints -> skip
            16: FakeNote({"Front": "plain question six"}),          # eligible
        }
        mw.col.get_note.side_effect = lambda nid: notes[nid]
        # Qt parenting needs a real QWidget as mw (QProgressDialog parent).
        root = QWidget()
        root.col = mw.col
        root.taskman = MagicMock()
        tab_batch_mod.mw = root
        self.mw = root

        fake = FakeSelf()
        fake.config = {}
        fake.selected_card_ids = [101, 102, 103, 104, 105, 106]
        fake.batch_skip_existing_cb = StubWidget(checked=True)
        fake.batch_regen_version_cb = StubWidget(checked=False)
        fake.batch_regen_min_version_edit = StubWidget(text="")
        fake.batch_limit_spin = StubWidget(value=100)
        fake.rb_native_async = StubWidget(checked=False)
        fake.rb_local_queue = StubWidget(checked=True)
        fake.batch_full_scan_cb = StubWidget(checked=False)
        fake.batch_deck_chooser = StubWidget(text="TestDeck")
        fake._pending_batch = None
        fake._batch_force = False
        fake.tabs = MagicMock()
        fake.tabs.count.return_value = 0
        fake.update_batch_status_tab = lambda: None
        fake._on_batch_method_changed = lambda: None
        fake._refresh_batch_controls = lambda: None
        fake._record_batch_scan_cursor = lambda deck: None
        self.fake = fake

    def tearDown(self):
        tab_batch_mod.mw = self._orig_mw
        tab_batch_mod.info = self._orig_info
        main_dialog_mod._confirm_modeless = self._orig_confirm

    def _pump_until_pending(self, timeout_rounds=3000):
        for _ in range(timeout_rounds):
            self.app.processEvents()
            if getattr(self.fake, "_pending_batch", None):
                return True
        return False

    def test_chunked_selection_scan_populates_pending_batch(self):
        tab_batch_mod.BatchTabMixin.on_start_config_batch(self.fake)

        self.assertTrue(self._pump_until_pending(),
                        "chunked scan never completed (no pending batch)")
        pending = self.fake._pending_batch
        # 101 eligible, 102 hinted, 103 skipped-marked, 104 eligible,
        # 105 hinted, 106 eligible
        self.assertEqual(pending["chunked_ids"], [101, 104, 106])
        self.assertEqual(pending["deck_name"], "Selected Cards")
        self.assertFalse(pending["is_native"])
        # Phase-3 modeless confirm (or its _confirm_modeless fallback)
        # was presented exactly once for the completed scan.
        self.assertEqual(len(self.confirm_calls), 1)

    def test_resume_discard_prompt_cancel_discards_and_scans_fresh(self):
        fake = self.fake
        fake.selected_card_ids = None
        bm = bm_mod.batch_manager
        orig_jobs = bm.local_queue_jobs
        orig_active = bm.local_queue_active
        bm.local_queue_jobs = [{
            "id": "job_old", "queue": [111, 222], "total": 2, "failed_cards": [],
            "config": {}, "provider": None, "pass": 1, "errors": 0,
        }]
        bm.local_queue_active = False
        stop_calls = []
        resume_calls = []

        def fake_stop():
            stop_calls.append(True)

        def fake_start_resume(card_ids=None):
            resume_calls.append(card_ids)
            return True

        try:
            with patch.object(bm, "stop_local_queue", fake_stop), \
                 patch.object(bm, "start_local_sequential_queue", fake_start_resume):
                tab_batch_mod.BatchTabMixin.on_start_config_batch(fake)
                self.app.processEvents()

                # Resume/discard confirmation is showing; nothing decided yet.
                self.assertEqual(len(self.confirm_calls), 1)
                self.assertIn("UNFINISHED BATCH", self.confirm_calls[0]["text"])
                self.assertEqual(stop_calls, [])
                self.assertIsNone(fake._pending_batch)

                # Cancel = discard old queue and start fresh.
                self.confirm_calls[0]["cancel"]()
                self.assertEqual(stop_calls, [True])
                self.assertEqual(resume_calls, [])

                self.assertTrue(self._pump_until_pending(),
                                "fresh scan after discard never completed")
                self.assertEqual(fake._pending_batch["deck_name"], "TestDeck")
                self.assertEqual(fake._pending_batch["chunked_ids"],
                                 [101, 104, 106])
        finally:
            bm.local_queue_jobs = orig_jobs
            bm.local_queue_active = orig_active

    def test_resume_discard_prompt_proceed_resumes_without_scan(self):
        fake = self.fake
        fake.selected_card_ids = None
        bm = bm_mod.batch_manager
        orig_jobs = bm.local_queue_jobs
        orig_active = bm.local_queue_active
        bm.local_queue_jobs = [{
            "id": "job_old", "queue": [111, 222], "total": 2, "failed_cards": [],
            "config": {}, "provider": None, "pass": 1, "errors": 0,
        }]
        bm.local_queue_active = False
        stop_calls = []
        resume_calls = []

        try:
            with patch.object(bm, "stop_local_queue", lambda: stop_calls.append(True)), \
                 patch.object(bm, "start_local_sequential_queue",
                              lambda card_ids=None: resume_calls.append(card_ids) or True):
                tab_batch_mod.BatchTabMixin.on_start_config_batch(fake)
                self.app.processEvents()
                self.assertEqual(len(self.confirm_calls), 1)

                self.confirm_calls[0]["proceed"]()
                self.assertEqual(resume_calls, [None])
                self.assertEqual(stop_calls, [])
                # No fresh scan ran.
                for _ in range(50):
                    self.app.processEvents()
                self.assertIsNone(fake._pending_batch)
        finally:
            bm.local_queue_jobs = orig_jobs
            bm.local_queue_active = orig_active


    def test_refresh_deck_list_restores_searchable_chooser(self):
        """Regression: _refresh_deck_list early-returned on a valid current
        deck, skipping its own searchable-state restore — callers that set
        the chooser non-editable (stop/finish) left it a plain dropdown."""
        from addon.config_ui.widgets import NoWheelComboBox
        from addon.config_ui.tab_batch import ENTIRE_COLLECTION
        from types import SimpleNamespace

        chooser = NoWheelComboBox()
        chooser.setEditable(True)
        chooser.addItem(ENTIRE_COLLECTION)
        chooser.addItems(["TestDeck", "Deck B"])
        chooser.setCurrentText("TestDeck")
        chooser.setEditable(False)

        fake = SimpleNamespace(
            batch_deck_chooser=chooser, selected_deck_name="TestDeck")
        tab_batch_mod.BatchTabMixin._refresh_deck_list(fake)

        self.assertTrue(chooser.isEditable())
        self.assertIsNotNone(chooser.completer())
        self.assertEqual(chooser.currentText(), "TestDeck")
        self.assertEqual(chooser.itemText(0), ENTIRE_COLLECTION)


    def test_normalize_config_coerces_corrupt_shapes(self):
        from types import SimpleNamespace
        norm = main_dialog_mod.ConfigDialog._normalize_config
        fake = SimpleNamespace()

        # Unhashable (list) model value must not crash normalization.
        out = norm(fake, {"api_keys": {"gemini": "k"},
                          "models": {"gemini": ["m1", "m2"]}})
        self.assertIsInstance(out["models"]["gemini"], str)

        # String-form disabled list must actually disable the provider:
        # derived primary must skip gemini and land on a configured fallback.
        out = norm(fake, {
            "api_keys": {"gemini": "k", "openai": "k2"},
            "models": {"gemini": "g1", "openai": "o1"},
            "disabled_providers": "gemini",
            "provider_priority": ["gemini", "openai"],
        })
        self.assertEqual(out["disabled_providers"], ["gemini"])
        self.assertEqual(out["ai_provider"], "openai")

        # Duplicate priority entries are deduped, order preserved.
        out = norm(fake, {
            "api_keys": {"gemini": "k"}, "models": {"gemini": "g1"},
            "provider_priority": ["gemini", "openai", "gemini", "nope"],
        })
        self.assertEqual(out["provider_priority"][:2], ["gemini", "openai"])
        self.assertEqual(out["provider_priority"].count("gemini"), 1)


    def test_disabling_master_switch_preserves_pregen_preference(self):
        """Regression: _update_regen_controls(False) used to uncheck the
        pre-generate box, destroying the saved preference whenever the
        master Auto-Generate switch was toggled off."""
        from addon.config_ui.tab_general import GeneralTabMixin

        fake = self.fake
        names = [
            "auto_regenerate_all_cb", "auto_regenerate_if_modified_cb",
            "auto_regenerate_old_version_cb", "auto_regenerate_min_version_edit",
            "auto_regenerate_old_time_cb", "auto_regenerate_min_time_edit",
            "pre_generate_next_cb", "pre_generate_count_spin",
            "pregen_direct_save_cb",
        ]
        for name in names:
            setattr(fake, name, StubWidget(checked=True))
        # _update_regen_controls is a closure inside _create_general_tab, so
        # exercise the same logic via the mixin source contract instead:
        # extract and exec just that nested function against the fake.
        import inspect
        import textwrap
        src = inspect.getsource(GeneralTabMixin._create_general_tab)
        start = src.index("def _update_regen_controls(enabled):")
        end = src.index("self.pre_generate_next_cb.toggled.connect(", start)
        snippet = textwrap.dedent("\n".join(src[start:end].splitlines()))
        namespace = {"self": fake}
        exec(snippet, namespace)
        namespace["_update_regen_controls"](False)
        self.assertTrue(fake.pre_generate_next_cb.isChecked())
        self.assertNotIn(False, fake.pre_generate_next_cb.set_checked_calls)
        self.assertFalse(fake.pre_generate_count_spin._enabled)


    def test_orphan_cleanup_writes_back_to_originating_field(self):
        """do_clean must write the cleaned text back to the field the block
        lives in — previously the last-processed field's text was written
        into fields[0], corrupting it when the block sat in a later field."""
        import html as _html
        import json as _json
        from types import SimpleNamespace as _NS
        from unittest.mock import patch as _patch
        from aqt.qt import QPushButton
        from addon.card_parser import CardParser as _Parser

        parser = _Parser()
        payload = _json.dumps({"c1": {"hints": ["keep"]}, "c9": {"hints": ["orphan"]}})
        block = f'<div class="ai-hints-json" style="display:none">{_html.escape(payload, quote=False)}</div>'
        front_text = "FRONT CONTENT DO NOT OVERWRITE"

        class _Note(dict):
            id = 777

        note = _Note({"Front": front_text, "Back": f"Back text{block}"})
        orphaned = [{
            "note_id": 777,
            "preview": "Back text",
            "orphans": [(block, "c9")],
            "note": note,
        }]
        updated = []
        fake_mw = _NS(
            checkpoint=lambda *a, **k: None,
            reset=lambda *a, **k: None,
            col=_NS(update_note=lambda n: updated.append(n.id)),
        )

        parent = QWidget()
        with _patch.object(main_dialog_mod, "mw", fake_mw), \
             _patch.object(main_dialog_mod, "_show_info_nonmodal", lambda *a, **k: None), \
             _patch("addon.config_io.set_orphans_check_time", lambda *a, **k: None):
            dlg = main_dialog_mod._build_orphans_cleanup_dialog(parent, orphaned, parser)
            buttons = dlg.findChildren(QPushButton)
            clean_btn = next(b for b in buttons if "Remove" in b.text())
            clean_btn.click()

        self.assertEqual(note["Front"], front_text)
        self.assertNotIn("orphan", note["Back"])
        self.assertIn("keep", note["Back"])
        self.assertEqual(updated, [777])
        dlg.deleteLater()
        parent.deleteLater()

    def test_bulk_provider_thinking_sets_all_rows(self):
        """AI Providers tab: 'Set All Providers' applies the chosen thinking
        mode to every provider row's Think: combo."""
        from unittest.mock import patch as _patch
        from addon.config_ui.widgets import NoWheelComboBox
        from addon.config_ui.tab_providers import ProvidersTabMixin

        class _Row:
            def __init__(self):
                self.thinking_combo = NoWheelComboBox()
                self.thinking_combo.addItems(["Auto", "Off", "Low", "Medium", "High"])

        mixin = object.__new__(ProvidersTabMixin)
        mixin.provider_widgets = {"openai": _Row(), "gemini": _Row(), "groq": _Row()}
        mixin.bulk_provider_thinking_combo = NoWheelComboBox()
        mixin.bulk_provider_thinking_combo.addItems(["Low", "Medium", "High", "Off", "Auto"])
        mixin.bulk_provider_thinking_combo.setCurrentText("Low")

        with _patch("addon.config_ui.tab_providers.tooltip", lambda *a, **k: None):
            mixin.on_bulk_provider_thinking()

        for row in mixin.provider_widgets.values():
            self.assertEqual(row.thinking_combo.currentText(), "Low")

        mixin.bulk_provider_thinking_combo.setCurrentText("Auto")
        with _patch("addon.config_ui.tab_providers.tooltip", lambda *a, **k: None):
            mixin.on_bulk_provider_thinking()
        for row in mixin.provider_widgets.values():
            self.assertEqual(row.thinking_combo.currentText(), "Auto")

    def test_tools_orphan_shift_click_requests_full_scan(self):
        """Tools > Clean Orphaned Hints: plain click keeps the modified-only
        filter (full_scan=False); Shift+click forces a full scan."""
        from unittest.mock import patch as _patch
        import addon.config_ui as cui

        calls = []

        def _fake_standalone(parent, query="", scope_str="entire collection", full_scan=False):
            calls.append(full_scan)

        with _patch.object(main_dialog_mod, "_show_orphans_cleanup_dialog_standalone", _fake_standalone):
            cui._orphan_action_triggered()  # no Shift held in offscreen env
            self.assertEqual(calls, [False])
            cui.on_clean_orphaned_hints(full_scan=True)
            self.assertEqual(calls, [False, True])

    def test_safe_main_guards_deleted_owner(self):
        from aqt.qt import sip
        ran = []
        owner = QWidget()
        main_dialog_mod._safe_main(lambda: ran.append("live"), owner)
        self.assertEqual(ran, ["live"])

        sip.delete(owner)
        main_dialog_mod._safe_main(lambda: ran.append("dead"), owner)
        self.assertEqual(ran, ["live"])  # skipped, no exception

        def _boom():
            raise RuntimeError("widget deleted")
        main_dialog_mod._safe_main(_boom, None)  # swallowed

    def test_manage_keys_string_roundtrip(self):
        """ManageKeysDialog serialization must round-trip through
        _parse_all_keys without corrupting names/keys the plain text
        format cannot express (JSON fallback); plain format preserved
        for ordinary entries."""
        from addon.ai_client import AIClient as _AC
        from addon.config_ui.widgets import ManageKeysDialog

        def roundtrip(raw):
            parent = QWidget()
            dlg = ManageKeysDialog("openai", parent, raw)
            out = dlg.get_keys_string()
            dlg.deleteLater()
            parent.deleteLater()
            return _AC({})._parse_all_keys("openai", out), out

        parsed, out = roundtrip("primary:k1, disabled:key2")
        self.assertEqual(out, "primary:k1, disabled:key2")
        self.assertEqual(parsed, [
            {"key": "k1", "name": "primary", "enabled": True},
            {"key": "key2", "name": "", "enabled": False},
        ])

        parsed, out = roundtrip('{"key":"k","name":"x:y"}')
        self.assertTrue(out.startswith("["), out)
        self.assertEqual(parsed, [{"key": "k", "name": "x:y", "enabled": True}])

        parsed, _out = roundtrip('[{"key":"a,b;c","name":"n,1","enabled":false}]')
        self.assertEqual(parsed, [{"key": "a,b;c", "name": "n,1", "enabled": False}])

        parsed, _out = roundtrip('[{"key":"a:b","enabled":true}]')
        self.assertEqual(parsed, [{"key": "a:b", "name": "", "enabled": True}])

    def test_widget_skip_codes_coercion(self):
        from addon.config_ui.widgets import CustomProviderDialog

        def eff(saved, cfg_codes=None):
            dlg = CustomProviderDialog.__new__(CustomProviderDialog)
            dlg._skip_data = {"prov": saved} if saved != "ABSENT" else {}
            dlg._skip_provider = "prov"
            dlg.config = {"transient_skip_error_codes": cfg_codes} if cfg_codes is not None else {}
            if saved == "ABSENT":
                return dlg._default_skip_codes()
            return dlg._effective_skip_codes()

        self.assertEqual(eff([429, 503]), {429, 503})
        self.assertEqual(eff("503"), {503})
        self.assertEqual(eff(503), {503})
        self.assertEqual(eff(["x", 429]), {429})
        self.assertEqual(eff("ABSENT", "429"), {429})
        self.assertEqual(eff("ABSENT", []), set())


    def test_parallel_jobs_dispatch_and_idle_provider_takeover(self):
        """Live-equivalent parallel dispatch: job 2 starts on idle providers
        while provA is blocked mid-request on job 1; both finish cleanly."""
        import threading
        import time as _time
        from types import SimpleNamespace as _NS
        from unittest.mock import patch as _patch
        from addon import batch_manager as bm_mod

        class _Note(dict):
            def __init__(self, nid, front):
                super().__init__({"Front": front, "Back": "Ans"})
                self.id = nid

            def model(self):
                return {"name": "Basic", "tmpls": [{"qfmt": "", "afmt": ""}]}

            def cards(self):
                return []

        class _Card:
            def __init__(self, cid, note):
                self.id = cid
                self.ord = 0
                self.nid = note.id
                self._note = note

            def note(self):
                return self._note

        notes = {}
        cards = {}
        for cid in (601, 602, 603, 701, 702):
            notes[cid] = _Note(cid, f"Q{cid}")
            cards[cid] = _Card(cid, notes[cid])

        release_a = threading.Event()
        calls = []
        calls_lock = threading.Lock()

        class FakeClient:
            def __init__(self, config=None, is_batch=False, is_pregen=False):
                self.config = config or {}

            def _candidate_providers(self, primary):
                return ["provA", "provB"]

            def _provider_models(self, provider):
                return [f"model-{provider}"]

            def is_network_available(self):
                return True

            def generate_options(self, front, back, override_provider=None,
                                 only_this_provider=False, override_model=None):
                with calls_lock:
                    calls.append((override_provider, front))
                if override_provider == "provA":
                    release_a.wait(timeout=30)
                return {"hints": [f"hint-{front}"], "options": ["A", "B"],
                        "correct_answer": "A", "_model": f"model-{override_provider}",
                        "_provider": override_provider}

        fake_mw = _NS(
            taskman=_NS(run_on_main=lambda fn: fn()),
            col=_NS(update_note=lambda note: None),
            reviewer=_NS(card=None),
        )
        orig_bm_mw = bm_mod.mw
        bm_mod.mw = fake_mw
        import tempfile as _tf
        try:
            with _patch.dict(os.environ, {"AIHINTS_DATA_DIR": _tf.mkdtemp()}), \
                 _patch.object(bm_mod, "AIClient", FakeClient), \
                 _patch.object(bm_mod, "tooltip", lambda *a, **k: None), \
                 _patch("aqt.utils.tooltip", lambda *a, **k: None), \
                 _patch("addon.reviewer_hooks._get_card_from_collection",
                        side_effect=lambda cid: cards.get(cid)):
                manager = bm_mod.BatchManager()
                config = {"multithread_providers": True, "ai_provider": "provA",
                          "provider_priority": ["provA", "provB"],
                          "api_keys": {"provA": "k", "provB": "k"}}
                self.assertTrue(manager.start_local_sequential_queue(
                    [601, 602, 603], config))
                # Wait until provA is blocked mid-request on job 1 and provB
                # has drained job 1's queue and gone idle (Waiting status),
                # so the idle-provider filter at job 2's start is deterministic.
                deadline = _time.monotonic() + 20
                while _time.monotonic() < deadline:
                    with calls_lock:
                        seen_fronts = {f for _p, f in calls}
                        provs = {p for p, _f in calls}
                    statuses = {
                        bm_mod.BatchManager._status_provider(k, v): v.get("status")
                        for k, v in list(manager.active_threads_status.items())
                    }
                    if ("provA" in provs and {"Q601", "Q602", "Q603"} <= seen_fronts
                            and statuses.get("provA") == "Processing"
                            and statuses.get("provB") == "⏳ Waiting for peers"):
                        break
                    _time.sleep(0.05)
                # Queue job 2 while job 1 is running.
                self.assertTrue(manager.start_local_sequential_queue(
                    [701, 702], config))

                def _seen(provider, front):
                    with calls_lock:
                        return (provider, front) in calls

                deadline = _time.monotonic() + 20
                while _time.monotonic() < deadline:
                    if _seen("provB", "Q701") and _seen("provB", "Q702"):
                        break
                    _time.sleep(0.05)
                # provA is still blocked on job 1; job 2 was taken by provB.
                self.assertFalse(release_a.is_set())
                self.assertTrue(_seen("provB", "Q701"))
                self.assertTrue(_seen("provB", "Q702"))

                release_a.set()
                deadline = _time.monotonic() + 30
                while _time.monotonic() < deadline:
                    if not manager.local_queue_jobs and not manager.local_queue_active:
                        break
                    _time.sleep(0.1)
                self.assertEqual(manager.local_queue_jobs, [])
                self.assertFalse(manager.local_queue_active)
                for cid in (601, 602, 603, 701, 702):
                    field_text = notes[cid]["Front"] + notes[cid]["Back"]
                    self.assertIn("ai-hints-json", field_text, cid)
                    self.assertIn(f"hint-Q{cid}", field_text, cid)
        finally:
            release_a.set()
            bm_mod.mw = orig_bm_mw


if __name__ == "__main__":
    unittest.main()
