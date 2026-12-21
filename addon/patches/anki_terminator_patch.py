import json
import re
import sys

# Hoisted: this runs for every cell of every browser row on every repaint.
_AI_HINTS_BLOCK_RE = re.compile(
    r'(?:[\s\n\r]|<br\s*/?>|&nbsp;|<div>\s*</div>)*<div\b[^>]*class=["\'][^"\']*(?:ai-hints-json|ai-hints-container)[^"\']*["\'][^>]*>.*?</div>(?:[\s\n\r]|<br\s*/?>|&nbsp;|<div>\s*</div>)*',
    flags=re.DOTALL | re.IGNORECASE,
)
_JSON_DECODER = json.JSONDecoder()

# Balanced block stripping: a non-greedy `.*?</div>` stops at the FIRST close
# tag, which leaks the outer `</div>` when a container div wraps the json div
# (or when hint HTML contains literal divs). Walk div tokens with a depth
# counter from the ai-hints opening tag to its matching close instead.
_AI_HINTS_OPEN_RE = re.compile(
    r'<div\b[^>]*class=["\'][^"\']*(?:ai-hints-json|ai-hints-container)[^"\']*["\'][^>]*>',
    flags=re.IGNORECASE,
)
_AI_HINTS_TOKEN_RE = re.compile(r'<div\b[^>]*(?<!/)>|</div\s*>', flags=re.IGNORECASE)
_AI_HINTS_SEP_RE = re.compile(r'(?:[\s\n\r]|<div>\s*</div>|<br\s*/?>|&nbsp;)*', flags=re.IGNORECASE)
_AI_HINTS_SEP_TAIL_RE = re.compile(r'(?:[\s\n\r]|<div>\s*</div>|<br\s*/?>|&nbsp;)*\Z', flags=re.IGNORECASE)


def _strip_ai_hints_blocks(text: str) -> str:
    result = ""
    pos = 0
    while True:
        m = _AI_HINTS_OPEN_RE.search(text, pos)
        if m is None:
            result += text[pos:]
            break
        depth = 1
        end = None
        for tm in _AI_HINTS_TOKEN_RE.finditer(text, m.end()):
            if tm.group(0)[1] == "/":
                depth -= 1
                if depth == 0:
                    end = tm.end()
                    break
            else:
                depth += 1
        if end is None:
            # Unbalanced markup: leave the remainder untouched.
            result += text[pos:]
            break
        result = _AI_HINTS_SEP_TAIL_RE.sub("", result + text[pos:m.start()])
        pos = _AI_HINTS_SEP_RE.match(text, end).end()
    return result


def _is_ai_hints_dict(obj) -> bool:
    if not isinstance(obj, dict):
        return False
    # Skipped-only payloads carry no hints/options keys at all: the minimal
    # form is {"c1": {"_skipped": true}} (see card_parser._is_skip_only_payload),
    # so _skipped must count as a marker at both levels or those blocks leak
    # into browser columns / previews as raw JSON.
    markers = ("hints", "options", "_skipped")
    if any(m in obj for m in markers):
        return True
    for val in obj.values():
        if isinstance(val, dict) and any(m in val for m in markers):
            return True
    return False

def clean_ai_hints_from_text(text: str) -> str:
    if not isinstance(text, str):
        return text

    # Fast path: nothing below can match unless one of these words is present.
    # "_skipped" is required: tag-stripped minimal skipped blocks
    # ({"c1": {"_skipped": true}}) contain neither "hints" nor "options".
    lowered = text.lower()
    if "hints" not in lowered and "options" not in lowered and "_skipped" not in lowered:
        return text.strip()

    cleaned = _strip_ai_hints_blocks(text)

    # Strip plain/tag-stripped JSON payloads that get saved in sfld (Sort Field)
    idx = 0
    while True:
        start_idx = cleaned.find("{", idx)
        if start_idx == -1:
            break

        # Skip whole cloze deletions: their content is user text and may
        # legitimately contain JSON-looking braces (e.g. an answer that is
        # literally '{"hints": [...]}'); only payloads OUTSIDE clozes strip.
        if cleaned.startswith("{{", start_idx):
            close_idx = cleaned.find("}}", start_idx + 2)
            idx = close_idx + 2 if close_idx != -1 else start_idx + 2
            continue

        try:
            # Decode from start_idx rather than slicing; the slice copied the
            # whole tail per brace, which was quadratic on CSS/JS-heavy cells.
            obj, actual_end_idx = _JSON_DECODER.raw_decode(cleaned, start_idx)
            if _is_ai_hints_dict(obj):
                cleaned = cleaned[:start_idx] + cleaned[actual_end_idx:]
                idx = start_idx
                continue
        except json.JSONDecodeError:
            pass
            
        idx = start_idx + 1
    return cleaned.strip()

