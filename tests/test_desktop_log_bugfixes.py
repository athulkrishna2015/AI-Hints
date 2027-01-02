import io
import json
import os
import sys
import time
import types
import unittest
import urllib.error
from unittest.mock import MagicMock, patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _ensure_anki_mocks():
    """Minimal Anki/Qt mocks so addon modules import cleanly outside Anki."""
    if "anki" not in sys.modules:
        anki_mod = types.ModuleType("anki")
        anki_errors = types.ModuleType("anki.errors")

        class NotFoundError(Exception):
            pass

        anki_errors.NotFoundError = NotFoundError
        anki_mod.errors = anki_errors
        sys.modules["anki"] = anki_mod
        sys.modules["anki.errors"] = anki_errors

    if "aqt" not in sys.modules:
        aqt_mod = types.ModuleType("aqt")
        aqt_qt = MagicMock()
        aqt_utils = types.ModuleType("aqt.utils")
        aqt_gh = types.ModuleType("aqt.gui_hooks")
        aqt_mw = MagicMock()
        aqt_mw.addonManager.getConfig.return_value = {}
        aqt_mod.mw = aqt_mw
        aqt_mod.gui_hooks = aqt_gh
        aqt_mod.qt = aqt_qt
        aqt_mod.utils = aqt_utils

        aqt_qt.QTimer.singleShot = staticmethod(lambda _ms, fn: None)
        aqt_utils.tooltip = MagicMock()
        aqt_utils.showInfo = MagicMock()
        aqt_utils.showWarning = MagicMock()
        aqt_utils.showCritical = MagicMock()
        aqt_utils.askUser = MagicMock(return_value=False)
        def _gh_getattr(name):
            lst = []
            setattr(aqt_gh, name, lst)
            return lst

        aqt_gh.__getattr__ = _gh_getattr
        sys.modules["aqt"] = aqt_mod
        sys.modules["aqt.qt"] = aqt_qt
        sys.modules["aqt.utils"] = aqt_utils
        sys.modules["aqt.gui_hooks"] = aqt_gh


_ensure_anki_mocks()

from addon.ai_client import (  # noqa: E402
    AIClient,
    FAILED_COMBOS_CACHE,
    FAILED_COMBOS_REASON,
    PROVIDER_ZERO_QUOTA_UNTIL,
    RATE_LIMIT_STREAK,
    _LingerPool,
)


def _zero_quota_http_error():
    body = {
        "error": {
            "code": 429,
            "message": "Quota exceeded",
            "details": [{
                "@type": "type.googleapis.com/google.rpc.ErrorInfo",
                "reason": "RATE_LIMIT_EXCEEDED",
                "domain": "googleapis.com",
                "metadata": {
                    "quota_limit": "ApiRequestsPerMinutePerProjectPerRegion",
                    "quota_limit_value": "0",
                },
            }],
        }
    }
    return urllib.error.HTTPError(
        "https://generativelanguage.googleapis.com/v1beta/interactions",
        429,
        "Too Many Requests",
        {},
        io.BytesIO(json.dumps(body).encode("utf-8")),
    )


