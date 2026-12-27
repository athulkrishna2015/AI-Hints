"""Regression tests: mobile script sync failure reporting.

sync_mobile_script() used to return bare False with no logging when the
collection was closed (e.g. Install clicked while the Remove-triggered
AnkiWeb sync had mw.col closed), surfacing only a generic
"Failed to sync script file to media folder." dialog. It must now return a
human-readable reason string for every failure path and None on success.
"""
import sys
import os
import unittest
from unittest.mock import MagicMock, patch

sys.dont_write_bytecode = True
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)


def _load_sync_fn():
    """Import addon.mobile_sync with aqt mocked out."""
    mock_aqt = types.ModuleType("aqt")
    mock_mw = MagicMock()
    mock_aqt.mw = mock_mw
    saved_aqt = sys.modules.get("aqt")
    saved_mw_pkg = sys.modules.get("aqt.mw") if "aqt.mw" in sys.modules else None
    sys.modules["aqt"] = mock_aqt
    # addon package stub so relative imports resolve without executing __init__
    pkg = types.ModuleType("addon")
    pkg.__path__ = [os.path.join(PROJECT_ROOT, "addon")]
    pkg.__package__ = "addon"
    saved_addon = sys.modules.get("addon")
    sys.modules["addon"] = pkg
    try:
        import importlib
        mod = importlib.import_module("addon.mobile_sync")
        return mod, mod.sync_mobile_script, mock_mw
    finally:
        if saved_aqt is not None:
            sys.modules["aqt"] = saved_aqt
        else:
            sys.modules.pop("aqt", None)
        if saved_addon is not None:
            sys.modules["addon"] = saved_addon
        else:
            sys.modules.pop("addon", None)
        sys.modules.pop("addon.mobile_sync", None)
        sys.modules.pop("addon.config_ui", None)
        sys.modules.pop("addon.logger", None)


import types


class SyncMobileScriptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod, _sync, cls.mock_mw = _load_sync_fn()
        cls.sync = staticmethod(cls.mod.sync_mobile_script)

    def _col(self, tmp_media_dir):
        col = MagicMock()
        col.media.dir.return_value = tmp_media_dir

        def fake_write_data(name, data):
            # Anki's media.write_data(desired_fname, data: bytes) expects raw
            # bytes, not a file-like object; mirror that contract here so a
            # regression back to io.BytesIO fails loudly.
            assert isinstance(data, (bytes, bytearray)), (
                f"write_data expects bytes, got {type(data).__name__}"
            )
            with open(os.path.join(tmp_media_dir, name), "wb") as f:
                f.write(data)

        col.media.write_data.side_effect = fake_write_data
        return col

    def test_no_collection_returns_reason_not_false(self):
        self.mock_mw.col = None
        result = self.sync()
        self.assertIsInstance(result, str)
        self.assertTrue(len(result) > 0)
        self.assertIn("collection", result.lower())

    def test_success_returns_none(self, ):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            self.mock_mw.col = self._col(d)
            result = self.sync()
            self.assertIsNone(result)
            dest = os.path.join(d, "_ai_hints_template.js")
            self.assertTrue(os.path.exists(dest))
            src = os.path.join(PROJECT_ROOT, "addon", "web", "template.js")
            with open(src, "r", encoding="utf-8") as f:
                self.assertEqual(open(dest, "r", encoding="utf-8").read(), f.read())

    def test_exception_returns_error_string(self):
        col = MagicMock()
        col.media.dir.side_effect = RuntimeError("disk on fire")
        self.mock_mw.col = col
        result = self.sync()
        self.assertIsInstance(result, str)
        self.assertIn("disk on fire", result)

    def test_missing_source_returns_reason(self):
        self.mock_mw.col = MagicMock()
        with patch.object(self.mod.os.path, "exists", side_effect=[False]):
            result = self.sync()
        self.assertIsInstance(result, str)
        self.assertIn("not found", result.lower())

    def test_overwrites_stale_existing_script_even_if_write_data_deduplicates(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            dest = os.path.join(d, "_ai_hints_template.js")
            with open(dest, "w", encoding="utf-8") as f:
                f.write("// stale older template.js")

            col = MagicMock()
            col.media.dir.return_value = d
            trashed = []

            def fake_trash(names):
                trashed.extend(names)
                for n in names:
                    p_old = os.path.join(d, n)
                    if os.path.exists(p_old):
                        os.remove(p_old)

            def fake_dedup_write_data(name, data):
                target = name
                if os.path.exists(os.path.join(d, target)):
                    target = "_ai_hints_template-dedup.js"
                with open(os.path.join(d, target), "wb") as f:
                    f.write(data)
                return target

            col.media.trash_files.side_effect = fake_trash
            col.media.write_data.side_effect = fake_dedup_write_data
            self.mock_mw.col = col

            result = self.sync()
            self.assertIsNone(result)
            self.assertEqual(trashed, ["_ai_hints_template.js"])
            src_path = os.path.join(PROJECT_ROOT, "addon", "web", "template.js")
            with open(src_path, "r", encoding="utf-8") as f:
                expected = f.read()
            self.assertEqual(open(dest, "r", encoding="utf-8").read(), expected)
            self.assertFalse(os.path.exists(os.path.join(d, "_ai_hints_template-dedup.js")))


class InsertTemplateBlockPlacementTests(unittest.TestCase):
    """Regression tests: back-side block placement.

    The AI-HINTS block used to be appended at the very end of every non-cloze
    back template, so on AnkiDroid hints/options rendered AFTER all of the
    back-side content. It must be anchored between the front and back
    sections: right after <hr id=answer>, or after {{FrontSide}} when no
    divider exists. Cloze tldraw/cloze anchoring keeps priority on cloze
    templates, and front sides stay appended at the end.
    """

    @classmethod
    def setUpClass(cls):
        cls.mod = _load_sync_fn()[0]
        cls.insert = staticmethod(cls.mod._insert_template_block)

    BLOCK = "<!-- AI-HINTS-BEGIN -->X<!-- AI-HINTS-END -->"

    def test_back_side_after_answer_hr(self):
        tpl = "{{FrontSide}}\n<hr id=answer>\n{{Back}}"
        out = self.insert(tpl, self.BLOCK)
        before, after = out.split(self.BLOCK)
        self.assertIn("<hr id=answer>", before)
        self.assertIn("{{Back}}", after)
        self.assertNotIn("{{Back}}", before)

    def test_back_side_after_frontside_when_no_hr(self):
        tpl = "{{FrontSide}}\n{{Back}}"
        out = self.insert(tpl, self.BLOCK)
        before, after = out.split(self.BLOCK)
        self.assertIn("{{FrontSide}}", before)
        self.assertIn("{{Back}}", after)

    def test_cloze_tldraw_anchor_still_wins(self):
        tpl = (
            '{{cloze:Text}}<ae-tldraw></ae-tldraw>'
            '<script src="tldraw.js"></script><hr id=answer>{{Back}}'
        )
        out = self.insert(tpl, self.BLOCK, is_cloze=True)
        before, after = out.split(self.BLOCK)
        self.assertIn("tldraw.js", before)
        self.assertIn("<hr id=answer>", after)

    def test_front_side_still_appended_at_end(self):
        tpl = "{{Question}}<br>{{Extra}}"
        out = self.insert(tpl, self.BLOCK, is_front=True)
        self.assertTrue(out.endswith(self.BLOCK))

    def test_no_anchors_falls_back_to_append(self):
        tpl = "<div>plain template</div>"
        out = self.insert(tpl, self.BLOCK)
        self.assertTrue(out.endswith(self.BLOCK))


class AutoUpdateCheckpointTests(unittest.TestCase):
    """auto_update_mobile_setup runs on every config save; it must only
    create an undo checkpoint (and save models) when a template actually
    changes, not on every routine save."""

    @classmethod
    def setUpClass(cls):
        cls.mod, _sync, cls.mock_mw = _load_sync_fn()

    def test_checkpoint_only_when_template_changes(self):
        old_block = "<!-- AI-HINTS-BEGIN -->OLD<!-- AI-HINTS-END -->"
        model = {
            "flds": [{"name": "Front"}],
            "type": 0,
            "tmpls": [{
                "qfmt": "{{Front}}<br>" + old_block,
                "afmt": "{{FrontSide}}<hr id=answer>{{Back}}" + old_block,
            }],
        }
        mw = self.mock_mw
        mw.addonManager.getConfig.return_value = {"mobile_setup_completed": True}
        mw.col = MagicMock()
        mw.col.models.all.return_value = [model]
        mw.checkpoint.reset_mock()
        mw.col.models.save.reset_mock()

        self.mod.auto_update_mobile_setup()
        self.assertEqual(mw.checkpoint.call_count, 1)
        self.assertEqual(mw.col.models.save.call_count, 1)
        self.assertNotIn("OLD", model["tmpls"][0]["qfmt"])

        # Second run with already-current templates: no checkpoint, no save.
        mw.checkpoint.reset_mock()
        mw.col.models.save.reset_mock()
        self.mod.auto_update_mobile_setup()
        self.assertEqual(mw.checkpoint.call_count, 0)
        self.assertEqual(mw.col.models.save.call_count, 0)


class InstallIdempotenceTests(unittest.TestCase):
    """Re-running install/auto-update must not grow or duplicate blocks."""

    @classmethod
    def setUpClass(cls):
        cls.mod = _load_sync_fn()[0]

    def _install(self, tpl, field, cloze, front):
        import re
        clean = re.sub(r"<!-- AI-HINTS-BEGIN -->.*?<!-- AI-HINTS-END -->",
                       "", tpl, flags=re.DOTALL)
        block = self.mod._get_full_template_block(
            field, clean, "window.aiHintsMobileConfig = {};",
            is_cloze=cloze, is_front=front)
        return self.mod._insert_template_block(
            clean, block, is_cloze=cloze, is_front=front)

    def test_reinstall_is_stable_across_template_shapes(self):
        cases = [
            ("{{FrontSide}}<hr id=answer>{{Back}}", "Front", False, False),
            ("{{Front}} {{Back}}", "Front", False, True),
            ("{{cloze:Text}}", "Text", True, True),
            ("{{cloze:Text}}<hr id=answer>{{Back}}", "Text", True, False),
            ("", "Front", False, True),
        ]
        for tpl, field, cloze, front in cases:
            once = self._install(tpl, field, cloze, front)
            twice = self._install(once, field, cloze, front)
            self.assertEqual(once, twice, tpl)
            self.assertEqual(twice.count("AI-HINTS-BEGIN"), 1, tpl)


if __name__ == "__main__":
    unittest.main(verbosity=2)
