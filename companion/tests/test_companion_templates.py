import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PY_ROOT = REPO_ROOT / "app" / "src" / "main" / "python"
GEN_CORE_PARENT = REPO_ROOT / "build" / "generated" / "aihints" / "python"

for p in (str(PY_ROOT), str(GEN_CORE_PARENT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from aihints_android import templates


class TestCompanionTemplates(unittest.TestCase):
    def _basic_model(self):
        return {
            "id": 1,
            "name": "Basic",
            "type": 0,
            "flds": [{"name": "Front"}, {"name": "Back"}],
            "tmpls": [
                {
                    "ord": 0,
                    "name": "Card 1",
                    "qfmt": "{{Front}}",
                    "afmt": "{{FrontSide}}<hr id=answer>{{Back}}",
                }
            ],
        }

    def test_build_block_includes_bridge_renderer_and_offline_fallback(self):
        block = templates.build_block(
            "Front",
            "{{Front}}",
            {"mobile_show_extra_buttons": False},
            is_cloze=False,
            is_front=True,
            port=8766,
        )
        bridge = templates.bridge_tag(8766)
        renderer = templates.renderer_tag(8766)
        fallback = templates.fallback_renderer_tag()

        self.assertIn(bridge, block)
        self.assertIn(renderer, block)
        self.assertIn(fallback, block)
        self.assertIn("_ai_hints_template.js", fallback)
        self.assertLess(block.index(bridge), block.index(renderer))
        self.assertLess(block.index(renderer), block.index(fallback))

    def test_install_model_reports_bridge_and_offline_fallback_and_is_idempotent(self):
        model = self._basic_model()
        changed_first = templates.install_model(model, {}, port=8766)
        self.assertTrue(changed_first)

        states = templates.block_state(model, port=8766)
        self.assertEqual(len(states), 2)
        for st in states:
            self.assertTrue(st["installed"])
            self.assertTrue(st["bridge"])
            self.assertTrue(st["offline_fallback"])

        # Re-installing should be a no-op
        changed_second = templates.install_model(model, {}, port=8766)
        self.assertFalse(changed_second)

    def test_install_model_upgrades_legacy_companion_template_missing_fallback(self):
        model = self._basic_model()
        legacy_block = (
            "<!-- AI-HINTS-BEGIN -->\n"
            f"{templates.bridge_tag(8766)}\n"
            f"{templates.renderer_tag(8766)}\n"
            "<!-- AI-HINTS-END -->"
        )
        model["tmpls"][0]["qfmt"] = "{{Front}}\n\n" + legacy_block
        model["tmpls"][0]["afmt"] = "{{FrontSide}}<hr id=answer>\n\n" + legacy_block + "\n\n{{Back}}"

        before = templates.block_state(model, port=8766)
        self.assertTrue(all(st["bridge"] and not st["offline_fallback"] for st in before))

        changed = templates.install_model(model, {}, port=8766)
        self.assertTrue(changed)
        after = templates.block_state(model, port=8766)
        self.assertTrue(all(st["bridge"] and st["offline_fallback"] for st in after))

    def test_bridge_tag_carries_secret_and_old_template_needs_migration(self):
        secret = "0123456789abcdef" * 4
        self.assertIn(f"/bridge.js?t={secret}", templates.bridge_tag(8766, secret))
        self.assertNotIn("?t=", templates.bridge_tag(8766))

        model = self._basic_model()
        templates.install_model(model, {}, port=8766)  # pre-secret template
        states = templates.block_state(model, port=8766, secret=secret)
        self.assertTrue(all(st["installed"] and not st["bridge"] for st in states))

        changed = templates.install_model(model, {}, port=8766, secret=secret)
        self.assertTrue(changed)
        states = templates.block_state(model, port=8766, secret=secret)
        self.assertTrue(all(st["bridge"] for st in states))
        self.assertFalse(templates.install_model(model, {}, port=8766, secret=secret))


if __name__ == "__main__":
    unittest.main()
