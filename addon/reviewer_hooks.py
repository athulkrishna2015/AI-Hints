import os
import json
import re
import time
import sys
from anki.errors import NotFoundError
from aqt import mw, gui_hooks
from aqt.qt import QMessageBox, QMenu, QAction, QPoint, Qt, QDialog, QVBoxLayout, QTimer
from .logger import logger, info, tooltip, state
from .config_io import escape_search_quoted
from .card_parser import _iter_hint_blocks as _cp_iter_hint_blocks
from .card_parser import _json_size_depth_guard as _cp_json_guard

ADDON_PACKAGE = __name__.split(".")[0]


def _get_config():
    """Cached add-on config for the card-show hot path.

    mw.addonManager.getConfig() re-parses meta.json (potentially hundreds
    of KB) on every call; the show pipeline called it 10+ times per card
    on the main thread. get_cached_config() serves a stat-validated cache
    in production and falls through to getConfig() under test mocks.
    """
    from .config_io import get_cached_config
    return get_cached_config(ADDON_PACKAGE)

def _safe_loads(raw):
    """Guarded json.loads for AI payloads extracted from cards/bridge messages.

    Huge or deeply-nested blobs stall the UI for seconds (C scanner holds the GIL)
    and can abort the process via unbounded recursion. Refuse them instead.
    """
    s = str(raw) if raw is not None else ""
    try:
        _cp_json_guard(s)
    except ValueError as e:
        logger.info(f"AI-Hints: refused JSON parse, {e}")
        raise
    return json.loads(s)

# Lazy imports for helper types
def CardParser(*args, **kwargs):
    from .card_parser import CardParser as ActualCardParser
    return ActualCardParser(*args, **kwargs)

def AIClient(*args, **kwargs):
    from .ai_client import AIClient as ActualAIClient
    return ActualAIClient(*args, **kwargs)

def initialize_batch_manager(*args, **kwargs):
    from .batch_manager import initialize_batch_manager as actual_init
    return actual_init(*args, **kwargs)

def register_network_state_callback(*args, **kwargs):
    from .ai_client import register_network_state_callback as actual_register
    return actual_register(*args, **kwargs)

_hooks_registered = False
_generating_card_ids = set()
# Cards whose note has no usable cloze content right now. Pre-gen must not
# hammer them in a loop (they can never produce hints) — skip for a cooldown.
_pregen_contentless_until: dict = {}
PREGEN_CONTENTLESS_COOLDOWN_SECONDS = 1800
# Monotonic per-card generation ownership. Cancelling/superseding an attempt
# invalidates its token so late provider/linger completions cannot write.
_generation_tokens = {}
_generation_serial = 0


def _next_generation_token(card_id):
    global _generation_serial
    _generation_serial += 1
    token = _generation_serial
    _generation_tokens[card_id] = token
    return token


def _generation_is_current(card_id, token):
    return _generation_tokens.get(card_id) == token


def _schedule_generation_done(card_id, on_done, result, token=None):
    """Deliver a finished generation to the main thread.

    If scheduling itself fails (e.g. profile closing), clear the
    generating/token state here — otherwise the card stays in
    _generating_card_ids forever and every later generation attempt
    for it early-returns as "already generating". When a token is given,
    only clear state if it still belongs to this attempt: a stale
    worker's failed scheduling must not retire a newer attempt's token.
    """
    try:
        mw.taskman.run_on_main(lambda: on_done(result))
    except Exception:
        if token is None or _generation_tokens.get(card_id) == token:
            _generating_card_ids.discard(card_id)
            _generation_tokens.pop(card_id, None)


def _pregen_data_matches_card(card, data, parser):
    """Validate disk-cache entries against the exact prompt source when known."""
    if not isinstance(data, dict) or "_pregen_front" not in data or "_pregen_back" not in data:
        # Older cache entries did not retain the prompt snapshot. Preserve their
        # compatibility; newly generated entries always carry both values.
        return True
    return _pregen_source_is_current(card, data.get("_pregen_front", ""), data.get("_pregen_back", ""), parser)


def _pregen_source_is_current(card, expected_front, expected_back, parser):
    """Validate cached data against its original prompt before reusing it."""
    try:
        fresh_card = mw.col.get_card(card.id)
        front, back = parser.get_note_content(fresh_card.note(), fresh_card)
        return front == expected_front and back == expected_back
    except Exception as e:
        logger.info(f"AI-Hints: Could not verify cached pregen source for card {card.id}: {e}")
        return False


def _strip_pregen_source(data):
    if isinstance(data, dict):
        data.pop("_pregen_front", None)
        data.pop("_pregen_back", None)
    return data
# Card whose generation was aborted because the network was down; retried as soon
# as connectivity returns so a card is never left permanently un-generated.
_network_paused_card = None
_just_generated_card_ids = set()
_just_cleared_card_ids = set()

import os, json
from collections import UserDict

class PregenCache(UserDict):
    """Disk-backed dictionary to persist pre-generated data across Anki sessions."""
    _MAX_ENTRIES = 500

    def __init__(self, filepath):
        super().__init__()
        self.filepath = filepath
        import threading as _threading
        self._save_lock = _threading.Lock()
        self._save_gen = 0
        self.load()

    def load(self):
        try:
            if os.path.exists(self.filepath):
                with open(self.filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.data = {int(k) if k.isdigit() else k: v for k, v in data.items()}
        except Exception as e:
            from .logger import logger
            logger.error(f"Failed to load pregen cache: {e}")

    def save(self):
        import threading as _threading
        with self._save_lock:
            self._save_gen += 1
            my_gen = self._save_gen
            snapshot = {str(k): v for k, v in list(self.data.items())}
        path = self.filepath
        def _write():
            # Serialize writers and skip superseded snapshots: without the
            # generation check, a delayed older save thread could overwrite
            # a newer cache file with stale contents.
            with self._save_lock:
                if my_gen != self._save_gen:
                    return
                try:
                    from .config_io import atomic_write_json
                    atomic_write_json(path, snapshot)
                except Exception as e:
                    from .logger import logger
                    logger.error(f"Failed to save pregen cache: {e}")
        t = _threading.Thread(target=_write, daemon=True)
        t.start()
        return t

    def __setitem__(self, key, value):
        super().__setitem__(key, value)
        while len(self.data) > self._MAX_ENTRIES:
            del self.data[next(iter(self.data))]
        self.save()

    def __delitem__(self, key):
        super().__delitem__(key)
        self.save()

    def pop(self, key, default=None):
        if key in self.data:
            val = super().pop(key)
            self.save()
            return val
        return default

    def clear(self):
        super().clear()
        self.save()

_pregenerated_data = None


def _get_pregenerated_data() -> PregenCache:
    """Lazily create the pregen cache, stored in the profile data dir
    (migrated from the addon folder on first use) so it survives updates."""
    global _pregenerated_data
    if _pregenerated_data is None:
        try:
            from .config_io import resolve_data_file

            path = resolve_data_file("pregen_cache.json")
        except Exception:
            path = os.path.join(os.path.dirname(__file__), "pregen_cache.json")
        _pregenerated_data = PregenCache(path)
    return _pregenerated_data

_generated_hint_cache = {}
_popup_dialog_instance = None
MAX_HINT_CACHE_SIZE = 200

_review_token = 0
_last_undo_time = 0

# ---- AI-update undo stack (Ctrl+Alt+Z in the reviewer) ----------------------
# Before every AI write that replaces existing data we snapshot the previous
# per-card JSON block (or None when the card had NO AI data yet). Popping
# restores step-by-step: replaced result -> ... -> original value.
MAX_AI_UNDO_STACK = 50
_ai_undo_stack = []  # [{"card_id": int, "note_id": int, "field_idx": int, "block_html": str|None}]
# Displaced states from undos; Ctrl+Alt+Shift+Z walks forward again.
_ai_redo_stack = []
_reviewer_is_ending = False

_css_cache = None
_js_cache = None

# Cache for find_hints_block results, keyed on (note.id, note.mod).
# Avoids redundant regex scans of all note fields when the same note is
# accessed multiple times within the same card-show pipeline
# (webview_will_set_content → _trigger_frontend_setup → card_has_hints).
_HINTS_BLOCK_CACHE: dict = {}
_HINTS_BLOCK_CACHE_MAX = 50

def _cached_find_hints_block(parser, note, card):
    """find_hints_block with a cache keyed on note id + field CONTENT + ord.

    Anki's note.mod has 1-second resolution, so an edit made during review
    (e.g. adding a new cloze) can keep the same mod value as the pre-edit
    state. Keying on note.mod alone therefore let a stale block from a
    previously viewed card "bleed" into the edited card. Hashing the actual
    field content makes the cache invalid the instant the text changes.
    """
    try:
        note_id = getattr(note, "id", None)
        if note_id is not None:
            try:
                fields = list(note.values()) if hasattr(note, "values") else list(getattr(note, "fields", []))
            except Exception:
                fields = []
            # Cheap order-sensitive fingerprint of the note content.
            content_key = hash(tuple(str(f) for f in fields))
            cache_key = (note_id, content_key, getattr(card, "ord", None))
            hit = _HINTS_BLOCK_CACHE.get(cache_key)
            if hit is not None:
                # Sentinel: we cached a "no block" result as the empty string
                return hit if hit != "" else None
    except Exception:
        cache_key = None

    result = parser.find_hints_block(note, card)

    try:
        if cache_key is not None:
            # Evict oldest entries if we hit the cap
            while len(_HINTS_BLOCK_CACHE) >= _HINTS_BLOCK_CACHE_MAX:
                _HINTS_BLOCK_CACHE.pop(next(iter(_HINTS_BLOCK_CACHE)))
            _HINTS_BLOCK_CACHE[cache_key] = result if result is not None else ""
    except Exception:
        pass

    return result

# Notes whose blocks have already been format-checked for their exact
# current content. The check itself (parse + re-serialize every block)
# ran on the main thread inside webview_will_set_content on EVERY show;
# keying on a content hash makes repeat shows of unchanged notes free,
# while any edit changes the hash and re-triggers the check once.
_FORMATTED_CHECKED: dict = {}
_FORMATTED_CHECKED_MAX = 200


def _format_blocks_once(parser, note, card):
    try:
        note_id = getattr(note, "id", None)
        fields = list(note.values()) if hasattr(note, "values") else list(getattr(note, "fields", []))
        key = (note_id, hash(tuple(str(f) for f in fields))) if note_id is not None else None
    except Exception:
        key = None
    if key is not None and key in _FORMATTED_CHECKED:
        return False
    changed = parser.format_unformatted_blocks_in_note(note, card)
    if key is not None:
        if len(_FORMATTED_CHECKED) >= _FORMATTED_CHECKED_MAX:
            _FORMATTED_CHECKED.clear()
        _FORMATTED_CHECKED[key] = True
    return changed


def _invalidate_hints_block_cache(note=None):
    """Drop all or one entry from the block-result cache after a write."""
    if note is None:
        _HINTS_BLOCK_CACHE.clear()
        return
    try:
        note_id = getattr(note, "id", None)
        if note_id is not None:
            for key in list(_HINTS_BLOCK_CACHE.keys()):
                if key[0] == note_id:
                    del _HINTS_BLOCK_CACHE[key]
    except Exception:
        pass

# Addon version loaded once at import time
_ADDON_VERSION: str = ""
try:
    _addon_dir = os.path.dirname(__file__)
    with open(os.path.join(_addon_dir, "VERSION"), "r", encoding="utf-8") as _vf:
        _ADDON_VERSION = _vf.read().strip()
except Exception:
    pass

def get_addon_version() -> str:
    """Return the addon version string (e.g. '1.4.2')."""
    return _ADDON_VERSION

def _note_set_tag(note, tag: str, add: bool) -> bool:
    """Add or remove a tag from a note. Returns True if the note was changed."""
    if not tag:
        return False
    try:
        tags = note.tags
        has_tag = any(t == tag or t.lower() == tag.lower() for t in tags)
        if add and not has_tag:
            note.tags.append(tag)
            return True
        elif not add and has_tag:
            note.tags = [t for t in tags if t.lower() != tag.lower()]
            return True
    except Exception as e:
        logger.error(f"AI-Hints: Failed to modify tag '{tag}' on note: {e}")
    return False

def _apply_results_to_card(card, data, is_manual=True, web=None, skip_redraw=False, update_ui=True, skip_undo_snapshot=False):
    # NOTE: skip_undo_snapshot is deprecated and ignored — background writes
    # (pregen direct-save, moved-on completions) are undoable per card.
    _ = skip_undo_snapshot
    if not card or not data:
        return False

    # Force reload fresh objects from the collection on the main thread 
    # to ensure we are not working with stale/pre-Undo data.
    try:
        fresh_card = mw.col.get_card(card.id)
        note = fresh_card.note()
    except Exception as e:
        logger.error(f"AI-Hints: Could not reload card {card.id} for saving: {e}")
        return False

    if web is None:
        web = getattr(mw.reviewer, "web", None)

    config = _get_config() or {}

    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )
    
    data = parser.normalize_hint_data(data)
    if _ADDON_VERSION:
        data["_version"] = _ADDON_VERSION
        
    logger.debug(
        f"AI-Hints: Applying data to card {fresh_card.id} (Note {note.id}, Ord {fresh_card.ord}, Model {data.get('_model', 'unknown')})"
    )
        
    toggles = {
        "show_hints_button": config.get("show_hints_button", True),
        "show_options_button": config.get("show_options_button", True)
    }
    
    if config.get("debug_logging", False):
        try:
            current_id = (mw.reviewer.card.id if mw.reviewer and mw.reviewer.card else None)
            if isinstance(data, dict):
                keys = ", ".join(str(k) for k in data.keys())
                keyed = any(isinstance(v, dict) for v in data.values())
                src_present = bool(data.get("_src"))
                per_key = ""
                if keyed:
                    per_key = ", ".join(
                        f"{k}:src={'Y' if isinstance(v, dict) and v.get('_src') else 'N'}"
                        for k, v in data.items()
                    )
                else:
                    per_key = f"src={'Y' if src_present else 'N'}"
            else:
                keys, per_key = "n/a", "n/a"
            logger.info(
                f"[BLEED-WRITE] target card={fresh_card.id} ord={fresh_card.ord} note={note.id} "
                f"reviewer_card={current_id} match={current_id == fresh_card.id} "
                f"gtype={data.get('_generation_type', '?') if isinstance(data, dict) else '?'} "
                f"keys=[{keys}] {per_key}"
            )
        except Exception as e:
            try:
                logger.info(f"[BLEED-WRITE] dump failed: {e!r}")
            except Exception:
                pass
    
    # Snapshot the pre-write state so Ctrl+Alt+Z can step back through
    # AI updates (replaced result -> ... -> original value).
    # This includes background saves (moved-on generations, direct pregen):
    # the stack is per-card, so a silent write to card B stays undoable/
    # redoable when the user later reviews B. Anki's native undo is never
    # touched either way. `skip_undo_snapshot` is kept as a deprecated no-op
    # for backward compatibility and is intentionally ignored.
    _pre_snap = None
    _pre_snap_ok = False
    try:
        _pre_snap = _capture_ai_snapshot(fresh_card)
        _pre_snap_ok = True
    except Exception as snap_err:
        logger.debug(f"AI-Hints: pre-write snapshot skipped: {snap_err}")

    if parser.update_note_with_hints(note, data, toggles, fresh_card):
        if _pre_snap_ok:
            try:
                _clear_redo_for_card(fresh_card.id)  # fresh write diverges history
                _push_ai_undo({
                    "card_id": fresh_card.id,
                    "note_id": note.id,
                    "field_idx": (_pre_snap or {}).get("field_idx", 0),
                    "block_html": (_pre_snap or {}).get("block_html"),
                })
            except Exception as snap_err:
                logger.debug(f"AI-Hints: undo push skipped: {snap_err}")
        logger.info(f"AI-Hints: Updating database for card {fresh_card.id} (Note {note.id}, Ord {fresh_card.ord}) with new hints.")
        # Apply note tags based on config
        _config = config  # already loaded above
        is_skipped = bool(data.get("_skipped"))
        has_hints = bool(data.get("hints") or data.get("options"))
        if _config.get("tag_hinted_notes", False):
            hint_tag = _config.get("hint_tag", "ai-hints") or "ai-hints"
            _note_set_tag(note, hint_tag, has_hints and not is_skipped)
        if _config.get("tag_skipped_notes", True):
            skip_tag = _config.get("skip_tag", "ai-hints::skipped") or "ai-hints::skipped"
            _note_set_tag(note, skip_tag, is_skipped)
        
        mw.col.update_note(note)
        _invalidate_hints_block_cache(note)
        _remember_generated_hints(fresh_card, data, toggles)
        _just_generated_card_ids.add(fresh_card.id)
        
        # Update UI if we are still on the card in this webview
        if web and update_ui:
            if skip_redraw:
                _push_hint_data_to_frontend(web, fresh_card, data, is_manual=is_manual)
            else:
                # History-aware refresh: manual regenerate keeps the 51b68ea
                # refresh+JS path so the card visibly updates without a flash
                # race. Autogen uses a full refresh (495c166/e7b2043) so the
                # compiled card HTML already contains the hints — no JS patch
                # needed, matching the pregen race fix.
                try:
                    refresh_current_card(card=fresh_card, web=web)
                except Exception as e:
                    logger.error(f"AI-Hints card refresh failed: {e}")
                    _push_hint_data_to_frontend(web, fresh_card, data, is_manual=is_manual)
                    return True
                if is_manual:
                    _push_hint_data_to_frontend(web, fresh_card, data, is_manual=is_manual)

        return True
    return False

