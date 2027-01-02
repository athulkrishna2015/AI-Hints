"""Android orchestration: read a card, call the add-on's AI core, write it back.

Every behaviour that can be shared with the add-on (parsing, block layout,
cloze scoping, stale detection, provider fallback) comes from the vendored
``ai_hints_core`` package. This module only supplies the pieces desktop gets
from Anki/Qt: note access, persistence, UI state and event delivery.
"""

from __future__ import annotations

import copy
from datetime import datetime
import html
import json
import re
import threading
import time
import traceback
from typing import Any, Dict, List, Optional, Tuple

from ai_hints_core.ai_client import AIClient
from ai_hints_core.card_parser import CardParser
from ai_hints_core.logger import log_context, logger, state as vendor_state

import ai_hints_core

from .proxies import CardProxy, NoteProxy, note_from_json
from .store import ConfigStore, PregenCache, UndoStack
from . import templates as template_ops

try:  # pragma: no cover - only unavailable on very old AnkiDroid builds
    from ai_hints_core.ai_client import PROVIDER_ORDER
except Exception:  # pragma: no cover
    PROVIDER_ORDER = []


class GenerationCancelled(Exception):
    pass


class Engine:
    def __init__(self, store: ConfigStore, port: Any):
        self.store = store
        self.port = port
        self.undo = UndoStack()
        self.pregen_cache = PregenCache(store.data_dir)
        self._lock = threading.RLock()
        self._note_locks: Dict[int, threading.RLock] = {}
        self._generating: Dict[Tuple[int, int], threading.Event] = {}
        self._generating_is_pregen: Dict[Tuple[int, int], bool] = {}
        self._generation_status: Dict[Tuple[int, int], Optional[str]] = {}
        self._generation_errors: Dict[Tuple[int, int], str] = {}
        self._generation_tokens: Dict[Tuple[int, int], int] = {}
        self._generation_serial: int = 0
        self._last_undo_times: Dict[int, float] = {}
        self._active_card: Optional[Tuple[int, int]] = None
        self._active_deck: str = ""
        self._just_cleared: set[Tuple[int, int]] = set()
        self._pregen_contentless_until: Dict[Tuple[int, int], float] = {}
        self._pregen_timer: Optional[threading.Timer] = None
        self._choices_cache: Dict[str, List[Dict[str, Any]]] = {}
        self._review_token = str(int(time.time() * 1000))

    # ------------------------------------------------------------------ util
    def config(self) -> Dict[str, Any]:
        return self.store.get()

    def _parser(self) -> CardParser:
        config = self.config()
        return CardParser(
            mathjax_format=config.get("mathjax_format", "delimiters"),
            fix_latex=config.get("fix_latex", False),
        )

    def _note_lock(self, nid: int) -> threading.RLock:
        with self._lock:
            lock = self._note_locks.get(nid)
            if lock is None:
                lock = threading.RLock()
                self._note_locks[nid] = lock
            return lock

    def _next_generation_token(self, key: Tuple[int, int]) -> int:
        with self._lock:
            self._generation_serial += 1
            token = self._generation_serial
            self._generation_tokens[key] = token
            return token

    def _is_generation_current(self, key: Tuple[int, int], token: int) -> bool:
        with self._lock:
            return self._generation_tokens.get(key) == token

    def _emit(self, nid: int, event: Dict[str, Any], ord_: Optional[int] = None) -> None:
        event = dict(event)
        event["nid"] = int(nid)
        if ord_ is not None:
            event["ord"] = int(ord_)
        key = (int(nid), int(ord_)) if ord_ is not None else None
        if key is not None and event.get("type") == "generating" and event.get("active"):
            with self._lock:
                self._generation_status[key] = event.get("status")
        elif key is not None and event.get("type") == "generating":
            with self._lock:
                if event.get("error"):
                    self._generation_errors[key] = str(event["error"])
                else:
                    self._generation_errors.pop(key, None)
        try:
            self.port.emit(json.dumps(event, ensure_ascii=False))
        except Exception as exc:  # pragma: no cover - bridge gone
            logger.debug(f"AI-Hints: event emit failed: {exc}")

    def _toast(self, nid: int, message: str) -> None:
        self._emit(nid, {"type": "toast", "message": message})

    # ----------------------------------------------------------------- state
    @staticmethod
    def _norm_text(value: str) -> str:
        t = html.unescape(str(value or ""))
        t = re.sub(r"<br\s*/?>", " ", t, flags=re.IGNORECASE)
        t = re.sub(r"<[^>]+>", " ", t)
        t = t.replace("\u00a0", " ")
        return re.sub(r"\s+", " ", t).strip().lower()

    @staticmethod
    def _strip_cloze_placeholders(value: str) -> str:
        # CardParser cloze focusing inserts a "Current cloze deletion:" label
        # and an "(existing hint: ...)" suffix around the [...] placeholder;
        # rendered DOM text has neither, so strip them before comparing.
        value = re.sub(r"\(existing hint:[^)]*\)", " ", value, flags=re.IGNORECASE)
        value = re.sub(r"current cloze deletion:", " ", value, flags=re.IGNORECASE)
        value = re.sub(r"@@@ai_hints_active_(?:start|end)@@@", " ", value, flags=re.IGNORECASE)
        return re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", value)).strip()

    @staticmethod
    def _anki_escape(value: str) -> str:
        return str(value or "").replace("\\", "\\\\").replace('"', '\\"')

    def resolve_card(
        self, deck: str, note_type: str, text: str, ord_: int = 0
    ) -> Dict[str, Any]:
        """Resolve a card's nid via AnkiDroid's search when AnkiDroidJS is absent.

        Strictly requires an exact unique match (never guesses among multiple
        candidate notes).
        """
        dom_norm = self._norm_text(text)
        if not dom_norm:
            return {"ok": False, "error": "empty-card-text"}

        parts: List[str] = []
        if deck.strip():
            parts.append(f'deck:"{self._anki_escape(deck.strip())}"')
        if note_type.strip():
            parts.append(f'note:"{self._anki_escape(note_type.strip())}"')

        # Add up to 3 distinctive words from the visible text to narrow search.
        # [^\W_] is unicode word chars minus underscore; the old explicit
        # Latin-1 range included \u00d7/\u00f7, producing tokens like
        # "7\u00d714" that Anki search can never match.
        words = re.findall(r"[^\W_]{3,}", dom_norm, flags=re.UNICODE)
        if len(words) < 3:
            # Short numeric fronts (e.g. "7 \u00d7 14 = [...]") have no long
            # words; number tokens still narrow the candidate search, and
            # the strict exact-text match below prevents guessing.
            words += re.findall(r"\d+", dom_norm)
        seen_w = set()
        tokens: List[str] = []
        for w in sorted(words, key=len, reverse=True):
            if w not in seen_w:
                seen_w.add(w)
                tokens.append(w)
            if len(tokens) >= 3:
                break
        if not tokens:
            # No >=3-char word tokens (short numeric front, CJK text, ...).
            # Search the whole visible text as one phrase instead of falling
            # through to an unbounded deck:* scan (~19s on large collections).
            tokens = [dom_norm[:50]]
        for tok in tokens:
            parts.append(f'"{self._anki_escape(tok)}"')

        scoped = bool(deck.strip() or note_type.strip())
        if not scoped and tokens and all(len(t) < 3 for t in tokens):
            # Unscoped search on sub-3-char tokens (e.g. "1") is unbounded
            # on the AnkiDroid provider (~30s); without deck/note scope we
            # cannot resolve such a card quickly or uniquely. Bail out
            # instead of stalling card boot.
            return {"ok": False, "error": "not-found"}
        query = " ".join(parts)
        try:
            cards = json.loads(self.port.findCards(query, 50) or "[]")
            if tokens and scoped:
                # The deck/note query can hit the 50-candidate cap before
                # reaching this note (large decks), and some providers
                # return nothing for quoted multi-token phrases. Always
                # merge a token-only query's candidates too; the strict
                # text matching below still prevents guessing.
                merged = list(cards) if isinstance(cards, list) else []
                seen_keys = {
                    (e.get("nid"), e.get("ord"))
                    for e in merged if isinstance(e, dict)
                }
                token_query = " ".join(f'"{self._anki_escape(t)}"' for t in tokens)
                extra_cards = json.loads(self.port.findCards(token_query, 50) or "[]")
                for extra in (extra_cards if isinstance(extra_cards, list) else []):
                    if isinstance(extra, dict):
                        key = (extra.get("nid"), extra.get("ord"))
                        if key not in seen_keys:
                            seen_keys.add(key)
                            merged.append(extra)
                cards = merged
        except Exception as exc:
            return {"ok": False, "error": str(exc) or exc.__class__.__name__}
        if not isinstance(cards, list) or not cards:
            return {"ok": False, "error": "not-found"}

        parser = self._parser()
        dom_no_cloze = self._strip_cloze_placeholders(dom_norm)
        exact_matches: List[Tuple[int, int]] = []
        contains_matches: List[Tuple[int, int]] = []
        seen_nids = set()

        for entry in cards:
            try:
                nid = int(entry.get("nid") or 0)
            except Exception:
                continue
            if not nid or nid in seen_nids:
                continue
            seen_nids.add(nid)
            note = self.read_note(nid)
            if note is None:
                continue
            # The DOM ordinal can be wrong/absent (previewer, new study
            # screen): focusing the wrong cloze deletion changes which text
            # is hidden, so try every plausible ordinal and keep the one
            # that actually matches. Strict equality/substring checks below
            # still prevent guessing among different notes.
            # Only cloze notes need ordinal probing; for Basic notes the
            # front only depends on ord via reversed templates (0/1).
            try:
                _model = note.model() or {}
            except Exception:
                _model = {}
            _is_cloze = _model.get("type") == 1 or "cloze" in str(_model.get("name") or "").lower()
            if _is_cloze:
                _cloze_ords = [int(ord_), 0, 1, 2, 3, 4, 5, 6, 7]
                for _, _fval in note.items():
                    if isinstance(_fval, str) and "{{c" in _fval:
                        for _cm in re.finditer(r"\{\{c(\d+)::", _fval):
                            _c_idx = int(_cm.group(1)) - 1
                            if _c_idx >= 0:
                                _cloze_ords.append(_c_idx)
                _ord_tries = _cloze_ords
            else:
                _tmpl_count = len(_model.get("tmpls") or [])
                _ord_tries = [int(ord_), *range(max(2, _tmpl_count))]
            for try_ord in dict.fromkeys(_ord_tries):
                card = CardProxy(nid, try_ord)
                try:
                    front, _ = parser.get_note_content(note, card)
                except Exception:
                    continue
                front_norm = self._norm_text(front)
                if not front_norm:
                    continue
                front_no_cloze = self._strip_cloze_placeholders(front_norm)
                if front_norm == dom_norm or (front_no_cloze and front_no_cloze == dom_no_cloze):
                    exact_matches.append((nid, try_ord))
                    break
                if len(front_norm) >= 4 and (
                    front_norm in dom_norm or (len(front_no_cloze) >= 4 and front_no_cloze in dom_no_cloze)
                ):
                    contains_matches.append((nid, try_ord))
                    break

        if len(exact_matches) == 1:
            nid, matched_ord = exact_matches[0]
            return {"ok": True, "nid": nid, "ord": int(matched_ord)}
        if not exact_matches and len(contains_matches) == 1:
            nid, matched_ord = contains_matches[0]
            return {"ok": True, "nid": nid, "ord": int(matched_ord)}
        if len(exact_matches) > 1 or len(contains_matches) > 1:
            return {"ok": False, "error": "ambiguous"}
        return {"ok": False, "error": "not-found"}

    def resolve_card_id(self, cid: int) -> Dict[str, Any]:
        """Resolve a native Anki card id without guessing from card text."""
        try:
            identity = json.loads(self.port.readCardIdentity(int(cid)) or "{}")
            nid = int(identity.get("nid") or 0)
            ord_ = int(identity.get("ord") or 0)
        except Exception as exc:
            return {"ok": False, "error": str(exc) or "not-found"}
        if nid <= 0:
            return {"ok": False, "error": "not-found"}
        return {"ok": True, "nid": nid, "ord": ord_}

    def read_note(self, nid: int) -> Optional[NoteProxy]:
        raw = self.port.readNote(int(nid))
        return note_from_json(raw or "")

    def payload_for_card(
        self,
        parser: CardParser,
        note: NoteProxy,
        card: CardProxy,
        *,
        allow_stale: bool = False,
    ) -> Optional[Dict[str, Any]]:
        block = None
        try:
            block = parser.find_hints_block(note, card)
        except Exception as exc:
            logger.debug(f"AI-Hints: find_hints_block failed: {exc}")

        if not block and allow_stale:
            # Stale blocks are intentionally hidden by find_hints_block on display;
            # only the editor/warning-removal paths should inspect stale data.
            block = self._find_any_block(parser, note, card)
        if not block:
            return None

        try:
            inner = block[block.index(">") + 1 :]
            inner = re.sub(r"(</div>\s*)+$", "", inner)
            parsed = parser._parse_json_payload(inner)
        except Exception as exc:
            logger.debug(f"AI-Hints: payload parse failed: {exc}")
            return None
        key = f"c{card.ord + 1}"
        if parser._is_keyed_payload(parsed):
            if key not in parsed:
                return None
            data = parsed.get(key)
        else:
            data = parsed
        if isinstance(data, dict) and data:
            return data
        # Legacy HTML-only blocks: fall back to the vendor extractor.
        try:
            extracted = parser._extract_data_from_html_block(block)
        except Exception:
            extracted = None
        return extracted if isinstance(extracted, dict) and extracted else None

    def _find_any_block(
        self, parser: CardParser, note: NoteProxy, card: CardProxy
    ) -> Optional[str]:
        try:
            from ai_hints_core.card_parser import _iter_hint_blocks
        except Exception:
            return None
        for value in note.values():
            if not isinstance(value, str):
                continue
            try:
                matches = list(_iter_hint_blocks(value))
            except Exception:
                continue
            for match in matches:
                block = match.group(0)
                try:
                    if parser._block_matches_card(block, card):
                        return block
                except Exception:
                    continue
        return None

    def has_any_block(self, note: NoteProxy) -> bool:
        for value in note.values():
            if isinstance(value, str) and "ai-hints-json" in value:
                return True
        return False

    def is_skipped(self, parser: CardParser, note: NoteProxy, card: CardProxy) -> bool:
        data = self.payload_for_card(parser, note, card)
        return bool(data and data.get("_skipped"))

    # -------------------------------------------------------------- ui config
    def invalidate_choices_cache(self) -> None:
        with self._lock:
            self._choices_cache.clear()

    def _model_choices(self, config: Dict[str, Any]) -> List[Dict[str, Any]]:
        import hashlib

        try:
            from ai_hints_core.ai_client import FAILED_COMBOS_CACHE

            runtime_bl = sorted(str(k) for k in FAILED_COMBOS_CACHE.keys())
        except Exception:
            runtime_bl = []

        raw_fp = json.dumps(
            [
                config.get("ai_provider"),
                config.get("provider_priority"),
                config.get("model_fallbacks"),
                config.get("disabled_fallback_models"),
                config.get("disabled_providers"),
                config.get("custom_providers"),
                config.get("models"),
                config.get("model_blacklist_data"),
                runtime_bl,
                config.get("global_model_priority"),
                config.get("use_global_model_priority"),
                config.get("disabled_global_model_priority"),
                config.get("model_variants"),
                # Presence (not values) of keys: changing a key changes
                # which providers are "ready" without retaining secrets.
                sorted(
                    str(k)
                    for k, v in (config.get("api_keys") or {}).items()
                    if str(v or "").strip()
                )
                if isinstance(config.get("api_keys"), dict)
                else [],
            ],
            sort_keys=True,
            default=str,
        )
        fingerprint = hashlib.sha256(raw_fp.encode("utf-8")).hexdigest()
        with self._lock:
            cached = self._choices_cache.get(fingerprint)
        if cached is not None:
            return copy.deepcopy(cached)
        try:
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

            priority = config.get("provider_priority")
            if not isinstance(priority, list) or not priority:
                priority = list(PROVIDER_ORDER) + [
                    p for p in custom.keys() if isinstance(p, str)
                ]
            universe: List[str] = []
            for provider in [primary] + list(priority) + [
                p for p in custom.keys() if isinstance(p, str)
            ]:
                if provider and provider not in universe:
                    universe.append(provider)

            choices: List[Dict[str, Any]] = []
            for provider in universe:
                custom_entry = custom.get(provider)
                primary_model = ""
                extra_fallbacks = None
                if isinstance(custom_entry, dict):
                    primary_model = str(custom_entry.get("model") or "")
                    extra_fallbacks = custom_entry.get("model_fallbacks") or []
                enabled_fb = (
                    client._enabled_fallback_models(provider)
                    if provider in custom
                    else []
                )
                candidates = [
                    *enabled_fb,
                    primary_model or client._get_model(provider),
                    *client._model_list(extra_fallbacks),
                    *client._model_list(configured_fallbacks.get(provider, [])),
                ]
                disabled_set = disabled_map.get(provider, [])
                if not isinstance(disabled_set, (list, set)):
                    disabled_set = []
                variants = config.get("model_variants") or {}
                if not isinstance(variants, dict):
                    variants = {}
                enabled_models: List[str] = []
                disabled_models: List[str] = []
                seen = set()
                for candidate in candidates:
                    model = client._normalize_model(provider, candidate)
                    if not model or model in seen:
                        continue
                    seen.add(model)
                    if model in disabled_set:
                        disabled_models.append(model)
                    else:
                        enabled_models.append(model)
                if not enabled_models and not disabled_models:
                    continue
                blacklisted = [
                    m for m in enabled_models if client._is_model_failed(provider, m)
                ]
                choices.append(
                    {
                        "provider": provider,
                        "enabled": provider in ready_candidates
                        and provider not in disabled_providers,
                        "models": enabled_models,
                        "disabled_models": disabled_models,
                        "blacklisted": blacklisted,
                        "variants": {
                            model: {
                                **client._model_variant(provider, model),
                                **(
                                    variants.get(f"{provider}|{model}", {})
                                    if isinstance(variants.get(f"{provider}|{model}"), dict)
                                    else {}
                                ),
                            }
                            for model in enabled_models + disabled_models
                        },
                    }
                )
            choices.sort(key=lambda c: 0 if c["enabled"] else 1)
            with self._lock:
                self._choices_cache.clear()
                self._choices_cache[fingerprint] = copy.deepcopy(choices)
            return choices
        except Exception as exc:
            logger.debug(f"AI-Hints: model choices failed: {exc}")
            return []

    def ui_config(
        self,
        nid: int,
        ord_: int,
        *,
        is_answer: bool,
        has_data: bool,
        auto_reveal: bool = False,
    ) -> Dict[str, Any]:
        config = self.config()
        key = (int(nid), int(ord_))
        with self._lock:
            generating = key in self._generating
            preg = any(k != key and self._generating_is_pregen.get(k) for k in self._generating)
            gen_status = self._generation_status.get(key)
            gen_error = self._generation_errors.get(key)
        return {
            "show_on_card": config.get("show_on_card", True),
            "auto_reveal": auto_reveal,
            "auto_show_hints": config.get("auto_show_hints", True),
            "auto_show_options": config.get("auto_show_options", True),
            "auto_show_hints_answer": config.get("auto_show_hints_answer", True),
            "auto_show_options_answer": config.get("auto_show_options_answer", True),
            "options_before_hints": config.get("options_before_hints", True),
            "generation_enabled": bool(config.get("generate_hints_enabled", True))
            or bool(config.get("generate_options_enabled", True)),
            "rate_good_on_correct": config.get("rate_good_on_correct", False),
            "rate_again_on_wrong": config.get("rate_again_on_wrong", False),
            "rate_good_delay_ms": config.get("rate_good_delay_ms", 0),
            "rate_again_delay_ms": config.get("rate_again_delay_ms", 1000),
            "manual_show_hints": config.get("manual_show_hints", True),
            "manual_show_options": config.get("manual_show_options", False),
            "mathjax_format": config.get("mathjax_format", "delimiters"),
            "fix_latex": config.get("fix_latex", False),
            "review_token": self._review_token,
            "is_generating": generating,
            "is_pregenerating": preg,
            "is_lingering": generating and gen_status == "Lingering",
            "generation_error": gen_error if not generating else None,
            "shortcuts": config.get("shortcuts", {}),
            "is_answer_side": bool(is_answer),
            "hints_font_size": config.get("hints_font_size", ""),
            "answer_display_position": config.get("answer_display_position", "between"),
            "has_data": bool(has_data),
            "model_choices": self._model_choices(config),
        }

    def has_valid_hints(self, nid: int, ord_: int) -> bool:
        """Lightweight check used by batch/pregen without building ui_config."""
        note = self.read_note(nid)
        if note is None:
            return False
        parser = self._parser()
        data = self.payload_for_card(parser, note, CardProxy(nid, ord_), allow_stale=False)
        return bool(data and (data.get("hints") or data.get("options") or data.get("_skipped")))

    @staticmethod
    def _version_less_than(v1: str, v2: str) -> bool:
        def _parts(v: str) -> Tuple[int, ...]:
            nums = re.findall(r"\d+", str(v or ""))
            return tuple(int(n) for n in nums) if nums else (0,)
        return _parts(v1) < _parts(v2)

    @staticmethod
    def _pregen_data_matches(
        parser: CardParser, note: NoteProxy, card: CardProxy, data: Dict[str, Any]
    ) -> bool:
        if not isinstance(data, dict) or "_pregen_front" not in data or "_pregen_back" not in data:
            return True
        try:
            front, back = parser.get_note_content(note, card)
            return front == data.get("_pregen_front", "") and back == data.get("_pregen_back", "")
        except Exception:
            return False

    @staticmethod
    def _strip_pregen_source(data: Dict[str, Any]) -> Dict[str, Any]:
        out = dict(data)
        out.pop("_pregen_front", None)
        out.pop("_pregen_back", None)
        return out

    def _apply_cached_pregen(
        self, nid: int, ord_: int, cached: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        lock = self._note_lock(nid)
        with lock:
            note = self.read_note(nid)
            if note is None:
                return None
            parser = self._parser()
            card = CardProxy(nid, ord_)
            if not self._pregen_data_matches(parser, note, card, cached):
                logger.info(
                    f"AI-Hints: discarding stale pregen cache for note {nid} ord {ord_}"
                )
                return None
            config = self.config()
            snapshot = self._capture_ai_snapshot(note, parser, card, config)
            toggles = {
                "show_hints_button": config.get("show_hints_button", True),
                "show_options_button": config.get("show_options_button", True),
            }
            clean = self._strip_pregen_source(cached)
            clean.setdefault("_generation_type", "pregen")
            clean.setdefault("_version", ai_hints_core.ADDON_VERSION)
            if not parser.update_note_with_hints(note, clean, toggles, card):
                return None
            self._apply_tags(note, clean, config)
            self._write_note(note, snapshot, "pregen-apply")
            return self.payload_for_card(parser, note, card) or clean

    def _schedule_pregen(self, current_key: Tuple[int, int], deck: str = "") -> None:
        config = self.config()
        if not config.get("auto_generate_new", False) or not config.get("pre_generate_next", True):
            return
        if not config.get("generate_hints_enabled", True) and not config.get("generate_options_enabled", True):
            return
        with self._lock:
            if self._pregen_timer is not None:
                self._pregen_timer.cancel()
            target_deck = deck or self._active_deck
            timer = threading.Timer(
                0.5, self._trigger_next_pregeneration, args=(current_key, target_deck)
            )
            timer.daemon = True
            self._pregen_timer = timer
            timer.start()

    def _trigger_next_pregeneration(
        self, current_key: Optional[Tuple[int, int]] = None, deck: str = ""
    ) -> None:
        config = self.config()
        if not config.get("auto_generate_new", False) or not config.get("pre_generate_next", True):
            return
        if not config.get("generate_hints_enabled", True) and not config.get("generate_options_enabled", True):
            return
        if current_key is None:
            current_key = self._active_card
        with self._lock:
            if any(not is_p for is_p in self._generating_is_pregen.values()):
                return
            try:
                pregen_limit = max(0, int(config.get("pre_generate_count", 3)))
            except (TypeError, ValueError):
                pregen_limit = 3
            if pregen_limit <= 0:
                return
            active_pregen = sum(1 for k in self._generating if k != current_key)
            if active_pregen >= pregen_limit:
                return

        if not hasattr(self.port, "peekScheduledCards"):
            return
        try:
            if not AIClient(config, is_pregen=True).is_network_available():
                return
        except Exception:
            pass
        try:
            fetch_depth = max(5, pregen_limit + 4)
            raw = self.port.peekScheduledCards(str(deck or self._active_deck or ""), fetch_depth)
            candidates = json.loads(raw or "[]")
        except Exception as exc:
            logger.debug(f"AI-Hints pre-gen: peekScheduledCards failed: {exc}")
            return
        if not isinstance(candidates, list) or not candidates:
            return

        now = time.time()
        prepared = 0
        next_target: Optional[Tuple[int, int]] = None
        for entry in candidates:
            if vendor_state.GLOBAL_STOP:
                return
            try:
                cid_nid = int(entry.get("nid") or 0)
                cid_ord = int(entry.get("ord") or 0)
            except Exception:
                continue
            if not cid_nid:
                continue
            cand_key = (cid_nid, cid_ord)
            if current_key and cand_key == current_key:
                continue
            with self._lock:
                if self._pregen_contentless_until.get(cand_key, 0.0) > now:
                    continue
            if self.has_valid_hints(cid_nid, cid_ord):
                continue
            with self._lock:
                in_flight = cand_key in self._generating
            if cand_key in self.pregen_cache or in_flight:
                prepared += 1
                if prepared >= pregen_limit:
                    return
                continue
            next_target = cand_key
            break

        if next_target is None:
            return

        logger.info(
            f"AI-Hints: triggering pre-generation for note {next_target[0]} ord {next_target[1]} "
            f"(prepared={prepared}/{pregen_limit})"
        )
        thread = threading.Thread(
            target=self.generate,
            kwargs={
                "nid": next_target[0],
                "ord_": next_target[1],
                "is_pregen": True,
                "is_manual": False,
                "is_batch": False,
            },
            name=f"aihints-pregen-{next_target[0]}-{next_target[1]}",
            daemon=True,
        )
        thread.start()

    @staticmethod
    def _parse_timestamp(value: str) -> Optional[datetime]:
        text = str(value or "").strip()
        if not text:
            return None
        normalized = text.replace("T", " ").rstrip("Z").strip()
        for fmt in (
            "%Y-%m-%d %H:%M:%S.%f",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
        ):
            try:
                return datetime.strptime(normalized, fmt)
            except ValueError:
                continue
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            return None

    @classmethod
    def _time_less_than(cls, t1: str, t2: str) -> bool:
        d1 = cls._parse_timestamp(t1)
        d2 = cls._parse_timestamp(t2)
        if d1 is not None and d2 is not None:
            return d1 < d2
        return str(t1 or "").replace("T", " ") < str(t2 or "").replace("T", " ")

    def _needs_auto_regen(self, data: Optional[Dict[str, Any]], config: Dict[str, Any]) -> bool:
        if not data or data.get("_skipped"):
            return False
        if config.get("auto_regenerate_all", False):
            return True
        if config.get("auto_regenerate_if_old_version", False):
            min_ver = str(config.get("auto_regenerate_min_version") or "").strip()
            saved_ver = str(data.get("_version") or "")
            if min_ver and self._version_less_than(saved_ver, min_ver):
                return True
        if config.get("auto_regenerate_if_old_time", False):
            min_time = str(config.get("auto_regenerate_min_time") or "").strip()
            saved_time = str(data.get("_timestamp") or data.get("_generated_at") or "").strip()
            if min_time and saved_time and self._time_less_than(saved_time, min_time):
                return True
        return False

    def state(
        self, nid: int, ord_: int, is_answer: bool, deck: str = ""
    ) -> Dict[str, Any]:
        key = (int(nid), int(ord_))
        is_new_question = False
        with self._lock:
            if deck:
                self._active_deck = str(deck)
            if not is_answer and self._active_card != key:
                self._active_card = key
                self._review_token = str(int(time.time() * 1000))
                self._just_cleared.intersection_update({key})
                is_new_question = True
            # Promote an in-flight pregen for this card to foreground
            if not is_answer and key in self._generating and self._generating_is_pregen.get(key):
                self._generating_is_pregen[key] = False

        config = self.config()
        with self._lock:
            last_undo = self._last_undo_times.get(int(nid), 0.0)
            was_just_cleared = key in self._just_cleared
        if not is_answer and not was_just_cleared and key in self.pregen_cache:
            if time.time() - last_undo >= 0.5:
                cached = self.pregen_cache.pop(nid, ord_)
                if cached is not None:
                    try:
                        applied = self._apply_cached_pregen(nid, ord_, cached)
                    except Exception as exc:
                        logger.warning(f"AI-Hints: transient pregen apply failure for note {nid} ord {ord_}: {exc}")
                        self.pregen_cache.put(nid, ord_, cached)
                        applied = None
                    if applied is not None:
                        self._schedule_pregen(key, deck)

        note = self.read_note(nid)
        if note is None:
            return {"ok": False, "error": "note-not-found", "nid": nid}
        parser = self._parser()
        card = CardProxy(nid, ord_)
        data = self.payload_for_card(parser, note, card, allow_stale=False)
        model = note.model() or {}

        if is_new_question and config.get("auto_generate_new", False):
            with self._lock:
                last_undo = self._last_undo_times.get(int(nid), 0.0)
                was_just_cleared = key in self._just_cleared
            if (
                time.time() - last_undo >= 0.5
                and not was_just_cleared
                and not (data and data.get("_skipped"))
            ):
                needs_gen = data is None or self._needs_auto_regen(data, config)
                with self._lock:
                    already_running = key in self._generating
                if needs_gen and not already_running:
                    vendor_state.GLOBAL_STOP = False
                    threading.Thread(
                        target=self.generate,
                        kwargs={
                            "nid": nid,
                            "ord_": ord_,
                            "is_pregen": False,
                            "is_manual": False,
                            "is_batch": False,
                        },
                        name=f"aihints-auto-{nid}-{ord_}",
                        daemon=True,
                    ).start()
                elif not needs_gen:
                    self._schedule_pregen(key, deck)

        return {
            "ok": True,
            "card": {
                "id": str(nid),
                "nid": nid,
                "ord": ord_,
                "model": model.get("name", ""),
            },
            "hints": data,
            "uiConfig": self.ui_config(
                nid, ord_, is_answer=is_answer, has_data=data is not None
            ),
            "flags": {
                "hasAnyBlock": self.has_any_block(note),
                "isSkipped": bool(data and data.get("_skipped")),
                "tags": note.tags,
            },
        }

    # ----------------------------------------------------------------- writes
    def _write_note(
        self,
        note: NoteProxy,
        snapshot: Optional[Dict[str, Any]],
        label: str,
    ) -> bool:
        changed = note.changed_fields()
        tags_changed = note.changed_tags()
        if not changed and not tags_changed:
            return False
        # Write first, push undo only after both writes succeed so a
        # failed write never leaves a phantom undo entry.
        if changed:
            self.port.updateFields(
                note.nid, json.dumps(changed, ensure_ascii=False)
            )
        if tags_changed:
            try:
                self.port.updateTags(note.nid, json.dumps(note.tags, ensure_ascii=False))
            except Exception as exc:
                if changed:
                    # Best-effort rollback of fields so the note isn't left partially mutated.
                    orig_changed = {
                        k: note._original[k] for k in changed if k in note._original
                    }
                    if orig_changed:
                        try:
                            self.port.updateFields(
                                note.nid, json.dumps(orig_changed, ensure_ascii=False)
                            )
                        except Exception as rb_exc:
                            logger.error(f"AI-Hints: field rollback failed after tag write error: {rb_exc}")
                raise exc
        if snapshot is not None:
            self.undo.push(note.nid, snapshot, label)
        return True

    def _apply_tags(
        self, note: NoteProxy, data: Dict[str, Any], config: Dict[str, Any]
    ) -> None:
        skipped = bool(data.get("_skipped"))
        has_hints = bool(data.get("hints") or data.get("options"))
        if config.get("tag_hinted_notes", True):
            self._set_tag(note, config.get("hint_tag", "ai-hints") or "ai-hints", has_hints and not skipped)
        if config.get("tag_skipped_notes", True):
            self._set_tag(
                note,
                config.get("skip_tag", "ai-hints::skipped") or "ai-hints::skipped",
                skipped,
            )

    @staticmethod
    def _set_tag(note: NoteProxy, tag: str, add: bool) -> None:
        if not tag:
            return
        has = any(t.lower() == tag.lower() for t in note.tags)
        if add and not has:
            note.tags.append(tag)
        elif not add and has:
            note.tags = [t for t in note.tags if t.lower() != tag.lower()]

    # ------------------------------------------------------------- generation
    def generate(
        self,
        nid: int,
        ord_: int,
        *,
        override_provider: Optional[str] = None,
        override_model: Optional[str] = None,
        only_this_provider: bool = False,
        override_variant: Optional[Dict[str, Any]] = None,
        is_pregen: bool = False,
        is_manual: bool = True,
        is_batch: bool = False,
        skip_if_exists: bool = False,
    ) -> Dict[str, Any]:
        key = (int(nid), int(ord_))
        if is_manual:
            with self._lock:
                self._just_cleared.discard(key)
        if not is_pregen and not is_batch and key in self.pregen_cache:
            with self._lock:
                in_flight = key in self._generating
            if not in_flight:
                cached = self.pregen_cache.pop(nid, ord_)
                if cached is not None:
                    applied = self._apply_cached_pregen(nid, ord_, cached)
                    if applied is not None:
                        self._emit(nid, {"type": "data", "data": applied, "isManual": is_manual}, ord_=ord_)
                        self._schedule_pregen(key)
                        return {"ok": True, "data": applied, "fromCache": True}

        cancel = threading.Event()
        with self._lock:
            if key in self._generating:
                return {"ok": False, "error": "already-generating"}
            if is_pregen and any(not p for p in self._generating_is_pregen.values()):
                return {"ok": False, "error": "foreground-busy"}
            self._generating[key] = cancel
            self._generating_is_pregen[key] = bool(is_pregen)
            self._generation_errors.pop(key, None)
            self._generation_status[key] = None
            self._generation_serial += 1
            gen_token = self._generation_serial
            self._generation_tokens[key] = gen_token
        if is_manual and not is_batch:
            # Desktop clears the emergency stop when the user explicitly
            # asks for a generation (reviewer_hooks.generate_hints).
            vendor_state.GLOBAL_STOP = False

        started = time.time()
        try:
            # Phase 1 (locked): read the note and capture front/back.
            lock = self._note_lock(nid)
            with lock:
                self._emit(
                    nid,
                    {
                        "type": "generating",
                        "active": True,
                        "status": None,
                        "error": None,
                        "cardId": str(nid),
                        "isPregen": is_pregen,
                    },
                    ord_=ord_,
                )
                note = self.read_note(nid)
                if note is None:
                    raise RuntimeError("Note not found (was it deleted?)")
                config = self.config()
                parser = self._parser()
                card = CardProxy(nid, ord_)
                front, back = parser.get_note_content(note, card)
                if not front.strip() and not back.strip():
                    if is_pregen:
                        self._pregen_contentless_until[key] = time.time() + 1800
                        self._schedule_pregen(key)
                        return {"ok": False, "error": "contentless"}
                    raise RuntimeError(
                        "Nothing to send: this card's front side is empty."
                    )

            # Phase 2 (unlocked): network work. Holding the per-note lock
            # here would block clear/edit/undo for the whole request.
            client = AIClient(config, is_pregen=is_pregen, is_batch=is_batch)
            def publish_status(status: Optional[str]) -> None:
                if not self._is_generation_current(key, gen_token):
                    return
                with self._lock:
                    self._generation_status[key] = status
                self._emit(
                    nid,
                    {
                        "type": "generating",
                        "active": True,
                        "status": status,
                        "error": None,
                        "cardId": str(nid),
                        "isPregen": is_pregen,
                    },
                    ord_=ord_,
                )

            client.status_cb = publish_status
            if override_provider:
                if hasattr(client, "has_ready_provider") and not client.has_ready_provider(override_provider):
                    if not client.is_network_available():
                        raise RuntimeError(
                            "No network connection. Check your connection and try again."
                        )
                    raise RuntimeError(
                        f"Provider '{override_provider}' is not ready. Check its API key in AI-Hints settings."
                    )
            elif not client.has_any_ready_provider():
                if not client.is_network_available():
                    raise RuntimeError(
                        "No network connection. Check your connection and try again."
                    )
                raise RuntimeError(
                    "No provider is ready. Add an API key in AI-Hints settings."
                )
            log_context.source = "pregen" if is_pregen else "reviewer"
            try:
                data = client.generate_options(
                    front,
                    back,
                    override_provider=override_provider,
                    only_this_provider=only_this_provider,
                    override_model=override_model,
                    override_variant=override_variant,
                )
            finally:
                log_context.source = None

            if cancel.is_set() or vendor_state.GLOBAL_STOP or not self._is_generation_current(key, gen_token):
                raise GenerationCancelled()
            with self._lock:
                last_undo = self._last_undo_times.get(int(nid), 0.0)
            if time.time() - last_undo < 1.0:
                logger.info(f"AI-Hints: discarding generation for note {nid} ord {ord_} due to recent undo")
                raise GenerationCancelled()

            if not isinstance(data, dict) or (
                not data.get("hints")
                and not data.get("options")
                and not data.get("_skipped")
            ):
                raise RuntimeError(
                    "The AI returned no usable hints. Check the provider settings."
                )

            # Phase 3 (locked): re-read the fresh note and current config so
            # edits or settings changes made during the network call are not
            # clobbered (desktop does the same).
            config = self.config()
            with self._lock:
                still_pregen = bool(self._generating_is_pregen.get(key, is_pregen))
                is_on_screen = (
                    (self._active_card == key)
                    if (is_batch or still_pregen)
                    else (self._active_card is None or self._active_card == key)
                )

            if still_pregen and not is_on_screen and not config.get("pregen_direct_save", False):
                cached_payload = dict(data)
                cached_payload["_generation_type"] = "pregen"
                cached_payload["_version"] = ai_hints_core.ADDON_VERSION
                cached_payload["_generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                cached_payload["_pregen_front"] = front
                cached_payload["_pregen_back"] = back
                with self._lock:
                    if (
                        cancel.is_set()
                        or vendor_state.GLOBAL_STOP
                        or not self._is_generation_current(key, gen_token)
                        or key in self._just_cleared
                    ):
                        raise GenerationCancelled()
                    self.pregen_cache.put(nid, ord_, cached_payload)
                logger.info(f"AI-Hints: pre-generated note {nid} ord {ord_} (saved to pregen cache)")
                self._emit(
                    nid,
                    {
                        "type": "generating",
                        "active": False,
                        "status": None,
                        "error": None,
                        "cardId": str(nid),
                        "isPregen": True,
                    },
                    ord_=ord_,
                )
                self._schedule_pregen(key)
                return {"ok": True, "data": cached_payload, "cached": True}

            with lock:
                fresh = self.read_note(nid)
                if fresh is None:
                    raise RuntimeError("Note not found (was it deleted?)")
                if cancel.is_set() or vendor_state.GLOBAL_STOP or not self._is_generation_current(key, gen_token):
                    raise GenerationCancelled()
                config = self.config()
                parser = self._parser()
                snapshot = self._capture_ai_snapshot(fresh, parser, card, config)
                toggles = {
                    "show_hints_button": config.get("show_hints_button", True),
                    "show_options_button": config.get("show_options_button", True),
                }
                data = dict(data)
                existing_payload = self.payload_for_card(parser, fresh, card)
                if skip_if_exists and existing_payload and (
                    existing_payload.get("hints")
                    or existing_payload.get("options")
                    or existing_payload.get("_skipped")
                ):
                    return {"ok": True, "skippedExisting": True, "data": existing_payload}
                if is_batch:
                    gen_type = "batch"
                elif is_pregen:
                    gen_type = "pregen"
                elif is_manual:
                    gen_type = "regenerate" if (existing_payload and (existing_payload.get("hints") or existing_payload.get("options"))) else "manual"
                else:
                    gen_type = "auto"
                data.setdefault("_generation_type", gen_type)
                data["_version"] = ai_hints_core.ADDON_VERSION
                data["_generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                if not parser.update_note_with_hints(
                    fresh, data, toggles, card, skip_if_exists=skip_if_exists
                ):
                    if skip_if_exists:
                        return {"ok": True, "skippedExisting": True, "data": existing_payload}
                    raise RuntimeError("Could not write the hints block to this note.")
                self._apply_tags(fresh, data, config)
                self._write_note(fresh, snapshot, "generate")

                written = self.payload_for_card(parser, fresh, card) or data
            if is_on_screen:
                self._emit(
                    nid,
                    {
                        "type": "data",
                        "data": written,
                        "isManual": is_manual,
                        "elapsedMs": int((time.time() - started) * 1000),
                    },
                    ord_=ord_,
                )
            logger.info(
                f"AI-Hints: generated for note {nid} ord {ord_} "
                f"in {time.time() - started:.1f}s"
            )
            self._emit(
                nid,
                {
                    "type": "generating",
                    "active": False,
                    "status": None,
                    "error": None,
                    "cardId": str(nid),
                    "isPregen": is_pregen,
                },
                ord_=ord_,
            )
            if not is_batch:
                self._schedule_pregen(key)
            return {"ok": True, "data": written}
        except GenerationCancelled:
            logger.info(f"AI-Hints: generation cancelled for note {nid} ord {ord_}")
            if self._is_generation_current(key, gen_token) or key not in self._generating:
                self._emit(nid, {"type": "cancelled"}, ord_=ord_)
                self._emit(
                    nid,
                    {
                        "type": "generating",
                        "active": False,
                        "status": None,
                        "error": None,
                        "cardId": str(nid),
                        "isPregen": is_pregen,
                    },
                    ord_=ord_,
                )
            with self._lock:
                if self._generation_tokens.get(key) == gen_token:
                    self._generation_status.pop(key, None)
            return {"ok": False, "error": "cancelled"}
        except Exception as exc:
            message = str(exc) or exc.__class__.__name__
            logger.error(f"AI-Hints: generation failed for note {nid} ord {ord_}: {message}")
            logger.debug(traceback.format_exc())
            if self._is_generation_current(key, gen_token):
                with self._lock:
                    self._generation_status.pop(key, None)
                    self._generation_errors[key] = message
                self._emit(
                    nid,
                    {
                        "type": "generating",
                        "active": False,
                        "status": "Failed",
                        "error": message,
                        "cardId": str(nid),
                        "isPregen": is_pregen,
                    },
                    ord_=ord_,
                )
            return {"ok": False, "error": message}
        finally:
            with self._lock:
                if self._generating.get(key) is cancel:
                    self._generating.pop(key, None)
                    self._generating_is_pregen.pop(key, None)
                if self._generation_tokens.get(key) == gen_token:
                    self._generation_tokens.pop(key, None)
                    self._generation_status.pop(key, None)

    def cancel(
        self,
        nid: Optional[int] = None,
        ord_: Optional[int] = None,
        *,
        set_global_stop: Optional[bool] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            if nid is None:
                keys = list(self._generating.keys())
            elif ord_ is None:
                keys = [k for k in self._generating if k[0] == int(nid)]
            else:
                target = (int(nid), int(ord_))
                keys = [target] if target in self._generating else []
            events = []
            for k in keys:
                ev = self._generating.pop(k, None)
                if ev is not None:
                    events.append(ev)
                self._generating_is_pregen.pop(k, None)
                self._generation_tokens.pop(k, None)
                self._generation_status.pop(k, None)
            remaining = len(self._generating)
        effective_global = (nid is None) if set_global_stop is None else bool(set_global_stop)
        # Desktop parity: only flip the process-global emergency-stop flag when
        # cancelling everything or when no other card generation remains active,
        # so cancelling one card never kills an unrelated batch or pre-gen job.
        if effective_global or remaining == 0:
            vendor_state.GLOBAL_STOP = True
        for event in events:
            event.set()
        return {"ok": True, "cancelled": len(events)}

    # -------------------------------------------------------------- mutations
    def _mutate(
        self,
        nid: int,
        ord_: int,
        label: str,
        fn,
        *,
        emit_clear: bool = False,
    ) -> Dict[str, Any]:
        lock = self._note_lock(nid)
        with lock:
            note = self.read_note(nid)
            if note is None:
                return {"ok": False, "error": "note-not-found"}
            parser = self._parser()
            card = CardProxy(nid, ord_)
            config = self.config()
            snapshot = self._capture_ai_snapshot(note, parser, card, config)
            try:
                changed = fn(note, parser, card, config)
            except Exception as exc:
                logger.error(f"AI-Hints: {label} failed for note {nid}: {exc}")
                return {"ok": False, "error": str(exc) or exc.__class__.__name__}
            if not changed:
                return {"ok": True, "changed": False}
            try:
                self._write_note(note, snapshot, label)
            except Exception as exc:
                logger.error(f"AI-Hints: {label} write failed for note {nid}: {exc}")
                return {"ok": False, "error": str(exc) or exc.__class__.__name__}
            data = self.payload_for_card(parser, note, card)
            if emit_clear or data is None:
                self._emit(nid, {"type": "clear"})
            else:
                self._emit(nid, {"type": "data", "data": data, "isManual": True})
            return {"ok": True, "changed": True, "data": data}

    def clear(self, nid: int, ord_: int) -> Dict[str, Any]:
        self.pregen_cache.pop(nid, ord_)
        self.cancel(nid, ord_, set_global_stop=False)

        def run(note, parser, card, config):
            before = list(note.tags)
            changed = parser.clear_hints_from_note(note, card)
            if config.get("tag_hinted_notes", True):
                self._set_tag(note, config.get("hint_tag", "ai-hints"), False)
            if config.get("tag_skipped_notes", True):
                self._set_tag(note, config.get("skip_tag", "ai-hints::skipped"), False)
            return bool(changed or note.tags != before)

        res = self._mutate(nid, ord_, "clear", run, emit_clear=True)
        if res.get("ok"):
            with self._lock:
                self._just_cleared.add((int(nid), int(ord_)))
        return res

    def skip(self, nid: int, ord_: int) -> Dict[str, Any]:
        def run(note, parser, card, config):
            data = {"hints": [], "options": [], "_skipped": True}
            toggles = {
                "show_hints_button": config.get("show_hints_button", True),
                "show_options_button": config.get("show_options_button", True),
            }
            if not parser.update_note_with_hints(note, data, toggles, card):
                return False
            self._apply_tags(note, data, config)
            return True

        return self._mutate(nid, ord_, "skip", run)

    def unskip(self, nid: int, ord_: int) -> Dict[str, Any]:
        def run(note, parser, card, config):
            before = list(note.tags)
            changed = parser.unskip_hints_from_note(note, card)
            if config.get("tag_skipped_notes", True):
                self._set_tag(note, config.get("skip_tag", "ai-hints::skipped"), False)
            return bool(changed or note.tags != before)

        res = self._mutate(nid, ord_, "unskip", run)
        if res.get("ok"):
            with self._lock:
                self._just_cleared.discard((int(nid), int(ord_)))
        return res

    def bulk_action(
        self,
        query: str,
        action: str,
        limit: int = 200,
    ) -> Dict[str, Any]:
        """Apply a collection-wide action to cards matching an Anki search.

        Mirrors the add-on's browser context menu (skip / unskip / clear) without
        requiring a desktop browser selection. Generation is handled by the
        batch runner instead because it needs progress and pause control.
        """
        if action not in ("skip", "unskip", "clear", "tag_hinted"):
            return {"ok": False, "error": f"unknown bulk action: {action}"}
        try:
            clamped = max(0, min(int(limit), 100000))
            raw = self.port.findCards(query or "", clamped)
            cards = json.loads(raw or "[]")
        except Exception as exc:
            return {"ok": False, "error": str(exc) or exc.__class__.__name__}
        if not isinstance(cards, list):
            return {"ok": False, "error": "search returned invalid results"}

        seen = set()
        total = 0
        changed = 0
        failed = 0
        errors: List[str] = []
        for entry in cards:
            try:
                nid = int(entry.get("nid") or 0)
                ord_ = int(entry.get("ord") or 0)
            except Exception:
                failed += 1
                continue
            if not nid or (nid, ord_) in seen:
                continue
            seen.add((nid, ord_))
            total += 1
            try:
                if action == "skip":
                    result = self.skip(nid, ord_)
                elif action == "unskip":
                    result = self.unskip(nid, ord_)
                elif action == "tag_hinted":
                    result = self._tag_hinted_note(nid, ord_)
                else:
                    result = self.clear(nid, ord_)
            except Exception as exc:
                result = {"ok": False, "error": str(exc) or exc.__class__.__name__}
            if result.get("ok"):
                if result.get("changed"):
                    changed += 1
            else:
                failed += 1
                if len(errors) < 5:
                    errors.append(str(result.get("error") or "failed"))
        return {
            "ok": True,
            "action": action,
            "query": query,
            "total": total,
            "changed": changed,
            "failed": failed,
            "errors": errors,
        }

    def _tag_hinted_note(self, nid: int, ord_: int) -> Dict[str, Any]:
        """Add the configured hint tag to a note that already has hints."""
        lock = self._note_lock(nid)
        with lock:
            note = self.read_note(nid)
            if note is None:
                return {"ok": False, "error": "note-not-found"}
            parser = self._parser()
            data = self.payload_for_card(parser, note, CardProxy(nid, ord_))
            if not data or data.get("_skipped") or not (
                data.get("hints") or data.get("options")
            ):
                return {"ok": True, "changed": False}
            config = self.config()
            tag = config.get("hint_tag", "ai-hints") or "ai-hints"
            if any(t.lower() == tag.lower() for t in note.tags):
                return {"ok": True, "changed": False}
            snapshot = self._capture_ai_snapshot(note, parser, card, config)
            self._set_tag(note, tag, True)
            self._write_note(note, snapshot, "tag-hinted")
            return {"ok": True, "changed": True}

    @staticmethod
    def _option_is_correct(option: Any, correct_answer: Any) -> bool:
        if not correct_answer:
            return False

        def _norm(val: Any) -> str:
            t = html.unescape(str(val or ""))
            t = re.sub(r"<br\s*/?>", " ", t, flags=re.IGNORECASE)
            t = re.sub(r"<[^>]+>", " ", t)
            t = t.replace("\u00a0", " ")
            t = t.replace("\u2018", "'").replace("\u2019", "'")
            t = t.replace("\u201c", '"').replace("\u201d", '"')
            t = t.replace("\u2013", "-").replace("\u2014", "-").replace("\u2212", "-")
            t = re.sub(r"\\displaystyle\b", "", t)
            t = re.sub(r"^\s*(?:answer|option|choice)\s*[:\-]\s*", "", t, flags=re.IGNORECASE)
            return re.sub(r"\s+", " ", t).strip().lower()

        norm_opt = _norm(option)
        norm_ans = _norm(correct_answer)
        if not norm_opt or not norm_ans:
            return False
        if norm_opt == norm_ans:
            return True
        return re.sub(r"\s+", "", norm_opt) == re.sub(r"\s+", "", norm_ans)

    def _capture_ai_snapshot(
        self, note: NoteProxy, parser: CardParser, card: CardProxy, config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Capture only the AI-Hints block and AI-managed tags so undo/redo never clobbers user edits."""
        hint_tag = config.get("hint_tag", "ai-hints") or "ai-hints"
        skip_tag = config.get("skip_tag", "ai-hints::skipped") or "ai-hints::skipped"
        ai_tags = {
            hint_tag: any(t.lower() == hint_tag.lower() for t in note.tags),
            skip_tag: any(t.lower() == skip_tag.lower() for t in note.tags),
        }
        field_name = None
        block_html = None
        from ai_hints_core.card_parser import _iter_hint_blocks

        for name, val in note.items():
            if not isinstance(val, str) or "ai-hints-json" not in val:
                continue
            for m in _iter_hint_blocks(val):
                blk = m.group(0)
                if not hasattr(parser, "_block_matches_card") or parser._block_matches_card(blk, card):
                    field_name = name
                    block_html = blk
                    break
            if block_html is not None:
                break
        if field_name is None and note.keys():
            field_name = note.keys()[0]
        return {
            "scoped": True,
            "field_name": field_name,
            "block_html": block_html,
            "ai_tags": ai_tags,
        }

    def _restore_ai_snapshot(
        self, note: NoteProxy, parser: CardParser, card: CardProxy, snapshot: Dict[str, Any]
    ) -> None:
        if not snapshot.get("scoped"):
            note.restore(snapshot)
            return
        parser.clear_hints_from_note(note, card)
        block_html = snapshot.get("block_html")
        field_name = snapshot.get("field_name")
        if block_html and field_name and field_name in note:
            current_val = note[field_name]
            sep = "\n" if current_val and not current_val.endswith("\n") else ""
            note[field_name] = f"{current_val}{sep}{block_html}"
        for tag, present in (snapshot.get("ai_tags") or {}).items():
            self._set_tag(note, tag, bool(present))

    def edit_item(
        self,
        nid: int,
        ord_: int,
        item_type: str,
        index: int,
        value: str,
        *,
        allow_append: bool = False,
    ) -> Dict[str, Any]:
        if item_type not in ("hints", "options"):
            return {"ok": False, "error": f"invalid-item-type: {item_type}"}
        should_clear = [False]
        range_err = [None]

        def run(note, parser, card, config):
            data = self.payload_for_card(parser, note, card, allow_stale=True)
            if data is None:
                data = {"hints": [], "options": []}
            data = copy.deepcopy(data)
            key = item_type
            items = list(data.get(key) or [])
            text = (value or "").strip()
            if allow_append and index < 0:
                if not text:
                    return False
                items.append(text)
            elif index < 0 or index >= len(items):
                range_err[0] = "index-out-of-range"
                return False
            elif text:
                old_val = items[index]
                items[index] = text
                if key == "options" and self._option_is_correct(
                    old_val, data.get("correct_answer")
                ):
                    data["correct_answer"] = text
            else:
                items.pop(index)
                if key == "options" and not items and "correct_answer" in data:
                    del data["correct_answer"]
            data[key] = items
            data.pop("_skipped", None)
            if not (data.get("hints") or []) and not (data.get("options") or []):
                # Perform the clear atomically inside the same note lock.
                should_clear[0] = True
                before_tags = list(note.tags)
                cleared = parser.clear_hints_from_note(note, card)
                if config.get("tag_hinted_notes", True):
                    self._set_tag(note, config.get("hint_tag", "ai-hints"), False)
                if config.get("tag_skipped_notes", True):
                    self._set_tag(note, config.get("skip_tag", "ai-hints::skipped"), False)
                return bool(cleared or note.tags != before_tags)
            toggles = {
                "show_hints_button": config.get("show_hints_button", True),
                "show_options_button": config.get("show_options_button", True),
            }
            if not parser.update_note_with_hints(note, data, toggles, card):
                return False
            self._apply_tags(note, data, config)
            return True

        res = self._mutate(nid, ord_, "edit-item", run)
        if range_err[0]:
            return {"ok": False, "error": range_err[0]}
        if should_clear[0] and res.get("ok"):
            self.pregen_cache.pop(nid, ord_)
            self.cancel(nid, ord_, set_global_stop=False)
            with self._lock:
                self._just_cleared.add((int(nid), int(ord_)))
            self._emit(nid, {"type": "clear"}, ord_=ord_)
        return res

    def add_item(self, nid: int, ord_: int, item_type: str, value: str) -> Dict[str, Any]:
        return self.edit_item(nid, ord_, item_type, -1, value, allow_append=True)

    def remove_warning(self, nid: int, ord_: int) -> Dict[str, Any]:
        def run(note, parser, card, config):
            return parser.remove_warning_hint_from_note(note, card)

        return self._mutate(nid, ord_, "remove-warning", run)

    def undo_last(self, nid: int, ord_: int) -> Dict[str, Any]:
        self.pregen_cache.pop(nid, ord_)
        lock = self._note_lock(nid)
        with lock:
            note = self.read_note(nid)
            if note is None:
                return {"ok": False, "error": "note-not-found"}
            entry = self.undo.peek_undo(nid)
            if entry is None:
                return {"ok": False, "error": "nothing-to-undo"}
            parser = self._parser()
            card = CardProxy(nid, ord_)
            config = self.config()
            current_before = self._capture_ai_snapshot(note, parser, card, config)
            self._restore_ai_snapshot(note, parser, card, entry["snapshot"])
            try:
                changed = self._write_note(note, None, "")
            except Exception as exc:
                return {"ok": False, "error": str(exc) or exc.__class__.__name__}
            if not changed:
                return {"ok": True, "changed": False, "label": entry.get("label")}
            self.undo.commit_undo(nid, current_before)
            with self._lock:
                self._last_undo_times[int(nid)] = time.time()
            data = self.payload_for_card(parser, note, card)
            if data is None:
                self._emit(nid, {"type": "clear"})
            else:
                self._emit(nid, {"type": "data", "data": data, "isManual": True})
            return {"ok": True, "label": entry.get("label")}

    def redo_last(self, nid: int, ord_: int) -> Dict[str, Any]:
        self.pregen_cache.pop(nid, ord_)
        lock = self._note_lock(nid)
        with lock:
            note = self.read_note(nid)
            if note is None:
                return {"ok": False, "error": "note-not-found"}
            entry = self.undo.peek_redo(nid)
            if entry is None:
                return {"ok": False, "error": "nothing-to-redo"}
            parser = self._parser()
            card = CardProxy(nid, ord_)
            config = self.config()
            current_before = self._capture_ai_snapshot(note, parser, card, config)
            self._restore_ai_snapshot(note, parser, card, entry["snapshot"])
            try:
                changed = self._write_note(note, None, "")
            except Exception as exc:
                return {"ok": False, "error": str(exc) or exc.__class__.__name__}
            if not changed:
                return {"ok": True, "changed": False, "label": entry.get("label")}
            self.undo.commit_redo(nid, current_before)
            data = self.payload_for_card(parser, note, card)
            if data is None:
                self._emit(nid, {"type": "clear"})
            else:
                self._emit(nid, {"type": "data", "data": data, "isManual": True})
            return {"ok": True, "label": entry.get("label")}

    # -------------------------------------------------------------- templates
    def shutdown(self) -> None:
        with self._lock:
            if self._pregen_timer is not None:
                self._pregen_timer.cancel()
                self._pregen_timer = None
        self.cancel()
        self.pregen_cache.flush(timeout=1.0)

    def install_templates(self, port: int, model_id: Optional[int] = None, secret: str = "") -> Dict[str, Any]:
        models = json.loads(self.port.listModels() or "[]")
        config = self.config()
        changed_models = 0
        details = []
        for model in models:
            if model_id is not None and int(model.get("id") or 0) != int(model_id):
                continue
            try:
                changed = template_ops.install_model(model, config, port, secret)
            except Exception as exc:
                details.append(
                    {"model": model.get("name"), "error": str(exc)}
                )
                continue
            if changed:
                try:
                    self.port.updateModel(json.dumps(model, ensure_ascii=False))
                except Exception as exc:
                    logger.warning(
                        f"AI-Hints: failed to persist model {model.get('name')}: {exc}"
                    )
                    details.append(
                        {
                            "model": model.get("name"),
                            "changed": True,
                            "persisted": False,
                            "error": str(exc),
                        }
                    )
                    continue
                changed_models += 1
            details.append(
                {
                    "model": model.get("name"),
                    "changed": changed,
                    "templates": template_ops.block_state(model, port, secret),
                }
            )
        return {"ok": True, "changedModels": changed_models, "details": details}

    def migrate_templates(self, port: int, secret: str = "") -> Dict[str, Any]:
        """Rewrite only note types already carrying our block.

        Upgrade path for the bridge-secret change: older templates load
        bridge.js without the secret and would be rejected. Note types
        without our block are left untouched (installing everywhere stays
        an explicit user action).
        """
        models = json.loads(self.port.listModels() or "[]")
        config = self.config()
        changed_models = 0
        for model in models:
            states = template_ops.block_state(model, port, secret)
            if not any(s["installed"] for s in states):
                continue
            if all(s["bridge"] for s in states if s["installed"]):
                continue
            try:
                changed = template_ops.install_model(model, config, port, secret)
                if changed:
                    self.port.updateModel(json.dumps(model, ensure_ascii=False))
                    changed_models += 1
            except Exception as exc:
                logger.warning(
                    f"AI-Hints: template migration failed for {model.get('name')}: {exc}"
                )
        return {"ok": True, "changedModels": changed_models}

    def remove_templates(self, model_id: Optional[int] = None) -> Dict[str, Any]:
        models = json.loads(self.port.listModels() or "[]")
        changed_models = 0
        for model in models:
            if model_id is not None and int(model.get("id") or 0) != int(model_id):
                continue
            if template_ops.remove_model(model):
                try:
                    self.port.updateModel(json.dumps(model, ensure_ascii=False))
                except Exception as exc:
                    logger.warning(
                        f"AI-Hints: failed to persist removal for model {model.get('name')}: {exc}"
                    )
                    continue
                changed_models += 1
        return {"ok": True, "changedModels": changed_models}

    def template_status(self, port: int, secret: str = "") -> Dict[str, Any]:
        models = json.loads(self.port.listModels() or "[]")
        out = []
        for model in models:
            states = template_ops.block_state(model, port, secret)
            out.append(
                {
                    "id": model.get("id"),
                    "name": model.get("name"),
                    "isCloze": int(model.get("type") or 0) == 1,
                    "installed": any(s["installed"] for s in states),
                    "bridge": (
                        any(s["installed"] for s in states)
                        and all(s["bridge"] for s in states if s["installed"])
                    ),
                    "templates": states,
                }
            )
        return {"ok": True, "models": out}

    # ------------------------------------------------------------ model tests
    def test_provider(self, provider: str, model: str = "") -> Dict[str, Any]:
        config = self.config()
        try:
            client = AIClient(config)
            front = "The capital of France is ___."
            back = "Paris"
            log_context.source = "model_test"
            try:
                data = client.generate_options(
                    front, back, override_provider=provider, only_this_provider=True,
                    override_model=model or None,
                )
            finally:
                log_context.source = None
            ok = bool(data.get("hints") or data.get("options"))
            return {"ok": ok, "data": data, "error": None if ok else "empty response"}
        except Exception as exc:
            return {"ok": False, "error": str(exc) or exc.__class__.__name__}

    def fetch_models(self, provider: str) -> Dict[str, Any]:
        try:
            client = AIClient(self.config())
            return {"ok": True, "models": client.fetch_models(provider)}
        except Exception as exc:
            return {"ok": False, "error": str(exc) or exc.__class__.__name__}
