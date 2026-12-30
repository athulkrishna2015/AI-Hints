import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
PY_ROOT = REPO_ROOT / "app" / "src" / "main" / "python"
GEN_CORE_PARENT = REPO_ROOT / "build" / "generated" / "aihints" / "python"

for p in (str(PY_ROOT), str(GEN_CORE_PARENT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from aihints_android.engine import Engine
from aihints_android.store import ConfigStore, PregenCache
from aihints_android.batch import BatchRunner
from ai_hints_core.ai_client import AIClient
from ai_hints_core.logger import state as vendor_state


class FakePort:
    def __init__(self, notes=None, scheduled=None):
        self.notes = notes or {}
        self.scheduled = scheduled or []
        self.events = []
        self.writes = []
        self.card_ids = {}

    def emit(self, raw):
        self.events.append(json.loads(raw))

    def readNote(self, nid):
        note = self.notes.get(int(nid))
        return json.dumps(note) if note is not None else "{}"

    def readCardIdentity(self, cid):
        return json.dumps(self.card_ids.get(int(cid), {}))

    def updateFields(self, nid, fields_json):
        changed = json.loads(fields_json)
        self.writes.append((int(nid), changed))
        note = self.notes[int(nid)]
        for f in note["fields"]:
            if f["name"] in changed:
                f["value"] = changed[f["name"]]

    def updateTags(self, nid, tags_json):
        self.notes[int(nid)]["tags"] = json.loads(tags_json)

    def findCards(self, query, limit):
        return json.dumps(self.scheduled[:limit] if limit else self.scheduled)

    def peekScheduledCards(self, deck_name, limit):
        return json.dumps(self.scheduled[:limit] if limit else self.scheduled)


def _basic_note(nid, front="What is the symbol of carbon?", back="C"):
    return {
        "nid": nid,
        "mid": 1,
        "model": {
            "id": 1,
            "name": "Basic",
            "type": 0,
            "flds": [{"name": "Front"}, {"name": "Back"}],
            "tmpls": [{"ord": 0, "name": "Card 1", "qfmt": "{{Front}}", "afmt": "{{Back}}"}],
        },
        "fields": [{"name": "Front", "value": front}, {"name": "Back", "value": back}],
        "tags": [],
    }


def _cloze_note(nid, text="Carbon is {{c1::C}} and oxygen is {{c2::O}}"):
    return {
        "nid": nid,
        "mid": 2,
        "model": {
            "id": 2,
            "name": "Cloze",
            "type": 1,
            "flds": [{"name": "Text"}, {"name": "Back Extra"}],
            "tmpls": [{"ord": 0, "name": "Cloze", "qfmt": "{{cloze:Text}}", "afmt": "{{cloze:Text}}"}],
        },
        "fields": [{"name": "Text", "value": text}, {"name": "Back Extra", "value": ""}],
        "tags": [],
    }


class TestCompanionParity(unittest.TestCase):
    def setUp(self):
        vendor_state.GLOBAL_STOP = False
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ConfigStore(self.tmp.name)
        self.store.update({
            "ai_provider": "openai",
            "api_keys": {"openai": "sk-test"},
            "models": {"openai": "gpt-4o-mini"},
            "auto_generate_new": False,
            "pre_generate_next": False,
        })

    def tearDown(self):
        vendor_state.GLOBAL_STOP = False
        self.tmp.cleanup()

    def test_generation_stamps_generation_type_and_hides_stale_blocks_in_state(self):
        port = FakePort({101: _basic_note(101)})
        engine = Engine(self.store, port)
        fake_res = {"hints": ["Atomic number 6"], "options": ["C", "O", "N", "S"], "correct_answer": "C"}
        with patch.object(AIClient, "generate_options", return_value=fake_res), \
             patch.object(AIClient, "has_any_ready_provider", return_value=True):
            res = engine.generate(101, 0, is_manual=True)
        self.assertTrue(res["ok"])
        self.assertEqual(res["data"].get("_generation_type"), "manual")

        # Mutate front text so stored block becomes stale
        port.notes[101]["fields"][0]["value"] = "Completely different question"
        st = engine.state(101, 0, is_answer=False)
        self.assertTrue(st["ok"])
        self.assertIsNone(st["hints"])

    def test_native_card_id_resolves_exact_nid_and_ordinal(self):
        port = FakePort({101: _basic_note(101)}, scheduled=[])
        port.card_ids[123456] = {"nid": 101, "ord": 0}
        engine = Engine(self.store, port)
        self.assertEqual(engine.resolve_card_id(123456), {"ok": True, "nid": 101, "ord": 0})
        self.assertFalse(engine.resolve_card_id(999999)["ok"])

    def test_cloze_dom_text_resolves_despite_cloze_focus_label(self):
        # Rendered DOM shows [...] for the active cloze; CardParser's focused
        # front inserts "Current cloze deletion:" before it. Resolution must
        # still match exactly.
        port = FakePort({202: _cloze_note(202)}, scheduled=[{"nid": 202, "ord": 0}])
        engine = Engine(self.store, port)
        res = engine.resolve_card("", "", "Carbon is [...] and oxygen is O", 0)
        self.assertEqual(res, {"ok": True, "nid": 202, "ord": 0})

    def test_cloze_resolution_tries_other_ordinals_when_dom_ord_is_wrong(self):
        # DOM shows c2 hidden ([...]) but caller passes ord=0 (c1); focusing
        # c1 reveals O and hides C, which cannot match. Resolution must try
        # c2 and report ord=1.
        port = FakePort({202: _cloze_note(202)}, scheduled=[{"nid": 202, "ord": 1}])
        engine = Engine(self.store, port)
        res = engine.resolve_card("", "", "Carbon is C and oxygen is [...]", 0)
        self.assertEqual(res, {"ok": True, "nid": 202, "ord": 1})

    def test_resolve_short_numeric_text_uses_phrase_token(self):
        port = FakePort({101: _basic_note(101, front="42")}, scheduled=[{"nid": 101, "ord": 0}])
        queries = []
        orig = port.findCards
        def recording(query, limit):
            queries.append(query)
            return orig(query, limit)
        port.findCards = recording
        engine = Engine(self.store, port)
        res = engine.resolve_card("Deck", "", "42", 0)
        self.assertEqual(res, {"ok": True, "nid": 101, "ord": 0})
        self.assertTrue(any('"42"' in q for q in queries), queries)
        self.assertFalse(any(q.strip() == "" for q in queries), queries)

    def test_multi_cloze_cards_have_independent_generating_state(self):
        port = FakePort({202: _cloze_note(202)})
        engine = Engine(self.store, port)
        gate = threading.Event()
        entered = threading.Event()

        def slow_gen(*args, **kwargs):
            entered.set()
            gate.wait(timeout=2.0)
            return {"hints": ["H1"], "options": ["C", "O", "N", "S"]}

        with patch.object(AIClient, "generate_options", side_effect=slow_gen), \
             patch.object(AIClient, "has_any_ready_provider", return_value=True):
            t = threading.Thread(target=engine.generate, kwargs={"nid": 202, "ord_": 0, "is_manual": True})
            t.start()
            self.assertTrue(entered.wait(timeout=2.0))
            ui0 = engine.ui_config(202, 0, is_answer=False, has_data=False)
            ui1 = engine.ui_config(202, 1, is_answer=False, has_data=False)
            self.assertTrue(ui0["is_generating"])
            self.assertFalse(ui1["is_generating"])
            gate.set()
            t.join(timeout=2.0)

    def test_linger_status_cb_updates_ui_config_and_emits_event(self):
        port = FakePort({303: _basic_note(303)})
        engine = Engine(self.store, port)
        seen_lingering = []

        def fake_gen(self_client, *args, **kwargs):
            self_client.status_cb("Lingering")
            seen_lingering.append(engine.ui_config(303, 0, is_answer=False, has_data=False)["is_lingering"])
            self_client.status_cb(None)
            return {"hints": ["H"], "options": ["C", "O", "N", "S"]}

        with patch.object(AIClient, "generate_options", autospec=True, side_effect=fake_gen), \
             patch.object(AIClient, "has_any_ready_provider", return_value=True):
            res = engine.generate(303, 0, is_manual=True)
        self.assertTrue(res["ok"])
        self.assertEqual(seen_lingering, [True])
        self.assertFalse(engine.ui_config(303, 0, is_answer=False, has_data=False)["is_lingering"])
        self.assertTrue(any(e.get("status") == "Lingering" and e.get("ord") == 0 for e in port.events))

    def test_pregen_cache_persistence_consumption_and_stale_discard(self):
        cache = PregenCache(self.tmp.name)
        cache.put(401, 0, {"hints": ["H"], "options": ["C", "O"], "_pregen_front": "Q1", "_pregen_back": "A1"})
        cache.flush(timeout=2.0)

        reloaded = PregenCache(self.tmp.name)
        self.assertIn((401, 0), reloaded)

        # Matching source is applied on /state
        port = FakePort({401: _basic_note(401, front="Q1", back="A1")})
        engine = Engine(self.store, port)
        st = engine.state(401, 0, is_answer=False)
        self.assertTrue(st["ok"])
        self.assertIsNotNone(st["hints"])
        self.assertEqual(st["hints"]["hints"], ["H"])
        self.assertNotIn((401, 0), engine.pregen_cache)

        # Stale source is discarded on /state
        engine.pregen_cache.put(402, 0, {"hints": ["Old"], "options": ["X"], "_pregen_front": "Old Q", "_pregen_back": "Old A"})
        port.notes[402] = _basic_note(402, front="New Q", back="New A")
        st2 = engine.state(402, 0, is_answer=False)
        self.assertIsNone(st2["hints"])
        self.assertNotIn((402, 0), engine.pregen_cache)

    def test_batch_cancel_does_not_cancel_unrelated_reviewer_card(self):
        port = FakePort({501: _basic_note(501), 502: _basic_note(502)}, scheduled=[{"nid": 502, "ord": 0}])
        engine = Engine(self.store, port)
        batch = BatchRunner(engine)
        rev_gate = threading.Event()
        rev_entered = threading.Event()
        batch_entered = threading.Event()

        def fake_gen(front, back, **kwargs):
            if "Reviewer" in front:
                rev_entered.set()
                rev_gate.wait(timeout=2.0)
                return {"hints": ["Rev"], "options": ["A", "B"]}
            batch_entered.set()
            time.sleep(0.3)
            return {"hints": ["Bat"], "options": ["A", "B"]}

        port.notes[501]["fields"][0]["value"] = "Reviewer question"
        port.notes[502]["fields"][0]["value"] = "Batch question"

        with patch.object(AIClient, "generate_options", side_effect=fake_gen), \
             patch.object(AIClient, "has_any_ready_provider", return_value=True):
            t_rev = threading.Thread(target=engine.generate, kwargs={"nid": 501, "ord_": 0, "is_manual": True})
            t_rev.start()
            self.assertTrue(rev_entered.wait(timeout=2.0))
            batch.start("is:new", limit=1)
            self.assertTrue(batch_entered.wait(timeout=2.0))
            batch.cancel()
            # Reviewer card 501 must still be registered & not cancelled
            self.assertIn((501, 0), engine._generating)
            rev_gate.set()
            t_rev.join(timeout=2.0)
        self.assertTrue(engine.has_valid_hints(501, 0))


    def test_undo_redo_is_block_scoped_and_preserves_user_edits(self):
        port = FakePort({601: _basic_note(601, front="Q1", back="A1")})
        port.notes[601]["tags"] = ["user-tag"]
        engine = Engine(self.store, port)
        with patch.object(AIClient, "generate_options", return_value={"hints": ["H1"], "options": ["A1", "B1"]}), \
             patch.object(AIClient, "has_any_ready_provider", return_value=True):
            res = engine.generate(601, 0, is_manual=True)
        self.assertTrue(res["ok"])
        self.assertTrue(engine.has_valid_hints(601, 0))

        # User edits the Back field and adds a custom tag after AI generation
        port.notes[601]["fields"][1]["value"] = "A1 (user edit)"
        port.notes[601]["tags"].append("custom-study-tag")
        # Also seed pregen_cache to verify undo evicts it
        engine.pregen_cache.put(601, 0, {"hints": ["Cached"], "_src_hash": "hash"})

        undo_res = engine.undo_last(601, 0)
        self.assertTrue(undo_res["ok"])
        self.assertFalse(engine.has_valid_hints(601, 0))
        self.assertEqual(port.notes[601]["fields"][1]["value"], "A1 (user edit)")
        self.assertIn("user-tag", port.notes[601]["tags"])
        self.assertIn("custom-study-tag", port.notes[601]["tags"])
        self.assertIsNone(engine.pregen_cache.get(601, 0))

        redo_res = engine.redo_last(601, 0)
        self.assertTrue(redo_res["ok"])
        self.assertTrue(engine.has_valid_hints(601, 0))
        self.assertEqual(port.notes[601]["fields"][1]["value"], "A1 (user edit)")
        self.assertIn("custom-study-tag", port.notes[601]["tags"])

    def test_edit_item_validation_and_empty_clear(self):
        port = FakePort({602: _basic_note(602, front="Q2", back="A2")})
        engine = Engine(self.store, port)
        with patch.object(AIClient, "generate_options", return_value={"hints": ["OnlyHint"], "options": []}), \
             patch.object(AIClient, "has_any_ready_provider", return_value=True):
            self.assertTrue(engine.generate(602, 0, is_manual=True)["ok"])

        bad_type = engine.edit_item(602, 0, "bogus", 0, "X")
        self.assertFalse(bad_type["ok"])
        bad_idx = engine.edit_item(602, 0, "hints", 5, "X")
        self.assertFalse(bad_idx["ok"])
        # Deleting the only hint leaves both hints and options empty -> clears block
        del_res = engine.edit_item(602, 0, "hints", 0, "")
        self.assertTrue(del_res["ok"])
        self.assertFalse(engine.has_valid_hints(602, 0))

    def test_single_card_cancel_preserves_other_in_flight_work(self):
        from ai_hints_core.logger import state as core_state
        port = FakePort({603: _basic_note(603), 604: _basic_note(604)})
        engine = Engine(self.store, port)
        ev1 = threading.Event()
        ev2 = threading.Event()
        with engine._lock:
            engine._generating[(603, 0)] = ev1
            engine._generating[(604, 0)] = ev2
        core_state.GLOBAL_STOP = False
        engine.cancel(603, 0)
        self.assertTrue(ev1.is_set())
        self.assertFalse(ev2.is_set())
        self.assertFalse(core_state.GLOBAL_STOP)
        # Cancelling the last remaining job sets GLOBAL_STOP
        engine.cancel(604, 0)
        self.assertTrue(ev2.is_set())
        self.assertTrue(core_state.GLOBAL_STOP)
        core_state.GLOBAL_STOP = False

    def test_batch_skip_existing_does_not_overwrite_concurrent_hints(self):
        port = FakePort({605: _basic_note(605, front="Q5", back="A5")}, scheduled=[{"nid": 605, "ord": 0}])
        engine = Engine(self.store, port)
        batch = BatchRunner(engine)

        def fake_gen(front, back, **kwargs):
            # Simulate a concurrent note write landing while batch AI call is in flight
            existing_block = '<div class="ai-hints-json" style="display:none !important;">{"hints": ["ReviewerHint"], "options": ["A5"], "correct_answer": "A5"}</div>'
            port.notes[605]["fields"][1]["value"] = "A5\n" + existing_block
            return {"hints": ["BatchHint"], "options": ["A5"]}

        # Call engine.generate directly with skip_if_exists=True while note already gets populated mid-flight
        with patch.object(AIClient, "generate_options", side_effect=fake_gen), \
             patch.object(AIClient, "has_any_ready_provider", return_value=True):
            res = engine.generate(605, 0, is_manual=True, skip_if_exists=True)
        self.assertTrue(res["ok"])
        state = engine.state(605, 0, False)
        self.assertEqual(state["hints"]["hints"], ["ReviewerHint"])

    def test_import_config_preserves_existing_api_keys(self):
        from aihints_android import api as companion_api
        companion_api._store = self.store
        companion_api._engine = None
        companion_api._batch = None
        self.store.update({"api_keys": {"gemini": "secret-key-123"}, "ai_provider": "gemini"})
        incoming = json.dumps({"config": {"api_keys": {"gemini": ""}, "ai_provider": "openai"}})
        res = json.loads(companion_api.import_config(incoming))
        self.assertTrue(res["ok"])
        self.assertEqual(res["config"]["api_keys"]["gemini"], "secret-key-123")
        self.assertEqual(res["config"]["ai_provider"], "openai")

    def test_auto_regen_timestamp_comparison_and_clear_evicts_pregen(self):
        port = FakePort({606: _basic_note(606, front="Q6", back="A6")})
        engine = Engine(self.store, port)
        # Properly compare timestamps across formats / timezone offsets
        self.assertTrue(engine._time_less_than("2026-01-01T10:00:00", "2026-01-02T00:00:00"))
        self.assertFalse(engine._time_less_than("2026-01-02T10:00:00", "2026-01-01T00:00:00"))
        # Clear must evict pregen cache
        engine.pregen_cache.put(606, 0, {"hints": ["Pregen"], "_src_hash": "h"})
        self.assertIsNotNone(engine.pregen_cache.get(606, 0))
        engine.clear(606, 0)
        self.assertIsNone(engine.pregen_cache.get(606, 0))

if __name__ == "__main__":
    unittest.main()
