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


if __name__ == "__main__":
    unittest.main()