def _trigger_next_pregeneration(current_card_id=None):
    config = _get_config() or {}
    if not config.get("auto_generate_new", False) or not config.get("pre_generate_next", True):
        return

    # Use provided ID or fallback to reviewer
    if current_card_id is None:
        current_card_id = mw.reviewer.card.id if (mw.reviewer and mw.reviewer.card) else None
        
    if current_card_id and current_card_id in _generating_card_ids:
        logger.debug("AI-Hints pre-gen: Skipping because the current card is actively generating.")
        return

    client = AIClient(config, is_pregen=True)
    if "unittest" not in sys.modules and not client.is_network_available():
        logger.debug("AI-Hints pre-gen: Network offline; waiting for the network monitor.")
        return

    try:
        pregen_limit = int(config.get("pre_generate_count", 3))
    except (TypeError, ValueError, OverflowError):
        pregen_limit = 3
    if pregen_limit < 0:
        pregen_limit = 0

    # Check if our active pre-generations already reach the limit
    active_pregen_count = len([cid for cid in _generating_card_ids if cid != current_card_id])
    if active_pregen_count >= pregen_limit:
        logger.debug(f"AI-Hints pre-gen: Skipping because active pre-generations ({active_pregen_count}) reached limit ({pregen_limit}).")
        return

    def _task():
        try:
            # SAFETY: Do NOT use mw.col.sched.getCard() here. In v3 scheduler, getCard() 
            # actually takes the card from the queue. Calling it twice (here and then 
            # by the actual reviewer) causes the card to be skipped by the user.
            
            next_card = None
            if hasattr(mw.col.sched, "get_queued_cards"):
                # Modern Anki (2.1.49+) with v3 scheduler
                try:
                    # Fetch enough queued cards to cover our pregen limit plus current card
                    fetch_depth = max(5, pregen_limit + 4)
                    queued = mw.col.sched.get_queued_cards(fetch_limit=fetch_depth)
                except TypeError:
                    # Fallback for versions where positional or keyword arguments differ
                    try:
                        queued = mw.col.sched.get_queued_cards()
                    except Exception as e:
                        logger.debug(f"AI-Hints pre-gen: get_queued_cards failed: {e}")
                        return
                
                if queued:
                    # In modern Anki, get_queued_cards returns a QueuedCards protobuf object
                    # which has a 'cards' attribute. In older versions or mocks it might be a list.
                    cards = getattr(queued, "cards", queued)
                    if cards and len(cards) > 0:
                        prepared_count = 0
                        scan_reasons = []  # diagnostic: why each queued card was skipped
                        for first_item in cards:
                            cid = getattr(first_item, "card_id", None)
                            if cid is None:
                                # Protobuf version: QueuedCard.card.id
                                inner_card = getattr(first_item, "card", None)
                                cid = getattr(inner_card, "id", None)
                            
                            if cid:
                                # Skip if it's the current card
                                if current_card_id and cid == current_card_id:
                                    scan_reasons.append(f"{cid}:current")
                                    continue
                                
                                try:
                                    card = mw.col.get_card(cid)
                                except NotFoundError:
                                    # Queued snapshot may reference a card deleted since.
                                    logger.debug(f"AI-Hints pre-gen: queued card {cid} no longer exists; skipping.")
                                    continue
                                if not card:
                                    continue

                                # Skip cards that recently had no usable cloze
                                # content — otherwise a single contentless card
                                # keeps getting picked and blocks the whole buffer.
                                until = _pregen_contentless_until.get(cid, 0)
                                if until > time.time():
                                    logger.debug(
                                        f"AI-Hints pre-gen: skipping contentless card {cid} (cooldown)."
                                    )
                                    scan_reasons.append(f"{cid}:contentless")
                                    continue

                                if _card_is_skipped(card):
                                    # Deliberately skipped cards are covered: never pre-generate for them.
                                    scan_reasons.append(f"{cid}:skipped")
                                    continue

                                if card_has_hints(card):
                                    # We also need to be sure that the existing hints actually cover
                                    # this specific card's cloze (if it's a cloze card).
                                    # card_has_hints checks if there is ANY block matching the card.
                                    # For keyed blocks, we should check if this specific cloze ord is covered.
                                    card_ord = getattr(card, "ord", None)
                                    parser = CardParser(
                                        mathjax_format=config.get("mathjax_format", "delimiters"),
                                        fix_latex=config.get("fix_latex", False)
                                    )
                                    block = parser.find_hints_block(card.note(), card)
                                    
                                    # If block is found, we assume it's covered. 
                                    # If it's a cloze and missing its specific key, find_hints_block 
                                    # with the card passed in *should* return None if it doesn't have data for it.
                                    if block:
                                        # Already has hints on disk, does not count against our pregen buffer limit
                                        scan_reasons.append(f"{cid}:has-hints")
                                        continue
                                    
                                _pregen = _get_pregenerated_data()
                                if cid in _pregen or cid in _generating_card_ids:
                                    scan_reasons.append(f"{cid}:buffered")
                                    prepared_count += 1
                                    if prepared_count >= pregen_limit:
                                        logger.debug(f"AI-Hints pre-gen: Buffer is fully saturated with {prepared_count} cards.")
                                        return
                                    continue
                                
                                # This is the first upcoming card that needs generation and is not yet in the buffer
                                next_card = card
                                break
            else:
                # Fallback: some old schedulers don't support peeking easily.
                # In this case, it is safer to skip pre-generation than to risk skipping cards.
                logger.debug("AI-Hints pre-gen: get_queued_cards not available, skipping pre-gen.")
                return

            if not next_card:
                logger.debug(
                    "AI-Hints pre-gen: All upcoming cards are already prepared or have hints. "
                    "scan=%s", ",".join(scan_reasons) if scan_reasons else "(empty)"
                )
                return

            logger.info(f"AI-Hints: Triggering pre-generation for card {next_card.id} (buffer prepared={prepared_count}/{pregen_limit})")
            # Use taskman to run generation on main thread
            mw.taskman.run_on_main(lambda: generate_hints(is_manual=False, card=next_card, is_pregen=True))
        except Exception as e:
            logger.debug(f"AI-Hints pre-gen error in task: {e}")

    # Defer slightly to let UI settle
    QTimer.singleShot(500, _task)

def _on_network_state_changed(is_online):
    if is_online:
        # Network callbacks run on the monitor thread; use taskman.run_on_main
        # instead of QTimer.singleShot(0, ...) which is unsafe off the GUI thread.
        try:
            if mw and getattr(mw, "taskman", None):
                mw.taskman.run_on_main(_resume_generation_after_network_return)
            else:
                QTimer.singleShot(0, _resume_generation_after_network_return)
        except Exception:
            pass


def _resume_generation_after_network_return():
    """Restart generation for the card that was paused while the network was down."""
    try:
        if _network_paused_card is not None:
            card = mw.reviewer.card if mw.reviewer else None
            if card and card.id == _network_paused_card and card.id not in _generating_card_ids:
                logger.info(
                    "AI-Hints: Network restored; resuming generation for card %s.",
                    card.id,
                )
                generate_hints(is_manual=False, card=card)
                return
        _trigger_next_pregeneration()
    except Exception as e:
        logger.error(f"AI-Hints: Could not resume generation after network return: {e}")
        try:
            _trigger_next_pregeneration()
        except Exception:
            pass

def get_web_assets():
    global _js_cache, _css_cache
    if _js_cache is None:
        addon_dir = os.path.dirname(__file__)
        with open(os.path.join(addon_dir, "web", "template.js"), "r", encoding="utf-8") as f:
            _js_cache = f.read()
        
        # Dynamically extract STYLES block using regex so we don't duplicate CSS code
        import re
        style_match = re.search(r'const STYLES = `(.*?)`;', _js_cache, re.DOTALL)
        if style_match:
            _css_cache = style_match.group(1).strip()
        else:
            _css_cache = ""
    return _css_cache, _js_cache

def show_api_error_dialog(provider=None, is_custom=False):
    from aqt.qt import QMessageBox
    msg = QMessageBox(mw)
    msg.setIcon(QMessageBox.Icon.Warning)
    msg.setWindowTitle("AI-Hints")
    if provider is None:
        msg.setText("No AI provider is configured. Add an API key or set the active provider to a running local endpoint.")
    elif is_custom:
        msg.setText(f"API key for custom provider '{provider}' is not configured. Please add it in the add-on config.")
    else:
        msg.setText(f"API key for '{provider}' is not configured. Please add it in the add-on config.")
    
    config_btn = msg.addButton("Open Config", QMessageBox.ButtonRole.ActionRole)
    msg.addButton(QMessageBox.StandardButton.Cancel)

    # Non-blocking: reviewing can continue while the warning sits open;
    # Open Config is handled when the button is actually clicked.
    msg.setModal(False)
    try:
        from aqt.qt import Qt as _Qt
        msg.setAttribute(_Qt.WidgetAttribute.WA_DeleteOnClose, True)
    except Exception:
        pass

    def _open_config_if_clicked(clicked_btn):
        if clicked_btn == config_btn:
            from .config_ui import on_config_dialog
            on_config_dialog(mw)

    try:
        msg.buttonClicked.connect(_open_config_if_clicked)
    except Exception:
        pass
    msg.show()

def get_addon_dir():
    return os.path.dirname(__file__)

def _card_payload(card):
    if not card:
        return {"id": "", "ord": None}

    try:
        card_id = str(card.id)
    except Exception:
        card_id = ""
    try:
        card_ord = int(card.ord)
    except Exception:
        card_ord = None
    return {"id": card_id, "ord": card_ord}

def _card_context_payload(context):
    card = getattr(context, "card", None)
    if not card:
        card = getattr(context, "_card", None)

    if callable(card):
        try:
            card = card()
        except Exception:
            card = None

    if not card:
        is_reviewer = (
            getattr(context, "name", None) == "reviewer" or
            type(context).__name__ == "Reviewer"
        )
        if is_reviewer:
            card = getattr(mw.reviewer, "card", None)

    return _card_payload(card)

def _card_cache_key(card):
    if not card:
        return None
    try:
        card_id = str(card.id)
    except Exception:
        card_id = ""
        
    card_ord = None
    try:
        # We need the ord to distinguish clozes in the same note
        card_ord = int(card.ord)
    except Exception:
        pass
        
    if card_id and card_ord is not None:
        return ("id_ord", card_id, card_ord)
    if card_id:
        return ("id", card_id)

    if card_ord is not None:
        return ("ord", card_ord)
    return None

def _remember_generated_hints(card, data, toggles):
    key = _card_cache_key(card)
    if key is None:
        return
    # A card that now generated successfully is no longer contentless.
    try:
        _pregen_contentless_until.pop(getattr(card, "id", None), None)
    except Exception:
        pass
    _generated_hint_cache[key] = {"data": data, "toggles": toggles or {}}
    while len(_generated_hint_cache) > MAX_HINT_CACHE_SIZE:
        oldest_key = next(iter(_generated_hint_cache))
        del _generated_hint_cache[oldest_key]

def _forget_generated_hints(card):
    key = _card_cache_key(card)
    if key is not None:
        _generated_hint_cache.pop(key, None)


def _capture_ai_snapshot(card):
    """Snapshot the card's current AI block (field index + raw HTML).

    Returns None when the note carries no matching block at all, in which
    case callers push a block_html=None entry meaning "original value".
    """
    if not card:
        return None
    try:
        config = _get_config() or {}
        parser = CardParser(
            mathjax_format=config.get("mathjax_format", "delimiters"),
            fix_latex=config.get("fix_latex", False)
        )
        note = card.note()
        fields = list(note.values()) if hasattr(note, "values") else getattr(note, "fields", [])
        for idx, f_val in enumerate(fields):
            if not isinstance(f_val, str):
                continue
            for match in _cp_iter_hint_blocks(f_val):
                block = match.group(0)
                if parser._block_matches_card(block, card) and \
                        parser._json_block_has_data_for_card(block, match.group(1), card, note):
                    return {
                        "card_id": card.id,
                        "note_id": note.id,
                        "field_idx": idx,
                        "block_html": block,
                    }
    except Exception as e:
        logger.debug(f"AI-Hints: AI-undo snapshot failed: {e}")
    return None


def _push_ai_undo(snapshot):
    """Record a pre-write state. `snapshot` is a dict or a bare marker for
    'no prior data' (block_html=None)."""
    if snapshot is None:
        return
    _ai_undo_stack.append(snapshot)
    while len(_ai_undo_stack) > MAX_AI_UNDO_STACK:
        _ai_undo_stack.pop(0)


def _pop_ai_undo_for_card(card_id):
    """Return the most recent snapshot for this card (LIFO), or None."""
    for i in range(len(_ai_undo_stack) - 1, -1, -1):
        if _ai_undo_stack[i].get("card_id") == card_id:
            return _ai_undo_stack.pop(i)
    return None


def _clear_redo_for_card(card_id):
    """A fresh AI write diverges history: drop any redoable states."""
    _ai_redo_stack[:] = [s for s in _ai_redo_stack if s.get("card_id") != card_id]


def redo_last_ai_update():
    """Ctrl+Alt+Shift+Z: re-apply the state an 'Undo last AI update' removed."""
    from aqt.utils import tooltip as aqt_tooltip
    reviewer = getattr(mw, "reviewer", None)
    card = getattr(reviewer, "card", None) if reviewer else None
    if not card:
        aqt_tooltip("AI-Hints: no card on screen.")
        return

    snap = None
    for i in range(len(_ai_redo_stack) - 1, -1, -1):
        if _ai_redo_stack[i].get("card_id") == card.id:
            snap = _ai_redo_stack.pop(i)
            break
    if snap is None:
        aqt_tooltip("AI-Hints: nothing to redo for this card.")
        return

    try:
        note = card.note()
        fields = list(note.values()) if hasattr(note, "values") else getattr(note, "fields", [])
        card._snap_note = note
        new_fields, msg, changed = _apply_restore_to_fields(fields, card, snap)
        if new_fields is None:
            aqt_tooltip(f"AI-Hints: {msg}")
            return
        if not changed:
            aqt_tooltip(msg)
            # Re-push so the redo stack isn't consumed by a no-op (mirrors
            # undo_last_ai_update), and don't pollute the undo stack.
            _ai_redo_stack.append(snap)
            return
        # The current (pre-redo) state becomes undoable again.
        cur = _capture_ai_snapshot(card)
        _push_ai_undo({
            "card_id": card.id,
            "note_id": note.id,
            "field_idx": (cur or {}).get("field_idx", snap.get("field_idx", 0)),
            "block_html": (cur or {}).get("block_html"),
        })
        if hasattr(note, "fields"):
            note.fields[:] = new_fields
        _invalidate_hints_block_cache(note)
        mw.col.update_note(note)
        _forget_generated_hints(card)
        web = getattr(reviewer, "web", None)
        try:
            refresh_current_card(card=card, web=web)
        except Exception:
            _trigger_frontend_setup(card)
        aqt_tooltip(f"Redone — {msg}")
    except Exception as e:
        logger.error(f"AI-Hints: AI-update redo failed: {e}")
        aqt_tooltip(f"AI-Hints: redo failed ({e})")


def _apply_restore_to_fields(fields, card, snap):
    """Pure helper for undo_last_ai_update: applies `snap` to a copy-able
    field list. Returns (new_fields, message, changed) — new_fields is None
    when restoration isn't possible (field layout changed)."""
    parser = None
    try:
        config = _get_config() or {}
        parser = CardParser(
            mathjax_format=config.get("mathjax_format", "delimiters"),
            fix_latex=config.get("fix_latex", False)
        )
    except Exception:
        parser = CardParser()

    old_block = snap.get("block_html")

    # Locate whatever currently matches this card.
    current_span = None  # (field_idx, (start, end))
    for idx, f_val in enumerate(fields):
        if not isinstance(f_val, str):
            continue
        for match in _cp_iter_hint_blocks(f_val):
            block = match.group(0)
            if parser._block_matches_card(block, card) and \
                    parser._json_block_has_data_for_card(block, match.group(1), card, getattr(card, "_snap_note", None)):
                current_span = (idx, (match.start(), match.end()))
                break
        if current_span:
            break

    new_fields = list(fields)
    if old_block:
        target_idx = current_span[0] if current_span else snap.get("field_idx", 0)
        if target_idx >= len(new_fields) or not isinstance(new_fields[target_idx], str):
            return None, "could not restore (field changed)", False
        if current_span and current_span[0] == target_idx:
            s, e2 = current_span[1]
            new_fields[target_idx] = new_fields[target_idx][:s] + old_block + new_fields[target_idx][e2:]
        elif current_span:
            s, e2 = current_span[1]
            cur_idx = current_span[0]
            new_fields[cur_idx] = new_fields[cur_idx][:s] + new_fields[cur_idx][e2:]
            new_fields[target_idx] = new_fields[target_idx] + old_block
        else:
            new_fields[target_idx] = new_fields[target_idx] + old_block
        return new_fields, "AI-Hints: reverted to the previous AI result.", True

    # Original value = no AI data: strip the current block.
    if not current_span:
        return new_fields, "AI-Hints: already at the original value.", False
    idx, (s, e2) = current_span
    f_val = new_fields[idx]
    new_fields[idx] = f_val[:s] + f_val[e2:]
    return new_fields, "AI-Hints: removed AI data (back to original).", True


def undo_last_ai_update():
    """Ctrl+Alt+Z in the reviewer: step back through AI writes.

    First press restores the result that was replaced (e.g. the fast
    fallback candidate a lingering higher-priority model overwrote); the
    next press removes the AI data entirely (back to the original value).
    """
    from aqt.utils import tooltip as aqt_tooltip
    reviewer = getattr(mw, "reviewer", None)
    card = getattr(reviewer, "card", None) if reviewer else None
    if not card:
        aqt_tooltip("AI-Hints: no card on screen.")
        return

    snap = _pop_ai_undo_for_card(card.id)
    if snap is None:
        aqt_tooltip("AI-Hints: no previous AI update to undo for this card.")
        return

    try:
        note = card.note()
        fields = list(note.values()) if hasattr(note, "values") else getattr(note, "fields", [])
        # Let the restore helper run the same parser validation the capture
        # used, even without a live mw config (headless/tests).
        card._snap_note = note
        new_fields, msg, changed = _apply_restore_to_fields(fields, card, snap)

        if new_fields is None:
            aqt_tooltip(f"AI-Hints: {msg}")
            return

        if not changed:
            aqt_tooltip(msg)
            # Re-push so the stack isn't consumed by a no-op
            _push_ai_undo(snap)
            return

        # The state we just replaced becomes redoable (Ctrl+Alt+Shift+Z).
        cur = _capture_ai_snapshot(card)
        _ai_redo_stack.append({
            "card_id": card.id,
            "note_id": note.id,
            "field_idx": (cur or {}).get("field_idx", snap.get("field_idx", 0)),
            "block_html": (cur or {}).get("block_html"),
        })
        while len(_ai_redo_stack) > MAX_AI_UNDO_STACK:
            _ai_redo_stack.pop(0)

        if hasattr(note, "fields"):
            note.fields[:] = new_fields
        _invalidate_hints_block_cache(note)
        mw.col.update_note(note)
        _forget_generated_hints(card)
        web = getattr(reviewer, "web", None)
        try:
            refresh_current_card(card=card, web=web)
        except Exception:
            _trigger_frontend_setup(card)
        aqt_tooltip(msg)
    except Exception as e:
        logger.error(f"AI-Hints: AI-update undo failed: {e}")
        aqt_tooltip(f"AI-Hints: undo failed ({e})")

def _cached_hints_for_card(card):
    key = _card_cache_key(card)
    if key is None:
        return None
    cached = _generated_hint_cache.get(key)
    if cached and card and hasattr(card, "note"):
        try:
            note = card.note()
            config = _get_config() or {}
            parser = CardParser(
                mathjax_format=config.get("mathjax_format", "delimiters"),
                fix_latex=config.get("fix_latex", False)
            )
            model = note.model() if hasattr(note, "model") and callable(note.model) else None
            model_name = model["name"].lower() if model and isinstance(model, dict) and "name" in model else ""
            is_cloze = bool(model and ("cloze" in model_name or model.get("type") == 1))
            if is_cloze:
                card_ord = getattr(card, "ord", None)
                if card_ord is not None:
                    active_nums = parser.get_active_cloze_numbers(note)
                    if (card_ord + 1) not in active_nums:
                        _generated_hint_cache.pop(key, None)
                        return None
                    cloze_ans, found = parser.current_cloze_answer(note, card)
                    if not found or not parser._answers_match(cloze_ans, cached.get("data") or {}):
                        _generated_hint_cache.pop(key, None)
                        return None
        except Exception:
            pass
    return cached

