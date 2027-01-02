import copy
import json
import logging
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch


class TestConfigIoReviewFixes(unittest.TestCase):
    def test_corrupt_meta_json_aborts_preserve_write(self):
        from addon import config_io

        with tempfile.TemporaryDirectory() as tmp:
            meta_path = os.path.join(tmp, "meta.json")
            original = "{corrupt json!!!"
            with open(meta_path, "w", encoding="utf-8") as fh:
                fh.write(original)

            with patch.object(config_io, "_meta_path", return_value=meta_path):
                ok = config_io.write_pretty_config_preserve_keys(
                    "ai_hints", {"ai_provider": "gemini"}
                )
            self.assertFalse(ok)
            with open(meta_path, "r", encoding="utf-8") as fh:
                self.assertEqual(fh.read(), original)

    def test_get_cached_config_returns_deep_copy(self):
        from addon import config_io

        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "config.json")
            meta_path = os.path.join(tmp, "meta.json")
            with open(cfg_path, "w", encoding="utf-8") as fh:
                json.dump({"api_keys": {"openai": "sk-1"}}, fh)
            with open(meta_path, "w", encoding="utf-8") as fh:
                json.dump({"config": {"api_keys": {"openai": "sk-1"}}}, fh)

            fake_mw = types.SimpleNamespace(
                addonManager=types.SimpleNamespace(
                    getConfig=lambda _pkg: {"api_keys": {"openai": "sk-1"}}
                )
            )
            fake_aqt = types.ModuleType("aqt")
            fake_aqt.mw = fake_mw

            orig_aqt = sys.modules.get("aqt")
            sys.modules["aqt"] = fake_aqt
            config_io._invalidate_config_cache()
            try:
                with patch.object(config_io, "_ADDON_DIR", tmp), \
                     patch.object(config_io, "_meta_path", return_value=meta_path):
                    first = config_io.get_cached_config("ai_hints")
                    first["api_keys"]["openai"] = "MUTATED"
                    second = config_io.get_cached_config("ai_hints")
                    self.assertEqual(second["api_keys"]["openai"], "sk-1")
            finally:
                config_io._invalidate_config_cache()
                if orig_aqt is not None:
                    sys.modules["aqt"] = orig_aqt
                else:
                    sys.modules.pop("aqt", None)

    def test_orphans_check_time_handles_corrupt_file(self):
        from addon import config_io

        with tempfile.TemporaryDirectory() as tmp:
            ts_path = os.path.join(tmp, "orphans_last_check.txt")
            with open(ts_path, "w", encoding="utf-8") as fh:
                fh.write("not-a-number")
            with patch.object(config_io, "resolve_data_file", return_value=ts_path), \
                 patch.object(config_io, "read_meta_config", return_value={}):
                self.assertEqual(config_io.get_orphans_check_time(), 0)


class TestCardParserReviewFixes(unittest.TestCase):
    def test_normalize_hint_data_does_not_mutate_caller_dict(self):
        from addon.card_parser import CardParser

        parser = CardParser()
        raw = {"hints": ["one"], "options": ["a", "b"], "extra": 123}
        snapshot = copy.deepcopy(raw)
        normalized = parser.normalize_hint_data(raw)
        self.assertEqual(raw, snapshot)
        self.assertIsNot(normalized, raw)

    def test_parse_json_payload_preserves_valid_double_backslash_latex(self):
        from addon.card_parser import CardParser

        parser = CardParser()
        payload = '{"hints": ["Use \\\\alpha + \\\\beta"], "options": ["1"]}'
        parsed = parser._parse_json_payload(payload)
        self.assertIsInstance(parsed, dict)
        self.assertEqual(parsed["hints"][0], r"Use \alpha + \beta")

    def test_remove_warning_preserves_wrapper_and_other_hints(self):
        from addon.card_parser import CardParser

        parser = CardParser()
        payload = parser.serialize_json_payload({
            "hints": ["⚠️ Warning: check source", "Real <div>nested</div> hint"],
            "options": ["A", "B"],
        })
        field_val = f'Question<div class="ai-hints-json" style="display:none">{payload}</div>'

        class FakeNote(dict):
            def __init__(self, f):
                super().__init__(f)
                self.fields = list(f.values())

        note = FakeNote({"Front": field_val})
        changed = parser.remove_warning_hint_from_note(note, None)
        self.assertTrue(changed)
        self.assertIn('class="ai-hints-json"', note["Front"])
        self.assertNotIn("Warning: check source", note["Front"])
        self.assertIn("Real", note["Front"])

    def test_update_json_block_preserves_flat_skipped_with_correct_answer(self):
        from addon.card_parser import CardParser

        parser = CardParser()
        old_payload = parser.serialize_json_payload({"hints": ["h1"], "options": ["A"]})
        field_val = f'Q<div class="ai-hints-json" style="display:none">{old_payload}</div>'
        new_data = {"hints": [], "options": [], "_skipped": True, "correct_answer": "A"}
        updated = parser._update_json_block_in_field(
            field_val, new_data, card_key=None, toggles={"hints": True, "options": True}
        )
        self.assertIsInstance(updated, str)
        self.assertIn('"_skipped": true', updated.lower())


