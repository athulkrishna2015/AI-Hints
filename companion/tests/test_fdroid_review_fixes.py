"""Regression tests for F-Droid MR !65281 review fixes."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

COMPANION_ROOT = Path(__file__).resolve().parents[1]
GENERATED_PY = COMPANION_ROOT / "build" / "generated" / "aihints" / "python"
APP_PY = COMPANION_ROOT / "app" / "src" / "main" / "python"

for p in (GENERATED_PY, APP_PY):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

from ai_hints_core import ai_client  # noqa: E402


class TestFDroidReviewFixes(unittest.TestCase):
    def tearDown(self):
        ai_client.set_network_checker(None)

    def test_platform_network_checker_avoids_google_probe(self):
        calls = []
        ai_client.set_network_checker(lambda: (calls.append(1) or True))
        with mock.patch("urllib.request.urlopen") as mock_open:
            client = ai_client.AIClient({"ai_provider": "openai"})
            self.assertTrue(client.is_network_available())
            mock_open.assert_not_called()
        self.assertGreaterEqual(len(calls), 1)

    def test_platform_network_checker_reports_offline(self):
        ai_client.set_network_checker(lambda: False)
        with mock.patch("urllib.request.urlopen") as mock_open:
            client = ai_client.AIClient({"ai_provider": "openai"})
            self.assertFalse(client.is_network_available())
            mock_open.assert_not_called()

    def test_cooldown_summary_explains_401_pause_and_recovery(self):
        client = ai_client.AIClient(
            {
                "ai_provider": "local",
                "custom_providers": {
                    "local": {
                        "url": "http://127.0.0.1:11434/v1",
                        "model": "test-model",
                        "api_key": "k",
                    }
                },
            }
        )
        key = ("local", "test-model", "k")
        try:
            client._mark_combo_failed("local", "test-model", "k", delay_seconds=600, reason="HTTP 401")
            msg = client._cooldown_summary("local")
            self.assertIsNotNone(msg)
            self.assertIn("HTTP 401", msg)
            self.assertIn("Test provider", msg)
        finally:
            with ai_client._blacklist_lock:
                ai_client.FAILED_COMBOS_CACHE.pop(key, None)
                ai_client.FAILED_COMBOS_REASON.pop(key, None)
                ai_client.RATE_LIMIT_STREAK.pop(key, None)


if __name__ == "__main__":
    unittest.main()