def _qt_object_is_deleted(obj) -> bool:
    if obj is None:
        return True
    for module_name in ("aqt.qt", "PyQt6"):
        try:
            module = __import__(module_name, fromlist=["sip"])
            sip_mod = getattr(module, "sip", None)
            if sip_mod and sip_mod.isdeleted(obj):
                return True
        except Exception:
            pass
    return False

def _safe_web_eval(web, script: str) -> bool:
    if not web or _reviewer_is_ending or _qt_object_is_deleted(web):
        return False
    try:
        page = getattr(web, "page", None)
        if callable(page):
            page_obj = page()
            if _qt_object_is_deleted(page_obj):
                return False
    except Exception:
        pass
    try:
        web.eval(script)
        return True
    except RuntimeError as e:
        logger.debug(f"AI-Hints: skipped eval on closed webview: {e}")
    except Exception as e:
        logger.debug(f"AI-Hints: web eval failed: {e}")
    return False

def _push_hint_data_to_frontend(web, card, data, is_manual=True) -> bool:
    if not web or not card or not data:
        return False

    card_payload = json.dumps(_card_payload(card))
    data_payload = json.dumps(data)
    manual_payload = "true" if is_manual else "false"
    return _safe_web_eval(web, f"""
        (function() {{
            var card = {card_payload};
            var hintData = {data_payload};
            var isManual = {manual_payload};
            var attempts = 0;

            function isCurrentCard() {{
                if (!window.aiHintsCurrentCard) return null;
                return String(window.aiHintsCurrentCard.id) === String(card.id) &&
                    String(window.aiHintsCurrentCard.ord) === String(card.ord);
            }}

            function applyHints() {{
                attempts += 1;
                var current = isCurrentCard();
                if (current === false) return;

                if (current) {{
                    if (window.aiHintsUiConfig) {{
                        window.aiHintsUiConfig.is_generating = false;
                    }}
                    if (typeof window.aiHintsUpdateData === 'function') {{
                        window.aiHintsUpdateData(hintData, isManual);
                        return;
                    }}
                    if (typeof window.aiHintsSetup === 'function') {{
                        window.aiHintsSetup(card, hintData, undefined, true);
                        return;
                    }}
                }}

                if (attempts < 60) {{
                    setTimeout(applyHints, 50);
                }}
            }}

            applyHints();
        }})();
    """)

def _prepare_card_review_state(card):
    if not card:
        return

    to_remove = [cid for cid in _just_generated_card_ids if cid != card.id]
    for cid in to_remove:
        _just_generated_card_ids.discard(cid)

    to_remove_cleared = [cid for cid in _just_cleared_card_ids if cid != card.id]
    for cid in to_remove_cleared:
        _just_cleared_card_ids.discard(cid)

def _set_frontend_generating(web, active, card_id=None, is_pregen=False, status=None, error_msg=None):
    if not web:
        return
    status_arg = json.dumps(status) if status is not None else "undefined"
    error_arg = json.dumps(error_msg) if error_msg is not None else "undefined"
    card_id_arg = json.dumps(card_id) if card_id is not None else "undefined"
    _safe_web_eval(web, f"""
        (function() {{
            var active = {json.dumps(bool(active))};
            var cardId = {card_id_arg};
            var isPregen = {json.dumps(bool(is_pregen))};
            var status = {status_arg};
            var errorMsg = {error_arg};
            var attempts = 0;
            function applyState() {{
                attempts += 1;
                if (typeof window.aiHintsSetGenerating === 'function') {{
                    window.aiHintsSetGenerating(active, status, errorMsg, cardId, isPregen);
                    return;
                }}
                if (attempts < 20) setTimeout(applyState, 50);
            }}
            applyState();
        }})();
    """)

_MODEL_CHOICES_CACHE: dict = {}  # {fingerprint: choices_list}

def _model_choices_fingerprint(config: dict) -> int:
    """Cheap fingerprint of the config keys that affect model choices.

    Includes a snapshot of the blacklist cache so that models moving in/out
    of cooldown invalidate the picker result (e.g. the test that sets a
    FAILED_COMBOS_CACHE entry between calls must see a fresh result).
    """
    try:
        from .ai_client import FAILED_COMBOS_CACHE
        bl_fp = hash(frozenset(FAILED_COMBOS_CACHE.keys()))
    except Exception:
        bl_fp = 0
    try:
        return hash((
            config.get("ai_provider"),
            str(config.get("provider_priority", [])),
            str(config.get("disabled_providers", [])),
            str(config.get("models", {})),
            str(config.get("model_fallbacks", {})),
            str(config.get("disabled_fallback_models", {})),
            str(config.get("custom_providers", {})),
            str(config.get("use_global_model_priority")),
            str(config.get("global_model_priority", [])),
            str(config.get("disabled_global_model_priority", [])),
            bl_fp,
        ))
    except Exception:
        return 0

def _get_model_choices(config):
    """Builds the Alt+click "Generate with a specific model" picker data.

    Returns a list of {provider, enabled, models, disabled_models}:
      - providers: the full universe (primary + priority list + custom entries),
        including user-disabled or unready ones, flagged via `enabled: false`;
      - models: active + checked fallback models (blacklisted/on-cooldown models
        stay included so they can be retried explicitly);
      - disabled_models: unchecked fallback models, listed separately in the UI
        so the user can still force an explicit generation with them.

    Result is cached per config fingerprint so the expensive AIClient
    construction and provider-list walk happen at most once between config saves.
    """
    fp = _model_choices_fingerprint(config)
    cached = _MODEL_CHOICES_CACHE.get(fp)
    if cached is not None:
        return cached
    try:
        from .ai_client import PROVIDER_ORDER
        client = AIClient(config)
        primary = config.get("ai_provider", "openai")
        ready_candidates = client._candidate_providers(primary)
        custom = config.get("custom_providers") or {}
        if not isinstance(custom, dict):
            custom = {}
        configured_fallbacks = config.get("model_fallbacks") or {}
        if not isinstance(configured_fallbacks, dict):
            configured_fallbacks = {}
        disabled_map = config.get("disabled_fallback_models") or {}
        if not isinstance(disabled_map, dict):
            disabled_map = {}
        disabled_providers = config.get("disabled_providers") or []
        if not isinstance(disabled_providers, list):
            disabled_providers = []

        # Full provider universe (mirrors _candidate_providers' default order)
        # so explicitly-disabled / unready providers remain visible+selectable.
        priority = config.get("provider_priority")
        if not isinstance(priority, list) or not priority:
            priority = list(PROVIDER_ORDER) + [p for p in custom.keys() if isinstance(p, str)]
        universe = []
        for p in [primary] + list(priority) + [p for p in custom.keys() if isinstance(p, str)]:
            if p and p not in universe:
                universe.append(p)

        choices = []
        for p in universe:
            cp = custom.get(p)
            primary_model = ""
            extra_fallbacks = None
            if isinstance(cp, dict):
                primary_model = str(cp.get("model") or "")
                extra_fallbacks = cp.get("model_fallbacks") or []
            # Custom providers prioritize the ENABLED (checked) fallback
            # models over an auto-set/saved model, matching generation behavior.
            enabled_fb = client._enabled_fallback_models(p) if p in custom else []
            candidates_list = [
                *enabled_fb,
                primary_model or client._get_model(p),
                *client._model_list(extra_fallbacks),
                *client._model_list(configured_fallbacks.get(p, [])),
            ]
            disabled_set = disabled_map.get(p, [])
            if not isinstance(disabled_set, (list, set)):
                disabled_set = []
            enabled_models, disabled_models_list = [], []
            seen = set()
            for candidate in candidates_list:
                model = client._normalize_model(p, candidate)
                if not model or model in seen:
                    continue
                seen.add(model)
                if model in disabled_set:
                    disabled_models_list.append(model)
                else:
                    enabled_models.append(model)
            if not enabled_models and not disabled_models_list:
                continue
            # Models whose every configured key-combo is on cooldown get a 🚫
            # marker in the picker but stay selectable for explicit retries.
            blacklisted = [m for m in enabled_models if client._is_model_failed(p, m)]
            choices.append({
                "provider": p,
                "enabled": p in ready_candidates and p not in disabled_providers,
                "models": enabled_models,
                "disabled_models": disabled_models_list,
                "blacklisted": blacklisted,
            })
        # Enabled providers first (stable sort keeps priority order within
        # each group); the ⛔-marked disabled ones sink to the bottom.
        choices.sort(key=lambda c: 0 if c["enabled"] else 1)
        _MODEL_CHOICES_CACHE.clear()  # one entry at a time is enough
        _MODEL_CHOICES_CACHE[fp] = choices
        return choices
    except Exception as e:
        logger.debug(f"AI-Hints: Failed to build model choices: {e}")
        return []

def _get_ui_config(card, auto_reveal=False, is_answer=False, has_data=False):
    config = _get_config() or {}
    return {
        "show_on_card": config.get("show_on_card", True),
        "auto_reveal": auto_reveal,
        "auto_show_hints": config.get("auto_show_hints", False),
        "auto_show_options": config.get("auto_show_options", True),
        "auto_show_hints_answer": config.get("auto_show_hints_answer", True),
        "auto_show_options_answer": config.get("auto_show_options_answer", True),
        "options_before_hints": config.get("options_before_hints", True),
        "generation_enabled": config.get("generate_hints_enabled", True) or config.get("generate_options_enabled", True),
        "rate_good_on_correct": config.get("rate_good_on_correct", False),
        "rate_again_on_wrong": config.get("rate_again_on_wrong", False),
        "rate_good_delay_ms": config.get("rate_good_delay_ms", 0),
        "rate_again_delay_ms": config.get("rate_again_delay_ms", 1000),
        "manual_show_hints": config.get("manual_show_hints", True),
        "manual_show_options": config.get("manual_show_options", False),
        "mathjax_format": config.get("mathjax_format", "delimiters"),
        "fix_latex": config.get("fix_latex", False),
        "review_token": _review_token,
        "is_generating": card.id in _generating_card_ids if card else False,
        "is_pregenerating": any(cid != card.id for cid in _generating_card_ids) if card else False,
        "shortcuts": config.get("shortcuts", {}),
        "is_answer_side": is_answer,
        "hints_font_size": config.get("hints_font_size", ""),
        "answer_display_position": config.get("answer_display_position", "between"),
        "has_data": has_data,
        "model_choices": _get_model_choices(config)
    }

def _debug_dump_block_selection(note, card, valid_block, source, parser):
    config = _get_config() or {}
    if not config.get("debug_logging", False):
        return
    try:
        msg = (
            f"[BLEED] source={source} card={getattr(card, 'id', None)} "
            f"ord={getattr(card, 'ord', None)} note={getattr(note, 'id', None)} "
            f"found={bool(valid_block)}"
        )
        if valid_block:
            msg += (
                f" scope={parser._block_has_card_scope(valid_block)} "
                f"block_id={parser._data_attr(valid_block, 'data-ai-hints-card-id')} "
                f"block_ord={parser._data_attr(valid_block, 'data-ai-hints-card-ord')}"
            )
            try:
                inner = valid_block[valid_block.index(">") + 1:]
                inner = re.sub(r"(</div>\s*)+$", "", inner)
                parsed = parser._parse_json_payload(inner)
                keyed = parser._is_keyed_payload(parsed) if isinstance(parsed, dict) else False
                keys = ", ".join(str(k) for k in parsed.keys()) if isinstance(parsed, dict) else "n/a"
                src_info = ""
                if isinstance(parsed, dict):
                    if keyed:
                        src_info = ", ".join(
                            f"{k}:src={'Y' if isinstance(v, dict) and v.get('_src') else 'N'}"
                            for k, v in parsed.items()
                        )
                    else:
                        src_info = f"src={'Y' if parsed.get('_src') else 'N'}"
                msg += f" keyed={keyed} keys=[{keys}] {src_info}"
            except Exception as e:
                msg += f" payload_parse_err={e!r}"
        logger.info(msg)
    except Exception as e:
        try:
            logger.info(f"[BLEED] dump failed: {e!r}")
        except Exception:
            pass

def on_webview_will_set_content(web_content, context):
    if type(context).__name__ == "ReviewerBottomBar":
        return

    # Determine if we are in the reviewer or previewer context
    is_supported = (
        getattr(context, "name", None) in ["reviewer", "previewer"] or 
        type(context).__name__ in ["Reviewer", "Previewer"] or
        (context is None and any("reviewer.css" in c for c in web_content.css))
    )
    
    if not is_supported:
        return

    css, js = get_web_assets()
    if css:
        web_content.head += f"\n<style id='ai-hints-head-styles'>{css}</style>\n"

    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )

    card, web = _get_card_and_web_from_context(context)

    hints_blocks = []
    has_hints = False
    auto_reveal = False
    block_source = "none"
    if card:
        try:
            # Force reload to ensure we don't have stale data (especially for new cards)
            try:
                card.load()
                note = card.note()
                try:
                    note.load()
                except:
                    pass
            except Exception:
                note = None

            if note:
                # Auto-format and migrate unformatted/legacy JSON blocks on the fly during review
                try:
                    if _format_blocks_once(parser, note, card):
                        mw.col.update_note(note)
                        _invalidate_hints_block_cache(note)
                except Exception as format_err:
                    logger.error(f"Error auto-formatting note on review: {format_err}")

                # Only inject data validated for the active card. This prevents a
                # stale c2/c3 payload from being shown after clozes are added or edited.
                valid_block = _cached_find_hints_block(parser, note, card)
                if valid_block:
                    hints_blocks = [valid_block]
                    block_source = "note"
            
            # If no blocks in note, check cache
            if not hints_blocks:
                cached = _cached_hints_for_card(card)
                if cached:
                    block = parser.build_hints_block(
                        cached.get("data", {}),
                        cached.get("toggles", {}),
                        card,
                    )
                    hints_blocks = [block]
                    block_source = "cache"
            
            if hints_blocks:
                has_hints = True

            _debug_dump_block_selection(
                note, card, hints_blocks[0] if hints_blocks else None,
                source=block_source if hints_blocks else "none", parser=parser,
            )
            
            if card.id in _just_generated_card_ids:
                auto_reveal = True
        except Exception as e:
            logger.error(f"Failed to find hints blocks in on_webview_will_set_content: {e}")

    card_payload = json.dumps(_card_payload(card) if card else _card_context_payload(context))
    # Determine if we are currently displaying the back side (answer)
    is_answer = False
    if context and getattr(context, "name", None) == "reviewer":
        is_answer = getattr(mw.reviewer, "state", "") == "answer"
    elif context and getattr(context, "name", None) == "previewer":
        is_answer = getattr(context, "_state", "question") == "answer"

    ui_config = _get_ui_config(card, auto_reveal=auto_reveal, is_answer=is_answer, has_data=has_hints)
    ui_payload = json.dumps(ui_config)

    if config.get("auto_show_hints", False) or config.get("auto_show_options", False):
        logger.debug(
            "Auto-show active for card %s (hints=%s, options=%s)",
            card.id if card else "unknown",
            config.get("auto_show_hints", False),
            config.get("auto_show_options", False)
        )

    # Ensure placeholder exists for the unified script to target
    if "<ai-hints" not in web_content.body:
        web_content.body += "<ai-hints></ai-hints>"

    for block in hints_blocks:
        web_content.body += block
    
    # Inject state and the unified template script at the END of the body
    # to ensure all DOM elements (like .ai-hints-json blocks) are fully parsed 
    # and accessible by document.querySelectorAll before the script runs init().
    # Explicitly clear stale setup keys to prevent data from previous card bleeding into this one.
    state_js = f"""
<script>
(function() {{
    // Instantly wipe ALL stale AI-Hints elements and pending auto-rate timers
    // from previous card reviews to prevent bleed.
    if (window.aiHintsAutoRateTimeout) {{
        clearTimeout(window.aiHintsAutoRateTimeout);
        window.aiHintsAutoRateTimeout = null;
    }}
    document.querySelectorAll('.ai-hints-container, .ai-hints-container-rendered').forEach(e => e.remove());
    // A model-picker popup must never survive a card transition: remove it so
    // its paired Hotmouse suspension cannot outlive the review context.
    document.querySelectorAll('.ai-hints-model-picker').forEach(e => e.remove());
    document.querySelectorAll('.ai-hints-json').forEach(e => {{
        const inQa = document.getElementById('qa')?.contains(e);
        const isDirectBodyChild = e.parentNode === document.body;
        if (isDirectBodyChild || (document.getElementById('qa') && !inQa)) {{
            e.remove();
        }}
    }});
}})();
window.aiHintsLastSetupKey = undefined;
window.aiHintsSetupToken = undefined;
window.aiHintsCurrentCard = {card_payload};
window.aiHintsUiConfig = {ui_payload};
{js}
</script>
"""
    # Safety net: if a picker was somehow destroyed without sending its
    # 'closed' message, make sure Hotmouse is not left suspended forever.
    try:
        from .patches import hotmouse_patch
        hotmouse_patch.resume_hotmouse()
    except Exception:
        pass
    web_content.body += state_js

