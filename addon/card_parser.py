import re
import json
import html
from typing import Any, List, Optional, Tuple, Dict
try:
    from .latex_fixer import normalize_math_text, repair_latex_control_chars
except ImportError:
    # Fallback/debug info
    normalize_math_text = lambda x, **kwargs: x
    repair_latex_control_chars = lambda x: x

# ---------------------------------------------------------------------------
# Guarded JSON parsing for AI payloads
# ---------------------------------------------------------------------------
_AI_JSON_MAX_CHARS = 262144
_AI_JSON_MAX_DEPTH = 100

def _json_size_depth_guard(s):
    """Refuse huge/deeply nested payloads: C-level json.loads holds the GIL for
    the whole parse and unbounded nesting can abort via scanner recursion."""
    s = str(s) if s is not None else ""
    if len(s) > _AI_JSON_MAX_CHARS:
        raise ValueError(f"payload too large ({len(s)} chars)")
    depth = 0
    in_str = False
    esc = False
    for ch in s:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "[{":
            depth += 1
            if depth > _AI_JSON_MAX_DEPTH:
                raise ValueError("payload nested too deep")
        elif ch in "]}":
            depth -= 1

def _safe_loads(raw):
    """json.loads that refuses oversized/deeply-nested AI payloads."""
    s = str(raw) if raw is not None else ""
    _json_size_depth_guard(s)
    return json.loads(s)

def _loads_or_none(raw):
    """Like _safe_loads but returns None instead of raising."""
    try:
        return _safe_loads(raw)
    except Exception:
        return None

def find_json_candidates(text):
    """Brace-depth scan for `{...}` spans possibly holding naked AI JSON."""
    candidates = []
    start = -1
    depth = 0
    for i, char in enumerate(text):
        if char == '{':
            if depth == 0:
                start = i
            depth += 1
        elif char == '}':
            if depth > 0:
                depth -= 1
                if depth == 0 and start != -1:
                    candidates.append((start, i + 1, text[start:i+1]))
    return candidates

# ---------------------------------------------------------------------------
# Depth-aware AI-Hints block scanning
# ---------------------------------------------------------------------------
# The previous approach matched blocks with a non-greedy regex
# `(.*?)</div>`, which truncated any block whose payload contained real
# (unescaped) HTML — e.g. legacy blocks written before payloads were HTML-
# escaped. Updating such a note spliced the replacement into the middle of
# the block and corrupted the field. The scanner below pairs every opening
# <div ... class="ai-hints-json|ai-hints-container"> with its MATCHING
# </div>, honoring nesting depth.

_HINT_BLOCK_OPEN_RE = re.compile(
    r'<div\b[^>]*class=["\'][^"\']*(?:ai-hints-json|ai-hints-container)[^"\']*["\'][^>]*>',
    flags=re.IGNORECASE,
)
_DIV_TAG_RE = re.compile(r'<(/?)div\b[^>]*?(/?)>', flags=re.IGNORECASE)


class HintBlockMatch:
    """Mimics the subset of re.Match semantics used by block processors."""

    __slots__ = ("_text", "_s", "_e", "_is", "_ie", "_cls")

    def __init__(self, text: str, start: int, end: int, inner_start: int, inner_end: int, cls: str):
        self._text = text
        self._s = start
        self._e = end
        self._is = inner_start
        self._ie = inner_end
        self._cls = cls or ""

    def group(self, i=0):
        if i == 0:
            return self._text[self._s:self._e]
        if i in (1, 2):
            return self._text[self._is:self._ie]
        raise IndexError(f"no such group: {i}")

    def start(self, i=0):
        return self._s if i == 0 else self._is

    def end(self, i=0):
        return self._e if i == 0 else self._ie

    @property
    def span(self):
        return (self._s, self._e)

    @property
    def class_value(self) -> str:
        return html.unescape(self._cls)


def _iter_hint_blocks(text: str):
    """Yield HintBlockMatch objects for every balanced ai-hints block."""
    if not isinstance(text, str):
        return
    for open_match in _HINT_BLOCK_OPEN_RE.finditer(text):
        open_tag = open_match.group(0)
        cls_m = re.search(r'class\s*=\s*["\']([^"\']*)["\']', open_tag, flags=re.IGNORECASE)
        depth = 1
        close_start = close_end = None
        for t in _DIV_TAG_RE.finditer(text, open_match.end()):
            closing, selfclosing = t.group(1), t.group(2)
            if selfclosing and not closing:
                continue
            if closing:
                depth -= 1
                if depth == 0:
                    close_start, close_end = t.start(), t.end()
                    break
            else:
                depth += 1
        if close_start is None:
            # Unterminated block: skip rather than swallowing the rest of
            # the field the way the old non-greedy regex did.
            continue
        yield HintBlockMatch(
            text, open_match.start(), close_end, open_match.end(), close_start,
            cls_m.group(1) if cls_m else "",
        )


# Runs of noise commonly inserted around blocks by the Anki editor.
_WS_NOISE_RUN_RE = re.compile(
    r'(?:[\s]|<br\s*/?>|&nbsp;|<div>\s*</div>)+',
    flags=re.IGNORECASE,
)


def _consume_ws_noise(text: str, pos: int, direction: int):
    """Extend pos over whitespace/<br>/&nbsp;/empty-div noise. direction=-1 scans left."""
    if direction < 0:
        while pos > 0:
            m = None
            # try to extend by one noise token ending exactly at pos
            for t in _WS_NOISE_RUN_RE.finditer(text, max(0, pos - 40), pos):
                if t.end() == pos:
                    m = t
            if m is None and pos > 0 and text[pos - 1] in " \t\r\n":
                pos -= 1
                continue
            if m is None:
                break
            pos = m.start()
        return pos
    else:
        while pos < len(text):
            m = _WS_NOISE_RUN_RE.match(text, pos)
            if m is None:
                break
            pos = m.end()
        return pos


def _strip_block_with_ws(text: str, match: HintBlockMatch):
    """Remove a block plus adjacent editor noise; returns updated text."""
    s = _consume_ws_noise(text, match.start(), -1)
    e = _consume_ws_noise(text, match.end(), 1)
    return text[:s] + text[e:]

