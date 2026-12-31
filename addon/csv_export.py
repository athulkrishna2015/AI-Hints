"""CSV export of cards/notes — Qt-free core.

Powers the "Export Cards as CSV..." entries in the AI Hints context
submenus (card browser, browser sidebar groups, home-screen deck
browser). Field values are taken from the stored notes; AI-Hints payload
blocks embedded in those fields are stripped by default so the export
never carries addon data (unless the user unticks the removal option).

Everything here works against duck-typed collection/card/note objects
(``get_card``/``getCard``, ``get_note``/``getNote``, dict-like notes), so
the logic is unit-testable without a running Anki.
"""
import csv
import os
import html as _html
import re
from html.parser import HTMLParser

try:
    from .logger import logger
    # Single source of truth for AI-Hints stripping: the same cleaner that
    # hides payloads from card-browser rows and from third-party addons
    # (AnkiTerminator proxies). Reused here so CSV export, browser preview
    # and Terminator all strip identically (balanced blocks, naked JSON,
    # cloze-safe).
    from .patches.anki_terminator_patch import clean_ai_hints_from_text
except Exception:  # pragma: no cover - import fallback for direct scripts
    import logging

    logger = logging.getLogger("AI-Hints")

    def clean_ai_hints_from_text(text):
        return text.strip() if isinstance(text, str) else text

try:
    from .config_io import escape_search_quoted
except Exception:  # pragma: no cover
    def escape_search_quoted(text):
        return str(text).replace("\\", "\\\\").replace('"', '\\"')


SCOPE_SELECTED = "selected"
SCOPE_DECK = "deck"
SCOPE_TAG = "tag"
SCOPE_SEARCH = "search"
EXPORT_SCOPES = (SCOPE_SELECTED, SCOPE_DECK, SCOPE_TAG, SCOPE_SEARCH)

_PREFS_FILE = "export_csv_prefs.json"

class ExportOptions:
    """User choices from the export dialog."""

    def __init__(self, fields=None, remove_ai_hints=True, plain_text=False,
                 per_note=False, include_tags=False, include_deck=False,
                 include_note_type=False, include_card_id=False,
                 include_note_id=False, include_guid=False,
                 include_header=True, delimiter=","):
        self.fields = list(fields) if fields is not None else None
        self.remove_ai_hints = bool(remove_ai_hints)
        self.plain_text = bool(plain_text)
        self.per_note = bool(per_note)
        self.include_tags = bool(include_tags)
        self.include_deck = bool(include_deck)
        self.include_note_type = bool(include_note_type)
        self.include_card_id = bool(include_card_id)
        self.include_note_id = bool(include_note_id)
        self.include_guid = bool(include_guid)
        self.include_header = bool(include_header)
        # Delimiters importers auto-detect (Anki importer + CSV Import+):
        # comma, semicolon, tab, pipe. Anything else falls back to comma.
        self.delimiter = delimiter if delimiter in (",", ";", "\t", "|") else ","

    def to_prefs(self):
        return {
            "fields": self.fields,
            "remove_ai_hints": self.remove_ai_hints,
            "plain_text": self.plain_text,
            "per_note": self.per_note,
            "include_tags": self.include_tags,
            "include_deck": self.include_deck,
            "include_note_type": self.include_note_type,
            "include_card_id": self.include_card_id,
            "include_note_id": self.include_note_id,
            "include_guid": self.include_guid,
            "include_header": self.include_header,
            "delimiter": self.delimiter,
        }

    @classmethod
    def from_prefs(cls, prefs):
        prefs = prefs if isinstance(prefs, dict) else {}
        return cls(
            fields=prefs.get("fields") if isinstance(prefs.get("fields"), list) else None,
            remove_ai_hints=prefs.get("remove_ai_hints", True),
            plain_text=prefs.get("plain_text", False),
            per_note=prefs.get("per_note", False),
            include_tags=prefs.get("include_tags", False),
            include_deck=prefs.get("include_deck", False),
            include_note_type=prefs.get("include_note_type", False),
            include_card_id=prefs.get("include_card_id", False),
            include_note_id=prefs.get("include_note_id", False),
            include_guid=prefs.get("include_guid", False),
            include_header=prefs.get("include_header", True),
            delimiter=prefs.get("delimiter", ","),
        )


# ---------------------------------------------------------------------------
# Collection access helpers (duck-typed: real Anki + test fakes)
# ---------------------------------------------------------------------------