def _trigger_frontend_setup(card=None, web=None):
    logger.debug(f"AI-Hints: _trigger_frontend_setup called. Input card={type(card).__name__} (has note={hasattr(card, 'note')})")
    
    # Detect if 'card' is actually an Anki context (e.g. Reviewer, Previewer instance) rather than a Card object
    if card is not None and not hasattr(card, "note"):
        orig_card = card
        card, extracted_web = _get_card_and_web_from_context(card)
        if extracted_web:
            web = extracted_web
        logger.debug(f"AI-Hints: Extracted Card={type(card).__name__ if card else None} from context {type(orig_card).__name__}")

    if card is None:
        card = getattr(mw.reviewer, "card", None)
        logger.debug(f"AI-Hints: Fallback to mw.reviewer.card yields Card={type(card).__name__ if card else None}")
    
    if not card:
        logger.debug("AI-Hints: _trigger_frontend_setup aborted: no active card found.")
        return
    if _reviewer_is_ending:
        logger.debug("AI-Hints: _trigger_frontend_setup aborted: reviewer is ending.")
        return

    if web is None:
        web = getattr(mw.reviewer, "web", None)

    _prepare_card_review_state(card)

    is_answer = False
    if mw.reviewer:
        is_answer = getattr(mw.reviewer, "state", "") == "answer"

    has_hints = card_has_hints(card)
    ui_config = _get_ui_config(card, is_answer=is_answer, has_data=has_hints)
    ui_config_json = json.dumps(ui_config)

    card_data = {"id": str(card.id), "ord": int(card.ord)}

    # Pass hint data directly so the frontend can render it even if the
    # DOM injection in on_webview_will_set_content was skipped or the
    # JSON block is missing for any reason.
    hint_data = None
    try:
        config = _get_config() or {}
        # ... (rest of hint_data lookup)
        parser = CardParser(
            mathjax_format=config.get("mathjax_format", "delimiters"),
            fix_latex=config.get("fix_latex", False)
        )
        # Try memory cache first (fast)
        cached = _cached_hints_for_card(card)
        if cached:
            hint_data = cached.get("data")
        else:
            # Fall back to reading from the note field
            try:
                try:
                    card.load()
                except Exception:
                    pass
                note = card.note()
                try:
                    note.load()
                except Exception:
                    pass
                block_html = _cached_find_hints_block(parser, note, card)
                if block_html:
                    import html as _html
                    from .card_parser import _iter_hint_blocks as _cp_iter_hint_blocks
                    _inner_raw = None
                    for _bm in _cp_iter_hint_blocks(block_html):
                        _inner_raw = _bm.group(1)
                        break
                    if _inner_raw is not None:
                        parsed = parser._parse_json_payload(_inner_raw)
                        if isinstance(parsed, dict) and parsed:
                            # Unwrap keyed payload for this card
                            card_ord = getattr(card, "ord", None)
                            if card_ord is not None:
                                card_key = f"c{card_ord + 1}"
                                if card_key in parsed and "hints" not in parsed:
                                    parsed = parsed[card_key]
                            if isinstance(parsed, dict) and parsed:
                                hint_data = parsed
            except Exception as e:
                logger.debug(f"AI-Hints: Could not read note hints in _trigger_frontend_setup: {e}")
    except Exception as e:
        logger.debug(f"AI-Hints: _trigger_frontend_setup hint lookup failed: {e}")

    hint_data_json = json.dumps(hint_data)  # null if no data
    # If has_hints is true but the payload could not be extracted, do not claim
    # authority: fall back to the DOM block rather than hiding valid data after
    # a transient read/parse failure. A clean "no valid data" result is
    # authoritative and must suppress the stale raw block.
    authoritative = not (hint_data is None and has_hints)
    logger.debug(f"AI-Hints: _trigger_frontend_setup evaluating JS for Card ID: {card.id}, Ord: {card.ord}, has_hints={hint_data is not None}, authoritative={authoritative}")
    if web:
        _safe_web_eval(web, f"""
            (function() {{
                var data = {json.dumps(card_data)};
                var hintData = {hint_data_json};
                var uiConfig = {ui_config_json};
                var token = String(data.id) + ':' + String(data.ord) + ':' + {json.dumps("a" if is_answer else "q")} + ':' + {json.dumps(_review_token)};
                window.aiHintsSetupToken = token;
                function applySetup() {{
                    if (window.aiHintsSetupToken !== token) return;
                    if (typeof window.aiHintsSetup === 'function') {{
                        // When Python has a definitive answer for this exact
                        // card, pass authoritative=true so the frontend never
                        // falls back to a stale raw .ai-hints-json block when
                        // hintData is null.
                        window.aiHintsSetup(data, hintData, uiConfig, {json.dumps(authoritative)});
                    }}
                }}
                var attempts = 0;
                function trySetup() {{
                    if (window.aiHintsSetupToken !== token) return;
                    attempts += 1;
                    if (typeof window.aiHintsSetup === 'function') {{
                        applySetup();
                    }} else if (attempts < 150) {{
                        setTimeout(trySetup, 10);
                    }}
                }}
                trySetup();
            }})();
        """)

def _get_card_and_web_from_context(context):
    """Helper to extract the active card and web object from various Anki contexts
    (Reviewer, Previewer, etc.)."""
    
    # 1. Prioritize getting the card directly from the context object (Reviewer/Previewer instance).
    # During card transitions, mw.reviewer.card might still point to the previous card
    # while the context object is already preparing the content for the new one.
    card = getattr(context, "card", None)
    if not card:
        card = getattr(context, "_card", None)
        
    if callable(card):
        try:
            card = card()
        except Exception:
            card = None
    
    # 2. Fallback to global reviewer if context doesn't yield a card
    if not card and mw.reviewer:
        card = mw.reviewer.card

    # Final fallback if we have a card id but no card object
    if not card and hasattr(context, "cardId"):
        card_id = getattr(context, "cardId")
        if card_id and mw.col:
            try:
                card = mw.col.get_card(card_id)
            except:
                pass

    web = getattr(context, "web", None)
    if not web:
        # Fallback for internal naming conventions
        web = getattr(context, "_web", None)
    
    if not web and mw.reviewer:
        web = mw.reviewer.web
        
    return card, web

def _load_stale_hints_for_card(note, card, parser):
    """Load this card's payload from a scope-matched block even when it is
    stale (cloze answer no longer matches the stored `_src` snapshot).

    `find_hints_block` deliberately refuses stale data so the reviewer never
    *shows* it — but the inline editor is allowed to work on it: saving goes
    through `update_note_with_hints`, whose `_attach_source_answer` step
    re-snapshots `_src` to the current cloze text, re-basing the edited data
    onto the new content and making it fresh again.

    Returns (data_dict_or_None, toggles_or_None).
    """
    import html as _html
    try:
        if hasattr(note, "values") and callable(note.values):
            fields = list(note.values())
        else:
            fields = list(getattr(note, "fields", []))
    except Exception:
        return None, None
    card_ord = getattr(card, "ord", None)
    card_key = f"c{card_ord + 1}" if card_ord is not None else None
    for f_val in fields:
        if not isinstance(f_val, str):
            continue
        try:
            matches = list(_cp_iter_hint_blocks(f_val))
        except Exception:
            continue
        for match in matches:
            block = match.group(0)
            try:
                if not parser._block_matches_card(block, card):
                    continue
                raw = _html.unescape(match.group(1) or "")
                parsed = parser._parse_json_payload(raw)
                if isinstance(parsed, dict) and card_key and card_key in parsed and "hints" not in parsed:
                    card_data = parsed[card_key]
                else:
                    card_data = parsed
                if not isinstance(card_data, dict) or not card_data:
                    continue
                toggles = parser._extract_toggles_from_block(block)
                return card_data, toggles
            except Exception:
                continue
    return None, None


def _option_is_correct(option, correct_answer) -> bool:
    """Match an option against `correct_answer` the way the frontend does.

    The correct option can be at ANY index — the UI finds it by text, not by
    position.  Inline edits must use the same rule so removing/editing a
    distractor never promotes or overwrites the correct answer.
    """
    if not correct_answer:
        return False

    import html as _html

    def _norm(value):
        text = _html.unescape(str(value or ""))
        text = re.sub(r"<br\s*/?>", " ", text, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", " ", text)
        text = text.replace("\u00a0", " ")
        text = text.translate(str.maketrans({
            "\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'",
            "\u2212": "-", "\u2013": "-", "\u2014": "-",
        }))
        text = re.sub(r"^(?:answer|option|choice)\s*[:.)-]\s*", "", text.strip().casefold())
        return "".join(re.sub(r"\\displaystyle\b", "", text).split())

    normalized = _norm(option)
    return bool(normalized) and normalized == _norm(correct_answer)


def edit_item(card, web, item_type: str, index: int, new_value: str):
    if not card:
        logger.error("AI-Hints: No card provided for edit_item")
        return

    import copy
    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )

    note = card.note()

    # 1. Try memory cache first
    cached = _cached_hints_for_card(card)
    data = None
    toggles = None
    if cached:
        # Avoid direct modification in-place of cached object
        data = copy.deepcopy(cached.get("data"))
        toggles = copy.deepcopy(cached.get("toggles"))

    # 2. If not in cache, load from note
    if not data or not toggles:
        block_html = parser.find_hints_block(note, card)
        if block_html:
            import re, html as _html
            m = re.search(
                r'<div\b[^>]*class=["\'][^"\']*ai-hints-json[^"\']*["\'][^>]*>(.*?)</div>',
                block_html, re.DOTALL | re.IGNORECASE
            )
            if m:
                import json as _json
                try:
                    raw = _html.unescape(m.group(1) or "")
                    parsed = _safe_loads(raw)
                    card_ord = getattr(card, "ord", None)
                    card_key = None
                    if card_ord is not None:
                        card_key = f"c{card_ord + 1}"

                    if isinstance(parsed, dict) and card_key and card_key in parsed and "hints" not in parsed:
                        data = parsed[card_key]
                    else:
                        data = parsed
                    toggles = parser._extract_toggles_from_block(block_html)
                except Exception as e:
                    logger.error(f"AI-Hints: Failed to parse hints JSON: {e}")

        if not data:
            # No *valid* block found — but a stale one (cloze edited after
            # generation, so the answer no longer matches `_src`) is still
            # editable. Saving re-snapshots `_src` onto the current cloze
            # text, so the edit re-bases the data instead of being blocked.
            try:
                stale_data, stale_toggles = _load_stale_hints_for_card(note, card, parser)
            except Exception as e:
                logger.debug(f"AI-Hints: stale-block load failed: {e}")
                stale_data, stale_toggles = None, None
            if stale_data:
                data = copy.deepcopy(stale_data)
                if stale_toggles and not toggles:
                    toggles = copy.deepcopy(stale_toggles)

    # 3. Fallbacks
    if not data:
        data = {"hints": [], "options": []}
    if not toggles:
        toggles = {
            "show_hints_button": config.get("show_hints_button", True),
            "show_options_button": config.get("show_options_button", True)
        }

    # Ensure deep copies/mutable items
    if not isinstance(data, dict):
        data = {"hints": [], "options": []}
    if "hints" not in data or not isinstance(data["hints"], list):
        data["hints"] = []
    if "options" not in data or not isinstance(data["options"], list):
        data["options"] = []

    # 4. Modify the item. The JS bridge delivers raw JSON values; coerce
    # defensively so malformed payloads (string/float/bool indexes,
    # non-string values) cannot raise TypeError/AttributeError inside the
    # webview message handler.
    if not isinstance(new_value, str):
        new_value = "" if new_value is None else str(new_value)
    if isinstance(index, bool):
        logger.error(f"AI-Hints: Invalid edit index {index!r}")
        return
    if index is not None and not isinstance(index, int):
        if isinstance(index, float) and not index.is_integer():
            logger.error(f"AI-Hints: Invalid edit index {index!r}")
            return
        try:
            index = int(index)
        except (TypeError, ValueError):
            logger.error(f"AI-Hints: Invalid edit index {index!r}")
            return

    is_removal = not new_value or not new_value.strip()

    if index is None:
        # Append a new item. Blank input adds nothing.
        if item_type not in ("hints", "options"):
            logger.error(f"AI-Hints: Unknown edit type {item_type}")
            return
        if not is_removal:
            data[item_type].append(new_value)
    elif item_type == "hints":
        items = list(data["hints"])
        if 0 <= index < len(items):
            if is_removal:
                items.pop(index)
            else:
                items[index] = new_value
            data["hints"] = items
        else:
            logger.error(f"AI-Hints: Edit index {index} out of range for hints ({len(items)})")
            tooltip("AI-Hints: Could not save — this card's data may be stale. Try regenerating the hint.")
            return
    elif item_type == "options":
        items = list(data["options"])
        if 0 <= index < len(items):
            old_value = items[index]
            was_correct = _option_is_correct(old_value, data.get("correct_answer"))
            if is_removal:
                items.pop(index)
                data["options"] = items
                # Never promote another option to correct just because it is
                # now first.  If the correct option itself was removed, keep
                # the stored answer (it may be re-added); only drop the key
                # when no options remain at all.
                if not items and "correct_answer" in data:
                    del data["correct_answer"]
            else:
                items[index] = new_value
                data["options"] = items
                # Keep correct_answer in sync ONLY when the option that was
                # edited is the correct one.  Editing a distractor at index 0
                # must not hijack the correct answer.
                if was_correct:
                    data["correct_answer"] = new_value
        else:
            logger.error(f"AI-Hints: Edit index {index} out of range for options ({len(items)})")
            tooltip("AI-Hints: Could not save — this card's data may be stale. Try regenerating the options.")
            return
    else:
        logger.error(f"AI-Hints: Unknown edit type {item_type}")
        return

    # 5. Record the pre-edit state so Ctrl+Alt+Z / Ctrl+Alt+Shift+Z can step
    # back through inline edits the same way they step through AI writes. This
    # covers append, delete and modify (add_item routes through here too), and
    # the both-lists-empty branch below, which clears the block outright.
    _pre_snap = None
    _pre_snap_ok = False
    try:
        _pre_snap = _capture_ai_snapshot(card)
        _pre_snap_ok = True
    except Exception as snap_err:
        logger.debug(f"AI-Hints: inline-edit undo snapshot skipped: {snap_err}")

    # 6. Save back to note and update Anki database
    # If both hints and options are empty, clear it entirely
    if not data.get("hints") and not data.get("options"):
        if _pre_snap_ok:
            try:
                _clear_redo_for_card(card.id)
                _push_ai_undo({
                    "card_id": card.id,
                    "note_id": getattr(note, "id", None),
                    "field_idx": (_pre_snap or {}).get("field_idx", 0),
                    "block_html": (_pre_snap or {}).get("block_html"),
                })
            except Exception as snap_err:
                logger.debug(f"AI-Hints: inline-edit undo push skipped: {snap_err}")
        clear_hints(card, web)
        return

    if parser.update_note_with_hints(note, data, toggles, card):
        if _pre_snap_ok:
            try:
                _clear_redo_for_card(card.id)
                _push_ai_undo({
                    "card_id": card.id,
                    "note_id": getattr(note, "id", None),
                    "field_idx": (_pre_snap or {}).get("field_idx", 0),
                    "block_html": (_pre_snap or {}).get("block_html"),
                })
            except Exception as snap_err:
                logger.debug(f"AI-Hints: inline-edit undo push skipped: {snap_err}")
        mw.col.update_note(note)
        _invalidate_hints_block_cache(note)
        # Update cache with the modified dict
        _remember_generated_hints(card, data, toggles)
        # Push updated data to frontend (without refresh/flicker)
        if web:
            _push_hint_data_to_frontend(web, card, data, is_manual=False)
            tooltip("AI-Hints: Saved.")
    else:
        logger.error("AI-Hints: Failed to update note with edited items")

def add_item(card, web, item_type: str, new_value: str):
    """Append a new hint/option from the card's Ctrl+click "+ Add" row."""
    edit_item(card=card, web=web, item_type=item_type, index=None, new_value=new_value)

def on_webview_did_receive_js_message(handled, message, context):
    card, web = _get_card_and_web_from_context(context)
    
    if message.startswith("{"):
        try:
            data = _safe_loads(message)
            if isinstance(data, dict) and data.get("action") == "ai_hints_edit_item":
                edit_item(
                    card=card,
                    web=web,
                    item_type=data.get("type"),
                    index=data.get("index"),
                    new_value=data.get("value")
                )
                return (True, None)
            if isinstance(data, dict) and data.get("action") == "ai_hints_add_item":
                add_item(
                    card=card,
                    web=web,
                    item_type=data.get("type"),
                    new_value=data.get("value")
                )
                return (True, None)
            if isinstance(data, dict) and data.get("action") == "ai_hints_generate_override":
                _variant = data.get("variant")
                generate_hints(
                    card=card,
                    web=web,
                    is_manual=True,
                    override_provider=data.get("provider"),
                    override_model=data.get("model"),
                    override_variant=_variant if isinstance(_variant, dict) else None
                )
                return (True, None)
            if isinstance(data, dict) and data.get("action") == "ai_hints_model_picker":
                # Suspend/Resume Hotmouse while the picker popup is open so the
                # wheel scrolls the list instead of flipping cards.
                from .patches import hotmouse_patch
                if data.get("state") == "open":
                    hotmouse_patch.suspend_hotmouse()
                else:
                    hotmouse_patch.resume_hotmouse()
                return (True, None)
        except Exception as e:
            logger.error(f"AI-Hints: Failed to parse JS JSON message: {e}")

    if message == "ai_hints_generate":
        generate_hints(card=card, web=web)
        return (True, None)
    if message == "ai_hints_cancel":
        cancel_hints(card=card, web=web)
        return (True, None)
    if message == "ai_hints_clear":
        clear_hints(card=card, web=web)
        return (True, None)
    if message == "ai_hints_remove_warning":
        # Legacy path: older template.js builds rendered warnings with a
        # dedicated "Remove Warning" button. Current templates delete warnings
        # like any other hint (Ctrl/Cmd + ✕ via ai_hints_edit_item), so this
        # only fires from stale cached pages.
        remove_warning_hint(card=card, web=web)
        return (True, None)
    if message == "ai_hints_refresh":
        refresh_current_card(card=card, web=web)
        return (True, None)
    if message == "ai_hints_restart_speed_focus":
        restart_speed_focus_timer()
        return (True, None)
    if message == "ai_hints_show_menu":
        show_bottom_bar_menu()
        return (True, None)
    if message == "ai_hints_rate_good":
        # Rate card as "Good" (ease level 3 in Anki) and move forward
        try:
            # Prevent auto-answering if the user recently performed an undo to avoid skipping cards
            if time.time() - _last_undo_time < 0.8:
                logger.info("AI-Hints: Skipping auto-rating Good due to recent undo lock.")
                return (True, None)
            if mw.reviewer and mw.reviewer.state == "answer":
                # Ensure the reviewer is in the answer state when grading
                mw.reviewer._answerCard(3)
        except Exception as e:
            logger.error(f"AI-Hints: Failed to answer card via auto-rate: {e}")
        return (True, None)
    if message == "ai_hints_rate_again":
        # Rate card as "Again" (ease level 1 in Anki) and move forward
        try:
            # Prevent auto-answering if the user recently performed an undo to avoid skipping cards
            if time.time() - _last_undo_time < 0.8:
                logger.info("AI-Hints: Skipping auto-rating Again due to recent undo lock.")
                return (True, None)
            if mw.reviewer and mw.reviewer.state == "answer":
                # Ensure the reviewer is in the answer state when grading
                mw.reviewer._answerCard(1)
        except Exception as e:
            logger.error(f"AI-Hints: Failed to answer card via auto-rate again: {e}")
        return (True, None)
    if message == "ai_hints_skip":
        skip_ai_for_card(card=card, web=web)
        return (True, None)
    return handled

def cancel_hints(card=None, web=None):
    if card is None:
        card = mw.reviewer.card
    if not card:
        return
    if web is None:
        web = getattr(mw.reviewer, "web", None)
    
    card_id = getattr(card, "id", None)
    logger.info(f"AI-Hints: User requested cancel for card {card_id}")
    
    # Per-card cancel invalidates this card's generation token without setting
    # GLOBAL_STOP, so unrelated concurrent pre-generations are not aborted.
    if card_id:
        _generation_tokens.pop(card_id, None)
        _generating_card_ids.discard(card_id)
        
    if web:
        _set_frontend_generating(web, False, card_id=card_id)

