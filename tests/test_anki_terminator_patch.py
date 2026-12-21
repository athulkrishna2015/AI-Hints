import unittest
import sys
import os

sys.dont_write_bytecode = True
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from addon.patches.anki_terminator_patch import (
    clean_ai_hints_from_text,
    CleanNoteProxy,
    CleanCardProxy,
)

class FakeNote(dict):
    def __init__(self, fields, fields_list=None):
        super().__init__(fields)
        self._fields_list = fields_list or list(fields.values())

    @property
    def fields(self):
        return self._fields_list

    def some_method(self):
        return "original_method_value"

class FakeCard:
    def __init__(self, note):
        self._note = note
        self.id = 12345

    def note(self):
        return self._note

    def other_card_method(self):
        return "card_method_value"

class TestAnkiTerminatorPatch(unittest.TestCase):

    def test_clean_ai_hints_from_text(self):
        # 1. Plain text should remain untouched
        self.assertEqual(clean_ai_hints_from_text("Simple text value"), "Simple text value")

        # 2. Text with only hidden JSON should be completely cleared
        hidden_json = '<div class="ai-hints-json" style="display:none">{"hints": ["h1"], "options": ["o1"]}</div>'
        self.assertEqual(clean_ai_hints_from_text(hidden_json), "")

        # 3. Tag-stripped JSON block (e.g. from sfld) should be completely cleared
        stripped_json = '1 9 {\n  "c1": {\n    "hints": [\n      "Consider hierarchical logic."\n    ],\n    "options": [\n      "option1",\n      "option2"\n    ]\n  }\n}'
        self.assertEqual(clean_ai_hints_from_text(stripped_json), "1 9")

        # 4. Another tag-stripped JSON block with multiple clozes
        stripped_multi = 'what is carbon {\n  "c1": {\n    "hints": ["H1"],\n    "options": ["O1"]\n  },\n  "c2": {\n    "hints": ["H2"],\n    "options": ["O2"]\n  }\n}'
        self.assertEqual(clean_ai_hints_from_text(stripped_multi), "what is carbon")

        # 5. Text with both hidden JSON and visible container should be completely cleared
        mixed = (
            'Some start text\n'
            '<div class="ai-hints-json" style="display:none">{"hints": ["h1"], "options": ["o1"]}</div>\n'
            '<div class="ai-hints-container">\n'
            '<b>AI Hints:</b><ul><li>Hint 1</li></ul>\n'
            '</div>\n'
            'Some end text'
        )
        cleaned = clean_ai_hints_from_text(mixed)
        self.assertIn("Some start text", cleaned)
        self.assertIn("Some end text", cleaned)
        self.assertNotIn("ai-hints-json", cleaned)
        self.assertNotIn("ai-hints-container", cleaned)
        self.assertNotIn("Hint 1", cleaned)

        # 6. Cloze note text should not have its clozes stripped, but should have the JSON block stripped if present
        cloze_with_json = '{{c1::കരിം}} + {{c1::പുലി}} എന്ന് ചേർത്തെഴുതുമ്പോൾ ലഭിക്കുന്ന പദമാണ് കരിമ്പുലി {\n  "c1": {\n    "hints": [\n      "Consider hierarchical logic."\n    ],\n    "options": [\n      "option1",\n      "option2"\n    ]\n  }\n}'
        self.assertEqual(clean_ai_hints_from_text(cloze_with_json), '{{c1::കരിം}} + {{c1::പുലി}} എന്ന് ചേർത്തെഴുതുമ്പോൾ ലഭിക്കുന്ന പദമാണ് കരിമ്പുലി')

        # 7. Cloze note text without JSON should remain fully untouched
        cloze_only = '{{c1::കരിം}} + {{c1::പുലി}} എന്ന് ചേർത്തെഴുതുമ്പോൾ ലഭിക്കുന്ന പദമാണ് കരിമ്പുലി'
        self.assertEqual(clean_ai_hints_from_text(cloze_only), cloze_only)

    def test_clean_container_wrapped_block_no_leaked_close(self):
        # Container wrapping the json div: balanced matching must consume
        # both close tags, not leak the outer </div>.
        wrapped = (
            'Q<div class="ai-hints-container">'
            '<div class="ai-hints-json" style="display:none">'
            '{"hints": ["h1"], "options": ["A"]}</div></div>tail'
        )
        self.assertEqual(clean_ai_hints_from_text(wrapped), "Qtail")

        # Literal nested divs inside the block content.
        nested = (
            'Q<div class="ai-hints-container"><div>hint <div>deep</div></div></div>tail'
        )
        self.assertEqual(clean_ai_hints_from_text(nested), "Qtail")

        # Unbalanced markup: the block stripper bails (no swallowed text),
        # then the raw-payload scan still removes the JSON payload itself.
        unbalanced = 'Q<div class="ai-hints-json">{"hints": []}tail'
        out = clean_ai_hints_from_text(unbalanced)
        self.assertNotIn('{"hints": []}', out)
        self.assertIn("tail", out)

    def test_clean_cloze_containing_json_text_preserved(self):
        # User content: a cloze whose answer is literally JSON-looking text
        # must not be eaten by the tag-stripped payload scan.
        cloze_json = 'Answer is {{c1::{"hints": ["x"]}}} today'
        self.assertEqual(clean_ai_hints_from_text(cloze_json), cloze_json)

        # A real stripped payload AFTER a cloze still strips.
        mixed = (
            '{{c1::word}} definition {\n  "c1": {\n'
            '    "hints": ["H"], "options": ["O"]\n  }\n}'
        )
        self.assertEqual(clean_ai_hints_from_text(mixed), "{{c1::word}} definition")

    def test_clean_skipped_only_payloads(self):
        # Minimal skipped block (no hints/options keys): tag-stripped form
        # as shown in the browser Sort Field column must be hidden too.
        skipped = r'\(3 \times 13 = {{c1::39}}\) { "c1": { "_skipped": true } }'
        self.assertEqual(clean_ai_hints_from_text(skipped), r'\(3 \times 13 = {{c1::39}}\)')

        # Pretty-printed minimal skipped block.
        pretty = 'What is 3x13? {\n  "c1": {\n    "_skipped": true\n  }\n}'
        self.assertEqual(clean_ai_hints_from_text(pretty), "What is 3x13?")

        # Top-level skipped marker only.
        self.assertEqual(clean_ai_hints_from_text('note {"_skipped": true}'), "note")

        # Div-wrapped minimal skipped block (raw field content).
        wrapped = 'Q<div class="ai-hints-json" style="display:none">{"c1": {"_skipped": true}}</div>'
        self.assertEqual(clean_ai_hints_from_text(wrapped), "Q")

        # A cloze whose answer is literally a skipped-marker JSON stays intact.
        cloze_skipped = 'Answer is {{c1::{"_skipped": true}}} today'
        self.assertEqual(clean_ai_hints_from_text(cloze_skipped), cloze_skipped)

        # Plain prose merely mentioning the word is untouched (not JSON).
        prose = "the _skipped flag marks this card"
        self.assertEqual(clean_ai_hints_from_text(prose), prose)

    def test_browser_did_fetch_row_registration_with_non_iterable_anki_hooks(self):
        # Anki's generated Hook objects are not iterable. A membership check
        # against card_will_show previously raised TypeError and prevented the
        # browser row cleaner later in setup from being registered.
        import json
        from types import SimpleNamespace
        from unittest.mock import patch
        from addon.patches import anki_terminator_patch as patch_module

        class FakeAnkiHook:
            def __init__(self):
                self._hooks = []

            def append(self, callback):
                self._hooks.append(callback)

            def remove(self, callback):
                if callback in self._hooks:
                    self._hooks.remove(callback)

            def count(self):
                return len(self._hooks)

            def __call__(self, *args):
                for callback in list(self._hooks):
                    callback(*args)

        hooks = SimpleNamespace(
            card_will_show=FakeAnkiHook(),
            browser_did_fetch_row=FakeAnkiHook(),
        )
        with patch.dict("sys.modules", {"aqt": SimpleNamespace(gui_hooks=hooks)}):
            patch_module.setup_anki_terminator_patch()
            patch_module.setup_anki_terminator_patch()

        self.assertEqual(hooks.browser_did_fetch_row.count(), 1)
        self.assertEqual(hooks.card_will_show.count(), 0)

        payload = {
            "c1": {
                "hints": ["Supreme law of India", "Drafted by the Constituent Assembly"],
                "options": ["Indian Constitution", "Government of India Act", "Charter Act"],
                "correct_answer": "Indian Constitution",
                "_provider": "gemini",
                "_model": "gemini-2.5-flash",
                "_generated_at": "2026-12-20 10:15:00",
                "_generation_type": "batch",
                "_src": "Indian Constitution",
            },
            "c2": {
                "hints": ["Celebrated as Constitution Day", "Two months before Republic Day"],
                "options": ["26 November 1949", "26 January 1950", "15 August 1947"],
                "correct_answer": "26 November 1949",
                "_provider": "cerebras",
                "_model": "zai-glm-4.7",
                "_generated_at": "2026-12-20 10:16:00",
                "_generation_type": "manual",
                "_src": "26 November 1949",
            },
        }
        base_card_text = "The {{c1::Indian Constitution}} was adopted on {{c2::26 November 1949}}"
        row = SimpleNamespace(cells=[
            SimpleNamespace(text=f"{base_card_text} {json.dumps(payload, indent=2)}"),
            SimpleNamespace(text=r'\\(3 \\times 13 = [...]\\) { "c1": { "_skipped": true } }'),
            SimpleNamespace(text="Kerala PSC::Polity"),
        ])
        hooks.browser_did_fetch_row(12345, False, row, ("noteFld", "question", "deck"))

        self.assertEqual(row.cells[0].text, base_card_text)
        self.assertEqual(row.cells[1].text, r'\\(3 \\times 13 = [...]\\)')
        self.assertEqual(row.cells[2].text, "Kerala PSC::Polity")

    def test_clean_note_proxy_getitem(self):
        note = FakeNote({
            "Front": "What is alpha?<br><div class=\"ai-hints-json\" style=\"display:none\">payload</div>",
            "Back": "Alpha"
        })
        proxy = CleanNoteProxy(note)

        # Accessing Front should be cleaned
        self.assertEqual(proxy["Front"], "What is alpha?")
        # Accessing Back should be unchanged
        self.assertEqual(proxy["Back"], "Alpha")

    def test_clean_note_proxy_methods(self):
        note = FakeNote({
            "Front": "Front <div class=\"ai-hints-json\">payload</div>",
            "Back": "Back"
        })
        proxy = CleanNoteProxy(note)

        # Test keys()
        self.assertEqual(list(proxy.keys()), ["Front", "Back"])

        # Test values()
        self.assertEqual(proxy.values(), ["Front", "Back"])

        # Test items()
        self.assertEqual(proxy.items(), [("Front", "Front"), ("Back", "Back")])

        # Test get()
        self.assertEqual(proxy.get("Front"), "Front")
        self.assertEqual(proxy.get("Back"), "Back")
        self.assertEqual(proxy.get("NonExistent", "default"), "default")

        # Test len()
        self.assertEqual(len(proxy), 2)

        # Test __contains__
        self.assertTrue("Front" in proxy)
        self.assertFalse("NonExistent" in proxy)

        # Test attribute access delegation
        self.assertEqual(proxy.some_method(), "original_method_value")

        # Test fields property
        self.assertEqual(proxy.fields, ["Front", "Back"])

    def test_clean_card_proxy(self):
        note = FakeNote({
            "Text": "Base text <div class=\"ai-hints-json\">payload</div>"
        })
        card = FakeCard(note)
        proxy = CleanCardProxy(card)

        # Attribute lookup should be delegated
        self.assertEqual(proxy.id, 12345)
        self.assertEqual(proxy.other_card_method(), "card_method_value")

        # card.note() should return a CleanNoteProxy
        card_note = proxy.note()
        self.assertTrue(isinstance(card_note, CleanNoteProxy))
        self.assertEqual(card_note["Text"], "Base text")

if __name__ == "__main__":
    unittest.main()