class CardParser:

    def __init__(self, mathjax_format: str = "delimiters", fix_latex: bool = False, **kwargs):
        self.mathjax_format = mathjax_format
        self.fix_latex = fix_latex
        self.container_class = "ai-hints-container"
        self.json_class = "ai-hints-json"

    def normalize_hint_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Normalize generated hint text before storage or direct reviewer injection."""
        if not isinstance(data, dict):
            return {"hints": [], "options": []}

        # Handle skipped cards: keep only the skip marker, no empty arrays.
        if data.get("_skipped"):
            return {"_skipped": True}

        # Handle new format with separate correct_answer and distractors.
        # We keep correct_answer so it survives into JSON storage; it is NOT
        # rendered in the UI (the frontend only reads "hints" and "options").
        data = dict(data)
        correct_answer_raw = None
        if "correct_answer" in data and "distractors" in data:
            ans = data.get("correct_answer", "")
            dist = data.get("distractors", [])
            if not isinstance(dist, list):
                dist = [dist]
            data["options"] = [ans] + dist
            correct_answer_raw = ans  # remember before merging

        # Check if it's a hints/options object
        if "hints" in data or "options" in data:
            normalized = {"hints": [], "options": []}
            for key in ("hints", "options"):
                values = data.get(key, [])
                if not isinstance(values, list):
                    values = [values]
                
                seen = set()
                for value in values:
                    text = str(value).strip()
                    # Strip hallucinations before any math normalization
                    text = self._strip_ai_hallucinations(text)
                    
                    text = self._normalize_math_text(text)
                    if text == str(value).strip() and re.search(r"[\\_^{}]", text):
                        try:
                            from .latex_fixer import _wrap_bare_math_tokens

                            text = normalize_math_text(
                                _wrap_bare_math_tokens(text),
                                output_format=self._latex_output_format(),
                                fix_latex=self.fix_latex,
                            )
                        except Exception:
                            pass
                    if (
                        self._latex_output_format() == "dollars"
                        and text == str(value).strip()
                        and re.fullmatch(r"[A-Za-z](?:_[A-Za-z0-9]+|\^[A-Za-z0-9]+)+", text)
                    ):
                        text = f"${text}$"
                    if self.mathjax_format == "tags":
                        text = self._convert_to_mathjax_tags(text)
                    
                    # Only dedupe options, hints can be similar
                    if key == "options":
                        if not text:
                            continue
                        # Normalize whitespace for comparison
                        cmp_text = " ".join(text.strip().casefold().split())
                        if cmp_text in seen:
                            continue
                        seen.add(cmp_text)
                    
                    normalized[key].append(text)

            # Persist the correct answer in the JSON payload (storage-only,
            # not rendered by the frontend) so it can be used later for
            # answer-checking, analytics, or export.
            if correct_answer_raw is not None:
                ca = str(correct_answer_raw).strip()
                ca = self._strip_ai_hallucinations(ca)
                ca = self._normalize_math_text(ca)
                if self.mathjax_format == "tags":
                    ca = self._convert_to_mathjax_tags(ca)
                normalized["correct_answer"] = ca
            elif "correct_answer" in data:
                # Already in options-only format but caller included correct_answer key
                ca = str(data["correct_answer"]).strip()
                ca = self._strip_ai_hallucinations(ca)
                ca = self._normalize_math_text(ca)
                if self.mathjax_format == "tags":
                    ca = self._convert_to_mathjax_tags(ca)
                normalized["correct_answer"] = ca

            # Preserve metadata keys (starting with '_')
            for k, v in data.items():
                if k.startswith("_") and k not in normalized:
                    normalized[k] = v

            return normalized
        
        # Handle keyed structure (e.g. c1, c2)
        normalized = {}
        for k, v in data.items():
            if isinstance(v, dict):
                normalized[k] = self.normalize_hint_data(v)
            elif k.startswith("_"):
                normalized[k] = v
            else:
                pass # skip unknown fields
        return normalized



    def _strip_ai_hallucinations(self, text: str) -> str:
        if not text:
            return ""
        
        # 1. Strip trailing JSON or technical metadata hallucinations
        # We look for a trailing { ... } that contains technical keys.
        # We use \\* to match any number of backslashes before the quote (escaped JSON).
        text = re.sub(r'\s*\{[\s\S]*\\*"(?:hints|options|c\d+)\\*"\s*:[\s\S]*\}\s*$', '', text)
        
        # 2. Strip "Answer: " or "Option: " prefixes if AI included them
        # We ensure it's a prefix by using ^ and check for optional space after colon
        text = re.sub(r'^(?:Answer|Option|Hint|Choice|Distractor)\s*:\s*', '', text, flags=re.IGNORECASE)
        
        # 3. Strip surrounding quotes if the AI wrapped the entire string in them
        text = text.strip()
        if len(text) >= 2 and text[0] == text[-1] and text[0] in '"\'':
            text = text[1:-1]
            
        return text.strip()

    def _normalize_math_text(self, text: str) -> str:
        return normalize_math_text(text, output_format=self._latex_output_format(), fix_latex=self.fix_latex)

    def _latex_output_format(self) -> str:
        if str(self.mathjax_format).lower() in {"inline", "dollar", "dollars"}:
            return "dollars"
        return "anki"

    def _convert_to_mathjax_tags(self, text: str) -> str:
        r"""Converts standard LaTeX delimiters \( \) and \[ \] to Anki's <anki-mathjax> tags."""
        if not isinstance(text, str):
            return text

        text = normalize_math_text(text, output_format="anki", fix_latex=self.fix_latex)
        
        # Replace \( ... \) and \[ ... \] with <anki-mathjax> ... </anki-mathjax>
        text = re.sub(r'\\\((.*?)\\\)', r'<anki-mathjax>\1</anki-mathjax>', text, flags=re.DOTALL)
        text = re.sub(r'\\\[(.*?)\\\]', r'<anki-mathjax>\1</anki-mathjax>', text, flags=re.DOTALL)
        return text

    def get_note_content(self, note, card=None) -> Tuple[str, str]:
        """Extracts front and back content for AI context.
        Uses the first field as Front and all others as Back context.
        For reversed cards (card.ord > 0 on non-cloze notes), reads the card
        template's qfmt to determine the actual front field and swaps accordingly."""
        model = note.model() or {}
        model_name = str(model.get("name") or "").lower()
        fields = list(note.items())
        if not fields:
            return "", ""

        front = fields[0][1]
        back = ""

        # If it's a Cloze card, we focus on the specific cloze
        # Check both name and internal model type (1 = Cloze)
        if "cloze" in model_name or model.get("type") == 1:
            front, back, found = self._focus_current_cloze(front, card)
            if not found:
                return "", ""
        else:
            # Detect reversed card templates by inspecting the card's template qfmt.
            # For "Basic (and reversed card)", card.ord==1 uses the second template
            # which shows Field[1] on the front and Field[0] on the back.
            front_field_index = 0
            if card is not None:
                try:
                    model = note.model()
                    templates = model.get("tmpls", [])
                    card_ord = self._card_ord(card)
                    if card_ord is not None and card_ord < len(templates):
                        tmpl = templates[card_ord]
                        qfmt = tmpl.get("qfmt", "")
                        # Find which field name appears first in the question template.
                        # fields is a list of (field_name, value) tuples.
                        first_match_idx = None
                        first_match_pos = len(qfmt) + 1
                        for idx, (fname, _) in enumerate(fields):
                            # Search for field references like {{Field}}, {{type:Field}}, {{cloze:Field}}, etc., with optional spaces
                            pattern = re.compile(r'\{\{\s*(?:[^}]*?:)?\s*' + re.escape(fname) + r'\s*\}\}')
                            match = pattern.search(qfmt)
                            if match:
                                pos = match.start()
                                if pos < first_match_pos:
                                    first_match_pos = pos
                                    first_match_idx = idx
                        if first_match_idx is not None and first_match_idx != 0:
                            front_field_index = first_match_idx
                except Exception:
                    pass  # Fall back to default field[0] as front

            if front_field_index != 0:
                # Reversed: the front field is not field[0]
                front = fields[front_field_index][1]
                # The back field for a reversed card is typically the first field (index 0)
                back = fields[0][1] if len(fields) > 0 else ""
            else:
                front = fields[0][1]
                # In standard cards, only the front and back (index 0 and 1) fields are sent
                back = fields[1][1] if len(fields) > 1 else ""

        return self._clean_html(front), self._clean_html(back)


    def _clean_html(self, html_text: str) -> str:
        """Remove most HTML tags to reduce tokens and noise."""
        import os
        if not isinstance(html_text, str):
            html_text = str(html_text or "")
        
        # Remove scripts and styles
        html_text = re.sub(r"<(script|style).*?>.*?</\1>", "", html_text, flags=re.DOTALL | re.IGNORECASE)
        
        # Aggressively remove AI-Hints blocks (JSON and container) including their content
        # to prevent existing hints from polluting the AI prompt context (depth-balanced).
        for match in reversed(list(_iter_hint_blocks(html_text))):
            html_text = html_text[:match.start()] + html_text[match.end():]

        # Convert images to a textual placeholder with their source filename / alt text
        def replace_img(match):
            tag = match.group(0)
            src_match = re.search(r'src=["\']([^"\']+)["\']', tag, re.IGNORECASE)
            alt_match = re.search(r'alt=["\']([^"\']+)["\']', tag, re.IGNORECASE)
            
            src_val = os.path.basename(src_match.group(1)) if src_match else ""
            alt_val = alt_match.group(1) if alt_match else ""
            
            parts = []
            if alt_val:
                parts.append(alt_val)
            if src_val:
                parts.append(src_val)
            
            if parts:
                return " [Image: " + " - ".join(parts) + "] "
            return " [Image] "

        html_text = re.sub(r"<img\b[^>]*>", replace_img, html_text, flags=re.IGNORECASE)

        # Remove all other tags but keep content
        text = re.sub(r"<.*?>", " ", html_text)
        text = html.unescape(text)
        # Clean up whitespace
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def _split_cloze_content(self, content: str) -> Tuple[str, str]:
        """Splits content into (answer, hint) while being depth-aware of nested clozes."""
        depth = 0
        i = 0
        while i < len(content):
            if content.startswith("{{", i):
                depth += 1
                i += 2
            elif content.startswith("}}", i):
                depth -= 1
                i += 2
            elif content.startswith("::", i) and depth == 0:
                return content[:i], content[i+2:]
            else:
                i += 1
        return content, ""

    def _resolve_nested_clozes(self, text: str) -> str:
        """Recursively resolves clozes within an answer."""
        iteration_limit = 50
        while iteration_limit > 0:
            # Find the FIRST cloze to start resolving its depth
            match = re.search(r"\{\{c(\d+)::", text)
            if not match:
                break
            
            start_pos = match.start()
            search_pos = match.end()
            depth = 1
            
            found_end = False
            while search_pos < len(text):
                if text.startswith("{{", search_pos):
                    depth += 1
                    search_pos += 2
                elif text.startswith("}}", search_pos):
                    depth -= 1
                    if depth == 0:
                        # Found the end of THIS cloze
                        inner_content = text[start_pos+2:search_pos]
                        # Resolve its internal content (answer vs hint)
                        tag_parts = inner_content.split("::", 1)
                        if len(tag_parts) < 2:
                            answer = inner_content
                        else:
                            content_after_tag = tag_parts[1]
                            answer, _hint = self._split_cloze_content(content_after_tag)
                        
                        # Recurse on the resolved part in case it has MORE nested clozes
                        answer = self._resolve_nested_clozes(answer)
                        
                        text = text[:start_pos] + answer + text[search_pos+2:]
                        found_end = True
                        break
                    search_pos += 2
                else:
                    search_pos += 1
            
            if not found_end:
                # Malformed: strip the start to avoid loop
                text = text[:start_pos] + text[start_pos+2:]
            
            iteration_limit -= 1
        return text

    def _focus_current_cloze(self, text: str, card=None, log_focus: bool = True) -> Tuple[str, str, bool]:
        """Mark the cloze deletion for the current card and extract all active answers."""
        from .logger import logger
        cloze_number = self._card_ord(card)
        if cloze_number is None:
            return text, "", False
        cloze_number += 1
        
        if log_focus:
            logger.debug(f"AI-Hints CardParser focusing cloze #{cloze_number} (card.ord={self._card_ord(card)})")

        answers_map = {} # {original_pos: cleaned_ans}

        ACTIVE_MARKER_START = "@@@AI_HINTS_ACTIVE_START@@@"
        ACTIVE_MARKER_END = "@@@AI_HINTS_ACTIVE_END@@@"

        def resolve_cloze_match(match_text: str, start_pos_in_original: int) -> str:
            """Resolves a single {{c1::answer::hint}} block."""
            # Strip outer {{ and }}
            inner = match_text[2:-2]
            
            # Format: c1::Answer::Hint
            parts = inner.split("::", 1)
            if len(parts) < 2:
                return match_text
            
            tag = parts[0]
            content_after_tag = parts[1]
            answer, hint = self._split_cloze_content(content_after_tag)
                
            try:
                num_match = re.search(r"\d+", tag)
                number = int(num_match.group()) if num_match else 0
            except (ValueError, AttributeError):
                return match_text

            if number != cloze_number:
                return self._resolve_nested_clozes(answer)

            # This IS the active cloze.
            resolved_answer = self._resolve_nested_clozes(answer)
            cleaned_ans = self._clean_html(resolved_answer)
            answers_map[start_pos_in_original] = cleaned_ans
            
            res = f"{ACTIVE_MARKER_START}[...]"
            if hint:
                res += f" (existing hint: {hint})"
            res += ACTIVE_MARKER_END
            return res

        def process_recursive(content: str) -> str:
            """Iteratively resolves the innermost clozes first using depth-aware logic."""
            iteration_limit = 100
            while iteration_limit > 0:
                # Find ALL starting clozes
                matches = list(re.finditer(r"\{\{c(\d+)::", content))
                if not matches:
                    break
                
                # Take the LAST one (most likely innermost)
                match = matches[-1]
                
                depth = 1
                start_pos = match.start()
                search_pos = match.end()
                
                found_end = False
                while search_pos < len(content):
                    if content.startswith("{{", search_pos):
                        depth += 1
                        search_pos += 2
                    elif content.startswith("}}", search_pos):
                        depth -= 1
                        if depth == 0:
                            cloze_text = content[start_pos:search_pos+2]
                            resolved = resolve_cloze_match(cloze_text, start_pos)
                            content = content[:start_pos] + resolved + content[search_pos+2:]
                            found_end = True
                            break
                        search_pos += 2
                    else:
                        search_pos += 1
                
                if not found_end:
                    # Malformed: skip this start by temporarily masking it
                    content = content[:start_pos] + "MASKED_START" + content[start_pos+2:]
                    continue 
                
                iteration_limit -= 1
            
            content = content.replace("MASKED_START", "{{")
            content = content.replace(ACTIVE_MARKER_START, "Current cloze deletion: ")
            content = content.replace(ACTIVE_MARKER_END, "")
            return content

        focused_text = process_recursive(text)
        sorted_answers = [answers_map[k] for k in sorted(answers_map.keys())]
        cloze_found = len(answers_map) > 0
        return focused_text, " ; ".join(sorted_answers), cloze_found

    def update_note_with_hints(self, note, data: Dict[str, List[str]], toggles: Dict[str, bool] = None, card=None, skip_if_exists: bool = False) -> bool:
        """Appends or replaces the AI hints block in the target field."""
        if not data or (not data.get("hints") and not data.get("options") and not data.get("_skipped")):
            return False

        # Safety check: Abort if data exists and we were instructed not to overwrite
        if skip_if_exists:
            existing = self.find_hints_block(note, card)
            if existing:
                return False

        data = self.normalize_hint_data(data)
        self._attach_source_answer(note, data, card)
        # Stripped from skipped blocks: the stale-detection snapshot is
        # pointless on a skipped card and would re-appear every re-skip.
        if data.get("_skipped"):
            data.pop("_src", None)

        # Determine the key for this card (e.g., 'c1' for cloze ord 0)
        card_key = None
        card_ord = self._card_ord(card)
        if card_ord is not None:
            card_key = f"c{card_ord + 1}"
        
        # Find target field
        field_name = self._find_target_field(note)
        if not field_name:
            # Fallback to last field if no target found
            note_keys = list(note.keys())
            if not note_keys:
                return False
            field_name = note_keys[-1]

        current_val = note[field_name]
        if not isinstance(current_val, str):
            current_val = str(current_val or "")
        
        new_val = self._update_json_block_in_field(current_val, data, card_key, toggles, card, note)
        note[field_name] = new_val
        return True

    def _update_json_block_in_field(self, current_val: str, new_data: Dict[str, List[str]], card_key: Optional[str], toggles: Dict[str, bool], card=None, note=None) -> str:
        # 1. First, try to find ANY existing block (JSON or HTML) that matches THIS specific card.
        # This is the most surgical update.
        matches = list(_iter_hint_blocks(current_val))
        
        # Priority 1: Update block that specifically matches this card
        for match in matches:
            block_html = match.group(0)
            if self._block_matches_card(block_html, card):
                # Found it! Now check if it's JSON or HTML.
                if self.json_class in block_html:
                    try:
                        raw_payload = match.group(1)
                        parsed = self._parse_json_payload(raw_payload)
                        if not isinstance(parsed, dict): parsed = {}
                        
                        # Merge or set data
                        if card_key:
                             # Ensure it is keyed
                             if not self._is_keyed_payload(parsed):
                                  if any(k in parsed for k in ("hints", "options", "_skipped", "correct_answer")):
                                       parsed = {"c1": parsed}
                                  else:
                                       parsed = {}
                             
                             parsed[card_key] = new_data
                        else:
                             parsed.update(new_data)

                        if note is None and card is not None and hasattr(card, "note"):
                            try:
                                note = card.note()
                            except Exception:
                                pass
                        # A skip marker for a card whose {{cN::}} is missing is the one key that
                        # legitimately looks orphaned. Purging it here would throw away the
                        # marker before it is saved, so the card is re-queued on every pass.
                        if note and not new_data.get("_skipped"):
                            parsed = self.purge_orphaned_cloze_keys(parsed, note)
                             
                        new_block = self._build_block(parsed, toggles, card if not card_key else None, minimal=self._is_skip_only_payload(parsed))
                        return current_val[:match.start()] + new_block + current_val[match.end():]
                    except Exception:
                        pass
                
                # If it matched card but was HTML-only or failed JSON parse, replace it entirely.
                new_block = self.build_hints_block({card_key: new_data} if card_key else new_data, toggles, card)
                return current_val[:match.start()] + new_block + current_val[match.end():]

        # Priority 2: Update ANY universal or legacy block found in the note
        if card_key:
            for match in matches:
                block_html = match.group(0)
                
                # If it's a JSON block, parse and merge
                if self.json_class in block_html:
                    try:
                        raw_payload = match.group(1)
                        parsed = self._parse_json_payload(raw_payload)
                        if isinstance(parsed, dict):
                            # Ensure it's keyed format
                            if not self._is_keyed_payload(parsed):
                                if any(k in parsed for k in ("hints", "options", "_skipped", "correct_answer")):
                                    parsed = {"c1": parsed}
                                else:
                                    parsed = {}
                                
                            if note is None and card is not None and hasattr(card, "note"):
                                try:
                                    note = card.note()
                                except Exception:
                                    pass
                            
                            # Merge data
                            parsed[card_key] = new_data
                            if note and not new_data.get("_skipped"):
                                parsed = self.purge_orphaned_cloze_keys(parsed, note)
                            new_block = self._build_block(parsed, toggles, None, minimal=self._is_skip_only_payload(parsed)) # keep universal
                            return current_val[:match.start()] + new_block + current_val[match.end():]
                    except Exception:
                        pass
                
                # If it's an HTML block, extract its data, convert to JSON, and merge!
                elif self.container_class in block_html:
                    legacy_data = self._extract_data_from_html_block(block_html)
                    if legacy_data:
                        # Determine its original key
                        block_ord = self._data_attr(block_html, "data-ai-hints-card-ord")
                        legacy_key = f"c{int(block_ord) + 1}" if block_ord else "c1"
                        
                        parsed = {legacy_key: legacy_data}
                        parsed[card_key] = new_data
                        
                        new_block = self._build_block(parsed, toggles, None, minimal=self._is_skip_only_payload(parsed)) # universal
                        return current_val[:match.start()] + new_block + current_val[match.end():]

        # 3. No match found: Append new block
        payload = {card_key: new_data} if card_key else new_data
        content_block = self.build_hints_block(payload, toggles, card if not card_key else None)
        if not current_val.strip():
            return content_block
        return current_val.strip() + "\n\n" + content_block

    def build_hints_block(self, data: Dict[str, List[str]], toggles: Dict[str, bool] = None, card=None) -> str:
        """Build the persisted/injected hints block as invisible JSON."""
        data = self.normalize_hint_data(data)
        return self._build_block(data, toggles, card, minimal=self._is_skip_only_payload(data))

    def _build_block(self, payload: Dict[str, Any], toggles: Dict[str, bool] = None, card=None, minimal: bool = False) -> str:
        """Serialize a payload into the hidden JSON div wrapper.

        Skipped cards get a bare `<div class="ai-hints-json" style="display:none">`
        wrapper: the addon-id/contenteditable/toggle attrs are decorative and
        unnecessary for a card that carries no hints UI.
        """
        attrs = "" if minimal else f" {self._build_attrs(toggles, card)}"
        return f'<div class="{self.json_class}"{attrs} style="display:none">{self.serialize_json_payload(payload)}</div>'

    def _is_skip_only_payload(self, data) -> bool:
        """True when the payload holds nothing but skip markers (no hints/options)."""
        if not isinstance(data, dict) or not data:
            return False
        if data.get("_skipped"):
            return True
        if self._is_keyed_payload(data):
            return all(isinstance(v, dict) and v.get("_skipped") for v in data.values())
        return False

    def _find_target_field(self, note) -> Optional[str]:
        # User requested to ALWAYS save to the first field of all cards
        # because other fields might not render in front of card.
        note_keys = list(note.keys())
        if not note_keys:
            return None
        return note_keys[0]

    def _build_attrs(self, toggles: Dict[str, bool] = None, card=None) -> str:
        attrs = [f'data-ai-hints-addon-id="2119980872"', 'contenteditable="false"']
        if toggles:
            attrs.extend([
                f'data-show-hints="{str(toggles.get("show_hints_button", True)).lower()}"',
                f'data-show-options="{str(toggles.get("show_options_button", True)).lower()}"',
            ])

        card_id = self._card_attr(card, "id")
        card_ord = self._card_ord(card)
        if card_id:
            attrs.append(f'data-ai-hints-card-id="{html.escape(card_id, quote=True)}"')
        if card_ord is not None:
            attrs.append(f'data-ai-hints-card-ord="{card_ord}"')
        return " ".join(attrs)

    def _card_attr(self, card, attr: str) -> str:
        if card is None:
            return ""
        value = getattr(card, attr, "")
        if callable(value):
            return ""
        text = str(value).strip()
        if not text or text.startswith("<"):
            return ""
        return text

    def _card_ord(self, card) -> Optional[int]:
        if card is None:
            return None
        value = getattr(card, "ord", None)
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
        return None

    def find_hints_block(self, note, card=None) -> Optional[str]:
        """Searches all fields of the note for an AI hints block matching the card."""
        # Anki Note objects have a .fields attribute (list of strings)
        fields = getattr(note, "fields", [])
        if not fields and hasattr(note, "values"):
            try:
                fields = list(note.values())
            except Exception:
                fields = []

        for f_val in fields:
            if not isinstance(f_val, str):
                continue
            for match in _iter_hint_blocks(f_val):
                block = match.group(0)
                # Check if this block is scoped to the card
                if self._block_matches_card(block, card):
                    # Check if the block actually HAS data for this specific card
                    if self._json_block_has_data_for_card(block, match.group(1), card, note, count_skipped_as_data=False):
                        return block
        return None

    def find_all_hints_blocks(self, note) -> List[str]:
        """Extracts all AI hints blocks from all fields of the note."""
        blocks = []
        fields = list(note.values()) if hasattr(note, "values") else getattr(note, "fields", [])
        for f_val in fields:
            if not isinstance(f_val, str):
                continue
            for match in _iter_hint_blocks(f_val):
                blocks.append(match.group(0))
        return blocks

    def get_orphaned_hints(self, note) -> List[Tuple[str, str, Any]]:
        """Scans the note and returns a list of orphaned hints.
        Each entry is a tuple: (block_html, key, payload)
        """
        raw_blocks = self.find_all_hints_blocks(note)
        if not raw_blocks:
            return []

        # Get active cards and their keys
        if hasattr(note, "cards") and callable(note.cards):
            active_ords = {c.ord for c in note.cards()}
        else:
            active_ords = None
        
        # Check if Cloze note
        model = note.model()
        model_name = model["name"].lower() if model else ""
        is_cloze = model and ("cloze" in model_name or model.get("type") == 1)

        if is_cloze:
            # Find all cloze numbers actually present in the note fields
            active_cloze_nums = set()
            fields_to_scan = []
            if hasattr(note, "values"):
                fields_to_scan = note.values()
            elif hasattr(note, "items"):
                fields_to_scan = [v for k, v in note.items()]
            
            for field_val in fields_to_scan:
                if isinstance(field_val, str):
                    for m in re.finditer(r'(?i)\{\{\s*c(\d+)\s*::', field_val):
                        active_cloze_nums.add(int(m.group(1)))
            if active_ords is not None:
                valid_keys = {f"c{num}" for num in active_cloze_nums if (num - 1) in active_ords}
            else:
                valid_keys = {f"c{num}" for num in active_cloze_nums}
        else:
            if active_ords is not None:
                valid_keys = {f"c{ord + 1}" for ord in active_ords}
            else:
                valid_keys = {"c1"} # default for standard note

        note_orphans = []
        for block in raw_blocks:
            if self.json_class in block:
                # The block is already a fully-balanced match; extract the
                # inner payload via the depth-aware scanner.
                inner_iter = list(_iter_hint_blocks(block))
                if not inner_iter:
                    continue
                raw = html.unescape(inner_iter[0].group(1) or "")
                try:
                    parsed = _safe_loads(raw)
                except Exception:
                    continue
                if isinstance(parsed, dict) and self._is_keyed_payload(parsed):
                    for key in list(parsed.keys()):
                        if re.fullmatch(r"c\d+", str(key)) and key not in valid_keys:
                            note_orphans.append((block, key, parsed[key]))
        return note_orphans


    def _extract_all_hints_from_fields(self, note) -> List[Dict[str, Any]]:
        """Scans all fields and returns a list of parsed data objects with metadata."""
        all_data = []
        for f_name in note.keys():
            data = self._extract_hints_from_field(note[f_name])
            if data:
                all_data.extend(data)
        return all_data

    def _extract_hints_from_field(self, field_val: str, card_key: Optional[str] = None) -> List[Dict[str, Any]]:
        """Extracts AI data from a single field string."""
        if not isinstance(field_val, str):
            return []

        extracted = []
        for match in _iter_hint_blocks(field_val):
            block = match.group(0)
            content = match.group(1)
            parsed = None
            try:
                parsed = self._parse_json_payload(content)
            except Exception:
                # Fallback: Attempt to extract from HTML structure
                parsed = self._extract_data_from_html_block(block)
                
            if not parsed:
                continue

            # Determine the key for this block if possible
            # We check the block attributes directly
            block_ord = self._data_attr(block, "data-ai-hints-card-ord")
            current_card_key = card_key
            if not current_card_key and block_ord:
                current_card_key = f"c{int(block_ord) + 1}"

            if self._is_keyed_payload(parsed):
                if current_card_key:
                    if current_card_key in parsed:
                        extracted.append({"data": parsed[current_card_key], "card_key": current_card_key, "toggles": self._extract_toggles_from_block(block)})
                else:
                    for k, v in parsed.items():
                        extracted.append({"data": v, "card_key": k, "toggles": self._extract_toggles_from_block(block)})
            else:
                extracted.append({"data": parsed, "card_key": current_card_key, "toggles": self._extract_toggles_from_block(block)})
                    
        return extracted

    def _extract_data_from_html_block(self, block_html: str) -> Optional[Dict[str, List[str]]]:
        """Heuristic extraction of hint/option data from rendered HTML containers."""
        hints = []
        options = []
        
        # Extract hints
        hint_list_match = re.search(r'class=["\']ai-hints-hint-list["\'][^>]*>(.*?)</ul>', block_html, re.DOTALL)
        if hint_list_match:
            hints = [re.sub(r'<[^>]+>', '', li).strip() for li in re.findall(r'<li>(.*?)</li>', hint_list_match.group(1), re.DOTALL)]
            
        # Extract options
        opt_list_match = re.search(r'class=["\']ai-hints-list["\'][^>]*>(.*?)</ul>', block_html, re.DOTALL)
        if opt_list_match:
            options = [re.sub(r'<[^>]+>', '', li).strip() for li in re.findall(r'<li>(.*?)</li>', opt_list_match.group(1), re.DOTALL)]
            
        if not hints and not options:
            return None
            
        return {"hints": hints, "options": options}

    def _extract_toggles_from_block(self, block_html: str) -> Dict[str, bool]:
        """Reads data attributes for visibility toggles."""
        return {
            "show_hints_button": self._data_attr(block_html, "data-show-hints") != "false",
            "show_options_button": self._data_attr(block_html, "data-show-options") != "false"
        }

    def _remove_all_hints_from_fields(self, note) -> bool:
        """Forcefully removes all AI hints blocks from all fields of the note."""
        cleared = False
        for f_name in note.keys():
            val = note[f_name]
            if not isinstance(val, str):
                continue
            new_val = val
            for match in reversed(list(_iter_hint_blocks(val))):
                new_val = _strip_block_with_ws(new_val, match)
            new_val = new_val.strip()
            if new_val != val:
                note[f_name] = new_val.strip()
                cleared = True
        return cleared

    def unskip_hints_from_note(self, note, card=None) -> bool:
        """Removes only the skipped AI hints indicators matching the card from all fields (both JSON and HTML blocks)."""
        card_ord = self._card_ord(card)
        card_key = f"c{card_ord + 1}" if card_ord is not None else None
        cleared = False

        for f_name in note.keys():
            current_val = note[f_name]
            if not isinstance(current_val, str):
                continue

            new_val = current_val
            field_cleared = False
            matches = list(_iter_hint_blocks(current_val))

            for match in reversed(matches):
                block_html = match.group(0)
                class_str = match.class_value

                # Check if it matches this card
                if not self._block_matches_card(block_html, card):
                    continue

                # Case A: JSON block
                if self.json_class in block_html:
                    try:
                        raw_payload = match.group(1)
                        parsed = self._parse_json_payload(raw_payload)
                        if isinstance(parsed, dict):
                            # Keyed JSON format
                            if self._is_keyed_payload(parsed):
                                if card_key and card_key in parsed:
                                    card_data = parsed[card_key]
                                    if isinstance(card_data, dict) and "_skipped" in card_data:
                                        # Only delete the "_skipped" attribute, preserve other data (hints/options)
                                        del card_data["_skipped"]
                                        # If the card's data is now completely empty (meaning no hints or options),
                                        # and there are no other cards with active hints/options in this JSON,
                                        # we can delete the block. Otherwise, save the updated JSON block.
                                        has_active_data = False
                                        for k, v in parsed.items():
                                            if isinstance(v, dict) and (v.get("hints") or v.get("options") or v.get("_skipped")):
                                                has_active_data = True
                                                break
                                                
                                        if has_active_data:
                                            new_payload = self.serialize_json_payload(parsed)
                                            new_val = new_val[:match.start(2)] + new_payload + new_val[match.end(2):]
                                            field_cleared = True
                                        else:
                                            # No active cards left in this JSON block, remove entire block
                                            new_val = new_val[:match.start()] + new_val[match.end():]
                                            field_cleared = True
                            else:
                                # Legacy/Universal block
                                if "_skipped" in parsed:
                                    del parsed["_skipped"]
                                    # If it still has other data, update the JSON. Otherwise, remove the block.
                                    if parsed.get("hints") or parsed.get("options"):
                                        new_payload = self.serialize_json_payload(parsed)
                                        new_val = new_val[:match.start(2)] + new_payload + new_val[match.end(2):]
                                        field_cleared = True
                                    else:
                                        new_val = new_val[:match.start()] + new_val[match.end():]
                                        field_cleared = True
                    except Exception as e:
                        logger.error(f"Error parsing JSON block during unskip: {e}")

                # Case B: HTML block
                elif self.container_class in block_html:
                    if 'data-ai-hints-skipped="true"' in block_html or "data-ai-hints-skipped='true'" in block_html:
                        # Remove the entire HTML block
                        new_val = new_val[:match.start()] + new_val[match.end():]
                        field_cleared = True

            if field_cleared:
                note[f_name] = new_val
                cleared = True

        return cleared

    def is_card_skipped(self, note, card=None) -> bool:
        """Returns True if the block matching this card is currently marked skipped.

        Mirrors the detection logic of `unskip_hints_from_note` (keyed `_skipped`
        flag in the JSON payload, or `data-ai-hints-skipped="true"` on an HTML
        container) so counts shown to the user match what unskip would change.
        """
        card_key = None
        card_ord = self._card_ord(card)
        if card_ord is not None:
            card_key = f"c{card_ord + 1}"

        fields = list(note.values()) if hasattr(note, "values") else getattr(note, "fields", [])
        for f_val in fields:
            if not isinstance(f_val, str):
                continue
            for match in _iter_hint_blocks(f_val):
                block_html = match.group(0)
                if not self._block_matches_card(block_html, card):
                    continue
                if self.container_class in block_html and self.json_class not in block_html:
                    if 'data-ai-hints-skipped="true"' in block_html or "data-ai-hints-skipped='true'" in block_html:
                        return True
                    continue
                try:
                    parsed = self._parse_json_payload(match.group(1))
                except Exception:
                    continue
                if not isinstance(parsed, dict):
                    continue
                if self._is_keyed_payload(parsed):
                    if card_key and isinstance(parsed.get(card_key), dict) and parsed[card_key].get("_skipped"):
                        return True
                elif parsed.get("_skipped"):
                    return True
        return False

    def clear_hints_from_note(self, note, card=None) -> bool:
        """Removes AI hints blocks matching the card from all fields, including HTML line breaks."""
        cleared = False
        card_ord = self._card_ord(card)
        card_key = f"c{card_ord + 1}" if card_ord is not None else None

        for f_name in note.keys():
            current_val = note[f_name]
            if not isinstance(current_val, str):
                continue
            
            new_val = current_val
            field_cleared = False
            
            # 1. Clean standard div container blocks
            matches = list(_iter_hint_blocks(current_val))
            # Work backwards to avoid offset issues
            for match in reversed(matches):
                block_html = match.group(0)
                
                if self.json_class in block_html and card_key:
                    # Try partial clear from keyed JSON
                    try:
                        raw_payload = match.group(1)
                        parsed = self._parse_json_payload(raw_payload)
                        if isinstance(parsed, dict) and card_key in parsed:
                            del parsed[card_key]
                            if parsed:
                                # Re-save updated JSON
                                new_payload = self.serialize_json_payload(parsed)
                                # We only replace the inner payload, keep the outer div
                                new_val = new_val[:match.start(1)] + new_payload + new_val[match.end(1):]
                                field_cleared = True
                                continue
                            # Else if empty, fall through to full removal
                        elif isinstance(parsed, dict) and self._is_keyed_payload(parsed):
                            continue
                    except Exception:
                        pass

                if self._block_matches_card(block_html, card):
                    # Remove the block plus adjacent <br>/whitespace noise the
                    # old regex used to consume as part of the match.
                    new_val = _strip_block_with_ws(new_val, match)
                    field_cleared = True

            # 2. Clean naked/raw JSON strings left behind by older versions or failures
            # Never strip JSON that lives inside a remaining wrapped hint block
            # (e.g., another card's non-keyed <div class="ai-hints-json"> block).
            import json
            wrapped_spans = [(m.start(), m.end()) for m in _iter_hint_blocks(new_val)]
            for start_idx, end_idx, candidate in reversed(find_json_candidates(new_val)):
                if any(ws <= start_idx and end_idx <= we for ws, we in wrapped_spans):
                    continue
                try:
                    # Clean candidate of internal HTML tags for parsing safety
                    clean_candidate = html.unescape(re.sub(r'<[^>]+>', '', candidate))
                    parsed = _safe_loads(clean_candidate)
                    if isinstance(parsed, dict):
                        is_ai_hints = False
                        is_keyed = False
                        if "hints" in parsed or "options" in parsed or "correct_answer" in parsed:
                            is_ai_hints = True
                        elif any(isinstance(val, dict) and ("hints" in val or "options" in val) for val in parsed.values()):
                            is_ai_hints = True
                            is_keyed = True
                        
                        if is_ai_hints:
                            if is_keyed:
                                if card_key and card_key in parsed:
                                    del parsed[card_key]
                                    if parsed:
                                        # Re-serialize and replace inner content
                                        new_payload = json.dumps(parsed, indent=2)
                                        new_val = new_val[:start_idx] + new_payload + new_val[end_idx:]
                                        field_cleared = True
                                        continue
                                else:
                                    # Key not in payload, do not touch this block
                                    continue
                            
                            # Otherwise full removal including surrounding whitespace/HTML linebreaks
                            left_str = new_val[:start_idx]
                            right_str = new_val[end_idx:]
                            
                            left_str = re.sub(r'(?:<br\s*/?>|\s|&nbsp;)+$', '', left_str, flags=re.IGNORECASE)
                            right_str = re.sub(r'^(?:<br\s*/?>|\s|&nbsp;)+', '', right_str, flags=re.IGNORECASE)
                            
                            new_val = left_str + right_str
                            field_cleared = True
                except Exception:
                    pass
            
            if field_cleared:
                # Systematic cleanup of multiple <br> tags at the end of the field
                new_val = re.sub(r'(?:<br\s*/?>|\s|&nbsp;)+$', '', new_val, flags=re.IGNORECASE)
                note[f_name] = new_val.strip()
                cleared = True
        
        return cleared

    def remove_warning_hint_from_note(self, note, card=None) -> bool:
        """Finds any hints block on the note matching the card, and filters out
        any hint containing a warning (i.e. '⚠️').
        Returns True if a warning was found and removed, False otherwise.
        """
        card_ord = self._card_ord(card)
        card_key = f"c{card_ord + 1}" if card_ord is not None else None
        
        modified = False

        for f_name in note.keys():
            current_val = note[f_name]
            if not isinstance(current_val, str):
                continue
                
            matches = list(_iter_hint_blocks(current_val))
            field_modified = False
            new_val = current_val
            
            # Work backwards to avoid offset issues
            for match in reversed(matches):
                block_html = match.group(0)
                if self._block_matches_card(block_html, card):
                    if self.json_class in block_html:
                        try:
                            raw_payload = match.group(1)
                            parsed = self._parse_json_payload(raw_payload)
                            if not isinstance(parsed, dict):
                                continue
                                
                            block_modified = False
                            # If keyed format
                            if self._is_keyed_payload(parsed):
                                if card_key and card_key in parsed:
                                    data = parsed[card_key]
                                    if isinstance(data, dict) and "hints" in data:
                                        orig_len = len(data["hints"])
                                        data["hints"] = [h for h in data["hints"] if "⚠️" not in str(h) and "⚠" not in str(h)]
                                        if len(data["hints"]) < orig_len:
                                            block_modified = True
                            else:
                                # Not keyed format
                                if "hints" in parsed:
                                    orig_len = len(parsed["hints"])
                                    parsed["hints"] = [h for h in parsed["hints"] if "⚠️" not in str(h) and "⚠" not in str(h)]
                                    if len(parsed["hints"]) < orig_len:
                                        block_modified = True
                                        
                            if block_modified:
                                new_payload = self.serialize_json_payload(parsed)
                                new_val = new_val[:match.start(1)] + new_payload + new_val[match.end(1):]
                                field_modified = True
                                modified = True
                        except Exception as e:
                            logger.error(f"Error removing warning from JSON: {e}")
                    else:
                        # HTML format
                        # Warnings are inside list items. Let's find <li> elements containing ⚠️ or ⚠
                        li_pattern = re.compile(r'<li\b[^>]*>[^<]*(?:⚠️|⚠).*?</li>', flags=re.DOTALL | re.IGNORECASE)
                        new_block_content, count = li_pattern.subn('', match.group(1))
                        if count > 0:
                            # Rebuild HTML block
                            new_block = block_html.replace(match.group(1), new_block_content)
                            new_val = new_val[:match.start()] + new_block + new_val[match.end():]
                            field_modified = True
                            modified = True
            
            if field_modified:
                note[f_name] = new_val.strip()
                
        return modified

    def _replace_or_append_block(self, current_val: str, content_block: str, card=None) -> str:
        matches = list(_iter_hint_blocks(current_val))
        if not matches:
            return current_val + "\n" + content_block

        for match in matches:
            if self._block_matches_card(match.group(0), card):
                return current_val[:match.start()] + content_block + current_val[match.end():]

        for match in matches:
            if not self._block_has_card_scope(match.group(0)):
                return current_val[:match.start()] + content_block + current_val[match.end():]

        return current_val.strip() + "\n\n" + content_block

    def _block_matches_card(self, block: str, card=None) -> bool:
        if card is None:
            return not self._block_has_card_scope(block)

        card_id = self._card_attr(card, "id")
        card_ord = self._card_ord(card)

        block_id = self._data_attr(block, "data-ai-hints-card-id")
        if card_id and block_id:
            return card_id == block_id

        block_ord = self._data_attr(block, "data-ai-hints-card-ord")
        if card_ord is not None and block_ord:
            return str(card_ord) == block_ord

        # If block has no specific scope, it matches all cards of the note
        return not self._block_has_card_scope(block)

    def _block_has_card_scope(self, block: str) -> bool:
        return bool(
            self._data_attr(block, "data-ai-hints-card-id")
            or self._data_attr(block, "data-ai-hints-card-ord")
        )

    def _data_attr(self, block: str, name: str) -> str:
        match = re.search(rf'\b{re.escape(name)}\s*=\s*["\']([^"\']*)["\']', block, flags=re.IGNORECASE)
        return html.unescape(match.group(1)) if match else ""



    def _parse_json_payload(self, raw_payload: str) -> Any:
        if not raw_payload:
            return {}
        # Clean up any HTML line breaks, divs, p tags, or styling tags that Anki's editor might have inserted
        cleaned = raw_payload.replace("&nbsp;", " ").replace("\xa0", " ")
        cleaned = re.sub(r'</?[a-zA-Z][a-zA-Z0-9]*\b[^>]*>', '\n', cleaned)
        unescaped = html.unescape(cleaned)
        parsed = _loads_or_none(unescaped)
        if not isinstance(parsed, dict):
            # Retry once with invalid JSON escapes repaired (e.g. a
            # hand-edited or externally written block containing a bare
            # \alpha). Without this the block looks hint-less forever:
            # find_hints_block never matches and format migration skips it.
            repaired = re.sub(
                r'\\(?:u[0-9a-fA-F]{4}|["\\/bfnrt]|.)',
                lambda m: m.group(0) if (
                    (len(m.group(0)) == 6 and m.group(0).startswith('\\u'))
                    or (len(m.group(0)) == 2 and m.group(0)[1] in '"\\/bfnrt')
                ) else '\\' + m.group(0),
                unescaped,
            )
            if repaired != unescaped:
                parsed = _loads_or_none(repaired)
        if not isinstance(parsed, dict):
            return {}

        def repair_val(val: Any) -> Any:
            if isinstance(val, dict):
                return {k: repair_val(v) for k, v in val.items()}
            elif isinstance(val, list):
                return [repair_val(item) for item in val]
            elif isinstance(val, str):
                return repair_latex_control_chars(val)
            return val

        return repair_val(parsed)

    def get_active_cloze_numbers(self, note) -> set[int]:
        """Returns a set of active cloze numbers present in the note text fields."""
        if not note:
            return set()
        fields_to_scan = []
        if hasattr(note, "values") and callable(note.values):
            try:
                fields_to_scan = list(note.values())
            except Exception:
                pass
        elif hasattr(note, "fields"):
            fields_to_scan = getattr(note, "fields", [])
        
        active_cloze_nums = set()
        for field_val in fields_to_scan:
            if isinstance(field_val, str):
                for m in re.finditer(r'(?i)\{\{\s*c(\d+)\s*::', field_val):
                    active_cloze_nums.add(int(m.group(1)))
        return active_cloze_nums

    def current_cloze_answer(self, note, card) -> Tuple[str, bool]:
        """Return the current card's cloze answer from any note field.

        The cloze deletion is not guaranteed to live in the first field (some
        note types put it in a later field), so stale-detection must scan every
        field instead of assuming ``fields[0]``.
        """
        if not note or card is None:
            return "", False
        fields_to_scan = []
        if hasattr(note, "values") and callable(note.values):
            try:
                fields_to_scan = list(note.values())
            except Exception:
                fields_to_scan = []
        elif hasattr(note, "fields"):
            fields_to_scan = getattr(note, "fields", [])
        for field_val in fields_to_scan:
            if not isinstance(field_val, str):
                continue
            _, answer, found = self._focus_current_cloze(field_val, card, log_focus=False)
            if found:
                return answer, True
        return "", False

    def purge_orphaned_cloze_keys(self, parsed: dict, note) -> dict:
        """Purges any cN keys from a keyed payload if the corresponding {{cN::}} tag is missing from the note."""
        if not isinstance(parsed, dict) or not note:
            return parsed
        model = note.model() if hasattr(note, "model") and callable(note.model) else None
        model_name = model["name"].lower() if model and isinstance(model, dict) and "name" in model else ""
        is_cloze = model and ("cloze" in model_name or model.get("type") == 1)
        if not is_cloze:
            return parsed
        active_nums = self.get_active_cloze_numbers(note)
        if not active_nums:
            return parsed
        keys_to_remove = []
        for key in parsed.keys():
            m = re.fullmatch(r"c(\d+)", str(key))
            if m:
                num = int(m.group(1))
                if num not in active_nums:
                    keys_to_remove.append(key)
        for k in keys_to_remove:
            del parsed[k]
        return parsed

    def _attach_source_answer(self, note, data: Dict[str, Any], card=None) -> None:
        """Stores the cloze answer the hints were generated from as `_src`.

        Stale-detection (`_answers_match`) compares the *current* cloze text
        against this immutable snapshot instead of the (possibly user-edited)
        `correct_answer`/`options`, so manually edited hints/options are never
        mistaken for stale data.
        """
        if card is None or not isinstance(data, dict):
            return
        card_ord = self._card_ord(card)
        if card_ord is None:
            return
        try:
            model = note.model() if hasattr(note, "model") and callable(note.model) else None
            model_name = model["name"].lower() if model and isinstance(model, dict) and "name" in model else ""
            if not (model and ("cloze" in model_name or model.get("type") == 1)):
                return
            ans, found = self.current_cloze_answer(note, card)
            if found and ans:
                data["_src"] = ans
        except Exception:
            pass

    def _answers_match(self, cloze_answer: str, card_data: dict) -> bool:
        """Checks whether the current cloze text matches the answer snapshot (`_src`).

        Older `_src`-less payloads (legacy data or manually edited data) are never
        invalidated on content matching, since we cannot reliably distinguish an
        intentional edit from stale copy-pasted data without a snapshot.
        """
        if not cloze_answer or not isinstance(card_data, dict):
            return True

        src = card_data.get("_src")
        if not src:
            return True  # No snapshot: trust the stored data.

        clean_current = self._cloze_sig(cloze_answer)
        if not clean_current:
            return True
        return clean_current == self._cloze_sig(src)

    @staticmethod
    def _cloze_sig(text: str) -> str:
        if not text:
            return ""
        return "".join(c for c in re.sub(r"<[^>]+>", "", str(text)).lower().strip() if c.isalnum())

    def _is_keyed_payload(self, payload: Dict[str, Any]) -> bool:
        if not isinstance(payload, dict):
            return False
        if "hints" in payload or "options" in payload or "_skipped" in payload:
            return False
        return any(re.fullmatch(r"c\d+", str(key)) for key in payload.keys())

    def _json_block_has_data_for_card(self, block: str, raw_payload: str, card=None, note=None, count_skipped_as_data=True) -> bool:
        if self.json_class not in block:
            return True

        card_ord = self._card_ord(card)
        if note is None and card is not None and hasattr(card, "note"):
            try:
                note = card.note()
            except Exception:
                note = None
        
        try:
            parsed = self._parse_json_payload(raw_payload)
        except Exception:
            return False

        if not isinstance(parsed, dict) or not parsed:
            return False

        if self._is_keyed_payload(parsed):
            if card_ord is None:
                return any(
                    isinstance(val, dict) and (bool(val.get("hints")) or bool(val.get("options")) or (count_skipped_as_data and bool(val.get("_skipped"))))
                    for val in parsed.values()
                )
            card_key = f"c{card_ord + 1}"
            if card_key not in parsed:
                return False
            card_data = parsed[card_key]
            if not isinstance(card_data, dict):
                return False
            
            has_valid_data = bool(card_data.get("hints")) or bool(card_data.get("options")) or (count_skipped_as_data and bool(card_data.get("_skipped")))
            if not has_valid_data:
                return False

            if note:
                model = note.model() if hasattr(note, "model") and callable(note.model) else None
                model_name = model["name"].lower() if model and isinstance(model, dict) and "name" in model else ""
                is_cloze = model and ("cloze" in model_name or model.get("type") == 1)
                if is_cloze:
                    active_nums = self.get_active_cloze_numbers(note)
                    if active_nums:
                        if (card_ord + 1) not in active_nums:
                            return False
                        
                        if card:
                            cloze_ans, found = self.current_cloze_answer(note, card)
                            if found and not self._answers_match(cloze_ans, card_data):
                                return False

            return True
            
        has_hints = bool(parsed.get("hints")) or bool(parsed.get("options")) or (count_skipped_as_data and bool(parsed.get("_skipped")))
        
        if (
            has_hints
            and not self._block_has_card_scope(block)
            and card_ord is not None
            and card_ord > 0
        ):
            return False
            
        return has_hints

    def _build_html_block(self, data: Dict[str, List[str]], attrs: str = "") -> str:
        if data.get("_skipped"):
             return f'<div class="{self.container_class}" {attrs} data-ai-hints-skipped="true"><hr><i>AI generation skipped for this card.</i></div>'

        hints = data.get("hints", [])
        options = data.get("options", [])
        
        hints_html = ""
        if hints:
            items = "".join([f"<li>{self._safe_hint_item_html(h)}</li>" for h in hints])
            hints_html = f'<b>AI Hints:</b><br><ul class="ai-hints-hint-list">{items}</ul>'
            
        options_html = ""
        if options:
            items = "".join([f"<li>{self._safe_hint_item_html(o)}</li>" for o in options])
            options_html = f'<b>AI Options:</b><br><ul class="ai-hints-list">{items}</ul>'
            
        return f"""
<div class="{self.container_class}" {attrs}>
    <hr>
    {hints_html}
    {options_html}
</div>
"""

    def _safe_hint_item_html(self, value) -> str:
        escaped = html.escape(str(value), quote=True)
        escaped = re.sub(r'&lt;(anki-mathjax)&gt;', r'<\1>', escaped, flags=re.IGNORECASE)
        escaped = re.sub(r'&lt;/(anki-mathjax)&gt;', r'</\1>', escaped, flags=re.IGNORECASE)
        return escaped

    def serialize_json_payload(self, data: dict) -> str:
        """Serializes JSON payload with pretty 2-space indentation, no ASCII encoding, and HTML escaping."""
        pretty_json = json.dumps(data, indent=2, ensure_ascii=False)
        return html.escape(pretty_json, quote=False)

    def format_unformatted_blocks_in_note(self, note, card=None) -> bool:
        """
        Scans all fields of the note for any JSON hints blocks.
        If a block is flat (legacy) or unformatted (compact/escaped), 
        it migrates/formats it, saves the note, and returns True.
        """
        fields = list(note.keys()) if hasattr(note, "keys") else []
        if not fields:
            return False
            
        note_changed = False

        for f_name in fields:
            val = note[f_name]
            if not isinstance(val, str) or self.json_class not in val:
                continue
                
            new_val = val
            field_changed = False
            matches = list(_iter_hint_blocks(val))
            for match in reversed(matches):
                block_html = match.group(0)
                raw_payload = match.group(1)
                try:
                    parsed = self._parse_json_payload(raw_payload)
                    if not isinstance(parsed, dict) or not parsed:
                        continue
                        
                    # 1. Check if it's a legacy flat block (no keys like c1, c2)
                    is_flat = not self._is_keyed_payload(parsed)
                    if is_flat:
                        parsed = {"c1": parsed}
                        
                    # 2. Serialize to pretty format
                    formatted_payload = self.serialize_json_payload(parsed)
                    
                    # 3. If either it was flat, or raw_payload has unicode escapes, or has different whitespace:
                    if is_flat or raw_payload != formatted_payload:
                        # Rebuild the div block
                        new_val = new_val[:match.start(1)] + formatted_payload + new_val[match.end(1):]
                        field_changed = True
                        note_changed = True
                except Exception as e:
                    from .logger import logger
                    logger.error(f"Error checking/formatting JSON block: {e}")
                    
            if field_changed:
                note[f_name] = new_val
                
        return note_changed


