import unittest
import urllib.error
from unittest.mock import patch, MagicMock
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from addon.ai_client import (
    AIClient,
    FAILED_COMBOS_CACHE,
    RATE_LIMIT_STREAK,
)
from blacklist_helpers import isolate_blacklist


class TestProviderModelFallbacks(unittest.TestCase):

    def setUp(self):
        isolate_blacklist(self)
        FAILED_COMBOS_CACHE.clear()
        RATE_LIMIT_STREAK.clear()
        self.base_config = {
            "api_keys": {
                "openai": "sk-openai-key",
                "anthropic": "sk-anthropic-key",
                "gemini": "sk-gemini-key",
            },
            "models": {
                "openai": "gpt-4o",
                "anthropic": "claude-3-7-sonnet-latest",
                "gemini": "gemini-2.5-flash",
            },
            "model_cooldown_minutes": 10,
        }

    def _mock_http_error(self, code=500, body=b'{"error": "boom"}'):
        err = urllib.error.HTTPError(url="http://mock.api", code=code,
                                     msg="Error", hdrs={}, fp=None)
        err.read = MagicMock(return_value=body)
        return err

    def _mock_ok_response(self, hints=None, options=None):
        hints = hints or ["hint_a"]
        options = options or ["opt_a"]
        payload = '{"hints": %s, "options": %s}' % (
            __import__("json").dumps(hints),
            __import__("json").dumps(options),
        )
        resp = MagicMock()
        resp.read.return_value = ('{"choices": [{"message": {"content": %s}}]}' %
                                  __import__("json").dumps(payload)).encode("utf-8")
        resp.__enter__.return_value = resp
        return resp

    # ------------------------------------------------------------------
    # Model fallback list construction (incl. custom providers)
    # ------------------------------------------------------------------

    def test_models_for_provider_builds_fallback_chain(self):
        """Standard provider: primary model first, then configured model_fallbacks."""
        client = AIClient({
            **self.base_config,
            "model_fallbacks": {
                "openai": ["gpt-4o-mini", "gpt-4-turbo"],
                "anthropic": ["claude-3-5-haiku-latest"],
            },
        })
        chain = client._models_for_provider("openai")
        self.assertEqual(chain, ["gpt-4o", "gpt-4o-mini", "gpt-4-turbo"])
        chain_anthropic = client._models_for_provider("anthropic")
        self.assertEqual(chain_anthropic, ["claude-3-7-sonnet-latest", "claude-3-5-haiku-latest"])

    def test_models_for_provider_custom_uses_your_fallbacks(self):
        """Custom provider: entry model + custom_cfg.model_fallbacks + top-level model_fallbacks."""
        config = {
            **self.base_config,
            "custom_providers": {
                "mycustom": {
                    "url": "https://custom.api/v1",
                    "model": "custom-primary",
                    "model_fallbacks": ["custom-fallback-a", "custom-fallback-b"],
                }
            },
            "model_fallbacks": {
                "mycustom": ["global-custom-fallback"],
            },
        }
        client = AIClient(config)
        chain = client._models_for_provider(
            "mycustom",
            client.config["custom_providers"]["mycustom"].get("model", ""),
            client.config["custom_providers"]["mycustom"].get("model_fallbacks", []),
        )
        self.assertEqual(chain, ["custom-primary", "custom-fallback-a",
                                 "custom-fallback-b", "global-custom-fallback"])

    def test_models_for_provider_filters_disabled_fallbacks(self):
        client = AIClient({
            **self.base_config,
            "model_fallbacks": {"openai": ["gpt-4o-mini", "gpt-4.5-turbo"]},
            "disabled_fallback_models": {"openai": ["gpt-4o-mini"]},
        })
        chain = client._models_for_provider("openai")
        self.assertNotIn("gpt-4o-mini", chain)
        self.assertIn("gpt-4.5-turbo", chain)

    def test_gemini_503_tries_next_configured_model(self):
        """A transient error cools one combo but does not skip Gemini's chain."""
        client = AIClient({
            **self.base_config,
            "ai_provider": "gemini",
            "model_fallbacks": {"gemini": ["gemini-next"]},
        })
        client._skip_provider_on_transient_outage = True
        tried = []

        def fake_post(url, data, headers, label=None):
            tried.append(data["model"])
            if data["model"] == "gemini-2.5-flash":
                raise self._mock_http_error(503, b'{"error":"service unavailable"}')
            return {
                "model": data["model"],
                "steps": [{"type": "model_output", "content": [{"type": "text", "text": '{"hints":["h"],"options":["a"]}'}]}],
            }

        with patch.object(AIClient, "_timed_post", side_effect=fake_post):
            result = client._call_gemini("sys", "prompt")

        self.assertEqual(tried, ["gemini-2.5-flash", "gemini-next"])
        self.assertEqual(result.get("hints"), ["h"])

    def test_transient_failure_does_not_mark_entire_provider_skipped(self):
        client = AIClient({**self.base_config})
        client._skip_provider_on_transient_outage = True
        self.assertTrue(client._skip_transient_provider_error("gemini", 503))
        self.assertNotIn("gemini", client._generation_skipped_providers)

    # ------------------------------------------------------------------
    # Standard provider: falls back across model_fallbacks
    # ------------------------------------------------------------------

    @patch("urllib.request.urlopen")
    def test_openai_compatible_falls_back_to_next_model(self, mock_urlopen):
        """Primary model fails with HTTP 500 -> next configured fallback model is used."""
        client = AIClient({
            **self.base_config,
            "model_fallbacks": {"openai": ["gpt-4o-mini"]},
        })
        mock_urlopen.side_effect = [
            self._mock_http_error(),
            self._mock_ok_response(),
        ]
        result = client._call_openai_compatible("openai", "sys", "prompt")
        self.assertEqual(result["hints"], ["hint_a"])
        self.assertEqual(result["_model"], "gpt-4o-mini")
        self.assertIn(("openai", "gpt-4o", "sk-openai-key"), FAILED_COMBOS_CACHE)
        self.assertNotIn(("openai", "gpt-4o-mini", "sk-openai-key"), FAILED_COMBOS_CACHE)

    @patch("urllib.request.urlopen")
    def test_openai_compatible_returns_failure_when_all_models_fail(self, mock_urlopen):
        client = AIClient({
            **self.base_config,
            "model_fallbacks": {"openai": ["gpt-4o-mini"]},
        })
        mock_urlopen.side_effect = [
            self._mock_http_error(),
            self._mock_http_error(),
        ]
        result = client._call_openai_compatible("openai", "sys", "prompt")
        self.assertEqual(result, {"hints": [], "options": []})
        self.assertIn(("openai", "gpt-4o", "sk-openai-key"), FAILED_COMBOS_CACHE)
        self.assertIn(("openai", "gpt-4o-mini", "sk-openai-key"), FAILED_COMBOS_CACHE)

    # ------------------------------------------------------------------
    # Custom provider fallback (the one the user asked about)
    # ------------------------------------------------------------------

    @patch("urllib.request.urlopen")
    def test_custom_provider_falls_back_to_next_model(self, mock_urlopen):
        """Custom provider: primary custom model -> its configured model_fallbacks."""
        config = {
            "custom_providers": {
                "mycustom": {
                    "url": "http://custom.api/v1",
                    "model": "custom-primary",
                    "model_fallbacks": ["custom-fallback-a", "custom-fallback-b"],
                    "api_key": "custom-key",
                }
            },
        }
        client = AIClient(config)
        mock_urlopen.side_effect = [
            self._mock_http_error(),
            self._mock_ok_response(),
        ]
        result = client._call_custom_provider("mycustom", "sys", "prompt")
        self.assertEqual(result["hints"], ["hint_a"])
        self.assertEqual(result["_model"], "custom-fallback-a")
        self.assertEqual(result["_provider"], "mycustom")
        self.assertIn(("mycustom", "custom-primary", "custom-key"), FAILED_COMBOS_CACHE)
        self.assertNotIn(("mycustom", "custom-fallback-a", "custom-key"), FAILED_COMBOS_CACHE)

    def test_custom_provider_retries_without_reasoning_on_422(self):
        """A provider that rejects the configured reasoning_effort level
        (e.g. Cohere: 'medium'/'low' not supported) is retried once without
        reasoning fields instead of blacklisting the combo."""
        config = {
            "custom_providers": {
                "coherence": {
                    "url": "http://custom.api/v1",
                    "model": "command-a-reasoning-08-2025",
                    "api_key": "k",
                }
            },
            "model_variants": {
                "coherence|command-a-reasoning-08-2025": {"reasoning_effort": "medium"},
            },
        }
        client = AIClient(config)
        err = self._mock_http_error(
            422,
            b'{"error":{"message":"unprocessable entity: reasoning_effort '
            b'\'medium\' and \'low\' are not supported. Use \'high\' instead"}}')
        ok = {"choices": [{"message": {"content": '{"hints": ["h"], "options": ["o"]}'}}]}
        calls = []

        def fake_post(url, data, headers, label=""):
            calls.append(dict(data))
            if len(calls) == 1:
                raise err
            return ok

        with patch.object(AIClient, "_timed_post", side_effect=fake_post):
            result = client._call_custom_provider("coherence", "sys", "prompt")

        self.assertEqual(result["hints"], ["h"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0].get("reasoning_effort"), "medium")
        self.assertNotIn("reasoning_effort", calls[1])
        self.assertNotIn(
            ("coherence", "command-a-reasoning-08-2025", "k"), FAILED_COMBOS_CACHE)

    @patch("urllib.request.urlopen")
    def test_custom_provider_uses_global_model_fallbacks_when_custom_empty(self, mock_urlopen):
        """Custom provider without its own model_fallbacks uses top-level model_fallbacks
        as its enabled model list (the saved provider 'model' is not used when enabled
        fallbacks exist)."""
        config = {
            "custom_providers": {
                "mycustom": {
                    "url": "http://custom.api/v1",
                    "model": "custom-primary",
                    "api_key": "custom-key",
                },
            },
            "model_fallbacks": {
                "mycustom": ["global-custom-fallback"],
            },
        }
        client = AIClient(config)
        mock_urlopen.side_effect = [self._mock_ok_response()]
        result = client._call_custom_provider("mycustom", "sys", "prompt")
        self.assertEqual(result["_model"], "global-custom-fallback")
        self.assertEqual(result["_provider"], "mycustom")
        self.assertNotIn(("mycustom", "global-custom-fallback", "custom-key"), FAILED_COMBOS_CACHE)

    # ------------------------------------------------------------------
    # Blacklisted models are skipped (fallback chain avoids them)
    # ------------------------------------------------------------------

    def test_models_for_provider_skips_blacklisted(self):
        client = AIClient({**self.base_config, "model_fallbacks": {"openai": ["gpt-4o-mini"]}})
        client._mark_combo_failed("openai", "gpt-4o-mini", "sk-openai-key", delay_seconds=1000)
        chain = client._models_for_provider("openai")
        self.assertNotIn("gpt-4o-mini", chain)

    # ------------------------------------------------------------------
    # Custom provider readiness does not block presence in candidate pool
    # ------------------------------------------------------------------

    def test_custom_provider_listed_in_provider_priority(self):
        from addon.ai_client import PROVIDER_ORDER
        config = {
            "custom_providers": {"mycustom": {"url": "http://custom.api/v1", "model": "m"}},
            "api_keys": {"mycustom": "k"},
            "provider_priority": ["openai", "mycustom"],
        }
        client = AIClient(config)
        # 'mycustom' is recognized as a real provider (not blindly added to default order)
        self.assertEqual(client._candidate_providers("mycustom"), ["mycustom"])


    def test_extract_content_steps_and_output_text(self):
        """Interactions-style steps and Responses-style output_text must yield
        their text, not a repr() of the whole payload."""
        client = AIClient(self.base_config)
        steps_shape = {"steps": [
            {"type": "reasoning", "content": [{"text": "thinking"}]},
            {"type": "model_output", "content": [{"text": '{"hints": '}]},
            {"type": "model_output", "content": [{"text": '["h"]}' }]},
        ]}
        self.assertEqual(client._extract_content(steps_shape), '{"hints": ["h"]}')
        self.assertEqual(client._extract_content({"output_text": "direct"}), "direct")