def clear_hints(card=None, web=None):
    if card is None:
        card = mw.reviewer.card
    if not card:
        return

    if web is None:
        web = getattr(mw.reviewer, "web", None)

    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )
    
    note = card.note()
    if parser.clear_hints_from_note(note, card):
        # Remove hint/skip tags when clearing
        _clear_config = config
        tag_changed = False
        if _clear_config.get("tag_hinted_notes", False):
            _hint_tag = _clear_config.get("hint_tag", "ai-hints") or "ai-hints"
            tag_changed = _note_set_tag(note, _hint_tag, False) or tag_changed
        if _clear_config.get("tag_skipped_notes", True):
            _skip_tag = _clear_config.get("skip_tag", "ai-hints::skipped") or "ai-hints::skipped"
            tag_changed = _note_set_tag(note, _skip_tag, False) or tag_changed
        mw.col.update_note(note)
        _invalidate_hints_block_cache(note)
        _forget_generated_hints(card)
        _just_cleared_card_ids.add(card.id)
        logger.info("AI-Hints cleared for card %s", card.id)
        tooltip("AI-Hints: Cleared.")
        if web:
            _safe_web_eval(web, "if (window.aiHintsClearData) { window.aiHintsClearData(); }")
            QTimer.singleShot(
                100,
                lambda: (
                    None if _reviewer_is_ending or _qt_object_is_deleted(web)
                    else refresh_current_card(card=card, web=web)
                )
            )
    elif _cached_hints_for_card(card):
        _forget_generated_hints(card)
        tooltip("AI-Hints: Cleared.")
        if web:
            _safe_web_eval(web, "if (window.aiHintsClearData) { window.aiHintsClearData(); }")
            QTimer.singleShot(
                100,
                lambda: (
                    None if _reviewer_is_ending or _qt_object_is_deleted(web)
                    else refresh_current_card(card=card, web=web)
                )
            )
    else:
        tooltip("AI-Hints: No cached data found to clear.")

def remove_warning_hint(card=None, web=None):
    if card is None:
        card = mw.reviewer.card
    if not card:
        return

    if web is None:
        web = getattr(mw.reviewer, "web", None)

    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )
    
    note = card.note()
    if parser.remove_warning_hint_from_note(note, card):
        mw.col.update_note(note)
        _invalidate_hints_block_cache(note)
        _forget_generated_hints(card)
        logger.info("AI-Hints warning removed for card %s", card.id)
        tooltip("AI-Hints: Warning removed.")
        if web:
            QTimer.singleShot(
                100,
                lambda: (
                    None if _reviewer_is_ending or _qt_object_is_deleted(web)
                    else refresh_current_card(card=card, web=web)
                )
            )
    else:
        tooltip("AI-Hints: No warning found.")

def _selected_browser_card_ids(browser):
    selected_cards = getattr(browser, "selectedCards", None)
    if not callable(selected_cards):
        selected_cards = getattr(browser, "selected_cards", None)
    if callable(selected_cards):
        return list(selected_cards())

    table = getattr(browser, "table", None)
    get_selected = getattr(table, "get_selected_card_ids", None)
    if callable(get_selected):
        return list(get_selected())
    return []

def _get_card_from_collection(card_id):
    collection = getattr(mw, "col", None)
    if collection is None:
        return None

    get_card = getattr(collection, "get_card", None)
    if not callable(get_card):
        get_card = getattr(collection, "getCard", None)
    if callable(get_card):
        try:
            return get_card(card_id)
        except NotFoundError:
            # Card was deleted while a batch/queue still referenced it.
            # Treat as missing so worker loops skip it instead of crashing.
            logger.debug(f"AI-Hints: Card {card_id} no longer exists; skipping.")
            return None
    return None

def clear_ai_hints_for_cards(card_ids) -> tuple[int, int, int]:
    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )

    notes_by_id = {}
    changed_notes = {}
    changed_cards = 0
    missing_cards = 0

    for card_id in card_ids:
        try:
            card = _get_card_from_collection(card_id)
            if not card:
                missing_cards += 1
                continue

            note_id = getattr(card, "nid", None)
            if note_id is not None and note_id in notes_by_id:
                note = notes_by_id[note_id]
            else:
                note = card.note()
                if note_id is not None:
                    notes_by_id[note_id] = note

            if parser.clear_hints_from_note(note, card):
                changed_cards += 1
                changed_notes[note_id if note_id is not None else id(note)] = note
                _forget_generated_hints(card)
        except Exception as e:
            missing_cards += 1
            logger.error(f"Failed to clear AI-Hints for card {card_id}: {e}")

    for note in changed_notes.values():
        try:
            mw.col.update_note(note)
        except Exception as e:
            logger.error(f"Failed to update note after clearing AI-Hints: {e}")

    return len(card_ids), changed_cards, len(changed_notes)

def clear_ai_hints_from_browser_selection(browser):
    card_ids = _selected_browser_card_ids(browser)
    if not card_ids:
        tooltip("AI-Hints: Select one or more cards first.")
        return 0, 0, 0

    mw.checkpoint("Clear AI Hints")
    res = clear_ai_hints_for_cards(card_ids)
    changed_cards = res[1]

    if changed_cards:
        refresh_browser = getattr(browser, "onReset", None)
        if callable(refresh_browser):
            try:
                refresh_browser()
            except Exception as e:
                logger.error(f"Failed to refresh browser after clearing AI-Hints: {e}")

    if changed_cards:
        tooltip(
            f"AI-Hints: Cleared cached data from {changed_cards} "
            f"selected card{'s' if changed_cards != 1 else ''}."
        )
    else:
        tooltip("AI-Hints: No cached data found on the selected cards.")

    return res

def unskip_ai_hints_for_cards(card_ids) -> tuple[int, int, int]:
    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )

    notes_by_id = {}
    changed_notes = {}
    changed_cards = 0
    missing_cards = 0

    for card_id in card_ids:
        try:
            card = _get_card_from_collection(card_id)
            if not card:
                missing_cards += 1
                continue

            note_id = getattr(card, "nid", None)
            if note_id is not None and note_id in notes_by_id:
                note = notes_by_id[note_id]
            else:
                note = card.note()
                if note_id is not None:
                    notes_by_id[note_id] = note

            if parser.unskip_hints_from_note(note, card):
                changed_cards += 1
                changed_notes[note_id if note_id is not None else id(note)] = note
        except Exception as e:
            missing_cards += 1
            logger.error(f"Failed to unskip AI-Hints for card {card_id}: {e}")

    for note in changed_notes.values():
        try:
            mw.col.update_note(note)
        except Exception as e:
            logger.error(f"Failed to update note after unskipping AI-Hints: {e}")

    # Remove skip tags from all changed notes
    try:
        _unskip_config = _get_config() or {}
        if _unskip_config.get("tag_skipped_notes", True):
            skip_tag = _unskip_config.get("skip_tag", "ai-hints::skipped") or "ai-hints::skipped"
            for note in changed_notes.values():
                if _note_set_tag(note, skip_tag, False):
                    try:
                        mw.col.update_note(note)
                    except Exception as e:
                        logger.error(f"AI-Hints: Failed to remove skip tag from note: {e}")
    except Exception as e:
        logger.error(f"AI-Hints: Error removing skip tags after unskip: {e}")

    return len(card_ids), changed_cards, len(changed_notes)

def unskip_ai_hints_from_browser_selection(browser):
    card_ids = _selected_browser_card_ids(browser)
    if not card_ids:
        tooltip("AI-Hints: Select one or more cards first.")
        return 0, 0, 0

    mw.checkpoint("Unskip AI Hints")
    res = unskip_ai_hints_for_cards(card_ids)
    changed_cards = res[1]

    if changed_cards:
        refresh_browser = getattr(browser, "onReset", None)
        if callable(refresh_browser):
            try:
                refresh_browser()
            except Exception as e:
                logger.error(f"Failed to refresh browser after unskipping AI-Hints: {e}")

    if changed_cards:
        tooltip(
            f"AI-Hints: Re-enabled AI generation for {changed_cards} "
            f"selected card{'s' if changed_cards != 1 else ''}."
        )
    else:
        tooltip("AI-Hints: Selected cards were not in skipped status.")

    return res

def skip_ai_hints_for_cards(card_ids) -> tuple[int, int, int]:
    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )

    toggles = {
        "show_hints_button": config.get("show_hints_button", True),
        "show_options_button": config.get("show_options_button", True)
    }

    notes_by_id = {}
    changed_notes = {}
    changed_cards = 0
    missing_cards = 0

    for card_id in card_ids:
        try:
            card = _get_card_from_collection(card_id)
            if not card:
                missing_cards += 1
                continue

            note_id = getattr(card, "nid", None)
            if note_id is not None and note_id in notes_by_id:
                note = notes_by_id[note_id]
            else:
                note = card.note()
                if note_id is not None:
                    notes_by_id[note_id] = note

            data = {"hints": [], "options": [], "_skipped": True}
            if parser.update_note_with_hints(note, data, toggles, card):
                changed_cards += 1
                changed_notes[note_id if note_id is not None else id(note)] = note
                _remember_generated_hints(card, data, toggles)
        except Exception as e:
            missing_cards += 1
            logger.error(f"Failed to skip AI-Hints for card {card_id}: {e}")

    for note in changed_notes.values():
        try:
            mw.col.update_note(note)
        except Exception as e:
            logger.error(f"Failed to update note after skipping AI-Hints: {e}")

    # Add skip tags to all changed notes
    try:
        _skip_config = _get_config() or {}
        if _skip_config.get("tag_skipped_notes", True):
            skip_tag = _skip_config.get("skip_tag", "ai-hints::skipped") or "ai-hints::skipped"
            for note in changed_notes.values():
                if _note_set_tag(note, skip_tag, True):
                    try:
                        mw.col.update_note(note)
                    except Exception as e:
                        logger.error(f"AI-Hints: Failed to add skip tag to note: {e}")
        if _skip_config.get("tag_hinted_notes", False):
            hint_tag = _skip_config.get("hint_tag", "ai-hints") or "ai-hints"
            for note in changed_notes.values():
                if _note_set_tag(note, hint_tag, False):
                    try:
                        mw.col.update_note(note)
                    except Exception as e:
                        logger.error(f"AI-Hints: Failed to remove hint tag from skipped note: {e}")
    except Exception as e:
        logger.error(f"AI-Hints: Error applying skip tags: {e}")

    return len(card_ids), changed_cards, len(changed_notes)

def skip_ai_hints_from_browser_selection(browser):
    card_ids = _selected_browser_card_ids(browser)
    if not card_ids:
        tooltip("AI-Hints: Select one or more cards first.")
        return 0, 0, 0

    mw.checkpoint("Skip AI Hints")
    res = skip_ai_hints_for_cards(card_ids)
    changed_cards = res[1]

    if changed_cards:
        refresh_browser = getattr(browser, "onReset", None)
        if callable(refresh_browser):
            try:
                refresh_browser()
            except Exception as e:
                logger.error(f"Failed to refresh browser after skipping AI-Hints: {e}")

    if changed_cards:
        tooltip(
            f"AI-Hints: Marked {changed_cards} "
            f"selected card{'s' if changed_cards != 1 else ''} as skipped."
        )
    else:
        tooltip("AI-Hints: Selected cards were already marked as skipped or couldn't be updated.")

    return res

def _export_dialog_parent(owner):
    """Top-level widget that invoked the export dialog (browser window).

    Parenting the dialog to `mw` raises/activates the main window when it
    is opened from the (separate) Browser window, pushing the user out of
    the browser. Parenting to the invoking window keeps focus there.
    """
    try:
        from aqt.qt import QWidget
        win = getattr(owner, "window", None)
        candidate = win() if callable(win) else owner
        if isinstance(candidate, QWidget):
            return candidate
    except Exception:
        pass
    return mw

def _open_csv_export(card_ids=None, scope=None, scope_value=None, parent=None):
    from .config_ui.export_csv import open_export_csv_dialog
    return open_export_csv_dialog(
        parent if parent is not None else mw,
        card_ids=card_ids, scope=scope, scope_value=scope_value)

def on_browser_context_menu(browser, menu):
    # Add separator before our menu
    menu.addSeparator()
    
    # Create AI Hints sub-menu
    global QMenu
    if "QMenu" not in globals():
        from aqt.qt import QMenu
    ai_menu = QMenu("AI Hints", menu)
    menu.addMenu(ai_menu)
    
    has_selection = bool(_selected_browser_card_ids(browser))
    
    # Action 1: Batch Generation UI
    act_batch_ui = ai_menu.addAction("✨ Batch Generation...")
    act_batch_ui.setEnabled(has_selection)
    
    def open_batch_ui(_checked=False, b=browser):
        from .config_ui import on_config_dialog
        on_config_dialog(mw, tab_index=4, card_ids=_selected_browser_card_ids(b))
        
    act_batch_ui.triggered.connect(open_batch_ui)
    
    # Action 2: Skip AI for Selected Cards
    act_skip = ai_menu.addAction("Skip AI for Selected Cards")
    act_skip.setEnabled(has_selection)
    act_skip.triggered.connect(lambda _checked=False, b=browser: skip_ai_hints_from_browser_selection(b))

    # Action 2.5: Unskip AI for Selected Cards
    act_unskip = ai_menu.addAction("Unskip AI for Selected Cards")
    act_unskip.setEnabled(has_selection)
    act_unskip.triggered.connect(lambda _checked=False, b=browser: unskip_ai_hints_from_browser_selection(b))

    # Action 3: Clear
    act_clear = ai_menu.addAction("Clear AI-Hints")
    act_clear.setEnabled(has_selection)
    act_clear.triggered.connect(lambda _checked=False, b=browser: clear_ai_hints_from_browser_selection(b))

    # Action 4: Clean Orphaned Hints...
    act_orphans = ai_menu.addAction("🧹 Clean Orphaned Hints...")
    act_orphans.setEnabled(has_selection)
    def on_clean_orphans_triggered() -> None:
        from .config_ui.main_dialog import on_clean_orphaned_hints
        card_ids = _selected_browser_card_ids(browser)
        if card_ids:
            query = "cid:" + ",".join(map(str, card_ids))
            on_clean_orphaned_hints(query, f"selected cards ({len(card_ids)})")
    act_orphans.triggered.connect(on_clean_orphans_triggered)

    # Action 5: Export Cards as CSV...
    act_export = ai_menu.addAction("Export Cards as CSV...")
    act_export.setEnabled(has_selection)
    act_export.triggered.connect(
        lambda _checked=False, b=browser: _open_csv_export(
            card_ids=_selected_browser_card_ids(b), scope="selected",
            parent=_export_dialog_parent(b))
    )

def on_sidebar_context_menu(sidebar, menu, item, index) -> None:
    search_node = getattr(item, "search_node", None)
    if not search_node:
        return

    try:
        search_string = sidebar.col.build_search_string(search_node)
    except Exception:
        return

    if not search_string:
        return

    try:
        card_ids = sidebar.col.find_cards(search_string)
    except Exception as e:
        logger.error(f"Failed to find cards for sidebar search query '{search_string}': {e}")
        return

    if not card_ids:
        return

    from aqt.utils import askUser
    from .config_ui import on_config_dialog

    # Add separator before our menu
    menu.addSeparator()

    # Create AI Hints sub-menu
    global QMenu
    if "QMenu" not in globals():
        from aqt.qt import QMenu
    ai_menu = QMenu("AI Hints", menu)
    menu.addMenu(ai_menu)

    # Action 1: Batch Generation...
    act_batch = ai_menu.addAction("✨ Batch Generation...")
    act_batch.triggered.connect(
        lambda _checked=False, cids=card_ids: on_config_dialog(mw, tab_index=4, card_ids=cids)
    )

    # Action 2: Skip AI for Group
    act_skip = ai_menu.addAction("Skip AI for Group")
    def on_skip_triggered() -> None:
        mw.checkpoint("Skip AI Hints")
        res = skip_ai_hints_for_cards(card_ids)
        changed_cards = res[1]
        
        # Trigger reload of browser if active
        browser = getattr(sidebar, "browser", None)
        if browser:
            refresh_browser = getattr(browser, "onReset", None)
            if callable(refresh_browser):
                try:
                    refresh_browser()
                except Exception as e:
                    logger.error(f"Failed to refresh browser after skipping: {e}")
                    
        if changed_cards:
            tooltip(f"AI-Hints: Skipped AI generation for {changed_cards} cards.")
        else:
            tooltip("AI-Hints: Selected cards were already marked as skipped or couldn't be updated.")
    act_skip.triggered.connect(on_skip_triggered)

    # Action 3: Unskip AI for Group
    act_unskip = ai_menu.addAction("Unskip AI for Group")
    def on_unskip_triggered() -> None:
        mw.checkpoint("Unskip AI Hints")
        res = unskip_ai_hints_for_cards(card_ids)
        changed_cards = res[1]
        
        browser = getattr(sidebar, "browser", None)
        if browser:
            refresh_browser = getattr(browser, "onReset", None)
            if callable(refresh_browser):
                try:
                    refresh_browser()
                except Exception as e:
                    logger.error(f"Failed to refresh browser after unskipping: {e}")
                    
        if changed_cards:
            tooltip(f"AI-Hints: Re-enabled AI generation for {changed_cards} cards.")
        else:
            tooltip("AI-Hints: No skipped card indicators found in selected group.")
    act_unskip.triggered.connect(on_unskip_triggered)

    # Action 4: Clear AI-Hints
    act_clear = ai_menu.addAction("Clear AI-Hints")
    def on_clear_triggered() -> None:
        from .config_ui.main_dialog import _confirm_modeless
        def _proceed():
            mw.checkpoint("Clear AI Hints")
            res = clear_ai_hints_for_cards(card_ids)
            changed_cards = res[1]
        
            browser = getattr(sidebar, "browser", None)
            if browser:
                refresh_browser = getattr(browser, "onReset", None)
                if callable(refresh_browser):
                    try:
                        refresh_browser()
                    except Exception as e:
                        logger.error(f"Failed to refresh browser after clearing: {e}")
                    
            if changed_cards:
                tooltip(f"AI-Hints: Cleared cached data from {changed_cards} cards.")
            else:
                tooltip("AI-Hints: No cached data found on the selected cards.")
        _confirm_modeless(mw, "AI-Hints", f"Are you sure you want to clear AI Hints from all {len(card_ids)} cards in this group?", _proceed)
    act_clear.triggered.connect(on_clear_triggered)

    # Action 5: Export Cards as CSV...
    from .csv_export import parse_sidebar_search
    exp_scope, exp_value = parse_sidebar_search(search_string)
    if exp_scope is None:
        exp_scope, exp_value = "search", search_string
    act_export = ai_menu.addAction("Export Cards as CSV...")
    act_export.triggered.connect(
        lambda _checked=False, cids=card_ids, s=exp_scope, v=exp_value:
            _open_csv_export(card_ids=cids, scope=s, scope_value=v,
                             parent=_export_dialog_parent(sidebar))
    )