class CleanNoteProxy:
    def __init__(self, original_note):
        if isinstance(original_note, CleanNoteProxy):
            self._note = original_note._note
        else:
            self._note = original_note

    def __getattr__(self, name):
        return getattr(self._note, name)

    def __getitem__(self, key):
        val = self._note[key]
        if isinstance(val, str):
            return clean_ai_hints_from_text(val)
        return val

    def __setitem__(self, key, value):
        self._note[key] = value

    def __contains__(self, item):
        return item in self._note

    def __len__(self):
        return len(self._note)

    def keys(self):
        return self._note.keys()

    def values(self):
        return [clean_ai_hints_from_text(v) if isinstance(v, str) else v for v in self._note.values()]

    def items(self):
        return [(k, clean_ai_hints_from_text(v) if isinstance(v, str) else v) for k, v in self._note.items()]

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default

    @property
    def fields(self):
        return [clean_ai_hints_from_text(v) if isinstance(v, str) else v for v in self._note.fields]

class CleanCardProxy:
    def __init__(self, original_card):
        if isinstance(original_card, CleanCardProxy):
            self._card = original_card._card
        else:
            self._card = original_card

    def __getattr__(self, name):
        return getattr(self._card, name)

    def note(self):
        return CleanNoteProxy(self._card.note())

def patch_anki_terminator():
    try:
        from aqt import mw
    except ImportError:
        return

    resizable_web_view_class = None
    for name, module in list(sys.modules.items()):
        if "dock_web_view" in name:
            if hasattr(module, "ResizableWebView"):
                resizable_web_view_class = getattr(module, "ResizableWebView")
                break

    if not resizable_web_view_class:
        return

    # Check if already patched to avoid double patching
    if hasattr(resizable_web_view_class, "_ai_hints_patched"):
        return
    original_get_field_text = resizable_web_view_class.get_field_text
    original_load_and_interact = resizable_web_view_class.load_and_interact

    def patched_get_field_text(self, card=None):
        if card is None and mw.state == "review":
            card = mw.reviewer.card
        if card is not None:
            card = CleanCardProxy(card)
        
        # In original get_field_text:
        #   if card is None and mw.state == "review":
        #       card = mw.reviewer.card
        #   else:
        #       return
        # Since we resolved card, we pass None to original and mock mw.reviewer.card
        original_reviewer_card = mw.reviewer.card
        try:
            mw.reviewer.card = card
            return original_get_field_text(self, None)
        finally:
            mw.reviewer.card = original_reviewer_card

    def patched_load_and_interact(self, card=None, *args, **kwargs):
        if card is None and hasattr(self, "last_card") and self.last_card is not None:
            card = self.last_card
        if card is None and mw.state == "review":
            card = mw.reviewer.card

        if card is not None:
            card = CleanCardProxy(card)
        return original_load_and_interact(self, card, *args, **kwargs)

    resizable_web_view_class.get_field_text = patched_get_field_text
    resizable_web_view_class.load_and_interact = patched_load_and_interact
    resizable_web_view_class._ai_hints_patched = True
    return True

