"""Batch generation over an Anki search query.

Mirrors the user-visible behaviour of the add-on's batch tab: pick a search,
generate for every card that does not already have hints, report progress,
and stay pausable/cancellable. The add-on's persistent resume queue is not
reproduced here (Android can be killed at any time); progress is reported
live instead.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Dict, List, Optional

from ai_hints_core.logger import logger, state as vendor_state


class BatchRunner:
    GLOBAL_NID = 0

    def __init__(self, engine):
        self.engine = engine
        self._lock = threading.RLock()
        self._thread: Optional[threading.Thread] = None
        self._pause = threading.Event()
        self._cancel = threading.Event()
        self._current_card: Optional[tuple[int, int]] = None
        self._state: Dict[str, Any] = {
            "running": False,
            "paused": False,
            "done": 0,
            "total": 0,
            "ok": 0,
            "failed": 0,
            "skipped": 0,
            "current": None,
            "error": None,
            "startedAt": None,
            "finishedAt": None,
            "query": "",
        }

    # ------------------------------------------------------------------ state
    def status(self) -> Dict[str, Any]:
        with self._lock:
            return dict(self._state)

    def _emit(self) -> None:
        with self._lock:
            payload = dict(self._state)
        self.engine._emit(self.GLOBAL_NID, {"type": "batch", "state": payload})

    def _update(self, **patch) -> None:
        with self._lock:
            self._state.update(patch)
        self._emit()

    # ----------------------------------------------------------------- control
    def start(
        self,
        query: str,
        limit: int = 50,
        provider: str = "",
        model: str = "",
        skip_existing: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            if self._state["running"]:
                return {"ok": False, "error": "already-running"}
            self._pause.clear()
            self._cancel.clear()
            # Mirror desktop batch_manager: clear any prior emergency stop
            # when explicitly starting a new batch run.
            vendor_state.GLOBAL_STOP = False
            self._state = {
                "running": True,
                "paused": False,
                "done": 0,
                "total": 0,
                "ok": 0,
                "failed": 0,
                "skipped": 0,
                "current": None,
                "error": None,
                "startedAt": time.time(),
                "finishedAt": None,
                "query": query,
            }
        self._emit()
        self._thread = threading.Thread(
            target=self._run,
            args=(query, max(0, int(limit)), provider, model, bool(skip_existing)),
            name="aihints-batch",
            daemon=True,
        )
        self._thread.start()
        return {"ok": True}

    def pause(self) -> Dict[str, Any]:
        with self._lock:
            if not self._state["running"]:
                return {"ok": False, "error": "not-running"}
            self._pause.set()
            self._state["paused"] = True
        self._emit()
        return {"ok": True}

    def resume(self) -> Dict[str, Any]:
        with self._lock:
            if not self._state["running"]:
                return {"ok": False, "error": "not-running"}
            self._pause.clear()
            self._state["paused"] = False
        self._emit()
        return {"ok": True}

    def cancel(self) -> Dict[str, Any]:
        self._cancel.set()
        self._pause.clear()
        with self._lock:
            active = self._current_card
        if active is not None:
            # Cancel only the batch runner's active card without killing an
            # unrelated foreground reviewer generation.
            self.engine.cancel(active[0], active[1], set_global_stop=False)
        return {"ok": True}

    # -------------------------------------------------------------------- work
    def _run(
        self,
        query: str,
        limit: int,
        provider: str,
        model: str,
        skip_existing: bool,
    ) -> None:
        limit = max(0, int(limit))
        config = self.engine.config()
        if config.get("batch_full_scan", False):
            limit = 0
        try:
            raw = self.engine.port.findCards(query or "", int(limit))
            cards: List[Dict[str, Any]] = json.loads(raw or "[]")
        except Exception as exc:
            logger.error(f"AI-Hints: batch search failed: {exc}")
            self._update(running=False, error=str(exc), finishedAt=time.time())
            return

        # Deduplicate (nid, ord) pairs while preserving order
        seen_keys = set()
        deduped: List[Dict[str, Any]] = []
        for card in cards:
            if not isinstance(card, dict):
                continue
            try:
                c_nid = int(card.get("nid") or 0)
                c_ord = int(card.get("ord") or 0)
            except (TypeError, ValueError):
                continue
            if not c_nid or (c_nid, c_ord) in seen_keys:
                continue
            seen_keys.add((c_nid, c_ord))
            deduped.append({"nid": c_nid, "ord": c_ord})
        cards = deduped

        if limit and len(cards) > limit:
            cards = cards[:limit]
        self._update(total=len(cards))

        try:
            for card in cards:
                if self._cancel.is_set():
                    break
                while self._pause.is_set() and not self._cancel.is_set():
                    time.sleep(0.2)
                if self._cancel.is_set():
                    break

                nid = int(card["nid"])
                ord_ = int(card["ord"])
                with self._lock:
                    self._current_card = (nid, ord_)
                self._update(current={"nid": nid, "ord": ord_})

                if skip_existing:
                    try:
                        if self.engine.has_valid_hints(nid, ord_):
                            with self._lock:
                                self._state["skipped"] += 1
                                self._state["done"] += 1
                            self._emit()
                            continue
                    except Exception as exc:
                        logger.debug(f"AI-Hints: batch skip-existing check failed for {nid}/{ord_}: {exc}")

                try:
                    result = self.engine.generate(
                        nid,
                        ord_,
                        override_provider=provider or None,
                        override_model=model or None,
                        only_this_provider=bool(provider and model),
                        is_pregen=False,
                        is_manual=False,
                        is_batch=True,
                        skip_if_exists=bool(skip_existing),
                    )
                except Exception as exc:
                    result = {"ok": False, "error": str(exc) or exc.__class__.__name__}
                finally:
                    with self._lock:
                        self._current_card = None

                with self._lock:
                    if result.get("error") == "cancelled" or self._cancel.is_set():
                        pass
                    else:
                        self._state["done"] += 1
                        if result.get("skippedExisting"):
                            self._state["skipped"] += 1
                        elif result.get("ok"):
                            self._state["ok"] += 1
                        else:
                            self._state["failed"] += 1
                            self._state["error"] = result.get("error")
                self._emit()
        except Exception as exc:
            logger.error(f"AI-Hints: batch loop crashed: {exc}")
            self._update(error=str(exc) or exc.__class__.__name__)
        finally:
            with self._lock:
                self._current_card = None
                self._state.update(
                    running=False,
                    paused=False,
                    current=None,
                    finishedAt=time.time(),
                    cancelled=self._cancel.is_set(),
                )
                ok_cnt = self._state["ok"]
                failed_cnt = self._state["failed"]
                skipped_cnt = self._state["skipped"]
            self._emit()
            logger.info(
                f"AI-Hints: batch finished — ok={ok_cnt} "
                f"failed={failed_cnt} skipped={skipped_cnt}"
            )