def on_deck_browser_context_menu(menu, did) -> None:
    from aqt.qt import QMenu, QAction
    from aqt.utils import askUser
    
    # Add separator before our menu
    menu.addSeparator()
    
    # Create AI Hints sub-menu
    ai_menu = QMenu("AI Hints", menu)
    menu.addMenu(ai_menu)
    
    # Action 1: Batch Generation...
    act_batch = ai_menu.addAction("✨ Batch Generation...")
    
    def get_deck_name(col) -> str:
        try:
            from anki.decks import DeckId
            return col.decks.name(DeckId(did))
        except:
            return col.decks.name(did)
            
    def on_batch_triggered() -> None:
        from aqt.operations import QueryOp
        def on_success(deck_name: str) -> None:
            if deck_name:
                from .config_ui import on_config_dialog
                on_config_dialog(mw, tab_index=4, deck_name=deck_name)
        QueryOp(
            parent=mw,
            op=get_deck_name,
            success=on_success,
        ).run_in_background()
        
    act_batch.triggered.connect(on_batch_triggered)
    
    # Action 2: Skip AI for All Cards in Deck
    act_skip = ai_menu.addAction("Skip AI for All Cards in Deck")
    
    def on_skip_triggered() -> None:
        from aqt.operations import QueryOp
        
        def run_skip(col) -> tuple[str, list[int]]:
            deck_name = get_deck_name(col)
            card_ids = col.find_cards(f'"deck:{escape_search_quoted(deck_name)}"')
            return deck_name, card_ids
            
        def on_success(res) -> None:
            deck_name, card_ids = res
            if not card_ids:
                tooltip("AI-Hints: No cards found in this deck.")
                return
            from .config_ui.main_dialog import _confirm_modeless
            def _proceed():
            
                def do_skip(col):
                    return skip_ai_hints_for_cards(card_ids)
                
                def on_skip_done(skip_res):
                    total, changed, changed_notes = skip_res
                    if changed > 0:
                        tooltip(f"AI-Hints: Marked {changed} cards as skipped.")
                    else:
                        tooltip("AI-Hints: Cards were already skipped or couldn't be updated.")
                    
                QueryOp(
                    parent=mw,
                    op=do_skip,
                    success=on_skip_done,
                ).run_in_background()
            _confirm_modeless(mw, "AI-Hints", f"Are you sure you want to mark all {len(card_ids)} cards in deck '{deck_name}' as skipped for AI hints?", _proceed)
        QueryOp(
            parent=mw,
            op=run_skip,
            success=on_success,
        ).run_in_background()
        
    act_skip.triggered.connect(on_skip_triggered)
    
    # Action 2.5: Unskip AI for All Cards in Deck
    act_unskip = ai_menu.addAction("Unskip AI for All Cards in Deck")
    
    def on_unskip_triggered() -> None:
        from aqt.operations import QueryOp
        
        def run_unskip(col) -> tuple[str, list[int], int]:
            deck_name = get_deck_name(col)
            card_ids = col.find_cards(f'"deck:{escape_search_quoted(deck_name)}"')
            config = _get_config() or {}
            parser = CardParser(
                mathjax_format=config.get("mathjax_format", "delimiters"),
                fix_latex=config.get("fix_latex", False)
            )
            # Group sibling cards by note so each note is loaded and parsed once
            # (a cloze note with N cards in the deck shares one field payload).
            cards_by_nid = {}
            for cid in card_ids:
                try:
                    card = _get_card_from_collection(cid)
                except Exception as e:
                    logger.error(f"AI-Hints: Failed to load card {cid} during skip count: {e}")
                    continue
                if card is None:
                    continue
                cards_by_nid.setdefault(getattr(card, "nid", None), []).append(card)

            total = len(card_ids)

            def _report_progress(done_count: int) -> None:
                def _update():
                    try:
                        mw.progress.update(
                            label=f"AI-Hints: Counting skipped cards... {done_count}/{total}",
                            value=done_count,
                            max=total,
                        )
                    except Exception:
                        pass
                try:
                    mw.taskman.run_on_main(_update)
                except Exception:
                    pass

            skipped_count = 0
            processed = 0
            last_report = 0.0
            for nid, cards in cards_by_nid.items():
                try:
                    note = mw.col.get_note(nid) if nid is not None else None
                except Exception as e:
                    logger.error(f"AI-Hints: Failed to load note {nid} during skip count: {e}")
                    note = None
                if note is not None:
                    for card in cards:
                        try:
                            if parser.is_card_skipped(note, card):
                                skipped_count += 1
                        except Exception as e:
                            logger.error(f"AI-Hints: Failed to check skip state for card {card.id}: {e}")
                processed += len(cards)
                now = time.time()
                if now - last_report >= 0.1:
                    last_report = now
                    _report_progress(processed)
            _report_progress(total)
            return deck_name, card_ids, skipped_count
            
        def on_success(res) -> None:
            deck_name, card_ids, skipped_count = res
            if not card_ids:
                tooltip("AI-Hints: No cards found in this deck.")
                return
            if skipped_count == 0:
                tooltip("AI-Hints: No skipped cards found in this deck.")
                return
            from .config_ui.main_dialog import _confirm_modeless
            def _proceed():
            
                def do_unskip(col):
                    return unskip_ai_hints_for_cards(card_ids)
                
                def on_unskip_done(unskip_res):
                    total, changed, changed_notes = unskip_res
                    if changed > 0:
                        tooltip(f"AI-Hints: Re-enabled AI generation for {changed} cards.")
                    else:
                        tooltip("AI-Hints: Selected cards were not in skipped status.")
                    
                QueryOp(
                    parent=mw,
                    op=do_unskip,
                    success=on_unskip_done,
                ).run_in_background()
            _confirm_modeless(mw, "AI-Hints", f"Are you sure you want to re-enable AI hints for {skipped_count} "
                f"skipped card{'s' if skipped_count != 1 else ''} in deck '{deck_name}'?", _proceed)
        QueryOp(
            parent=mw,
            op=run_unskip,
            success=on_success,
        ).with_progress("AI-Hints: Counting skipped cards...").run_in_background()
        
    act_unskip.triggered.connect(on_unskip_triggered)
    
    # Action 3: Clear AI-Hints for All Cards in Deck
    act_clear = ai_menu.addAction("Clear AI-Hints for All Cards in Deck")
    
    def on_clear_triggered() -> None:
        from aqt.operations import QueryOp
        
        def run_clear(col) -> tuple[str, list[int]]:
            deck_name = get_deck_name(col)
            card_ids = col.find_cards(f'"deck:{escape_search_quoted(deck_name)}"')
            return deck_name, card_ids
            
        def on_success(res) -> None:
            deck_name, card_ids = res
            if not card_ids:
                tooltip("AI-Hints: No cards found in this deck.")
                return
            from .config_ui.main_dialog import _confirm_modeless
            def _proceed():
                
                def do_clear(col):
                    return clear_ai_hints_for_cards(card_ids)
                
                def on_clear_done(clear_res):
                    total, changed, changed_notes = clear_res
                    if changed > 0:
                        tooltip(f"AI-Hints: Cleared data from {changed} cards.")
                    else:
                        tooltip("AI-Hints: No data found to clear.")
                    
                QueryOp(
                    parent=mw,
                    op=do_clear,
                    success=on_clear_done,
                ).run_in_background()
            _confirm_modeless(mw, "AI-Hints", f"Are you sure you want to clear AI hints from all {len(card_ids)} cards in deck '{deck_name}'? This cannot be undone.", _proceed)
        QueryOp(
            parent=mw,
            op=run_clear,
            success=on_success,
        ).run_in_background()
        
    act_clear.triggered.connect(on_clear_triggered)
    
    # Action 4: Clean Orphaned Hints...
    act_orphans = ai_menu.addAction("🧹 Clean Orphaned Hints...")
    def on_clean_orphans_triggered() -> None:
        from aqt.operations import QueryOp
        def run_orphans(col) -> str:
            return get_deck_name(col)
        def on_success(deck_name: str) -> None:
            if deck_name:
                from .config_ui.main_dialog import on_clean_orphaned_hints
                from .csv_export import escape_search_quoted
                query = f'deck:"{escape_search_quoted(deck_name)}"'
                on_clean_orphaned_hints(query, f"deck '{deck_name}'")
        QueryOp(
            parent=mw,
            op=run_orphans,
            success=on_success,
        ).run_in_background()
    act_orphans.triggered.connect(on_clean_orphans_triggered)

    # Action 5: Export Cards as CSV...
    act_export = ai_menu.addAction("Export Cards as CSV...")
    def on_export_triggered() -> None:
        from aqt.operations import QueryOp
        def on_success(deck_name: str) -> None:
            if deck_name:
                # The deck browser is rendered in the main Anki window;
                # keep mw as owner for this entry point.
                _open_csv_export(scope="deck", scope_value=deck_name, parent=mw)
        QueryOp(
            parent=mw,
            op=get_deck_name,
            success=on_success,
        ).run_in_background()
    act_export.triggered.connect(on_export_triggered)


def update_bottom_bar_button(card=None):
    config = _get_config() or {}
    reviewer = getattr(mw, "reviewer", None)
    bottom = getattr(getattr(reviewer, "bottom", None), "web", None)
    if not bottom:
        return

    if not config.get("show_in_bottom_bar", False):
        try:
            bottom.eval("""
                (function() {
                    const legacySlot = document.getElementById('ai-hints-bottom-slot');
                    if (legacySlot) {
                        legacySlot.remove();
                    }
                    const spacer = document.getElementById('ai-hints-bottom-spacer');
                    if (spacer) {
                        spacer.remove();
                    }
                    const group = document.getElementById('ai-hints-bottom-group');
                    const button = document.getElementById('ai-hints-bottom-button');
                    if (group && button) {
                        button.remove();
                        const parentCell = group.closest('td');
                        const children = Array.from(group.childNodes);
                        if (parentCell) {
                            parentCell.replaceChildren(...children);
                        }
                    }
                })();
            """)
        except Exception as e:
            logger.error(f"Failed to remove AI-Hints bottom button: {e}")
        return

    try:
        bottom.eval(_bottom_bar_button_script())
    except Exception as e:
        logger.error(f"Failed to add AI-Hints bottom button: {e}")

def _bottom_bar_button_script() -> str:
    return """
        (function() {
            const legacySlot = document.getElementById('ai-hints-bottom-slot');
            if (legacySlot) {
                legacySlot.remove();
            }
            if (document.getElementById('ai-hints-bottom-button')) {
                return;
            }

            const editBtn = document.querySelector("button[onclick*=\\"pycmd('edit')\\"], input[onclick*=\\"pycmd('edit')\\"]");
            const editCell = editBtn ? editBtn.closest('td') : null;
            const middle = document.getElementById('middle');
            if (!editBtn || !editCell || !middle) {
                return;
            }

            function cloneReviewButton(source, text) {
                const cloned = source.cloneNode(true);
                cloned.removeAttribute('id');
                cloned.title = 'AI-Hints';
                if (cloned.tagName === 'INPUT') {
                    cloned.value = text;
                } else {
                    cloned.textContent = text;
                }
                return cloned;
            }

            const aiBtn = cloneReviewButton(editBtn, 'AI Hints');
            aiBtn.id = 'ai-hints-bottom-button';
            aiBtn.removeAttribute('onclick');
            aiBtn.style.marginLeft = '0';
            aiBtn.onclick = function(event) {
                if (typeof pycmd === 'function') {
                    pycmd('ai_hints_show_menu');
                }
                event.preventDefault();
                event.stopPropagation();
            };

            const group = document.createElement('div');
            group.id = 'ai-hints-bottom-group';
            group.style.display = 'inline-flex';
            group.style.alignItems = 'flex-start';
            group.style.whiteSpace = 'nowrap';
            group.appendChild(editBtn);
            group.appendChild(aiBtn);
            editCell.replaceChildren(group);

            const placeholderCell = document.createElement('td');
            placeholderCell.id = 'ai-hints-bottom-spacer';
            placeholderCell.className = 'stat';
            placeholderCell.align = 'center';
            placeholderCell.vAlign = 'top';
            placeholderCell.setAttribute('aria-hidden', 'true');

            const placeholderBtn = cloneReviewButton(editBtn, 'AI Hints');
            placeholderBtn.removeAttribute('onclick');
            placeholderBtn.tabIndex = -1;
            placeholderBtn.disabled = true;
            placeholderBtn.style.marginLeft = '0';
            placeholderBtn.style.visibility = 'hidden';
            placeholderBtn.style.pointerEvents = 'none';
            placeholderCell.appendChild(placeholderBtn);

            middle.insertAdjacentElement('afterend', placeholderCell);
        })();
    """

def _find_speed_focus_module():
    import sys
    candidates = [
        "1046608507.reviewer",
        "speed_focus_mode.reviewer",
    ]
    for name in candidates:
        module = sys.modules.get(name)
        if module and hasattr(module, "set_answer_timeouts"):
            return module

    for module in list(sys.modules.values()):
        if (
            getattr(module, "PYCMD_IDENTIFIER", None) == "spdf"
            and hasattr(module, "set_answer_timeouts")
            and hasattr(module, "set_question_timeouts")
        ):
            return module
    return None

def restart_speed_focus_timer():
    sfm = _find_speed_focus_module()
    if not sfm:
        return

    try:
        reviewer = mw.reviewer
        if not reviewer or not reviewer.card:
            return

        if reviewer.state == "question":
            sfm.clear_answer_timeouts(reviewer)
            sfm.clear_question_timeouts(reviewer)
            sfm.set_answer_timeouts(reviewer)
        elif reviewer.state == "answer":
            sfm.clear_answer_timeouts(reviewer)
            sfm.clear_question_timeouts(reviewer)
            sfm.set_question_timeouts(reviewer)
    except Exception as e:
        logger.error(f"Failed to restart Speed Focus timer: {e}")

def refresh_current_card(card=None, web=None):
    if _reviewer_is_ending or (web is not None and _qt_object_is_deleted(web)):
        return

    reviewer = getattr(mw, "reviewer", None)
    
    if card:
        # NOTE: Do NOT call _forget_generated_hints(card) here.
        # refresh_current_card triggers _showQuestion() which fires on_show_question
        # → card_has_hints → cache lookup.
        # We no longer pop here. We let the consumption logic in on_show_question handle it.
        try:
            card.load()
            card.note().load()
        except Exception:
            pass
    
    # If we have a specific web view (e.g. Previewer), try to refresh it
    if web and card:
        # For Previewer, we can often just trigger a re-render
        # But if it's the reviewer, we use the specialized logic below
        if reviewer and web == reviewer.web:
            pass # Use standard reviewer logic
        else:
            # For other webviews, trigger frontend setup to sync data
            _trigger_frontend_setup(card, web=web)
            return

    if not reviewer or not getattr(reviewer, "card", None):
        return

    try:
        old_card = reviewer.card
        timer_started = getattr(
            old_card,
            "timer_started",
            getattr(old_card, "timerStarted", None),
        )

        get_card = getattr(getattr(mw, "col", None), "getCard", None)
        if callable(get_card):
            reviewer.card = get_card(old_card.id)
        else:
            try:
                old_card.load()
            except Exception:
                pass

        if timer_started is not None and getattr(reviewer, "card", None):
            if hasattr(reviewer.card, "timer_started"):
                reviewer.card.timer_started = timer_started
            else:
                reviewer.card.timerStarted = timer_started

        # Force the current face to redraw so newly-saved hints appear on the
        # question side immediately instead of waiting for Show Answer.
        state = getattr(reviewer, "state", None)
        if state == "question":
            show_question = getattr(reviewer, "_showQuestion", None)
            if callable(show_question):
                show_question()
                return
        elif state == "answer":
            show_answer = getattr(reviewer, "_showAnswer", None)
            if callable(show_answer):
                show_answer()
                return

        if hasattr(reviewer, "refresh") and callable(reviewer.refresh):
            reviewer.refresh()
            return

        redraw = getattr(reviewer, "_redraw_current_card", None)
        if callable(redraw):
            redraw()
            return
    except Exception as e:
        logger.error(f"Failed to refresh reviewer card: {e}")

def skip_ai_for_card(card=None, web=None):
    if card is None:
        card = mw.reviewer.card
    if not card:
        return
    
    if web is None:
        web = getattr(mw.reviewer, "web", None)

    logger.info(f"AI-Hints: Skipping AI for card {card.id}")
    
    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )
    
    data = {"hints": [], "options": [], "_skipped": True, "_generation_type": "skip"}
    _apply_results_to_card(card, data, is_manual=True, web=web)

def show_bottom_bar_menu():
    reviewer = getattr(mw, "reviewer", None)
    if not reviewer or not reviewer.card:
        return

    menu = QMenu(mw)
    
    # 1. Show Hint
    a_hint = QAction("Show Hint", menu)
    a_hint.triggered.connect(lambda: reviewer.web.eval(_click_ai_hints_action_script("toggle-hints")))
    menu.addAction(a_hint)
    
    # 2. Show Options
    a_opts = QAction("Show Options", menu)
    a_opts.triggered.connect(lambda: reviewer.web.eval(_click_ai_hints_action_script("toggle-options")))
    menu.addAction(a_opts)
    
    menu.addSeparator()

    # 3. Refresh. NOTE: connect via lambda — QAction.triggered emits a
    # `checked` bool that bare connections would land in the first
    # parameter (card=False made Skip a no-op and Regenerate non-manual).
    a_refresh = QAction("Refresh", menu)
    a_refresh.triggered.connect(lambda _checked=False: refresh_current_card())
    menu.addAction(a_refresh)

    # 4. Regenerate
    a_regen = QAction("Regenerate All", menu)
    a_regen.triggered.connect(lambda _checked=False: generate_hints(is_manual=True))
    menu.addAction(a_regen)

    # 5. Skip AI
    a_skip = QAction("Skip AI Generation", menu)
    a_skip.triggered.connect(lambda _checked=False: skip_ai_for_card())
    menu.addAction(a_skip)
    
    menu.addSeparator()
    
    # 6. Config
    a_config = QAction("Settings...", menu)
    def open_settings():
        from .config_ui import on_config_dialog
        on_config_dialog(mw)
    a_config.triggered.connect(open_settings)
    menu.addAction(a_config)
    
    menu.exec(QPoint(mw.cursor().pos()))

def _click_ai_hints_action_script(action: str) -> str:
    selector = json.dumps(f'[data-ai-hints-action="{action}"]')
    return f"""
        (function() {{
            const button = document.querySelector({selector});
            if (button && !button.disabled) {{
                button.click();
            }}
        }})();
    """

def close_popup_if_open():
    global _popup_dialog_instance
    if _popup_dialog_instance:
        _popup_dialog_instance.close()
        _popup_dialog_instance = None

