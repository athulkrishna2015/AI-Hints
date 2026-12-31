import json
import os
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PYTHON_ROOT = ROOT / "app" / "src" / "main" / "python"


class CompanionConfigAndLogsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.temp.name) / "app-data"
        os.environ["AIHINTS_DATA_DIR"] = str(self.data_dir)

        import sys

        sys.path.insert(0, str(PYTHON_ROOT))
        import importlib.util

        spec = importlib.util.spec_from_file_location(
            "materialize_core", ROOT / "tools" / "materialize_core.py"
        )
        materialize_core = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(materialize_core)

        self.generated = Path(self.temp.name) / "generated-core"
        python_core = self.generated / "python" / "ai_hints_core"
        python_core.parent.mkdir(parents=True)
        rc = materialize_core.materialize(
            materialize_core.DEFAULT_ADDON,
            python_core,
            Path(self.temp.name) / "assets",
            Path(self.temp.name) / "manifest.json",
            False,
        )
        if rc != 0:
            self.fail(f"could not materialize vendored AI-Hints core: {rc}")
        sys.path.insert(0, str(self.generated / "python"))
        from aihints_android import api

        self.api = api
        self.log_dir = self.data_dir / "ai_hints_bin"
        self.api.start("{}", str(self.data_dir), 8766)

    def _fake_port(self):
        class Port:
            def __init__(self):
                self.nid = 121212
                self.done = __import__("threading").Event()
                self.events = []

            def readNote(self, nid):
                return json.dumps({
                    "nid": nid,
                    "mid": 1,
                    "model": {"id": 1, "name": "Basic", "type": 0,
                              "flds": [{"name": "Front"}, {"name": "Back"}], "tmpls": []},
                    "fields": [{"name": "Front", "value": "What is the symbol of carbon?"},
                               {"name": "Back", "value": "C"}],
                    "tags": [],
                })

            def updateFields(self, nid, raw):
                pass

            def updateTags(self, nid, raw):
                pass

            def emit(self, raw):
                event = json.loads(raw)
                self.events.append(event)
                if event.get("type") == "generating" and event.get("active") is False:
                    self.done.set()

        port = Port()
        self.api._port = port
        self.api._engine = __import__("aihints_android.engine", fromlist=["Engine"]).Engine(self.api._store, port)
        return port

    def tearDown(self):
        self.api.shutdown()
        self.api._engine = None
        self.api._batch = None
        self.api._store = None
        self.api._logger_bound = False
        self.temp.cleanup()

    def test_import_meta_preserves_advanced_fallback_matrix(self):
        matrix = [["gemini", "gemini-fast"], ["openrouter", "router-model"]]
        meta = {
            "name": "AI-Hints",
            "config": {
                "use_global_model_priority": True,
                "global_model_priority": matrix,
                "disabled_global_model_priority": [["openrouter", "disabled"]],
                "model_fallbacks": {"gemini": ["gemini-backup"]},
                "unknown_future_config_key": {"kept": True},
            },
        }

        result = json.loads(self.api.import_config(json.dumps(meta)))

        self.assertTrue(result["ok"], result)
        saved = result["config"]
        self.assertTrue(saved["use_global_model_priority"])
        self.assertEqual(saved["global_model_priority"], matrix)
        self.assertEqual(
            saved["disabled_global_model_priority"], [["openrouter", "disabled"]]
        )
        self.assertEqual(saved["model_fallbacks"]["gemini"], ["gemini-backup"])
        self.assertEqual(saved["unknown_future_config_key"], {"kept": True})

    def test_import_actual_desktop_meta_keeps_full_advanced_matrix(self):
        source = Path("/mnt/0946E88701BE265B/portable/anki/addons/AI-Hints/addon/meta.json")
        if not source.is_file():
            self.skipTest("desktop add-on meta.json is not available in this environment")
        payload = source.read_text(encoding="utf-8")
        source_config = json.loads(payload)["config"]

        result = json.loads(self.api.import_config(payload))

        self.assertTrue(result["ok"], result.get("error"))
        imported = result["config"]
        self.assertEqual(
            imported.get("use_global_model_priority"),
            source_config.get("use_global_model_priority"),
        )
        self.assertEqual(
            imported.get("global_model_priority"),
            source_config.get("global_model_priority"),
        )
        self.assertEqual(
            imported.get("disabled_global_model_priority"),
            source_config.get("disabled_global_model_priority"),
        )
        self.assertEqual(result["advancedFallbackRows"], 1514)

    def test_ordinary_generate_skips_disabled_row_and_uses_enabled_matrix_fallback(self):
        port = self._fake_port()
        config = {
            "ai_provider": "openai",
            "api_keys": {"openai": "test-openai", "groq": "test-groq"},
            "use_global_model_priority": True,
            "global_model_priority": [
                ["openai", "disabled-row"],
                ["openai", "first-503"],
                ["groq", "fallback-ok"],
            ],
            "disabled_global_model_priority": [["openai", "disabled-row"]],
            "ignore_network_checks": True,
            "linger_on_timeout": False,
        }
        self.api._store.replace(config)
        tried = []

        def fake_call(client, provider, system_prompt, prompt, override_model=""):
            tried.append((provider, override_model))
            if override_model == "first-503":
                raise __import__("urllib.error").error.HTTPError(
                    "https://example.test", 503, "Unavailable", {}, None
                )
            return {"hints": ["fallback hint"], "options": ["C", "O"], "correct_answer": "C", "_model": override_model}

        import unittest.mock as mock

        with mock.patch("ai_hints_core.ai_client.AIClient._call_provider", autospec=True, side_effect=fake_call):
            started = json.loads(self.api.command(port.nid, 0, json.dumps({"action": "generate"})))
            self.assertTrue(started["started"])
            self.assertTrue(port.done.wait(5))

        self.assertEqual(tried, [("openai", "first-503"), ("groq", "fallback-ok")])
        self.assertTrue(any(e.get("type") == "data" for e in port.events))

    def test_picker_override_stays_single_model(self):
        port = self._fake_port()
        self.api._store.replace({
            "api_keys": {"openai": "test-openai", "groq": "test-groq"},
            "use_global_model_priority": True,
            "global_model_priority": [["groq", "matrix-model"]],
            "ignore_network_checks": True,
        })
        tried = []

        def fail_call(client, provider, system_prompt, prompt, override_model=""):
            tried.append((provider, override_model))
            raise RuntimeError("explicit model failed")

        import unittest.mock as mock

        with mock.patch("ai_hints_core.ai_client.AIClient._call_provider", autospec=True, side_effect=fail_call):
            started = json.loads(self.api.command(port.nid, 0, json.dumps({
                "action": "generate_override", "provider": "openai", "model": "picked-model"
            })))
            self.assertTrue(started["started"])
            self.assertTrue(port.done.wait(5))
        self.assertEqual(tried, [("openai", "picked-model")])
        self.assertTrue(any(e.get("type") == "generating" and e.get("error") for e in port.events))

    def test_logs_tail_and_clear_use_vendored_canonical_path(self):
        self.log_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.log_dir / "ai_hints.log"
        log_path.write_text("ERROR - generation failed for note 123\n", encoding="utf-8")

        self.assertEqual(self.api._log_path(), str(log_path))
        tail = json.loads(self.api.logs_tail())
        self.assertIn("generation failed for note 123", tail["lines"][0])

        cleared = json.loads(self.api.clear_logs())
        self.assertTrue(cleared["ok"])
        self.assertTrue(
            any("New session started" in line for line in json.loads(self.api.logs_tail())["lines"])
        )
        from ai_hints_core.logger import logger

        logger.error("test event after clear")
        self.assertTrue(
            any("test event after clear" in line for line in json.loads(self.api.logs_tail())["lines"])
        )


if __name__ == "__main__":
    unittest.main()