class TestCsvExportReviewFixes(unittest.TestCase):
    def test_html_to_text_no_double_unescape_and_strips_script_style(self):
        from addon.csv_export import html_to_text

        raw = (
            "<style>.x { color: red; }</style>"
            "<script>alert(1)</script>"
            "<table><tr><td>A</td><td>B</td></tr></table>"
            "&amp;lt;tag&amp;gt;"
        )
        out = html_to_text(raw)
        self.assertNotIn("color: red", out)
        self.assertNotIn("alert(1)", out)
        self.assertIn("A", out)
        self.assertIn("B", out)
        self.assertIn("&lt;tag&gt;", out)
        self.assertNotIn("<tag>", out)

    def test_tag_search_regex_accepts_quoted_tag_with_spaces(self):
        from addon.csv_export import _TAG_SEARCH_RE

        m = _TAG_SEARCH_RE.match('tag:"my tag"')
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "my tag")

        m2 = _TAG_SEARCH_RE.match("tag:plain_tag")
        self.assertIsNotNone(m2)
        self.assertEqual(m2.group(2), "plain_tag")

    def test_write_csv_accepts_generator_and_writes_atomically(self):
        from addon.csv_export import ExportOptions, write_csv

        fake_note = MagicMock()
        fake_note.id = 10
        fake_note.fields = ["Front Q", "Back A"]
        fake_note.tags = ["t1"]
        fake_note.note_type.return_value = {"name": "Basic", "flds": [{"name": "Front"}, {"name": "Back"}]}
        fake_note.keys.return_value = ["Front", "Back"]
        fake_note.__getitem__.side_effect = lambda k: {"Front": "Front Q", "Back": "Back A"}[k]

        fake_card = MagicMock()
        fake_card.id = 101
        fake_card.ord = 0
        fake_card.did = 1
        fake_card.note.return_value = fake_note
        fake_card.question.return_value = "Front Q"
        fake_card.answer.return_value = "Back A"

        fake_col = MagicMock()
        fake_col.get_card.return_value = fake_card
        fake_col.get_note.return_value = fake_note
        fake_col.decks.name.return_value = "Default"

        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "out.csv")
            cid_gen = (x for x in [101])
            opts = ExportOptions(fields=["Front"], include_card_id=True)
            res = write_csv(fake_col, cid_gen, out_path, opts)
            self.assertEqual(res["rows"], 1)
            self.assertTrue(os.path.exists(out_path))
            with open(out_path, "r", encoding="utf-8-sig") as fh:
                content = fh.read()
            self.assertIn("101", content)
            self.assertIn("Front Q", content)


class TestLoggerAndVariantsReviewFixes(unittest.TestCase):
    def test_context_filter_is_idempotent(self):
        from addon.logger import ContextFilter, log_context

        flt = ContextFilter()
        log_context.source = "batch"
        try:
            rec = logging.LogRecord("test", logging.INFO, __file__, 1, "hello", (), None)
            flt.filter(rec)
            first_msg = rec.msg
            flt.filter(rec)
            self.assertEqual(rec.msg, first_msg)
            self.assertEqual(first_msg.count("[BATCH]"), 1)
        finally:
            log_context.source = None

    def test_known_model_pairs_handles_non_dict_and_bad_entries(self):
        from addon.model_variants import known_model_pairs

        self.assertEqual(known_model_pairs(None), [])
        self.assertEqual(known_model_pairs("not-a-dict"), [])
        pairs = known_model_pairs({
            "global_model_priority": [["openai", "gpt-4o"], ["", "bad"], ["openai", ""], ["only-one"]],
        })
        self.assertEqual(pairs, [("openai", "gpt-4o")])