def generate_hints(is_manual=True, card=None, is_pregen=False, web=None, override_provider=None, override_model=None, override_variant=None):
    global _network_paused_card
    if card is None:
        card = mw.reviewer.card
    if not card:
        return
        
    if web is None:
        web = getattr(mw.reviewer, "web", None)

    config = _get_config() or {}
    # Master switch: if both hints and options generation are disabled, the addon
    # does nothing (manual, auto, pregen, and batch all funnel through here).
    if not config.get("generate_hints_enabled", True) and not config.get("generate_options_enabled", True):
        if not is_pregen:
            logger.info("AI-Hints: Generation is disabled (hints and options both off). Skipping.")
            try:
                tooltip("AI-Hints: Generation disabled — enable hints/options in Settings.")
            except Exception:
                pass
        return

    card_id = getattr(card, "id", None)
    
    # Check cache first for manual generation (to avoid redundant API calls)
    pregen_cache = _get_pregenerated_data()
    if not is_pregen and card_id in pregen_cache:
        cache_parser = CardParser(
            mathjax_format=config.get("mathjax_format", "delimiters"),
            fix_latex=config.get("fix_latex", False),
        )
        # Do not consume a cached result when another fresh attempt is already
        # running for this card. The worker completion will own the write.
        if card_id in _generating_card_ids:
            if web:
                _set_frontend_generating(web, True, card_id=card_id)
            return
        cached_data = pregen_cache.pop(card_id)
        if _pregen_data_matches_card(card, cached_data, cache_parser):
            logger.info(f"AI-Hints: Found pre-generated data for card {card_id} in disk cache. Applying directly.")
            _apply_results_to_card(card, _strip_pregen_source(cached_data), is_manual=is_manual, web=web)
            return
        logger.info(f"AI-Hints: Discarding stale pre-generated data for card {card_id}; source content changed.")

    if card_id in _generating_card_ids:
        if not is_pregen and web:
            # If we arrive at a card already being pre-generated, 
            # just trigger the UI animation so the user sees the progress.
            _set_frontend_generating(web, True, card_id=card_id)
        return
    
    # Priority: If ANY card is currently generating and this is a pre-gen, abort.
    # Current card (manual or auto) always has priority.
    if is_pregen and _generating_card_ids:
        return

    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )

    # A reviewer card can temporarily appear contentless while a cloze is being
    # created/edited, or while Anki is reconciling a just-added cloze card.
    # Never persist `_skipped` from this transient state: doing so can leave a
    # newly-created card permanently marked skipped. Just bail out without a
    # write; a later explicit request or review pass can retry with settled data.
    front, back = parser.get_note_content(card.note(), card)
    if not front and not back:
        logger.info(
            "AI-Hints: No usable content for card %s (likely a missing or changing cloze); "
            "not saving a skipped marker.",
            card_id,
        )
        if is_pregen:
            _pregen_contentless_until[card_id] = (
                time.time() + PREGEN_CONTENTLESS_COOLDOWN_SECONDS
            )
            _trigger_next_pregeneration(card_id)
        return

    # Starting a new attempt supersedes any older worker for this card. Its
    # provider request may still return (including via linger), but on_done
    # must not allow it to write over the newer attempt's result.
    generation_token = _next_generation_token(card_id)
    _generating_card_ids.add(card_id)

    def _abort_attempt():
        # Retire this attempt's ownership (only if still current). Used by
        # every early-exit below so a failed setup can never wedge the card
        # in _generating_card_ids with no worker left to clear it.
        _generating_card_ids.discard(card_id)
        if _generation_tokens.get(card_id) == generation_token:
            _generation_tokens.pop(card_id, None)
    # Past the offline gate: this attempt owns the card now, so a reconnect
    # must not fire a duplicate generation for it.
    if _network_paused_card == card_id:
        _network_paused_card = None

    restart_speed_focus_timer()

    config = _get_config() or {}
    
    provider = override_provider or config.get("ai_provider", "openai")

    try:
        client = AIClient(config, is_pregen=is_pregen)
    except Exception as e:
        logger.error(f"AI-Hints: failed to create AI client for card {card_id}: {e}")
        _abort_attempt()
        if web:
            _set_frontend_generating(web, False, card_id, is_pregen)
        return
    if web:
        # Surface linger waits on this card's own animation slot: while the
        # fallback walk blocks on a higher-priority lingering retry, the button
        # swaps to the distinct amber "waiting" style, and back on exit.
        # NOTE: generate_options runs on a background thread, so every push
        # MUST be marshalled to the main loop — touching the webview from a
        # non-GUI thread hard-crashes Qt.
        def _linger_status_cb(status, _web=web, _cid=card_id, _pregen=is_pregen):
            def _push():
                try:
                    if status:
                        _set_frontend_generating(_web, True, _cid, _pregen, "Lingering")
                    else:
                        _set_frontend_generating(_web, True, _cid, _pregen)
                except Exception:
                    pass
            try:
                mw.taskman.run_on_main(_push)
            except Exception:
                pass
        client.status_cb = _linger_status_cb
    try:
        _offline = "unittest" not in sys.modules and not client.is_network_available()
    except Exception:
        _offline = False
    if _offline:
        if not is_pregen:
            logger.info(f"AI-Hints: Network offline, generation paused for card {card_id}.")
            tooltip("AI-Hints: Network offline. Generation will resume when connectivity returns.")
        else:
            logger.info(f"AI-Hints: Network offline, pre-generation paused for card {card_id}.")
        if web:
            _set_frontend_generating(web, False, card_id, is_pregen, "Offline", "Network offline")
        _abort_attempt()
        # Only a foreground/auto attempt is worth resuming; a paused pre-generation
        # is picked up by the normal chain on reconnect anyway.
        if not is_pregen:
            _network_paused_card = card_id
        return

    try:
        _override_ready = client.has_ready_provider(override_provider) if override_provider else True
    except Exception:
        _override_ready = False
    if override_provider and not _override_ready:
        _abort_attempt()
        if not is_pregen:
            is_custom = override_provider in (config.get("custom_providers") or {})
            show_api_error_dialog(override_provider, is_custom=is_custom)
            # Stop animation in frontend
            _set_frontend_generating(web, False)
        return

    try:
        _any_ready = client.has_any_ready_provider()
    except Exception:
        _any_ready = False
    if not _any_ready:
        _abort_attempt()
        if not is_pregen:
            is_custom = provider in (config.get("custom_providers") or {})
            show_api_error_dialog(provider if provider else None, is_custom=is_custom)
            # Stop animation in frontend
            _set_frontend_generating(web, False)
        return

    logger.info(f"AI-Hints generating for card {card_id} (ord={card.ord}, manual={is_manual}, pregen={is_pregen}) using {provider}")
    
    if is_manual:
        # User explicitly asked for generation; clear any active emergency stop
        state.GLOBAL_STOP = False

    # Trigger animation in frontend
    if web:
        _set_frontend_generating(web, True, card_id, is_pregen)

    def on_done(data):
        # A cancellation or a newer generation may have claimed this card while
        # the network request was still running. Such stale completions must
        # never touch the note or clear the newer attempt's generating state.
        if not _generation_is_current(card_id, generation_token):
            if card_id not in _generation_tokens:
                _generating_card_ids.discard(card_id)
            logger.info(
                f"AI-Hints: Discarding stale generation result for card {card_id} "
                f"(attempt {generation_token}, current {_generation_tokens.get(card_id)})."
            )
            return

        # A cancel is authoritative even if the user navigated to another card
        # (which may reset the legacy global emergency-stop flag).
        if state.GLOBAL_STOP:
            logger.info(f"AI-Hints: Discarding generation result for card {card_id} after cancellation/stop.")
            _generation_tokens.pop(card_id, None)
            _generating_card_ids.discard(card_id)
            _set_frontend_generating(web, False, card_id, is_pregen)
            return

        # This callback owns the card and will run once; retire the token now.
        # The global serial ensures a later attempt can never reuse it.
        _generation_tokens.pop(card_id, None)

        # ALWAYS discard from generating set immediately so other code (and UI refreshes)
        # know this specific task is finished.
        _generating_card_ids.discard(card_id)

        try:
            if not mw.col:
                return

            if state.GLOBAL_STOP:
                logger.info(f"AI-Hints: Generation aborted for card {card_id} via Emergency Stop signal.")
                # Clear animation
                _set_frontend_generating(web, False, card_id, is_pregen)
                return

            # --- Undo Protection Shield (1.0s) ---
            # If an Undo recently happened, discard ANY generation that finishes 
            # to prevent 'future' data from overwriting the 'reverted' state.
            if time.time() - _last_undo_time < 1.0:
                logger.info(f"AI-Hints: Discarding finished generation for {card_id} due to recent Undo protection.")
                _set_frontend_generating(web, False, card_id, is_pregen)
                return

            if is_pregen:
                current_reviewer_card = getattr(mw.reviewer, "card", None)
                is_on_screen = current_reviewer_card and current_reviewer_card.id == card_id
                
                if data and (data.get("hints") or data.get("options")):
                    data["_generation_type"] = "pregen"
                    data["_pregen_front"] = front
                    data["_pregen_back"] = back
                    if is_on_screen:
                         logger.info(f"AI-Hints: Pre-generation complete for {card_id} (Applied immediately).")
                         _apply_results_to_card(card, _strip_pregen_source(data), is_manual=False, web=web, skip_redraw=True)
                         # Explicitly clear frontend state as well for double safety
                         _set_frontend_generating(web, False, card_id, is_pregen)
                    elif config.get("pregen_direct_save", False):
                        _apply_results_to_card(card, _strip_pregen_source(data), is_manual=False, web=None, update_ui=False)
                        logger.info(f"AI-Hints: Pre-generation complete for {card_id} (Saved directly to note).")
                        _set_frontend_generating(web, False, card_id, is_pregen)
                    else:
                        _get_pregenerated_data()[card_id] = data
                        logger.info(f"AI-Hints: Pre-generation complete for {card_id} (Saved to disk cache).")
                        _set_frontend_generating(web, False, card_id, is_pregen)
                else:
                    logger.info(f"AI-Hints: Pre-generation for {card_id} failed or returned no data.")
                    # If pre-gen failed and it was on screen (upgraded to foreground), clear animation
                    if is_on_screen:
                        _set_frontend_generating(web, False, card_id, is_pregen, "Failed")
                    else:
                        _set_frontend_generating(web, False, card_id, is_pregen)
                
                # IMPORTANT: Trigger the NEXT pre-generation to fill the buffer
                _trigger_next_pregeneration(card_id)
                return

            # --- Foreground / Standard Generation Path ---
            # Identity Verification: verify the card is still the one on screen
            current_reviewer_card = getattr(mw.reviewer, "card", None)
            if not current_reviewer_card or current_reviewer_card.id != card.id:
                # The user moved to another card or left the reviewer while
                # generation was in flight. Save silently without touching UI.
                logger.info(
                    f"AI-Hints: Generation finished for {card_id}, but user is now on "
                    f"{current_reviewer_card.id if current_reviewer_card else 'none'}. Saving to note without UI update."
                )
                if data and (data.get("hints") or data.get("options")):
                    if is_manual:
                        data["_generation_type"] = "regenerate" if card_has_hints(card) else "manual"
                    else:
                        data["_generation_type"] = "auto"
                    if _apply_results_to_card(card, _strip_pregen_source(data), is_manual=is_manual, web=None, update_ui=False):
                        _trigger_next_pregeneration(card_id)
                _set_frontend_generating(web, False, card_id, is_pregen)
                return

            if not data or (not data.get("hints") and not data.get("options")):
                if data is None:
                    data = {}
                err_status = data.get("_ai_error_type") or "Failed"
                err_msg = data.get("_ai_error_msg", "")
                
                # Safely update frontend to transition from animation -> feedback -> rest state
                try:
                    _set_frontend_generating(web, False, card_id, is_pregen, err_status, err_msg)
                except Exception:
                    pass
                return

            if data and (data.get("hints") or data.get("options")):
                if is_manual:
                    data["_generation_type"] = "regenerate" if card_has_hints(card) else "manual"
                else:
                    data["_generation_type"] = "auto"

            if _apply_results_to_card(card, _strip_pregen_source(data), is_manual=is_manual, web=web):
                # The current card just got its data — refill the pre-generation
                # buffer for the NEXT cards regardless of how this generation was
                # started (manual generations used to skip this, starving the
                # buffer until some later auto event happened to fire).
                _trigger_next_pregeneration(card_id)

                # Double safety: clear animation for current card
                _set_frontend_generating(web, False, card_id, is_pregen)
            else:
                try:
                    _set_frontend_generating(web, False, card_id, is_pregen, "Failed")
                except Exception: pass
                info("AI-Hints: No hints or options were generated.")
        finally:
            # Final safety discard
            _generating_card_ids.discard(card_id)

    import threading

    def run_async():
        import socket
        import urllib.error
        try:
            res = client.generate_options(front, back, override_provider=override_provider, only_this_provider=bool(override_provider), override_model=override_model, override_variant=override_variant)
            _schedule_generation_done(card_id, on_done, res, token=generation_token)
        except Exception as e:
            logger.error(f"AI-Hints generation error: {e}")
            
            is_network = False
            if isinstance(e, (socket.timeout, ConnectionError, TimeoutError)):
                is_network = True
            elif isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError):
                is_network = True
            
            payload = {
                "hints": [], 
                "options": [], 
                "_ai_error_type": "Offline" if is_network else "Failed",
                "_ai_error_msg": str(e)
            }
            _schedule_generation_done(card_id, on_done, payload, token=generation_token)

    try:
        threading.Thread(target=run_async, daemon=True).start()
    except Exception as e:
        logger.error(f"AI-Hints: failed to start generation thread for card {card_id}: {e}")
        _abort_attempt()
        if web:
            _set_frontend_generating(web, False, card_id, is_pregen)

def _card_is_skipped(card):
    """True when this card's block is deliberately marked skipped (`_skipped`)."""
    if not card:
        return False
    config = _get_config() or {}
    try:
        parser = CardParser(
            mathjax_format=config.get("mathjax_format", "delimiters"),
            fix_latex=config.get("fix_latex", False)
        )
        return parser.is_card_skipped(card.note(), card)
    except Exception:
        return False

def card_has_hints(card):
    if not card:
        return False
    
    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )
    
    try:
        # The note on disk is authoritative. The in-memory generation cache
        # can be stale if the note was edited or its hints cleared outside
        # the add-on (manual field edit, external tool, undo) — trusting it
        # made pre-gen treat such cards as already prepared and skip them.
        return bool(_cached_find_hints_block(parser, card.note(), card))
    except Exception:
        return False

def _stored_hint_models_for_note(note):
    """Yield (model, card_key) pairs stored in a note's AI-Hints JSON blocks."""
    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )
    try:
        for entry in parser._extract_all_hints_from_fields(note):
            data = entry.get("data") or {}
            model = data.get("_model")
            if model and str(model).strip():
                yield str(model).strip(), entry.get("card_key")
    except Exception:
        return

def collect_stored_models() -> list:
    """Return a sorted, de-duplicated list of every model recorded on any card."""
    models = {}
    try:
        for nid in mw.col.find_notes(""):
            try:
                note = mw.col.get_note(nid)
            except Exception:
                continue
            for model, _ in _stored_hint_models_for_note(note):
                models[model] = True
    except Exception as e:
        logger.error(f"AI-Hints: Failed to scan stored models: {e}")
        return []
    return sorted(models.keys(), key=str.lower)

def _iter_stored_model_matches(model_filter, note_ids=None, card_ids=None):
    """Yield (scanned, total, matched) after each note; return matched card ids.

    Generator form of find_cards_by_stored_model so callers can drive the
    scan in non-blocking timer slices instead of one synchronous loop.
    """
    target = (model_filter or "").strip().lower()
    if not target:
        return []
    if card_ids is not None:
        card_ids = set(card_ids)
    config = _get_config() or {}
    parser = CardParser(
        mathjax_format=config.get("mathjax_format", "delimiters"),
        fix_latex=config.get("fix_latex", False)
    )
    matches = []
    seen = set()
    try:
        if note_ids is not None:
            all_nids = list(note_ids)
        else:
            all_nids = mw.col.find_notes("")
        total = len(all_nids)
        for idx, nid in enumerate(all_nids):
            try:
                note = mw.col.get_note(nid)
                cards = note.cards()
            except Exception:
                yield (idx + 1, total, len(matches))
                continue
            if not cards:
                yield (idx + 1, total, len(matches))
                continue
            multi = len(cards) > 1
            for entry in parser._extract_all_hints_from_fields(note):
                data = entry.get("data") or {}
                model = data.get("_model")
                if not model or str(model).strip().lower() != target:
                    continue
                card_key = entry.get("card_key")
                if multi:
                    ord_for_key = None
                    if card_key and str(card_key)[0].lower() == "c":
                        try:
                            ord_for_key = int(str(card_key)[1:]) - 1
                        except Exception:
                            ord_for_key = None
                    for c in cards:
                        if card_ids is not None and c.id not in card_ids:
                            continue
                        if ord_for_key is None or c.ord == ord_for_key:
                            marker = (c.id, card_key)
                            if marker not in seen:
                                seen.add(marker)
                                matches.append(c.id)
                    break
                else:
                    c = cards[0]
                    marker = (c.id, card_key)
                    if marker not in seen:
                        seen.add(marker)
                        matches.append(c.id)
                    break
            yield (idx + 1, total, len(matches))
    except Exception as e:
        logger.error(f"AI-Hints: Failed to scan cards by stored model: {e}")
    return matches


def find_cards_by_stored_model(model_filter, progress_cb=None, update_every=50, note_ids=None, card_ids=None) -> list:
    """Return card ids whose stored AI _model matches model_filter (case-insensitive).

    By default the whole collection is scanned. Pass `note_ids` to limit the
    scan to a set of note ids (e.g. a deck), and/or `card_ids` to further
    restrict matches to a set of card ids (e.g. a browser selection).

    progress_cb(scanned, total, matched) is invoked roughly every `update_every`
    notes so the caller can keep the UI responsive / animate a progress indicator.
    """
    gen = _iter_stored_model_matches(model_filter, note_ids=note_ids, card_ids=card_ids)
    try:
        while True:
            scanned, total, matched = next(gen)
            if progress_cb and ((scanned - 1) % update_every == 0 or scanned == total):
                progress_cb(scanned, total, matched)
    except StopIteration as done:
        return done.value or []

def _card_saved_version(card) -> str:
    """Return the addon version string stored inside the card's JSON block.
    Returns an empty string if no version was recorded (i.e. generated before
    version tracking was introduced).
    """
    if not card:
        return ""
    # Check in-memory cache first
    cached = _cached_hints_for_card(card)
    if cached:
        data = cached.get("data") or {}
        ver = data.get("_version", "")
        if ver:
            return str(ver)
    try:
        import re
        import html as _html
        note = card.note()
        fields = getattr(note, "fields", [])
        if not fields and hasattr(note, "values"):
            fields = list(note.values())
        for field_val in fields:
            if not isinstance(field_val, str):
                continue
            from .card_parser import _iter_hint_blocks as _cp_iter_hint_blocks
            for _bm in _cp_iter_hint_blocks(field_val):
                raw = _html.unescape(_bm.group(1) or "")
                try:
                    parsed = _safe_loads(raw)
                    # Handle keyed payload (cloze)
                    card_ord = getattr(card, "ord", None)
                    if card_ord is not None:
                        card_key = f"c{card_ord + 1}"
                        if isinstance(parsed, dict) and card_key in parsed:
                            parsed = parsed[card_key]
                    if isinstance(parsed, dict):
                        return str(parsed.get("_version", ""))
                except Exception:
                    pass
    except Exception:
        pass
    return ""