class TestGlobalModelOverrides(unittest.TestCase):

    def setUp(self):
        isolate_blacklist(self)
        FAILED_COMBOS_CACHE.clear()
        RATE_LIMIT_STREAK.clear()

    def _client(self, **extra):
        cfg = {
            "api_keys": {"myprov": "k"},
            "custom_providers": {"myprov": {"url": "http://custom.api/v1", "model": "m1"}},
            "thinking_levels": {"myprov": {"m1": "off"}},
            "model_timeouts": {"myprov": {"m1": 0}},
            "model_cooldown_minutes": 10,
        }
        cfg.update(extra)
        return AIClient(cfg)

    def test_overlay_applies_and_restores(self):
        client = self._client(
            global_thinking_levels={"myprov": {"m1": "high"}},
            global_model_timeouts={"myprov": {"m1": 120}},
        )
        seen = {}

        def spy(client_self, provider, system_prompt, prompt, override_model=""):
            seen["think"] = (client.config.get("thinking_levels") or {}).get("myprov", {}).get("m1")
            seen["timeout"] = (client.config.get("model_timeouts") or {}).get("myprov", {}).get("m1")
            return {"hints": ["h1"], "options": ["a"], "correct_answer": "a"}

        with patch.object(AIClient, "_call_provider", spy):
            with client._global_model_overrides("myprov", "m1"):
                client._call_provider("myprov", "sys", "prompt", override_model="m1")
        self.assertEqual(seen["think"], "high")
        self.assertEqual(seen["timeout"], 120)
        self.assertEqual(client.config["thinking_levels"]["myprov"]["m1"], "off")
        self.assertEqual(client.config["model_timeouts"]["myprov"]["m1"], 0)

    def test_no_override_leaves_config_untouched(self):
        client = self._client()
        before = {"thinking_levels": dict(client.config["thinking_levels"]),
                  "model_timeouts": dict(client.config["model_timeouts"])}
        with client._global_model_overrides("myprov", "m1"):
            pass
        self.assertEqual(client.config["thinking_levels"], before["thinking_levels"])
        self.assertEqual(client.config["model_timeouts"], before["model_timeouts"])

    def test_explicit_off_overrides_inherited_level(self):
        client = self._client(
            thinking_levels={"myprov": {"m1": "high"}},
            global_thinking_levels={"myprov": {"m1": "off"}},
        )
        seen = {}

        def spy2(client_self, provider, system_prompt, prompt, override_model=""):
            seen["think"] = (client.config.get("thinking_levels") or {}).get("myprov", {}).get("m1")
            return {"hints": ["h"], "options": ["a"], "correct_answer": "a"}

        with patch.object(AIClient, "_call_provider", spy2):
            with client._global_model_overrides("myprov", "m1"):
                client._call_provider("myprov", "sys", "prompt", override_model="m1")
        self.assertEqual(seen["think"], "off")
        self.assertEqual(client.config["thinking_levels"]["myprov"]["m1"], "high")