def migrate_script_blocks_to_raw(col) -> int:
    """Emergency recovery: convert script-wrapped hint payloads back to raw JSON.

    v8.6.14 wrapped payloads in a nested ``<script type="application/json">``
    so Anki's ``strip_html`` would ignore them.  Anki's contenteditable editor
    strips ``<script>`` elements, leaving empty divs and breaking auto-generation.
    This converts any remaining script-wrapped blocks back to the raw-JSON format
    used by v8.6.13 and earlier.
    """
    import re
    from .logger import logger

    parser = CardParser()
    try:
        nids = col.db.list("select id from notes where flds like '%ai-hints-json%'")
    except Exception:
        nids = col.find_notes('"ai-hints-json"')

    changed = 0
    for nid in nids:
        try:
            note = col.get_note(nid)
            modified = False
            fields = list(note.keys()) if hasattr(note, "keys") else []
            for f_name in fields:
                val = note[f_name]
                if not isinstance(val, str) or parser.json_class not in val:
                    continue
                new_val = val
                for match in reversed(list(_iter_hint_blocks(val))):
                    block_html = match.group(0)
                    if parser.json_class not in block_html:
                        continue
                    raw_payload = match.group(1)
                    if not re.match(
                        r"\s*<script\b[^>]*type\s*=\s*[\"']application/json[\"']",
                        raw_payload,
                        flags=re.IGNORECASE,
                    ):
                        continue
                    try:
                        parsed = parser._parse_json_payload(raw_payload)
                    except Exception:
                        continue
                    if not isinstance(parsed, dict) or not parsed:
                        continue
                    new_payload = parser.serialize_json_payload(parsed)
                    new_val = new_val[: match.start(1)] + new_payload + new_val[match.end(1) :]
                    modified = True
                if new_val != val:
                    note[f_name] = new_val
                    modified = True
            if modified:
                col.update_note(note, skip_undo_entry=True)
                changed += 1
        except Exception as e:
            logger.error(f"AI-Hints: Failed to recover script block in note {nid}: {e}")
    return changed