class TestAIClientAndUpdaterReviewFixes(unittest.TestCase):
    def test_extract_and_elide_string_system_instruction(self):
        from addon.ai_client import _extract_system_text, _elide_system

        payload = {"system_instruction": "You are a tutor.", "contents": []}
        self.assertEqual(_extract_system_text(payload), "You are a tutor.")
        elided = _elide_system(payload, "abc123")
        self.assertIn("abc123", elided["system_instruction"])
        self.assertNotEqual(elided["system_instruction"], "You are a tutor.")

    def test_load_blacklist_parses_pipe_in_model_and_merges(self):
        from addon import ai_client

        with tempfile.TemporaryDirectory() as tmp:
            bl_path = os.path.join(tmp, "blacklist.json")
            future_ts = 9999999999
            with open(bl_path, "w", encoding="utf-8") as fh:
                json.dump({"custom|org|model|v1": future_ts}, fh)

            orig_loaded = ai_client._BLACKLIST_LOADED
            orig_bl = dict(ai_client.FAILED_COMBOS_CACHE)
            try:
                with open(bl_path, "w", encoding="utf-8") as fh:
                    json.dump({"version": 3, "combos_expiries": {"custom|org/model|key|1": future_ts}}, fh)
                client = ai_client.AIClient({})
                ai_client._BLACKLIST_LOADED = False
                ai_client.FAILED_COMBOS_CACHE.clear()
                ai_client.FAILED_COMBOS_CACHE[("openai", "in-memory-model", "default")] = future_ts
                with patch.object(ai_client, "BLACKLIST_FILE", bl_path), \
                     patch.object(ai_client, "_blacklist_path_resolved", True):
                    client._load_blacklist()
                self.assertIn(("custom", "org/model", "key|1"), ai_client.FAILED_COMBOS_CACHE)
                self.assertIn(("openai", "in-memory-model", "default"), ai_client.FAILED_COMBOS_CACHE)
                self.assertTrue(ai_client._BLACKLIST_LOADED)
            finally:
                ai_client._BLACKLIST_LOADED = orig_loaded
                ai_client.FAILED_COMBOS_CACHE.clear()
                ai_client.FAILED_COMBOS_CACHE.update(orig_bl)

    def test_maybe_auto_update_tolerates_corrupt_last_model_update(self):
        from addon import model_updater

        fake_aqt = types.ModuleType("aqt")
        fake_aqt.mw = types.SimpleNamespace(col=object())
        orig_aqt = sys.modules.get("aqt")
        sys.modules["aqt"] = fake_aqt
        try:
            with patch.object(model_updater, "read_meta_config", return_value={
                "auto_update_models": True,
                "last_model_update": "corrupt-timestamp",
            }), patch.object(model_updater, "run_auto_update", return_value={"changed": False}):
                with patch("addon.model_updater.threading.Thread") as mock_thread:
                    model_updater.maybe_auto_update()
                    mock_thread.assert_called_once()
        finally:
            if orig_aqt is not None:
                sys.modules["aqt"] = orig_aqt
            else:
                sys.modules.pop("aqt", None)


class TestMobileSyncAndPatchesReviewFixes(unittest.TestCase):
    def _import_mobile_sync(self):
        fake_aqt = types.ModuleType("aqt")
        fake_aqt.mw = MagicMock()
        orig_aqt = sys.modules.get("aqt")
        sys.modules["aqt"] = fake_aqt
        try:
            sys.modules.pop("addon.mobile_sync", None)
            from addon import mobile_sync
            return mobile_sync
        finally:
            if orig_aqt is not None:
                sys.modules["aqt"] = orig_aqt
            else:
                sys.modules.pop("aqt", None)

    def test_build_mobile_config_js_escapes_script_close(self):
        mobile_sync = self._import_mobile_sync()
        js = mobile_sync.build_mobile_config_js({"shortcuts": {"toggle": "</script><img src=x>"}})
        self.assertNotIn("</script>", js)
        self.assertIn(r"<\/script>", js)

    def test_cloze_field_check_does_not_false_match_prefix(self):
        mobile_sync = self._import_mobile_sync()
        block = mobile_sync._get_full_template_block(
            "Front", "{{cloze:FrontExtra}}", "window.x=1;", is_cloze=False, is_front=False
        )
        self.assertIn("{{Front}}", block)

    def test_tts_patch_depth_balanced_nested_div_and_idempotent(self):
        from addon.patches import tts_addon_patch

        nested = 'Hello <div class="ai-hints-json">{"hints":["a <div>nested</div> b"]}</div> World'
        extracted = tts_addon_patch._extract_ai_hints_div(nested)
        self.assertEqual(extracted, '<div class="ai-hints-json">{"hints":["a <div>nested</div> b"]}</div>')
        stripped = tts_addon_patch._strip_ai_hints_divs(nested)
        self.assertEqual(stripped, "Hello  World")


if __name__ == "__main__":
    unittest.main()