class TestAiClientLogBugfixes(unittest.TestCase):
    def setUp(self):
        PROVIDER_ZERO_QUOTA_UNTIL.clear()
        FAILED_COMBOS_CACHE.clear()
        FAILED_COMBOS_REASON.clear()
        RATE_LIMIT_STREAK.clear()

    def tearDown(self):
        PROVIDER_ZERO_QUOTA_UNTIL.clear()
        FAILED_COMBOS_CACHE.clear()
        FAILED_COMBOS_REASON.clear()
        RATE_LIMIT_STREAK.clear()

    def test_gemini_zero_quota_parks_and_stops_key_rotation(self):
        """Once a Gemini key triggers zero-quota parking, stop rotating remaining keys."""
        cfg = {
            "ai_provider": "gemini",
            "api_keys": {"gemini": "key-1, key-2, key-3, key-4"},
            "model": "gemini-3.6-flash",
            "model_fallbacks": {"gemini": ["gemini-3.5-flash"]},
        }
        client = AIClient(cfg)
        attempted_keys = []

        def _fake_post(url, data, headers, label):
            attempted_keys.append(headers["x-goog-api-key"])
            raise _zero_quota_http_error()

        with patch.object(client, "_timed_post", side_effect=_fake_post), \
             patch.object(client, "_save_blacklist"):
            res = client._call_gemini("sys", "user")

        self.assertEqual(res, {"hints": [], "options": []})
        self.assertEqual(attempted_keys, ["key-1"])
        self.assertGreater(PROVIDER_ZERO_QUOTA_UNTIL.get("gemini", 0), time.time())

    def test_linger_pool_skips_zero_quota_parked_provider(self):
        """Background linger threads must not fire requests to a zero-quota parked provider."""
        PROVIDER_ZERO_QUOTA_UNTIL["gemini"] = time.time() + 1800
        pool = _LingerPool({"api_keys": {"gemini": "key-1"}}, 60, "sys", "user")
        called = []
        with patch.object(AIClient, "_call_provider", side_effect=lambda *a, **kw: called.append(a)):
            pool.spawn(0, "gemini", "gemini-3.6-flash")
            for t in pool._threads:
                t.join(timeout=5)
        self.assertEqual(called, [])

    def test_parked_primary_provider_logged_at_debug_not_warning(self):
        PROVIDER_ZERO_QUOTA_UNTIL["gemini"] = time.time() + 1800
        cfg = {
            "ai_provider": "gemini",
            "api_keys": {"gemini": "k1", "openai": "k2"},
            "provider_priority": ["gemini", "openai"],
        }
        client = AIClient(cfg)
        with patch("addon.ai_client.logger") as mock_logger:
            cands = client._candidate_providers("gemini")
        self.assertEqual(cands, ["openai"])
        mock_logger.warning.assert_not_called()

    def test_openrouter_defaults_max_tokens_unless_overridden(self):
        """OpenRouter requests default max_tokens=4096 to avoid HTTP 402 reservation errors."""
        captured = []

        def _fake_post(url, data, headers, label):
            captured.append(dict(data))
            return {
                "choices": [{
                    "message": {
                        "content": json.dumps({"hints": ["h1"], "options": ["a", "b"], "correct_answer": "a"})
                    }
                }]
            }

        cfg = {
            "ai_provider": "openrouter",
            "api_keys": {"openrouter": "or-key"},
            "models": {"openrouter": "deepseek/deepseek-chat"},
        }
        client = AIClient(cfg)
        with patch.object(client, "_timed_post", side_effect=_fake_post):
            res = client._call_openai_compatible("openrouter", "sys", "user", override_model="deepseek/deepseek-chat")
        self.assertTrue(res.get("hints"))
        self.assertEqual(captured[0].get("max_tokens"), 4096)

        # Variant override still wins
        captured.clear()
        client2 = AIClient(cfg)
        client2._request_variant = {"max_tokens": 2048}
        with patch.object(client2, "_timed_post", side_effect=_fake_post):
            client2._call_openai_compatible("openrouter", "sys", "user", override_model="deepseek/deepseek-chat")
        self.assertEqual(captured[0].get("max_tokens"), 2048)

    def test_mark_combo_failed_invalidates_models_cache(self):
        """Batch workers must see empty _provider_models immediately after blacklisting."""
        cfg = {
            "api_keys": {"mistral": "m-key"},
            "models": {"mistral": "mistral-small-latest"},
        }
        client = AIClient(cfg)
        first = client._provider_models("mistral")
        self.assertEqual(first, ["mistral-small-latest"])

        with patch.object(client, "_save_blacklist"):
            client._mark_combo_failed("mistral", "mistral-small-latest", "m-key", delay_seconds=600)

        second = client._provider_models("mistral")
        self.assertEqual(second, [])


class TestReviewerHooksLogBugfixes(unittest.TestCase):
    def test_trigger_frontend_setup_parses_nbsp_and_br_in_hint_json(self):
        """_trigger_frontend_setup must parse Anki-edited HTML entities/tags inside hint JSON."""
        from addon import reviewer_hooks as rh

        card = MagicMock()
        card.id = 1798119994839
        card.ord = 0
        card.nid = 1798119994830
        note = MagicMock()
        note.id = 1798119994830
        note.mod = 12345
        note.fields = [
            'Front text',
            '<div class="ai-hints-json">{&nbsp;<br>"c1": {"hints": ["H1"], "options": ["A", "B"]}}</div>',
        ]
        card.note.return_value = note

        eval_calls = []
        web = MagicMock()
        with patch.object(rh, "_get_config", return_value={}), \
             patch.object(rh, "_cached_hints_for_card", return_value=None), \
             patch.object(rh, "_safe_web_eval", side_effect=lambda w, js: eval_calls.append(js)), \
             patch.object(rh, "mw") as mock_mw:
            mock_mw.reviewer.state = "question"
            mock_mw.reviewer.web = web
            rh._trigger_frontend_setup(card)

        self.assertTrue(eval_calls)
        self.assertIn('"H1"', eval_calls[-1])

    def test_on_undo_clears_generating_card_ids(self):
        """Undo must clear _generating_card_ids so cards cannot wedge and block pre-gen."""
        from addon import reviewer_hooks as rh
        import aqt

        rh._hooks_registered = False
        aqt.gui_hooks.state_did_undo.clear()
        rh.init_hooks()
        self.assertTrue(aqt.gui_hooks.state_did_undo)
        on_undo = aqt.gui_hooks.state_did_undo[-1]

        rh._generating_card_ids.add(1798815337987)
        rh._generation_tokens[1798815337987] = 37
        with patch.object(rh, "_trigger_frontend_setup"), \
             patch.object(rh, "_set_frontend_generating"):
            on_undo(None)

        self.assertNotIn(1798815337987, rh._generating_card_ids)
        self.assertNotIn(1798815337987, rh._generation_tokens)


if __name__ == "__main__":
    unittest.main()