class TestTransientProviderOutageConfig(unittest.TestCase):

    def setUp(self):
        isolate_blacklist(self)
        FAILED_COMBOS_CACHE.clear()
        RATE_LIMIT_STREAK.clear()

    def _client(self, **extra):
        config = {"api_keys": {"openai": "k"}, "models": {"openai": "gpt-4o"}}
        config.update(extra)
        client = AIClient(config)
        client._skip_provider_on_transient_outage = True
        return client

    def test_default_codes_skip_429_503_only(self):
        client = self._client()
        self.assertTrue(client._skip_transient_provider_error("openai", 429))
        client._generation_skipped_providers.clear()
        self.assertTrue(client._skip_transient_provider_error("openai", 503))
        client._generation_skipped_providers.clear()
        self.assertFalse(client._skip_transient_provider_error("openai", 500))

    def test_empty_codes_disables_skip_entirely(self):
        client = self._client(transient_skip_error_codes=[])
        self.assertFalse(client._skip_transient_provider_error("openai", 429))
        self.assertFalse(client._skip_transient_provider_error("openai", 503))

    def test_custom_codes_override_default(self):
        client = self._client(transient_skip_error_codes=[429])
        self.assertTrue(client._skip_transient_provider_error("openai", 429))
        self.assertFalse(client._skip_transient_provider_error("openai", 503))

    def test_provider_exclusion_disables_that_provider(self):
        client = self._client(transient_skip_providers={"openai": []})
        self.assertFalse(client._skip_transient_provider_error("openai", 429))
        self.assertTrue(client._skip_transient_provider_error("anthropic", 429))

    def test_per_provider_codes_override_global(self):
        client = self._client(
            transient_skip_error_codes=[503],
            transient_skip_providers={"openai": [429]},
        )
        self.assertTrue(client._skip_transient_provider_error("openai", 429))
        self.assertFalse(client._skip_transient_provider_error("openai", 503))
        self.assertFalse(client._skip_transient_provider_error("anthropic", 429))
        self.assertTrue(client._skip_transient_provider_error("anthropic", 503))

    def test_transient_skip_string_codes_coerced(self):
        # Hand-edited scalar/string code collections must coerce to the
        # intended codes, not per-character ints or empty sets.
        client = AIClient({"api_keys": {"openai": "k"},
                           "transient_skip_error_codes": "503"})
        client._skip_provider_on_transient_outage = True
        self.assertTrue(client._skip_transient_provider_error("openai", 503))
        client._generation_skipped_providers.clear()
        self.assertFalse(client._skip_transient_provider_error("openai", 429))

        client2 = AIClient({
            "api_keys": {"openai": "k"},
            "transient_skip_error_codes": [429],
            "transient_skip_providers": {"openai": 500},
        })
        client2._skip_provider_on_transient_outage = True
        self.assertTrue(client2._skip_transient_provider_error("openai", 500))
        client2._generation_skipped_providers.clear()
        self.assertFalse(client2._skip_transient_provider_error("openai", 429))

    def test_variant_number_rejects_non_finite_and_bool(self):
        from addon.ai_client import _variant_number
        self.assertIsNone(_variant_number("nan", float))
        self.assertIsNone(_variant_number("inf", float))
        self.assertIsNone(_variant_number(float("-inf"), float))
        self.assertIsNone(_variant_number(True, float))
        self.assertIsNone(_variant_number(True, int, 1))
        self.assertEqual(_variant_number("0.7", float), 0.7)
        self.assertEqual(_variant_number(4096, int, 1), 4096)

    def test_flag_off_never_skips(self):
        client = self._client()
        client._skip_provider_on_transient_outage = False
        self.assertFalse(client._skip_transient_provider_error("openai", 429))

    def test_transient_error_does_not_skip_provider_fallbacks(self):
        client = self._client()
        self.assertTrue(client._skip_transient_provider_error("openai", 503))
        self.assertNotIn("openai", client._generation_skipped_providers)

    def test_transient_error_rotates_key_next_generation(self):
        config = {
            "api_keys": {"openai": "k1,k2"},
            "models": {"openai": "gpt-4o"},
            "model_cooldown_minutes": 10,
        }
        client = AIClient(config)
        client._skip_provider_on_transient_outage = True
        err = urllib.error.HTTPError(url="http://mock.api", code=503,
                                     msg="Service Unavailable", hdrs={}, fp=None)
        err.read = MagicMock(return_value=b'{"error": "overloaded"}')
        ok = {"choices": [{"message": {"content": '{"hints": ["h"], "options": ["a"]}'}}]}
        posted = []

        def fake_post(client_self, *args):
            posted.append(args)
            if len(posted) == 1:
                raise err
            return ok

        def _used_key(call_args):
            for a in call_args:
                if isinstance(a, dict) and "Authorization" in a:
                    return a["Authorization"]
            return None

        with patch.object(AIClient, "_timed_post", side_effect=fake_post):
            gen1 = client._call_openai_compatible("openai", "sys", "prompt")
            # The key/model failure is blacklisted, then same-generation
            # fallback proceeds to the other key.
            self.assertEqual(gen1.get("hints"), ["h"])
            self.assertEqual(len(posted), 2)
            self.assertTrue(client._is_combo_failed("openai", "gpt-4o", "k1"))
            # Generation 2 (next card): fresh per-generation state, rotates to k2.
            client._generation_skipped_providers = set()
            gen2 = client._call_openai_compatible("openai", "sys", "prompt")
            self.assertEqual(gen2.get("hints"), ["h"])
            self.assertEqual(len(posted), 3)
            self.assertNotEqual(_used_key(posted[0]), _used_key(posted[1]))

    def test_transient_error_on_single_key_returns_no_result_without_fallback(self):
        config = {
            "api_keys": {"openai": "k1"},
            "models": {"openai": "gpt-4o"},
            "model_cooldown_minutes": 10,
        }
        client = AIClient(config)
        client._skip_provider_on_transient_outage = True
        err = urllib.error.HTTPError(url="http://mock.api", code=503,
                                     msg="Service Unavailable", hdrs={}, fp=None)
        err.read = MagicMock(return_value=b'{"error": "overloaded"}')
        with patch.object(AIClient, "_timed_post", side_effect=err) as mock_post:
            result = client._call_openai_compatible("openai", "sys", "prompt")
        self.assertEqual(result, {"hints": [], "options": []})
        self.assertEqual(mock_post.call_count, 1)
        self.assertTrue(client._is_combo_failed("openai", "gpt-4o", "k1"))


