"""Regression tests for bugs and edge cases fixed in the companion code review."""

from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

COMPANION_ROOT = Path(__file__).resolve().parents[1]
GENERATED_PY = COMPANION_ROOT / "build" / "generated" / "aihints" / "python"
APP_PY = COMPANION_ROOT / "app" / "src" / "main" / "python"

for p in (GENERATED_PY, APP_PY):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

from aihints_android import api, batch, engine, proxies, store, templates  # noqa: E402


class _FakePort:
    def __init__(self, models=None, notes=None, card_ids=None):
        self._models = models or []
        self._notes = notes or {}
        self._card_ids = card_ids or []
        self.queries = []
        self.updated_fields = []
        self.updated_tags = []
        self.emitted = []

    def listModels(self):
        return json.dumps(self._models)

    def readNote(self, nid):
        note = self._notes.get(int(nid))
        return json.dumps(note) if note else ""

    def findCards(self, query, limit):
        self.queries.append((query, limit))
        return json.dumps({"ok": True, "cardIds": self._card_ids[:limit]})

    def updateFields(self, nid, changed_json):
        self.updated_fields.append((int(nid), json.loads(changed_json)))
        return json.dumps({"ok": True})

    def updateTags(self, nid, tags_json):
        self.updated_tags.append((int(nid), json.loads(tags_json)))
        return json.dumps({"ok": True})

    def emitEvent(self, payload_json):
        self.emitted.append(json.loads(payload_json))