def _version_less_than(v1: str, v2: str) -> bool:
    """Return True if version string v1 is strictly less than v2.
    Compares as tuples of integers (major, minor, patch).
    An empty or unparseable version is treated as 0.0.0.
    """
    def _parse(v: str):
        try:
            parts = []
            for piece in str(v).strip().lstrip("v").split("."):
                # Tolerate suffixes like "7-beta": take the leading integer.
                digits = ""
                for ch in piece.strip():
                    if ch.isdigit():
                        digits += ch
                    else:
                        break
                parts.append(int(digits) if digits else 0)
            # Pad to 3 components
            while len(parts) < 3:
                parts.append(0)
            return tuple(parts[:3])
        except Exception:
            return (0, 0, 0)
    return _parse(v1) < _parse(v2)

def _card_saved_generation_time(card) -> str:
    """Return the generation time string stored inside the card's JSON block (in format %Y-%m-%d %H:%M:%S).
    Returns an empty string if no generation time was recorded.
    """
    if not card:
        return ""
    cached = _cached_hints_for_card(card)
    if cached:
        data = cached.get("data") or {}
        time_str = data.get("_generated_at", "")
        if time_str:
            return str(time_str)
    try:
        import re
        import html as _html
        note = card.note()
        fields = getattr(note, "fields", [])
        if not fields and hasattr(note, "values"):
            fields = list(note.values())
        for field_val in fields:
            if not isinstance(field_val, str):
                continue
            from .card_parser import _iter_hint_blocks as _cp_iter_hint_blocks
            for _bm in _cp_iter_hint_blocks(field_val):
                raw = _html.unescape(_bm.group(1) or "")
                try:
                    parsed = _safe_loads(raw)
                    card_ord = getattr(card, "ord", None)
                    if card_ord is not None:
                        card_key = f"c{card_ord + 1}"
                        if isinstance(parsed, dict) and card_key in parsed:
                            parsed = parsed[card_key]
                    if isinstance(parsed, dict):
                        return str(parsed.get("_generated_at", ""))
                except Exception:
                    pass
    except Exception:
        pass
    return ""

def _time_less_than(t1: str, t2: str) -> bool:
    """Return True if time string t1 is strictly older than t2.
    Supports %Y-%m-%d %H:%M:%S and partial formats.
    """
    if not t1 or not t2:
        return False
    t1_clean = t1.strip().replace("T", " ")
    t2_clean = t2.strip().replace("T", " ")
    from datetime import datetime
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt1 = datetime.strptime(t1_clean, fmt)
            dt2 = datetime.strptime(t2_clean, fmt)
            return dt1 < dt2
        except ValueError:
            pass
    min_len = min(len(t1_clean), len(t2_clean))
    if min_len >= 10:
        try:
            dt1 = datetime.strptime(t1_clean[:min_len], "%Y-%m-%d %H:%M:%S"[:min_len])
            dt2 = datetime.strptime(t2_clean[:min_len], "%Y-%m-%d %H:%M:%S"[:min_len])
            return dt1 < dt2
        except ValueError:
            pass
    return t1_clean < t2_clean

def trigger_js_click(text_contains: str, emoji: str) -> None:
    web = getattr(mw.reviewer, "web", None)
    if not web:
        return
    # json.dumps both needles so quotes/backslashes in config values can't
    # break out of the JS string literals.
    text_needle = json.dumps(str(text_contains))
    emoji_needle = json.dumps(str(emoji))
    js = f"""
    (function() {{
        const btns = document.querySelectorAll('.ai-hints-btn');
        for (const btn of btns) {{
            const txt = btn.textContent || "";
            if (txt.includes({text_needle}) || txt.includes({emoji_needle})) {{
                btn.click();
                break;
            }}
        }}
    }})();
    """
    _safe_web_eval(web, js)

def on_state_shortcuts_will_change(state: str, shortcuts: list) -> None:
    if state != "review":
        return

    config = _get_config() or {}
    shortcuts_cfg = config.get("shortcuts", {})
    if not shortcuts_cfg:
        return

    modifier = shortcuts_cfg.get("modifier", "alt")

    def get_shortcut_string(mod: str, key: str) -> str:
        if not key:
            return ""
        key_str = key.strip().upper()
        if not key_str:
            return ""
        if not mod or mod.lower() == "none":
            return key_str
        
        # Support compound modifiers like ctrl+shift -> Ctrl+Shift+Key
        parts = [p.strip().capitalize() for p in mod.split("+") if p.strip()]
        if not parts:
            return key_str
        return "+".join(parts) + "+" + key_str

    def get_front_shortcut_string(key: str) -> str:
        if not key:
            return ""
        return key.strip().upper()

    def front_side_only(action):
        def wrapped():
            reviewer = getattr(mw, "reviewer", None)
            if reviewer and getattr(reviewer, "state", "") == "question":
                action()
        return wrapped

    def add_shortcut(shortcut_text: str, action) -> None:
        if shortcut_text and not any(existing[0] == shortcut_text for existing in shortcuts):
            shortcuts.append((shortcut_text, action))

    # Step back through AI writes on the current card (replaced result ->
    # original). Fixed binding; independent of the user's modifier scheme.
    add_shortcut("Ctrl+Alt+Z", undo_last_ai_update)
    # Forward again through displaced AI states.
    add_shortcut("Ctrl+Alt+Shift+Z", redo_last_ai_update)

    # Register bare option keys before the add-on's legacy bare button keys.
    # Anki consumes these shortcuts at the reviewer level, so JavaScript never
    # gets a chance to handle them. The callback is question-side-only and
    # becomes a no-op when no option with that number is rendered.
    # Older configs may not have option-selection keys; leave those configs'
    # existing bare shortcuts untouched until the setting is initialized.
    opt_keys_str = shortcuts_cfg.get("select-options-keys", "")
    option_digits = []
    if opt_keys_str == "1-9":
        option_digits = list(range(1, 10))
    elif "-" in opt_keys_str:
        try:
            start, end = (int(part.strip()) for part in opt_keys_str.split("-", 1))
            option_digits = list(range(start, end + 1))
        except (TypeError, ValueError):
            pass
    else:
        for key in opt_keys_str.split(","):
            try:
                option_digits.append(int(key.strip()))
            except (TypeError, ValueError):
                pass

    def select_option_js(index: int):
        web = getattr(mw.reviewer, "web", None)
        if not web:
            return
        web.eval(f"""
            (function() {{
                const listItems = document.querySelectorAll('.ai-hints-list li');
                if (listItems && listItems[{index}]) listItems[{index}].click();
            }})();
        """)

    def install_option_shortcut(digit: int) -> None:
        key = str(digit)
        index = digit - 1
        for pos, (existing_key, existing_action) in enumerate(shortcuts):
            if existing_key != key:
                continue
            if getattr(existing_action, "_ai_hints_option_wrapper", False):
                # Already wrapped by a previous state change; wrapping again
                # would grow the call chain on every review entry.
                return

            # Anki already owns 1-4 for answer ratings. Preserve that action
            # on the answer side while taking priority on the question side.
            def option_or_anki_rating(
                original=existing_action,
                option_index=index,
            ):
                reviewer = getattr(mw, "reviewer", None)
                if reviewer and getattr(reviewer, "state", "") == "question":
                    select_option_js(option_index)
                else:
                    original()

            option_or_anki_rating._ai_hints_option_wrapper = True
            shortcuts[pos] = (key, option_or_anki_rating)
            return

        add_shortcut(key, front_side_only(lambda idx=index: select_option_js(idx)))

    for digit in option_digits:
        install_option_shortcut(digit)

    # 1. generate
    gen_key = shortcuts_cfg.get("generate", "")
    if gen_key:
        gen_sc = get_shortcut_string(modifier, gen_key)
        if gen_sc:
            add_shortcut(gen_sc, lambda: generate_hints(is_manual=True))
        front_sc = get_front_shortcut_string(gen_key)
        if front_sc:
            add_shortcut(front_sc, front_side_only(lambda: generate_hints(is_manual=True)))

    # 2. toggle-options
    opt_key = shortcuts_cfg.get("toggle-options", "")
    if opt_key:
        opt_sc = get_shortcut_string(modifier, opt_key)
        if opt_sc:
            add_shortcut(opt_sc, lambda: trigger_js_click("Options", "🎯"))
        front_sc = get_front_shortcut_string(opt_key)
        if front_sc:
            add_shortcut(front_sc, front_side_only(lambda: trigger_js_click("Options", "🎯")))

    # 3. toggle-hints
    hints_key = shortcuts_cfg.get("toggle-hints", "")
    if hints_key:
        hints_sc = get_shortcut_string(modifier, hints_key)
        if hints_sc:
            add_shortcut(hints_sc, lambda: trigger_js_click("Hints", "💡"))
        front_sc = get_front_shortcut_string(hints_key)
        if front_sc:
            add_shortcut(front_sc, front_side_only(lambda: trigger_js_click("Hints", "💡")))

    # 4. clear
    clear_key = shortcuts_cfg.get("clear", "")
    if clear_key:
        clear_sc = get_shortcut_string(modifier, clear_key)
        if clear_sc:
            add_shortcut(clear_sc, lambda: clear_hints())
        front_sc = get_front_shortcut_string(clear_key)
        if front_sc:
            add_shortcut(front_sc, front_side_only(lambda: clear_hints()))

    # 5. refresh
    refresh_key = shortcuts_cfg.get("refresh", "")
    if refresh_key:
        refresh_sc = get_shortcut_string(modifier, refresh_key)
        if refresh_sc:
            add_shortcut(refresh_sc, lambda: refresh_current_card())
        front_sc = get_front_shortcut_string(refresh_key)
        if front_sc:
            add_shortcut(front_sc, front_side_only(lambda: refresh_current_card()))

    # 6. show-json
    json_key = shortcuts_cfg.get("show-json", "")
    if json_key:
        json_sc = get_shortcut_string(modifier, json_key)
        if json_sc:
            add_shortcut(json_sc, lambda: trigger_js_click("JSON", "📝"))
        front_sc = get_front_shortcut_string(json_key)
        if front_sc:
            add_shortcut(front_sc, front_side_only(lambda: trigger_js_click("JSON", "📝")))

    # 7. Intercept MCQ option selection hotkeys globally on Python/Qt side to prevent Anki's defaults (like flag triggers) from capturing them
    opt_mod = shortcuts_cfg.get("select-options-modifier", "none")
    if opt_keys_str:
        for d in option_digits:
            opt_sc_text = get_shortcut_string(opt_mod, str(d))
            if opt_sc_text:
                add_shortcut(opt_sc_text, front_side_only(lambda idx=d - 1: select_option_js(idx)))

def init_hooks():
    global _hooks_registered, _reviewer_is_ending
    if _hooks_registered:
        return
    _reviewer_is_ending = False
    register_network_state_callback(_on_network_state_changed)
    gui_hooks.webview_will_set_content.append(on_webview_will_set_content)
    gui_hooks.webview_did_receive_js_message.append(on_webview_did_receive_js_message)
    gui_hooks.browser_will_show_context_menu.append(on_browser_context_menu)
    gui_hooks.deck_browser_will_show_options_menu.append(on_deck_browser_context_menu)
    if hasattr(gui_hooks, "browser_sidebar_will_show_context_menu"):
        gui_hooks.browser_sidebar_will_show_context_menu.append(on_sidebar_context_menu)
    gui_hooks.state_shortcuts_will_change.append(on_state_shortcuts_will_change)
    
    # Initialize background tracking layer for ongoing batch processing jobs
    try:
        initialize_batch_manager()
    except Exception as _e:
        logger.error(f"Failed to init batch manager: {_e}")
    
    # Bottom bar button
    gui_hooks.reviewer_did_show_question.append(update_bottom_bar_button)
    gui_hooks.reviewer_did_show_answer.append(update_bottom_bar_button)
    
    # Frontend setup trigger
    def on_show_question(card):
        global _review_token, _reviewer_is_ending
        _reviewer_is_ending = False
        _review_token += 1
        state.GLOBAL_STOP = False

        # Auto generate for new cards if configured and no data exists
        config = _get_config() or {}

        # 1. Check if we have pre-generated data for THIS card.
        # Applied BEFORE _trigger_frontend_setup so the frontend push includes
        # the freshly applied data instead of rendering an empty state that
        # only resolves on the next interaction.
        pregen_cache = _get_pregenerated_data()
        if card.id in pregen_cache:
            # Skip applying pre-generated data if we just undid something.
            # This handles cases where Anki's state is still resolving.
            if time.time() - _last_undo_time < 0.5:
                logger.info(f"AI-Hints: Skipping pre-gen application for {card.id} due to recent undo.")
                # Retention: We do not pop here. It will be applied on the next show after the lockout.
            else:
                data = pregen_cache.pop(card.id)
                cache_parser = CardParser(
                    mathjax_format=config.get("mathjax_format", "delimiters"),
                    fix_latex=config.get("fix_latex", False),
                )
                if _pregen_data_matches_card(card, data, cache_parser):
                    logger.debug(f"AI-Hints: Applying pre-generated data for card {card.id}")
                    _apply_results_to_card(card, _strip_pregen_source(data), is_manual=False, skip_redraw=True)
                    # Now push the applied data to the UI and pre-generate the NEXT one
                    _trigger_frontend_setup(card)
                    _trigger_next_pregeneration(card.id)
                    return
                logger.info(f"AI-Hints: Discarding stale pre-generated data for card {card.id}; source content changed.")

        # Trigger frontend setup.
        # The JS-side 'aiHintsSetup' is now smarter and will bail out if
        # the card is already rendered via the script injection.
        _trigger_frontend_setup(card)

        # We no longer need multiple delayed retries because the unified template
        # script is injected into the body and handles its own init() on load,
        # and our smarter init() prevents flickering.

        if config.get("auto_generate_new", False) and card:
            # Skip auto-generation if we just undid something
            if time.time() - _last_undo_time < 0.5:
                logger.info("AI-Hints: Skipping auto-generation because of recent undo.")
                return

            # Skip if manually cleared during this view
            if card.id in _just_cleared_card_ids:
                logger.info(f"AI-Hints: Skipping auto-generation for card {card.id} because it was just manually cleared.")
                return

            card_skipped = _card_is_skipped(card)
            needs_generation = not card_has_hints(card) and not card_skipped
            force_regen = config.get("auto_regenerate_all", False) and not card_skipped

            # Version-gated regeneration: regenerate if the version stored on
            # the card is older than the configured minimum version.
            regen_old = False
            if (
                not force_regen
                and config.get("auto_regenerate_if_old_version", False)
                and card_has_hints(card)
            ):
                min_ver = config.get("auto_regenerate_min_version", "").strip()
                saved_ver = _card_saved_version(card)
                if min_ver and _version_less_than(saved_ver, min_ver):
                    regen_old = True
                    logger.info(
                        "AI-Hints: Card %s saved version '%s' < min '%s'; queuing regeneration.",
                        card.id, saved_ver, min_ver
                    )

            # Time-gated regeneration: regenerate if the generation time stored on
            # the card is older than the configured minimum generation time.
            regen_old_time = False
            if (
                not force_regen
                and not regen_old
                and config.get("auto_regenerate_if_old_time", False)
                and card_has_hints(card)
            ):
                min_time = config.get("auto_regenerate_min_time", "").strip()
                saved_time = _card_saved_generation_time(card)
                if min_time and _time_less_than(saved_time, min_time):
                    regen_old_time = True
                    logger.info(
                        "AI-Hints: Card %s saved generation time '%s' < min '%s'; queuing regeneration.",
                        card.id, saved_time, min_time
                    )

            # Modified-gated regeneration: regenerate if the card's note modified time is newer than its generation time.
            regen_modified = False
            gen_timestamp = 0
            saved_time = ""
            note_mod = 0
            if (
                not force_regen
                and not regen_old
                and not regen_old_time
                and config.get("auto_regenerate_if_modified", False)
                and card_has_hints(card)
            ):
                saved_time = _card_saved_generation_time(card)
                if saved_time:
                    try:
                        from datetime import datetime
                        dt_gen = datetime.strptime(saved_time, "%Y-%m-%d %H:%M:%S")
                        gen_timestamp = dt_gen.timestamp()
                    except Exception:
                        gen_timestamp = 0
                else:
                    gen_timestamp = 0

                try:
                    note = card.note()
                    if note and hasattr(note, "mod"):
                        note_mod = int(note.mod)
                except Exception:
                    pass

                # Using a 2-second buffer to prevent race conditions or rollover differences
                if note_mod > (gen_timestamp + 2):
                    regen_modified = True
                    from datetime import datetime
                    logger.info(
                        "AI-Hints: Card %s note modified time (%s) > saved generation time (%s); queuing regeneration.",
                        card.id, datetime.fromtimestamp(note_mod).strftime("%Y-%m-%d %H:%M:%S"), saved_time or "none"
                    )

            if needs_generation or force_regen or regen_old or regen_old_time or regen_modified:
                logger.info(f"AI-Hints: Auto-generating hints for card {card.id} (force_regen={force_regen}, regen_old={regen_old}, regen_old_time={regen_old_time}, regen_modified={regen_modified}).")
                generate_hints(is_manual=False, card=card)
            else:
                # Current card is already good. Pre-generate the NEXT one.
                _trigger_next_pregeneration(card.id)

    gui_hooks.reviewer_did_show_question.append(on_show_question)
    gui_hooks.reviewer_did_show_answer.append(_trigger_frontend_setup)
    
    def _on_reviewer_init(reviewer):
        global _reviewer_is_ending
        _reviewer_is_ending = False
        
    gui_hooks.reviewer_did_init.append(_on_reviewer_init)
    
    # Close popup on next card or when leaving reviewer
    def _on_reviewer_end():
        global _reviewer_is_ending
        _reviewer_is_ending = True
        close_popup_if_open()
        
        # Clear transient session markers to prevent bleed between sessions
        _just_generated_card_ids.clear()
        _just_cleared_card_ids.clear()
        _generated_hint_cache.clear()
        _HINTS_BLOCK_CACHE.clear()
        
    gui_hooks.reviewer_did_show_question.append(lambda _card: close_popup_if_open())
    gui_hooks.reviewer_will_end.append(_on_reviewer_end)
    gui_hooks.profile_will_close.append(_on_reviewer_end)
    
    # Sync UI and caches on undo operations
    def on_undo(changes):
        global _last_undo_time
        _last_undo_time = time.time()
        
        # When Anki undos, it often reverts multiple notes/cards.
        # To be safe, we clear ALL recently generated markers, caches and pre-gen buffers.
        logger.info("AI-Hints: Handling Undo. Wiping all transient session data to prevent bleed.")
        _just_generated_card_ids.clear()
        _just_cleared_card_ids.clear()
        _generated_hint_cache.clear()
        _HINTS_BLOCK_CACHE.clear()
        _generation_tokens.clear()
        _generating_card_ids.clear()
        try:
            if mw.reviewer and getattr(mw.reviewer, "web", None):
                _set_frontend_generating(mw.reviewer.web, False)
        except Exception:
            pass
        try:
            _get_pregenerated_data().clear()
        except Exception:
            pass

        if mw.reviewer and mw.reviewer.card:
            # Force UI setup for the restored card
            _trigger_frontend_setup(mw.reviewer.card)

    gui_hooks.state_did_undo.append(on_undo)
    
    _hooks_registered = True