class TestAnthropicVariantBudget(unittest.TestCase):
    def test_thinking_budget_raises_max_tokens_when_needed(self):
        """Default max_tokens=1024 must not silently drop a valid budget."""
        client = AIClient({
            "api_keys": {"anthropic": "k"},
            "models": {"anthropic": "claude-x"},
            "model_variants": {"anthropic|claude-x": {"thinking_budget": 2048}},
        })
        data = {"max_tokens": 1024}
        client._apply_variant_anthropic(data, "anthropic", "claude-x")
        self.assertEqual(data["thinking"], {"type": "enabled", "budget_tokens": 2048})
        self.assertGreater(data["max_tokens"], 2048)

    def test_oversized_budget_still_skipped(self):
        client = AIClient({
            "api_keys": {"anthropic": "k"},
            "models": {"anthropic": "claude-x"},
            "model_variants": {"anthropic|claude-x": {"thinking_budget": 100000}},
        })
        data = {"max_tokens": 1024}
        client._apply_variant_anthropic(data, "anthropic", "claude-x")
        self.assertNotIn("thinking", data)


class TestGlobalModelPriorityMatrix(unittest.TestCase):
    def test_disabled_global_model_priority_rows_are_skipped_and_fallback_works(self):
        """Rows listed as disabled, in pair or string form, are skipped."""
        config = {
            "ai_provider": "openai",
            "api_keys": {"openai": "sk-o", "groq": "sk-g"},
            "models": {"openai": "gpt-4o", "groq": "llama-3.3-70b-versatile"},
            "use_global_model_priority": True,
            "global_model_priority": [
                ["openai", "disabled-pair-model"],
                ["groq", "disabled-str-model"],
                ["openai", "down-primary-model"],
                ["groq", "healthy-fallback-model"],
            ],
            "disabled_global_model_priority": [
                ["openai", "disabled-pair-model"],
                "groq:disabled-str-model",
            ],
        }
        client = AIClient(config)
        attempted = []

        def fake_call_provider(provider, system_prompt, user_prompt, override_model=None, **kwargs):
            attempted.append((provider, override_model))
            if (provider, override_model) == ("openai", "down-primary-model"):
                return {"hints": [], "options": []}
            if (provider, override_model) == ("groq", "healthy-fallback-model"):
                return {"hints": ["H1"], "options": ["A", "B", "C", "D"], "model": override_model}
            return {"hints": [], "options": []}

        with patch.object(client, "_call_provider", side_effect=fake_call_provider):
            result = client.generate_options("What is the symbol of carbon?", "C")

        self.assertEqual(
            attempted,
            [("openai", "down-primary-model"), ("groq", "healthy-fallback-model")],
        )
        self.assertEqual(result.get("hints"), ["H1"])
        self.assertEqual(result.get("options"), ["A", "B", "C", "D"])


if __name__ == "__main__":
    unittest.main()