class CompanionCodeReviewTests(unittest.TestCase):
    def test_store_corrupt_config_creates_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            cfg_path = data_dir / "config.json"
            cfg_path.write_text("{not valid json", encoding="utf-8")

            st = store.ConfigStore(str(data_dir))
            loaded = st.get()
            self.assertIsInstance(loaded, dict)
            backups = list(data_dir.glob("config.json.corrupt.*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "{not valid json")

    def test_pregen_cache_save_generation_prevents_stale_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = store.PregenCache(tmp)
            cache.put(1, 0, {"html": "first-html", "model": "model-a"})
            cache.put(2, 0, {"html": "second-html", "model": "model-b"})
            time.sleep(0.75)
            reloaded = store.PregenCache(tmp)
            self.assertIsNotNone(reloaded.get(1, 0))
            self.assertIsNotNone(reloaded.get(2, 0))
            self.assertEqual(reloaded.get(2, 0)["html"], "second-html")

    def test_proxies_duplicate_field_name_preserves_first_occurrence(self):
        note_dict = {
            "nid": 10,
            "mid": 1,
            "fields": [
                {"name": "Front", "value": "first-value"},
                {"name": "Front", "value": "second-value"},
                {"name": "Back", "value": "back-value"},
            ],
            "tags": [],
        }
        note = proxies.NoteProxy(note_dict)
        self.assertEqual(note["Front"], "first-value")
        self.assertEqual(note.changed_fields(), {})
        note["Front"] = "updated-value"
        self.assertEqual(note.changed_fields(), {"Front": "updated-value"})

    def test_api_logs_tail_zero_and_negative(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "ai_hints.log"
            log_file.write_text("line1\nline2\nline3\n", encoding="utf-8")
            with mock.patch.object(api, "_log_path", return_value=str(log_file)):
                self.assertEqual(json.loads(api.logs_tail(0))["lines"], [])
                self.assertEqual(json.loads(api.logs_tail(-5))["lines"], [])
                self.assertEqual(json.loads(api.logs_tail(2))["lines"], ["line2\n", "line3\n"])

    def test_api_command_bad_args_returns_error_json(self):
        res = json.loads(api.command("not-an-int", 0, "{}"))
        self.assertFalse(res["ok"])
        self.assertIn("error", res)

    def test_api_import_config_empty_list_not_counted_as_provider_with_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            old_store = api._store
            old_engine = api._engine
            try:
                api._store = store.ConfigStore(tmp)
                api._engine = None
                payload = json.dumps({
                    "config": {
                        "api_keys": {
                            "gemini": [],
                            "openai": ["   "],
                            "anthropic": ["sk-ant-valid"],
                        }
                    }
                })
                res = json.loads(api.import_config(payload))
                self.assertTrue(res["ok"])
                self.assertEqual(res["providersWithKeys"], ["anthropic"])
            finally:
                api._store = old_store
                api._engine = old_engine

    def test_batch_idle_pause_resume_and_negative_limit(self):
        fake_port = _FakePort()
        with tempfile.TemporaryDirectory() as tmp:
            st = store.ConfigStore(tmp)
            eng = engine.Engine(st, fake_port)
            runner = batch.BatchRunner(eng)
            self.assertFalse(runner.pause()["ok"])
            self.assertFalse(runner.resume()["ok"])
            status = runner.start("deck:Test", limit=-10)
            self.assertTrue(status["ok"])
            for _ in range(20):
                if not runner.status()["running"]:
                    break
                time.sleep(0.05)
            self.assertFalse(runner.status()["running"])
            self.assertEqual(runner.status()["total"], 0)
            eng.shutdown()

    def test_engine_capture_ai_snapshot_nested_divs(self):
        nested_block = (
            '<div class="ai-hints-json" style="display:none">'
            '<div class="inner"><span>hint 1</span></div>'
            '</div>'
        )
        note = proxies.NoteProxy({
            "nid": 99,
            "mid": 1,
            "fields": [{"name": "Front", "value": f"Question {nested_block} trailing"}],
            "tags": [],
        })
        card = proxies.CardProxy(99, 0)
        with tempfile.TemporaryDirectory() as tmp:
            st = store.ConfigStore(tmp)
            eng = engine.Engine(st, _FakePort())
            parser = engine.CardParser(st.get())
            snap = eng._capture_ai_snapshot(note, parser, card, st.get())
            self.assertEqual(snap["field_name"], "Front")
            self.assertEqual(snap["block_html"], nested_block)
            eng.shutdown()

    def test_engine_template_status_empty_templates_bridge_false(self):
        fake_port = _FakePort(models=[
            {"id": 1, "name": "EmptyModel", "isCloze": False, "templates": []},
        ])
        with tempfile.TemporaryDirectory() as tmp:
            st = store.ConfigStore(tmp)
            eng = engine.Engine(st, fake_port)
            status = eng.template_status(8766)
            self.assertTrue(status["ok"])
            self.assertEqual(len(status["models"]), 1)
            self.assertFalse(status["models"][0]["installed"])
            self.assertFalse(status["models"][0]["bridge"])
            eng.shutdown()

    def test_engine_per_nid_undo_isolation(self):
        block = '<div class="ai-hints-json" style="display:none">{"hints":["h1"]}</div>'
        fake_port = _FakePort(notes={
            101: {"nid": 101, "mid": 1, "fields": [{"name": "Front", "value": f"Q1 {block}"}], "tags": []},
            202: {"nid": 202, "mid": 1, "fields": [{"name": "Front", "value": f"Q2 {block}"}], "tags": []},
        })
        with tempfile.TemporaryDirectory() as tmp:
            st = store.ConfigStore(tmp)
            eng = engine.Engine(st, fake_port)
            eng.undo.push(101, {"scoped": True, "field_name": "Front", "block_html": None, "ai_tags": {}}, "clear")
            eng.undo.push(202, {"scoped": True, "field_name": "Front", "block_html": None, "ai_tags": {}}, "clear")
            r1 = eng.undo_last(101, 0)
            self.assertTrue(r1["ok"])
            self.assertIn(101, eng._last_undo_times)
            self.assertNotIn(202, eng._last_undo_times)
            r2 = eng.undo_last(202, 0)
            self.assertTrue(r2["ok"])
            self.assertIn(202, eng._last_undo_times)
            eng.shutdown()

    def test_templates_build_block_resilient_to_script_attribute_order(self):
        variant_block = (
            "<!-- AI-HINTS-BEGIN -->\n"
            "<div id='ai-hints-root'></div>\n"
            "<script type=\"text/javascript\" src='_ai_hints_template.js'></script>\n"
            "<!-- AI-HINTS-END -->"
        )
        with mock.patch.object(templates.mobile_sync, "_get_full_template_block", return_value=variant_block):
            built = templates.build_block("Front", "{{Front}}", {}, is_cloze=False, is_front=True, port=8766)
        self.assertIn("http://127.0.0.1:8766/bridge.js", built)
        self.assertIn("http://127.0.0.1:8766/template.js", built)


if __name__ == "__main__":
    unittest.main()