def get_card(col, card_id):
    fn = getattr(col, "get_card", None) or getattr(col, "getCard", None)
    if not callable(fn):
        return None
    try:
        return fn(card_id)
    except Exception:
        return None


def get_note(col, note_id):
    fn = getattr(col, "get_note", None) or getattr(col, "getNote", None)
    if not callable(fn):
        return None
    try:
        return fn(note_id)
    except Exception:
        return None


def note_field_names(note):
    try:
        return list(note.keys())
    except Exception:
        return []


def note_type_name(col, note):
    for attr in ("note_type", "notetype"):
        val = getattr(note, attr, None)
        try:
            resolved = val() if callable(val) else val
        except Exception:
            resolved = None
        if isinstance(resolved, dict) and resolved.get("name"):
            return str(resolved["name"])
        if resolved is not None and getattr(resolved, "name", None):
            return str(resolved.name)
    model_fn = getattr(note, "model", None)
    if callable(model_fn):
        try:
            model = model_fn()
        except Exception:
            model = None
        if isinstance(model, dict) and model.get("name"):
            return str(model["name"])
    mid = getattr(note, "mid", None) or getattr(note, "nt_id", None)
    models = getattr(col, "models", None)
    get_model = getattr(models, "get", None) if models is not None else None
    if mid is not None and callable(get_model):
        try:
            model = get_model(mid)
        except Exception:
            model = None
        if isinstance(model, dict) and model.get("name"):
            return str(model["name"])
    return ""


def deck_name_for_card(col, card):
    did = getattr(card, "did", None)
    if did is None:
        return ""
    decks = getattr(col, "decks", None)
    name_fn = getattr(decks, "name", None) if decks is not None else None
    if callable(name_fn):
        try:
            name = name_fn(did)
        except Exception:
            name = None
        if name:
            return str(name)
    get_fn = getattr(decks, "get", None) if decks is not None else None
    if callable(get_fn):
        try:
            deck = get_fn(did)
        except Exception:
            deck = None
        if isinstance(deck, dict) and deck.get("name"):
            return str(deck["name"])
    return str(did)


def list_deck_names(col):
    decks = getattr(col, "decks", None)
    for meth in ("all_names_and_ids", "all_names"):
        fn = getattr(decks, meth, None) if decks is not None else None
        if callable(fn):
            try:
                result = fn()
            except Exception:
                continue
            names = []
            for item in result or []:
                # Real Anki returns protobuf DeckNameId objects (.name/.id);
                # str() on those yields multi-line "id: …\nname: …" text.
                # Legacy/fake APIs may give dicts, (name, id) tuples, objects
                # with .name, or plain strings.
                if isinstance(item, dict):
                    name = item.get("name")
                elif isinstance(item, (list, tuple)):
                    name = item[0] if item else None
                else:
                    name = getattr(item, "name", None) or str(item)
                if name:
                    names.append(str(name))
            return names
    return []


def list_tag_names(col):
    fn = getattr(col, "get_tags", None)
    if callable(fn):
        try:
            return [str(t) for t in (fn() or [])]
        except Exception:
            return []
    return []


# ---------------------------------------------------------------------------
# Scope resolution
# ---------------------------------------------------------------------------

def normalize_tag(tag):
    tag = str(tag or "").strip()
    if tag.lower().startswith("tag:"):
        tag = tag[4:].strip()
    if len(tag) >= 2 and tag[0] == '"' and tag[-1] == '"':
        tag = tag[1:-1]
    return tag.strip()


def card_ids_for_scope(col, scope, value=None, selected_ids=None):
    """Resolve a UI scope to card ids using the collection search."""
    if scope == SCOPE_SELECTED:
        return list(selected_ids or [])
    if scope == SCOPE_DECK:
        name = str(value or "").strip()
        if not name:
            return []
        # deck:"..." also matches subdecks of the named deck.
        return list(col.find_cards(f'deck:"{escape_search_quoted(name)}"'))
    if scope == SCOPE_TAG:
        tag = normalize_tag(value)
        if not tag:
            return []
        return list(col.find_cards(f'tag:"{escape_search_quoted(tag)}"'))
    if scope == SCOPE_SEARCH:
        query = str(value or "").strip()
        if not query:
            return []
        return list(col.find_cards(query))
    return []