def should_bypass_cleaning() -> bool:
    import sys
    frame = sys._getframe(1)
    
    addon_pkg = None
    try:
        from .. import ADDON_PACKAGE
        addon_pkg = ADDON_PACKAGE
    except Exception:
        pass
        
    while frame:
        func_name = frame.f_code.co_name
        mod_name = frame.f_globals.get("__name__", "")
        filename = frame.f_code.co_filename
        
        # Skip the patch's own frames
        if "anki_terminator_patch" in mod_name or func_name == "should_bypass_cleaning":
            frame = frame.f_back
            continue
            
        # 1. Database/collection note saving or editor functions
        if func_name in (
            "loadNote", "setNote", "set_note", "saveNow", "_save_current_note",
            "_to_backend_note", "update_note", "add_note", "flush", "addNote",
            "updateNote", "write", "save", "write_note", "add_or_update"
        ):
            return True
            
        # 2. Addon-initiated calls
        if addon_pkg and mod_name.startswith(addon_pkg):
            return True
        if mod_name.startswith("addon") or mod_name.startswith("AI-Hints") or mod_name.startswith("ai_hints"):
            return True
            
        # 3. Addon path check fallback
        if "AI-Hints/addon" in filename.replace("\\", "/") or "ai_hints/addon" in filename.replace("\\", "/"):
            return True
            
        # 4. Card rendering / Template compilation check
        if "template" in mod_name or "template" in filename or "template" in func_name or "render" in func_name:
            return True
            
        frame = frame.f_back
    return False

class CleanFieldsList(list):
    def __getitem__(self, idx):
        val = super().__getitem__(idx)
        if isinstance(idx, slice):
            return [clean_ai_hints_from_text(v) if (isinstance(v, str) and not should_bypass_cleaning()) else v for v in val]
        if isinstance(val, str) and not should_bypass_cleaning():
            return clean_ai_hints_from_text(val)
        return val

    def __iter__(self):
        for val in super().__iter__():
            if isinstance(val, str) and not should_bypass_cleaning():
                yield clean_ai_hints_from_text(val)
            else:
                yield val

def patch_anki_note_fields():
    """Wrap Note.fields in a cleaning proxy.

    SAFETY: this globally monkey-patches anki.notes.Note for the whole
    process, so it must only ever be installed once the Anki Terminator addon
    has actually been detected. Previously it ran unconditionally at startup,
    changing field-read behavior (with a stack-scan on every access) for ALL
    users — including those without Terminator — and risking cleaned text
    being written back by code that round-trips note.fields.
    """
    try:
        import anki.notes
        if hasattr(anki.notes.Note, "_ai_hints_fields_patched"):
            return

        original_init = anki.notes.Note.__init__
        def patched_init(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            self.fields = CleanFieldsList(self.fields)

        anki.notes.Note.__init__ = patched_init
        anki.notes.Note._ai_hints_fields_patched = True
    except Exception:
        pass

def setup_anki_terminator_patch():
    # The Note.fields proxy is invasive; install it ONLY when the Anki
    # Terminator webview module is actually present (checked now and after a
    # short delay to cover late-loading addons).
    try:
        from aqt.qt import QTimer
        # Attempt patching immediately in case already loaded...
        if patch_anki_terminator():
            patch_anki_note_fields()
        # ...and retry once shortly after startup.
        def _retry():
            if patch_anki_terminator():
                patch_anki_note_fields()
        QTimer.singleShot(1000, _retry)
    except Exception:
        pass

    try:
        from aqt import gui_hooks
        if hasattr(gui_hooks, "card_will_show"):
            def clean_card_preview(html, card, context):
                """Remove AI-Hints payloads from rendered browser/preview HTML.

                Browser hover previews render the card directly and do not
                pass through browser_did_fetch_row, so clean the rendered HTML
                in Anki's preview hook too. This is display-only; the card
                object and note fields are never modified.
                """
                if context not in ("previewQuestion", "previewAnswer", "clayoutQuestion", "clayoutAnswer"):
                    return html
                return clean_ai_hints_from_text(html)

            if clean_card_preview not in gui_hooks.card_will_show:
                gui_hooks.card_will_show.append(clean_card_preview)

        def clean_browser_row(item_id, is_card, row, columns):
            try:
                cells = getattr(row, "cells", None)
                if cells:
                    for cell in cells:
                        text = getattr(cell, "text", None)
                        if text:
                            cell.text = clean_ai_hints_from_text(text)
            except Exception:
                pass
        gui_hooks.browser_did_fetch_row.append(clean_browser_row)
    except Exception:
        pass