def scope_label(scope, value=None, selected_ids=None):
    if scope == SCOPE_SELECTED:
        n = len(selected_ids or [])
        return f"selected cards ({n})"
    if scope == SCOPE_DECK:
        return f'deck "{value}" (including subdecks)'
    if scope == SCOPE_TAG:
        return f'tag "{normalize_tag(value)}"'
    if scope == SCOPE_SEARCH:
        return f"search: {value}"
    return str(scope)


_DECK_SEARCH_RE = re.compile(r'^deck:"((?:\\.|[^"])*)"$')
_TAG_SEARCH_RE = re.compile(r'^tag:(?:"([^"]+)"|([^\s"]+))$')


def parse_sidebar_search(search_string):
    """Map a browser-sidebar node's search string to an export scope.

    Returns (scope, value); (None, None) when the node is neither a plain
    deck nor a plain tag group.
    """
    text = str(search_string or "").strip()
    m = _DECK_SEARCH_RE.match(text)
    if m:
        return SCOPE_DECK, re.sub(r"\\(.)", r"\1", m.group(1))
    m = _TAG_SEARCH_RE.match(text)
    if m:
        val = m.group(1) or m.group(2)
        if val:
            return SCOPE_TAG, val
    return None, None


# ---------------------------------------------------------------------------
# Field value cleanup
# ---------------------------------------------------------------------------

_BLOCK_TAGS_END_NEWLINE = {
    "p", "div", "li", "tr", "hr", "h1", "h2", "h3", "h4", "h5", "h6",
    "blockquote", "section", "article",
}
_SKIP_CONTENT_TAGS = {"script", "style"}


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_CONTENT_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "br":
            self.parts.append("\n")
        elif tag in _BLOCK_TAGS_END_NEWLINE:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if self._skip_depth:
            return
        if tag in ("br", "hr"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP_CONTENT_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if tag in ("td", "th"):
            self.parts.append(" ")
        elif tag in _BLOCK_TAGS_END_NEWLINE:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip_depth:
            self.parts.append(data)


def html_to_text(value):
    """Convert an Anki field's HTML to plain text (tags dropped, block
    breaks and <br> become newlines, entities unescaped)."""
    text = str(value or "")
    if "<" not in text and "&" not in text:
        return text
    parser = _TextExtractor()
    try:
        parser.feed(text)
        parser.close()
        out = "".join(parser.parts)
    except Exception:
        out = _html.unescape(re.sub(r"<[^>]+>", "", text))
    out = re.sub(r"\n{3,}", "\n\n", out)
    lines = [line.rstrip() for line in out.split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def clean_field_value(value, options):
    text = "" if value is None else str(value)
    if getattr(options, "remove_ai_hints", True):
        text = clean_ai_hints_from_text(text)
    if getattr(options, "plain_text", False):
        text = html_to_text(text)
    return text


# ---------------------------------------------------------------------------
# Row building / writing
# ---------------------------------------------------------------------------

def _collect_pairs(col, card_ids, per_note=False):
    """Load (card, note) pairs once per note; returns (pairs, skipped)."""
    pairs = []
    skipped = 0
    notes_by_id = {}
    seen_nids = set()
    for cid in card_ids or []:
        card = get_card(col, cid)
        if card is None:
            skipped += 1
            continue
        nid = getattr(card, "nid", None)
        if per_note and nid is not None and nid in seen_nids:
            continue
        if nid is not None and nid in notes_by_id:
            note = notes_by_id[nid]
        else:
            note = None
            if nid is not None:
                note = get_note(col, nid)
            if note is None:
                # Fakes / legacy APIs may hang the note off the card.
                note_fn = getattr(card, "note", None)
                if callable(note_fn):
                    try:
                        note = note_fn()
                    except Exception:
                        note = None
            if nid is not None:
                notes_by_id[nid] = note
        if note is None:
            skipped += 1
            continue
        if nid is not None:
            seen_nids.add(nid)
        pairs.append((card, note))
    return pairs, skipped


def discover_fields(col, card_ids, sample_limit=200):
    """Union of field names over the first notes in scope (order-stable)."""
    fields = []
    seen_fields = set()
    seen_nids = set()
    sampled = 0
    for cid in card_ids or []:
        if sampled >= sample_limit:
            break
        card = get_card(col, cid)
        if card is None:
            continue
        nid = getattr(card, "nid", None)
        if nid is not None:
            if nid in seen_nids:
                continue
            seen_nids.add(nid)
        note = get_note(col, nid) if nid is not None else None
        if note is None:
            note_fn = getattr(card, "note", None)
            if callable(note_fn):
                try:
                    note = note_fn()
                except Exception:
                    note = None
        if note is None:
            continue
        sampled += 1
        for name in note_field_names(note):
            if name not in seen_fields:
                seen_fields.add(name)
                fields.append(name)
    return fields


def build_rows(col, card_ids, options):
    """Return (headers, rows, skipped) for the given card ids/options."""
    options = options or ExportOptions()
    pairs, skipped = _collect_pairs(col, card_ids, per_note=options.per_note)
    if options.fields is not None:
        fields = list(options.fields)
    else:
        fields = []
        seen = set()
        for _card, note in pairs:
            for name in note_field_names(note):
                if name not in seen:
                    seen.add(name)
                    fields.append(name)

    # Column order is importer-oriented: note fields first (positional
    # importers map them in order), then optional metadata, with Tags
    # LAST — CSV Import+'s positional mode treats the trailing extra
    # column as tags, and both importers let users map the "Tags"/"GUID"
    # columns (Anki's importer matches updates by GUID when mapped).
    meta_headers = []
    if options.include_note_type:
        meta_headers.append("Note Type")
    if options.include_deck:
        meta_headers.append("Deck")
    if options.include_card_id:
        meta_headers.append("Card ID")
    if options.include_note_id:
        meta_headers.append("Note ID")
    if options.include_guid:
        meta_headers.append("GUID")
    if options.include_tags:
        meta_headers.append("Tags")
    headers = fields + meta_headers

    rows = []
    for card, note in pairs:
        row = []
        for name in fields:
            try:
                value = note[name]
            except Exception:
                value = ""
            row.append(clean_field_value(value, options))
        if options.include_note_type:
            row.append(note_type_name(col, note))
        if options.include_deck:
            row.append(deck_name_for_card(col, card))
        if options.include_card_id:
            row.append(str(getattr(card, "id", "") or ""))
        if options.include_note_id:
            row.append(str(getattr(note, "id", None) or getattr(card, "nid", "") or ""))
        if options.include_guid:
            row.append(str(getattr(note, "guid", "") or ""))
        if options.include_tags:
            tags = getattr(note, "tags", None) or []
            row.append(" ".join(str(t) for t in tags))
        rows.append(row)
    return headers, rows, skipped


def write_csv(col, card_ids, path, options=None, progress_cb=None):
    """Export *card_ids* to *path*; returns a stats dict."""
    import tempfile
    options = options or ExportOptions()
    card_ids = list(card_ids or [])
    headers, rows, skipped = build_rows(col, card_ids, options)
    if not headers:
        raise ValueError("No fields selected for export.")
    # Plain UTF-8 with NO BOM: importers that try UTF-8 before UTF-8-SIG
    # (e.g. CSV Import+) would otherwise see the first header cell as
    # "\ufeffFront" and fail to map the first column to its field.
    tmp_dir = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp_path = tempfile.mkstemp(dir=tmp_dir, prefix=".tmp-export-", suffix=".csv")
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh, delimiter=options.delimiter)
            if options.include_header:
                writer.writerow(headers)
            for idx, row in enumerate(rows, 1):
                writer.writerow(row)
                if progress_cb is not None:
                    try:
                        progress_cb(idx, len(rows))
                    except Exception:
                        pass
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    try:
        logger.info(
            f"AI-Hints: Exported {len(rows)} row(s) ({options.fields or 'all fields'}) "
            f"to {path} (skipped {skipped} missing card/note(s))."
        )
    except Exception:
        pass
    return {
        "path": path,
        "rows": len(rows),
        "cards": len(list(card_ids or [])),
        "skipped": skipped,
        "headers": headers,
    }


# ---------------------------------------------------------------------------
# Preferences sidecar (last dialog choices; never touches addon config)
# ---------------------------------------------------------------------------

def _prefs_path():
    try:
        from .config_io import read_json_file, resolve_data_file
        return resolve_data_file(_PREFS_FILE), read_json_file
    except Exception:
        return None, None


def load_export_prefs():
    path, read_json_file = _prefs_path()
    if not path or read_json_file is None:
        return {}
    try:
        data = read_json_file(path, {})
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_export_prefs(prefs):
    path, _ = _prefs_path()
    if not path:
        return
    try:
        from .config_io import atomic_write_json
        atomic_write_json(path, prefs or {})
    except Exception:
        pass
