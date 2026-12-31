import os
import json
import time
import html as _html
import threading
from typing import List, Dict, Set, Any, Optional
from aqt import mw
from aqt.qt import QTimer
from .logger import logger, info, tooltip, state
from .ai_client import AIClient
from .card_parser import CardParser
from .config_io import atomic_write_json, get_cached_config

ADDON_PATH = os.path.dirname(__file__)

def _is_model_test_context() -> bool:
    """Model-test calls must never mutate or display a real batch queue."""
    try:
        from .logger import log_context
        return getattr(log_context, "source", None) == "model_test"
    except Exception:
        return False


def _fmt_elapsed(sec: float) -> str:
    """Format a monotonic elapsed seconds value as a human-friendly duration."""
    sec = max(0, int(sec))
    m, s = divmod(sec, 60)
    if m >= 60:
        h, m = divmod(m, 60)
        return f"{h}h {m}m {s}s"
    if m:
        return f"{m}m {s:02d}s"
    return f"{s}s"

class BatchManager:
    def __init__(self):
        self.jobs = {} # Format: { job_name: { "created_at": time, "card_ids": [] } }
        self.timer = None
        self.card_attempts = {}
        self.active_providers = []
        self._polling_lock = threading.Lock()
        
        # Sequential Queue Runtime State (Backing fields/Master list of jobs)
        self.local_queue_jobs = []
        self.local_queue_active = False
        self.local_queue_paused = False
        # Transient per-run bypass for false-positive offline verdicts, set by
        # Force Start on the live job. Never persisted; resets on stop/finish.
        self._force_online = False
        
        # Live Runtime Diagnostic Hooks
        self.current_local_cid = None
        self.current_local_model = ""
        self.current_local_provider = ""
        self.last_run_stats = None
        
        self.active_threads_status = {}
        self._provider_last_success = {}
        self._db_lock = threading.RLock()
        self._thread_local = threading.local()
        self._job_threads = {}  # job_id -> Thread for parallel jobs
        self._sleep_inhibitor_proc = None
        self._sleep_inhibitor_active = False
        
        self.load_state()

    def _ensure_current_job(self):
        if not hasattr(self, "local_queue_jobs"):
            self.local_queue_jobs = []
        if not self.local_queue_jobs:
            self.local_queue_jobs.append({
                "id": "default",
                "queue": [],
                "total": 0,
                "failed_cards": [],
                "config": {},
                "provider": None,
                "pass": 1,
                "errors": 0
            })

    @property
    def current_job(self) -> Optional[Dict[str, Any]]:
        if hasattr(self, "local_queue_jobs") and self.local_queue_jobs:
            return self.local_queue_jobs[0]
        return None

    def _effective_job(self):
        """The job dict for the calling thread: its thread-local job while
        a driver/worker runs (parallel jobs each drive their own), else
        the head job for main-thread/UI callers."""
        job = getattr(self._thread_local, "job", None)
        if isinstance(job, dict):
            return job
        self._ensure_current_job()
        return self.local_queue_jobs[0]

    def _attempts_map(self, job=None):
        """Per-job card->failed-providers map (never shared between jobs)."""
        j = job if isinstance(job, dict) else getattr(self._thread_local, "job", None)
        if isinstance(j, dict):
            return j.setdefault("card_attempts", {})
        return self.card_attempts

    def _abort_event(self, job=None):
        """Per-job watchdog abort event (parallel drivers must not share one)."""
        j = job if isinstance(job, dict) else getattr(self._thread_local, "job", None)
        if isinstance(j, dict):
            ev = j.get("_abort_event")
            if ev is None:
                ev = threading.Event()
                j["_abort_event"] = ev
            return ev
        ev = getattr(self, "_abort_threads", None)
        if ev is None:
            ev = threading.Event()
            self._abort_threads = ev
        return ev

    @staticmethod
    def _status_job_id(key, info=None):
        if isinstance(info, dict) and info.get("job_id"):
            return info["job_id"]
        if isinstance(key, str) and "\x00" in key:
            return key.split("\x00", 1)[0]
        return None

    @staticmethod
    def _status_provider(key, info=None):
        if isinstance(info, dict) and info.get("provider"):
            return info["provider"]
        if isinstance(key, str) and "\x00" in key:
            return key.split("\x00", 1)[1]
        return key

    def _clear_job_statuses(self, job_id):
        for k in [k for k, v in list(self.active_threads_status.items())
                  if self._status_job_id(k, v) in (None, job_id)]:
            del self.active_threads_status[k]

    @property
    def local_queue(self) -> List[int]:
        return self._effective_job().setdefault("queue", [])

    @local_queue.setter
    def local_queue(self, val: List[int]):
        self._effective_job()["queue"] = val

    @property
    def local_queue_total(self) -> int:
        return self._effective_job().setdefault("total", 0)

    @local_queue_total.setter
    def local_queue_total(self, val: int):
        self._effective_job()["total"] = val

    @property
    def local_queue_failed_cards(self) -> List[int]:
        return self._effective_job().setdefault("failed_cards", [])

    @local_queue_failed_cards.setter
    def local_queue_failed_cards(self, val: List[int]):
        self._effective_job()["failed_cards"] = val

    @property
    def saved_config(self) -> Dict[str, Any]:
        return self._effective_job().setdefault("config", {})

    @saved_config.setter
    def saved_config(self, val: Dict[str, Any]):
        self._effective_job()["config"] = val

    @property
    def saved_provider(self) -> Optional[str]:
        return self._effective_job().get("provider", None)

    @saved_provider.setter
    def saved_provider(self, val: Optional[str]):
        self._effective_job()["provider"] = val

    @property
    def local_queue_pass(self) -> int:
        return self._effective_job().setdefault("pass", 1)

    @local_queue_pass.setter
    def local_queue_pass(self, val: int):
        self._effective_job()["pass"] = val

    @property
    def local_queue_errors(self) -> int:
        return self._effective_job().setdefault("errors", 0)

    @local_queue_errors.setter
    def local_queue_errors(self, val: int):
        self._effective_job()["errors"] = val

    def _state_file_path(self) -> str:
        """Use the canonical data-dir path (honours AIHINTS_DATA_DIR in tests).

        NOTE: single-dot import — this module lives in the top-level addon
        package, so ``..config_io`` always raises ImportError and silently
        fell back to the addon-folder path (wiped on addon update, and
        deleted by the startup migration that moves state to the profile
        bin dir this path never read).
        """
        try:
            from .config_io import resolve_data_file
            return resolve_data_file("ai_hints_batch_state.json")
        except Exception:
            return os.path.join(ADDON_PATH, "batch_state.json")

    def load_state(self):
        state_file = self._state_file_path()
        self._loaded_state_path = state_file
        if not os.path.exists(state_file):
            self.jobs = {}
            return
        try:
            with open(state_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            # Detect new nested structure vs legacy plain jobs dict
            if isinstance(data, dict) and ("native_jobs" in data or "local_cache" in data):
                self.jobs = data.get("native_jobs", {})
                
                # Restore Local Sequential Cache state
                cache = data.get("local_cache", {})
                if cache and isinstance(cache, dict):
                     self.local_queue_active = cache.get("active", False)
                     self.local_queue_paused = cache.get("paused", False)
                     self.last_run_stats = cache.get("last_run_stats", None)
                     self.local_queue_jobs = cache.get("jobs", [])
                     
                     # Backward compatibility: Reconstruct legacy job from individual fields if missing
                     if not self.local_queue_jobs and cache.get("queue"):
                          legacy_job = {
                              "id": f"legacy_{int(time.time())}",
                              "queue": cache.get("queue", []),
                              "total": cache.get("total", len(cache.get("queue", []))),
                              "failed_cards": cache.get("failed_cards", []),
                              "config": cache.get("config", {}),
                              "provider": cache.get("provider", None),
                              "pass": cache.get("pass", 1),
                              "errors": cache.get("errors", 0)
                          }
                          self.local_queue_jobs = [legacy_job]
                          
                     logger.info(f"BatchManager restored state. Active jobs: {len(self.local_queue_jobs)} (Active: {self.local_queue_active}, Paused: {self.local_queue_paused}).")
            else:
                # Legacy format
                self.jobs = data if isinstance(data, dict) else {}
                
        except Exception as e:
            logger.error(f"AI-Hints BatchManager failed load: {e}")
            self.jobs = {}

    def _save_state_throttled(self, min_interval: float = 30.0):
        """Rate-limited save_state for hot paths (per-card pop, per-failure).

        A crash loses at most min_interval of progress; the Verification Pass
        re-derives completed cards from their stored hints, so nothing is lost.
        """
        now = time.monotonic()
        if now - getattr(self, "_last_state_save", 0.0) < min_interval:
            return
        self._last_state_save = now
        self.save_state()

    # Volatile per-model tables excluded from the persisted state file. They
    # are runtime caches (thousands of entries, ~1MB) that would otherwise be
    # re-serialized on every save; user overrides live in meta.json and the
    # in-memory snapshot is unaffected.
    _VOLATILE_CONFIG_KEYS = ("api_keys", "model_blacklist_data",
                             "global_model_timeouts", "global_thinking_levels")

    @classmethod
    def _strip_volatile_config(cls, config: Dict[str, Any]) -> Dict[str, Any]:
        stripped = dict(config or {})
        for key in cls._VOLATILE_CONFIG_KEYS:
            stripped.pop(key, None)
        return stripped

    def save_state(self):
        if not hasattr(self, "_db_lock"):
            self._db_lock = threading.RLock()
        with self._db_lock:
            try:
                # Package combined persisted bundle
                serialized_jobs = []
                for job in getattr(self, "local_queue_jobs", []):
                    job_copy = dict(job)
                    job_copy["config"] = self._strip_volatile_config(job.get("config", {}))
                    # Transient per-job runtime state: never persisted
                    # (the abort Event is not JSON-serializable either).
                    for _transient in ("card_attempts", "_abort_event", "_providers"):
                        job_copy.pop(_transient, None)
                    serialized_jobs.append(job_copy)

                # Get active job fields for top-level backward compatibility
                active_job = self.current_job or {
                    "queue": [],
                    "total": 0,
                    "errors": 0,
                    "pass": 1,
                    "failed_cards": [],
                    "config": {},
                    "provider": None
                }
                stripped_config = self._strip_volatile_config(active_job.get("config", {}))

                payload = {
                    "native_jobs": dict(self.jobs),
                    "local_cache": {
                        "jobs": serialized_jobs,
                        "active": self.local_queue_active,
                        "paused": self.local_queue_paused,
                        "last_run_stats": self.last_run_stats,
                        # Top-level duplicate keys for backward compatibility
                        "queue": active_job.get("queue", []),
                        "total": active_job.get("total", 0),
                        "errors": active_job.get("errors", 0),
                        "pass": active_job.get("pass", 1),
                        "failed_cards": active_job.get("failed_cards", []),
                        "config": stripped_config,
                        "provider": active_job.get("provider", None)
                    }
                }
                state_file = self._state_file_path()
                # Atomic write (temp + os.replace) so a crash mid-write can
                # never leave a truncated/partial state file behind.
                atomic_write_json(state_file, payload)
            except Exception as e:
                logger.error(f"AI-Hints BatchManager failed save: {e}")

    def get_status_summary(self) -> str:
        """Builds rich contextual HTML summary of queue activity."""
        html_parts = []
        
        if self.local_queue_active:
            remaining = len(self.local_queue)
            done = self.local_queue_total - remaining
            status_txt = "<span style='color:#ffc107;'><b>⏸️ PAUSED</b></span>" if self.local_queue_paused else "<span style='color:#28a745;'><b>🔥 ACTIVE</b></span>"
            
            pass_str = f" (Pass #{self.local_queue_pass})" if self.local_queue_pass > 1 else ""
            html_parts.append(f"<div style='font-size:12px; padding-bottom:4px;'>{status_txt} <b>Local Sequential Queue{pass_str}</b></div>")
            
            # Show friendly description of the active job
            active_job = self.current_job
            if active_job and active_job.get("description"):
                html_parts.append(f"📦 Active Job: <b>{_html.escape(str(active_job['description']))}</b><br/>")
                
            html_parts.append(f"📊 Progress: <b>{done}</b> / {self.local_queue_total} cards generated. ({remaining} left)<br/>")
            failed_cards = getattr(self, "local_queue_failed_cards", [])
            if failed_cards:
                 html_parts.append("<div style='margin-top:4px;'>")
                 html_parts.append(f"⚠️ <b>Failed Cards ({len(failed_cards)}):</b> ")
                 links = []
                 for fcid in failed_cards[:15]:
                      _fcid_esc = _html.escape(str(fcid), quote=True)
                      links.append(f"<a href='browse:cid:{_fcid_esc}' style='color: #dc3545;'>[Card {_fcid_esc}]</a>")
                 html_parts.append(", ".join(links))
                 if len(failed_cards) > 15:
                      html_parts.append(f" <i>and {len(failed_cards) - 15} more</i>")
                 html_parts.append("</div>")
            
            active_threads = {}
            if getattr(self, "active_threads_status", None):
                try:
                    active_threads = dict(self.active_threads_status)
                except Exception:
                    pass

            # Draining notice: the queue is empty but workers are still finishing
            # the last in-flight requests. Show a clear "winding down" state so an
            # active batch at "0 left" doesn't look stuck on the drain window.
            if not getattr(self, "local_queue", None) and active_threads:
                in_flight = [
                    info for info in active_threads.values()
                    if info.get("cid") is not None and info.get("status") == "Processing"
                ]
                if in_flight:
                    oldest = min(
                        (float(info.get("since") or time.monotonic()) for info in in_flight)
                    )
                    draining_elapsed = time.monotonic() - oldest
                    waiting = len(active_threads) - len(in_flight)
                    note = (
                        f"🧼 <b>Draining:</b> {len(in_flight)} in-flight request(s) "
                        f"still completing (longest running {_fmt_elapsed(draining_elapsed)})"
                    )
                    if waiting:
                        note += f"; {waiting} provider(s) waiting on peers"
                    note += ". Batch is winding down — results apply automatically."
                    html_parts.append(
                        f"<div style='margin-top:4px; color:#6c757d; font-size:11px;'>{note}</div>"
                    )

            if active_threads:
                 html_parts.append("<div style='margin-top:6px; font-size:11px;'>")
                 html_parts.append("<b>Active Concurrent Threads:</b><br/>")
                 for prov, info in active_threads.items():
                      _cid_esc = _html.escape(str(info['cid']), quote=True) if info.get('cid') else ""
                      cid_link = f"<a href='browse:cid:{_cid_esc}' style='color: #007bff;'>[Card {_cid_esc}]</a>" if _cid_esc else ""
                      status_txt = str(info.get('status', '?'))
                      since = info.get("since")
                      if info.get("cid") is not None and since is not None:
                           elapsed = time.monotonic() - float(since)
                           status_txt = f"{status_txt} ({_fmt_elapsed(elapsed)})"
                      _prov_name = self._status_provider(prov, info)
                      _job_id = self._status_job_id(prov, info)
                      _job_tag = f" [{_job_id}]" if _job_id and len(getattr(self, "local_queue_jobs", []) or []) > 1 else ""
                      html_parts.append(
                          f"• 🔌 <b>{_html.escape(str(_prov_name).capitalize())}{_html.escape(_job_tag)}</b> "
                          f"({_html.escape(str(info.get('model', '?')))}): "
                          f"{_html.escape(status_txt)} {cid_link}<br/>"
                      )
                 html_parts.append("</div>")
            else:
                 if getattr(self, "current_local_provider", None):
                      html_parts.append(f"🔌 Provider: <b>{_html.escape(str(self.current_local_provider))}</b><br/>")

                 if self.current_local_model:
                      html_parts.append(f"🤖 Model: <code>{_html.escape(str(self.current_local_model))}</code><br/>")
                      
                 if self.current_local_cid:
                      # Explicitly provide HTML clickable navigation link
                      _cur_cid_esc = _html.escape(str(self.current_local_cid), quote=True)
                      html_parts.append(f"🔎 Currently Processing: <a href='browse:cid:{_cur_cid_esc}' style='color: #007bff;'>[View Card {_cur_cid_esc}]</a><br/>")
            
            if self.local_queue:
                 html_parts.append("<div style='margin-top:6px; font-size:11px;'>")
                 html_parts.append("<b>Pending in Active Job (Next 5):</b><br/>")
                 # Use a copy to avoid thread safety issues while iterating
                 with self._db_lock:
                     queue_snapshot = list(self.local_queue[:5])
                     total_remaining = len(self.local_queue)
                 
                 for cid in queue_snapshot:
                      _cid_esc = _html.escape(str(cid), quote=True)
                      html_parts.append(f"• <a href='browse:cid:{_cid_esc}' style='color: #007bff;'>[Card {_cid_esc}]</a>")
                      html_parts.append(f" <a href='discard:cid:{_cid_esc}' style='color: #dc3545; text-decoration: none;'>[✖ Discard]</a><br/>")
                 
                 if total_remaining > 5:
                      html_parts.append(f"<i>... and {total_remaining - 5} more.</i>")
                 html_parts.append("</div>")

            # Queue list helper
            queue_html = self._render_queued_jobs_html()
            if queue_html:
                 html_parts.append(queue_html)

            html_parts.append("<hr style='border:0; border-top:1px solid #ccc; margin:8px 0;'/>")

        elif self.local_queue:
            # Persisted but inactive
            remaining = len(self.local_queue)
            done = self.local_queue_total - remaining
            html_parts.append(f"💾 <b style='color:#fd7e14;'>Saved Dormant Queue</b> ({remaining} cards pending)<br/>")
            
            # Show friendly description of the active job
            active_job = self.current_job
            if active_job and active_job.get("description"):
                html_parts.append(f"📦 Job: <b>{_html.escape(str(active_job['description']))}</b><br/>")

            html_parts.append(f"Completed so far: {done} / {self.local_queue_total} total.<br/>")
            failed_cards = getattr(self, "local_queue_failed_cards", [])
            if failed_cards:
                 html_parts.append("<div style='margin-top:4px;'>")
                 html_parts.append(f"⚠️ <b>Failed Cards ({len(failed_cards)}):</b> ")
                 links = []
                 for fcid in failed_cards[:15]:
                      _fcid_esc = _html.escape(str(fcid), quote=True)
                      links.append(f"<a href='browse:cid:{_fcid_esc}' style='color: #dc3545;'>[Card {_fcid_esc}]</a>")
                 html_parts.append(", ".join(links))
                 if len(failed_cards) > 15:
                      html_parts.append(f" <i>and {len(failed_cards) - 15} more</i>")
                 html_parts.append("</div>")
            
            if self.local_queue:
                 html_parts.append("<div style='margin-top:6px; font-size:11px;'>")
                 html_parts.append("<b>Pending in Active Job (Next 5):</b><br/>")
                 with self._db_lock:
                     queue_snapshot = list(self.local_queue[:5])
                 
                 for cid in queue_snapshot:
                      _cid_esc = _html.escape(str(cid), quote=True)
                      html_parts.append(f"• <a href='browse:cid:{_cid_esc}' style='color: #007bff;'>[Card {_cid_esc}]</a>")
                      html_parts.append(f" <a href='discard:cid:{_cid_esc}' style='color: #dc3545; text-decoration: none;'>[✖ Discard]</a><br/>")
                 
                 if remaining > 5:
                      html_parts.append(f"<i>... and {remaining - 5} more.</i>")
                 html_parts.append("</div>")

            # Queue list helper
            queue_html = self._render_queued_jobs_html()
            if queue_html:
                 html_parts.append(queue_html)

            html_parts.append("<i>Click 'Resume Saved Queue' below to restart.</i><br/><br/>")
            
        elif self.last_run_stats:
            stats = self.last_run_stats
            success = stats['total'] - stats['errors']
            html_parts.append(f"<div style='font-size:12px; padding-bottom:4px;'><span style='color:#28a745;'><b>✅ COMPLETED</b></span> <b>Last Local Queue</b></div>")
            html_parts.append(f"✨ Success: <b>{success}</b> / {stats['total']} cards.<br/>")
            if stats['errors'] > 0:
                html_parts.append(f"⚠️ Errors: <span style='color:#dc3545;'>{stats['errors']}</span><br/>")
                failed_cards = stats.get("failed_cards", [])
                if failed_cards:
                     html_parts.append("<div style='margin-top:4px;'>")
                     html_parts.append("<b>Failed Card IDs:</b> ")
                     links = []
                     for fcid in failed_cards[:15]:
                          _fcid_esc = _html.escape(str(fcid), quote=True)
                          links.append(f"<a href='browse:cid:{_fcid_esc}' style='color: #dc3545;'>[Card {_fcid_esc}]</a>")
                     html_parts.append(", ".join(links))
                     if len(failed_cards) > 15:
                          html_parts.append(f" <i>and {len(failed_cards) - 15} more</i>")
                     html_parts.append("</div>")
            
            finished_at = time.strftime('%H:%M:%S', time.localtime(stats.get('time', 0)))
            html_parts.append(f"🕒 Finished at: {finished_at}<br/>")
            html_parts.append("<hr style='border:0; border-top:1px solid #ccc; margin:8px 0;'/>")

        if not self.jobs:
            if not html_parts:
                return "<div style='color:#6c757d; font-style:italic;'>No active batch jobs are currently running or pending.</div>"
        else:
            html_parts.append("<b>### Ongoing Cloud Batches:</b><br/>")
            now = time.time()
            for name, details in self.jobs.items():
                elapsed = int(now - details.get("created_at", now))
                minutes = elapsed // 60
                cards = len(details.get("card_ids", []))
                html_parts.append(f"🔹 <b>{_html.escape(str(name))}</b>: {cards} cards queued ({minutes} mins ago)<br/>")
        
        return "\n".join(html_parts)

    def _render_queued_jobs_html(self) -> str:
        """Helper to build a beautiful HTML queue list widget."""
        if not hasattr(self, "local_queue_jobs") or len(self.local_queue_jobs) <= 1:
            return ""
            
        html_parts = []
        html_parts.append("<div style='margin-top:10px; font-size:11px; padding:8px; background-color:rgba(0,0,0,0.03); border:1px solid rgba(0,0,0,0.05); border-radius:6px;'>")
        html_parts.append("<div style='font-weight:bold; margin-bottom:6px; color:#495057;'>📋 Queued Jobs List:</div>")
        
        for idx, job in enumerate(self.local_queue_jobs[1:], 1):
            job_id = _html.escape(str(job.get("id", "")), quote=True)
            desc = _html.escape(str(job.get("description", f"{job['total']} cards")))
            prov_str = f" ({_html.escape(str(job.get('provider') or 'Default'))})"
            
            # Build control links
            controls = []
            # Move Up
            if idx > 1:
                controls.append(f"<a href='job_up:{job_id}' style='color:#0d6efd; text-decoration:none;'>[▲ Up]</a>")
            # Move Down
            if idx < len(self.local_queue_jobs) - 1:
                controls.append(f"<a href='job_down:{job_id}' style='color:#0d6efd; text-decoration:none;'>[▼ Down]</a>")
            # Cancel
            controls.append(f"<a href='job_cancel:{job_id}' style='color:#dc3545; text-decoration:none; font-weight:bold;'>[✖ Cancel]</a>")
            
            controls_str = " ".join(controls)
            html_parts.append(
                f"<div style='margin-bottom:4px; display:flex; justify-content:space-between;'>"
                f"<span>• Job #{idx}: <b>{desc}</b>{prov_str}</span> "
                f"<span style='float:right;'>{controls_str}</span>"
                f"</div>"
            )
        
        html_parts.append("<div style='margin-top:6px; text-align:right;'>")
        html_parts.append("<a href='job_clear_all' style='color:#dc3545; text-decoration:none; font-size:10px;'>🗑️ Clear All Queued Jobs</a>")
        html_parts.append("</div>")
        html_parts.append("</div>")
        return "\n".join(html_parts)

    def discard_job(self, job_id: str) -> bool:
        """Removes a specific job from the jobs queue."""
        with self._db_lock:
             for idx, job in enumerate(self.local_queue_jobs):
                  if job.get("id") == job_id:
                       self._signal_job_abort(job)
                       self.local_queue_jobs.pop(idx)
                       if idx == 0:
                            # We discarded the active job!
                            if not self.local_queue_jobs:
                                 self.local_queue_active = False
                                 self.local_queue_paused = False
                       self.save_state()
                       return True
        return False

    def move_job_up(self, job_id: str) -> bool:
        """Moves a job up in the queue list."""
        with self._db_lock:
             for idx, job in enumerate(self.local_queue_jobs):
                  if job.get("id") == job_id:
                       if idx > 1: # Index 0 is active job, so we can only swap idx >= 2 with idx - 1
                            self.local_queue_jobs[idx], self.local_queue_jobs[idx - 1] = \
                                 self.local_queue_jobs[idx - 1], self.local_queue_jobs[idx]
                            self.save_state()
                            return True
        return False

    def move_job_down(self, job_id: str) -> bool:
        """Moves a job down in the queue list."""
        with self._db_lock:
             for idx, job in enumerate(self.local_queue_jobs):
                  if job.get("id") == job_id:
                       if 0 < idx < len(self.local_queue_jobs) - 1: # Can't move active job (idx 0) or last job down
                            self.local_queue_jobs[idx], self.local_queue_jobs[idx + 1] = \
                                 self.local_queue_jobs[idx + 1], self.local_queue_jobs[idx]
                            self.save_state()
                            return True
        return False

    def clear_all_queued_jobs(self) -> bool:
        """Discards all jobs in the queue."""
        with self._db_lock:
             for job in list(getattr(self, "local_queue_jobs", []) or []):
                 self._signal_job_abort(job)
             self.local_queue_jobs = []
             self.local_queue_active = False
             self.local_queue_paused = False
             self.save_state()
        return True

    def register_job(self, job_name: str, card_ids: List[int]):
        with self._db_lock:
            self.jobs[job_name] = {
                "created_at": int(time.time()),
                "card_ids": [int(cid) for cid in card_ids]
            }
        self.save_state()
        logger.info(f"AI-Hints: Registered batch job {job_name} for {len(card_ids)} cards.")
        self.start_timer_if_needed()

    def start_timer_if_needed(self):
        if not self.jobs:
            return
        if self.timer is not None:
            # Reuse the existing QTimer (parented to mw) instead of
            # leaking a new one on every poll cycle.
            if not self.timer.isActive():
                self.timer.start(10 * 60 * 1000)
            return

        # Start dynamic polling
        self.timer = QTimer(mw)
        self.timer.timeout.connect(self.poll_all_jobs_async)
        # Poll every 10 minutes (Batch is slow, no need to spam)
        self.timer.start(10 * 60 * 1000)
        logger.info("AI-Hints: Activated Batch Timer.")

    def poll_all_jobs_async(self):
        if not self.jobs:
            if self.timer:
                self.timer.stop()
            return
            
        threading.Thread(target=self._background_poll, daemon=True).start()

    def _background_poll(self):
        if not self._polling_lock.acquire(blocking=False):
            return # Already polling
        
        try:
            config = get_cached_config(os.path.basename(ADDON_PATH)) or {}
            client = AIClient(config)
            
            # Iterate copy of jobs keys under lock for safe concurrent deletion
            with self._db_lock:
                job_names = list(self.jobs.keys())
            for job_name in job_names:
                try:
                    status = client.get_gemini_batch_status(job_name)
                    if not isinstance(status, dict):
                        logger.warning(f"AI-Hints Batch {job_name} returned a malformed status payload; skipping this poll.")
                        continue
                    state = status.get("state", "UNKNOWN")
                    logger.debug(f"AI-Hints Batch {job_name} current state: {state}")

                    if state == "JOB_STATE_SUCCEEDED":
                        logger.info(f"AI-Hints Batch {job_name} has succeeded! Loading data...")
                        self._process_completed_batch(job_name, status)
                    elif state in ("JOB_STATE_FAILED", "JOB_STATE_CANCELLED", "JOB_STATE_EXPIRED"):
                        # The error field is normally an object, but guard the
                        # shape: a non-dict error raising here would skip the
                        # unregister below and wedge the job in every poll.
                        err_obj = status.get("error")
                        if isinstance(err_obj, dict):
                            err = err_obj.get("message", "Unknown error")
                        else:
                            err = str(err_obj) if err_obj else "Unknown error"
                        logger.error(f"AI-Hints Batch {job_name} ended with failure: {state}. Detail: {err}")
                        mw.taskman.run_on_main(lambda j=job_name, st=state: tooltip(f"AI-Hints Batch Job {j} {st.replace('JOB_STATE_', '')}"))
                        with self._db_lock:
                            self.jobs.pop(job_name, None)
                            no_jobs_left = not self.jobs
                        if no_jobs_left and self.timer:
                            mw.taskman.run_on_main(lambda t=self.timer: t.stop() if t else None)
                        mw.taskman.run_on_main(self.save_state)
                except Exception as e:
                    if "404" in str(e):
                        # Job no longer exists server-side (deleted/expired
                        # beyond retention): unregister instead of failing
                        # every poll forever.
                        logger.error(f"AI-Hints Batch {job_name} not found on server (404); removing from tracking.")
                        with self._db_lock:
                            self.jobs.pop(job_name, None)
                        mw.taskman.run_on_main(self.save_state)
                    else:
                        logger.error(f"AI-Hints Error during polling batch {job_name}: {e}")
        finally:
            self._polling_lock.release()

    def _process_completed_batch(self, job_name: str, full_payload: Dict):
        # Dest contains results array. Guard shapes: a non-dict dest or
        # non-list responses raising here would skip job cleanup in the
        # caller and leave the job re-polled (and re-failing) forever.
        dest = (full_payload or {}).get("dest") or {}
        if not isinstance(dest, dict):
            dest = {}
        # In REST API, field is inlinedResponses (or nested depending on raw map)
        # The web search confirm it's inlinedResponses. Let's be robust to case
        raw_responses = dest.get("inlinedResponses") or dest.get("inlined_responses", [])
        if not isinstance(raw_responses, list):
            raw_responses = []

        if not raw_responses:
            # Succeeded with no payload: clean the job up through the same
            # empty-results path instead of leaving it in self.jobs to be
            # re-polled (and re-warned) every 10 minutes forever.
            logger.warning(f"AI-Hints Batch {job_name} had SUCCEEDED state but no inlinedResponses payload found in dest.")
            mw.taskman.run_on_main(lambda: self._apply_results_to_db(job_name, {}, {}))
            return
            
        logger.info(f"AI-Hints processing {len(raw_responses)} raw response elements from batch.")

        parsed_results = {} # Map str(CardID) -> data_dict
        _batch_model = None  # resolved lazily once, not per response item
        
        from .config_ui import ADDON_PACKAGE
        config = get_cached_config(ADDON_PACKAGE) or {}
        client = AIClient(config)
        parser = CardParser(
            mathjax_format=config.get("mathjax_format", "delimiters"),
            fix_latex=config.get("fix_latex", False)
        )
        
        for item in raw_responses:
            if not isinstance(item, dict):
                continue
            metadata = item.get("metadata") or {}
            if not isinstance(metadata, dict):
                metadata = {}
            key = metadata.get("key")
            if not key:
                continue
            
            resp_body = item.get("response")
            if not resp_body:
                # Failed specific item?
                continue
                
            try:
                content = client._extract_content(resp_body)
                data = client._parse_json_result(content)
                if data.get("hints") or data.get("options") or data.get("distractors"):
                    data = parser.normalize_hint_data(data)
                    from .reviewer_hooks import _ADDON_VERSION # Safe late import
                    if _ADDON_VERSION:
                        data["_version"] = _ADDON_VERSION
                    data["_generation_type"] = "batch"
                    data["_provider"] = "gemini"
                    if _batch_model is None:
                        gemini_models = client._models_for_provider("gemini")
                        _batch_model = gemini_models[0] if gemini_models else "gemini-2.5-flash-lite"
                    data["_model"] = _batch_model
                    data["_generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
                    parsed_results[str(key)] = data
            except Exception as e:
                logger.error(f"AI-Hints: Failed to extract one response item in batch {job_name} (key={key}): {e}")
        
        # Final application to database MUST occur on main loop
        mw.taskman.run_on_main(lambda: self._apply_results_to_db(job_name, parsed_results, config))

    def _apply_results_to_db(self, job_name: str, results: Dict[str, Any], config: Dict):
        try:
            if not results:
                logger.warning(f"AI-Hints Batch {job_name} yielded 0 parseable answers.")
                if job_name in self.jobs:
                    del self.jobs[job_name]
                self.save_state()
                return
                
            logger.info(f"AI-Hints Applying {len(results)} database batch writes.")
            
            parser = CardParser(
                mathjax_format=config.get("mathjax_format", "delimiters"),
                fix_latex=config.get("fix_latex", False)
            )
            applied_count = 0
            notes_to_flush = {} # note_id -> note object
            
            toggles = {
                "show_hints_button": config.get("show_hints_button", True),
                "show_options_button": config.get("show_options_button", True)
            }
            
            from .reviewer_hooks import _get_card_from_collection # helper exists there
            
            for card_id_str, data in results.items():
                try:
                    cid = int(card_id_str)
                    card = _get_card_from_collection(cid)
                    if not card:
                        continue
                    
                    note = card.note()
                    # Safety gate: If user generated data while batch was running, DO NOT OVERWRITE.
                    if parser.update_note_with_hints(note, data, toggles, card, skip_if_exists=True):
                        notes_to_flush[note.id] = note
                        applied_count += 1
                except Exception as e:
                     logger.error(f"Error loading card {card_id_str} during batch apply: {e}")

            # Bulk flush
            for note in notes_to_flush.values():
                 mw.col.update_note(note)
            
            # Success cleanup!
            if job_name in self.jobs:
                del self.jobs[job_name]
            self.save_state()
            
            info(f"✨ AI-Hints: Batch job completed! Successfully updated {applied_count} cards across {len(notes_to_flush)} notes.")
            logger.info(f"AI-Hints: Final cleanup of Batch {job_name} complete.")
            
            # Stop timer if empty
            if not self.jobs and self.timer:
                self.timer.stop()
                
            # Force UI sync
            if mw.reviewer and mw.reviewer.card:
                # Slight chance current card was in the batch update
                from .reviewer_hooks import refresh_current_card
                refresh_current_card()

        except Exception as e:
            logger.error(f"AI-Hints Critical error finalizing batch {job_name} write to DB: {e}")

    def start_local_sequential_queue(self, card_ids: List[int] = None, config: Dict[str, Any] = None, provider_override: str = None):
        """Launches/Resumes a background thread loop to run sequential generation."""
        if _is_model_test_context():
            return False
        state.GLOBAL_STOP = False
        
        # 🚀 RESUME Logic
        if card_ids is None:
             if not self.local_queue:
                  logger.warning("Requested local queue resume but queue was empty.")
                  return False
             logger.info(f"Resuming local queue with {len(self.local_queue)} items.")
             # Use previously persisted config/provider
             config = self.saved_config or config
             provider_override = self.saved_provider
 
             # Re-inject fresh API keys from global config if missing in the resumed state.
             if config and not config.get("api_keys"):
                  try:
                       from aqt import mw
                       pkg = __name__.split(".")[0]
                       global_config = get_cached_config(pkg) or {}
                       config["api_keys"] = global_config.get("api_keys", {})
                  except Exception as e:
                       logger.error(f"Failed to re-inject API keys during batch resume: {e}")
             
             self.local_queue_active = True
             self.local_queue_paused = False
             self.save_state()
             
             t = threading.Thread(
                 target=self._run_local_queue,
                 args=(config, provider_override),
                 daemon=True
             )
             t.start()
             return True

        # Determine deck name description
        desc = f"{len(card_ids)} cards"
        try:
             from aqt import mw
             if card_ids and mw and mw.col:
                  deck_ids = set()
                  for cid in card_ids[:5]:
                       card = mw.col.get_card(cid)
                       if card:
                            deck_ids.add(card.did)
                  if len(deck_ids) == 1:
                       dname = mw.col.decks.get(list(deck_ids)[0]).get("name")
                       if dname:
                            desc = f"Deck: {dname} ({len(card_ids)} cards)"
        except Exception:
             pass

        # 🆕 START FRESH / QUEUE NEW JOB Logic
        new_job = {
            "id": f"job_{int(time.time())}_{len(self.local_queue_jobs)}",
            "queue": list(card_ids),
            "total": len(card_ids),
            "failed_cards": [],
            "config": config or {},
            "provider": provider_override,
            "pass": 1,
            "errors": 0,
            "description": desc
        }
        
        is_already_active = self.local_queue_active
        
        with self._db_lock:
            # If the current job list only has a dummy empty/default job, replace it
            if len(self.local_queue_jobs) == 1 and self.local_queue_jobs[0]["id"] == "default" and not self.local_queue_jobs[0]["queue"]:
                self.local_queue_jobs = [new_job]
            else:
                self.local_queue_jobs.append(new_job)
                
        logger.info(f"Queued new batch job {new_job['id']} with {len(card_ids)} cards.")
        
        if not is_already_active:
             self.local_queue_active = True
             self.local_queue_paused = False
             self.save_state()
             try:
                 cfg = config or self.saved_config or {}
                 if cfg.get("batch_prevent_sleep", False):
                     self._start_sleep_inhibitor()
             except Exception:
                 pass
             
             t = threading.Thread(
                 target=self._run_local_queue,
                 args=(config, provider_override),
                 daemon=True
             )
             t.start()
        else:
             # Run every queued job on its own dedicated driver thread.
             # Per-job state (statuses, attempts, abort event, stats) is
             # isolated, and the driver starts on providers that are idle
             # right now instead of waiting for the current job to drain
             # (busy providers join on its next verification pass).
             new_prov = provider_override or (config or {}).get("ai_provider", "")
             self._job_threads[new_job["id"]] = threading.Thread(
                 target=self._run_local_queue,
                 args=(config, provider_override, new_job["id"]),
                 daemon=True
             )
             self._job_threads[new_job["id"]].start()
             self.save_state()
             from aqt.utils import tooltip
             tooltip(f"📋 Queued {len(card_ids)} cards to run in parallel ({new_prov}).")
             
        return True

    def _signal_job_abort(self, job):
        ev = job.get("_abort_event") if isinstance(job, dict) else None
        if ev is not None:
            try:
                ev.set()
            except Exception:
                pass

    def stop_local_queue(self):
        """Stop and clear the ENTIRE local queue (all jobs, parallel included).

        Matches the Stop confirmation text ("Remaining queued cards will
        be discarded") and the resume/discard flow. Previously this only
        popped the head job, so queued/parallel jobs kept running and
        Stop appeared to do nothing.
        """
        self._force_online = False
        with self._db_lock:
             jobs = list(getattr(self, "local_queue_jobs", []) or [])
             for job in jobs:
                 self._signal_job_abort(job)
             self.local_queue_jobs = []
             self.local_queue_active = False
             self.local_queue_paused = False
             self.last_run_stats = None
             self.save_state()
             if jobs:
                 logger.info(
                     f"Local Sequential Queue: Stopped and discarded {len(jobs)} job(s): "
                     f"{[j.get('id') for j in jobs]}."
                 )
        return True

    def stop_all(self):
        """Emergency stop for ALL activity (Local Queue + Cloud Batches)."""
        state.GLOBAL_STOP = True
        self._force_online = False
        logger.info("🚨 EMERGENCY STOP: Aborting all active generations.")
        
        # Clear all jobs in queue
        with self._db_lock:
             for job in list(getattr(self, "local_queue_jobs", []) or []):
                 self._signal_job_abort(job)
             self.local_queue_jobs = []
             self.local_queue_active = False
             self.local_queue_paused = False
             
        # Clear cloud batches from tracking
        if self.jobs:
            count = len(self.jobs)
            self.jobs = {}
            if self.timer:
                self.timer.stop()
            logger.info(f"Cleared {count} cloud batch jobs from tracking.")
            
        self.save_state()
        from aqt.utils import tooltip
        tooltip("🛑 All generations stopped.")
        return True

    def set_pause_local_queue(self, pause_state: bool):
        """Sets global loop gate status."""
        self.local_queue_paused = pause_state
        self.save_state()
        logger.info(f"Local Queue Pause set to: {pause_state}")

    def force_resume_current(self) -> bool:
        """Force-start the CURRENT job: clears pause/stop flags and bypasses
        offline parking for this run. Queues no new job. Returns False when
        there is no live or dormant job to act on."""
        with self._db_lock:
            jobs = getattr(self, "local_queue_jobs", [])
            real_jobs = [j for j in jobs if j.get("id") != "default" or j.get("queue")]
            if not real_jobs and not self.local_queue_active:
                return False
        self._force_online = True
        state.GLOBAL_STOP = False
        if self.local_queue_active:
            # Worker threads are alive (possibly parked/offline or paused);
            # the flags wake them on their next cycle — no new threads needed.
            self.local_queue_paused = False
            self.save_state()
            logger.info("AI-Hints Force Start: current job resumed, offline checks bypassed for this run.")
            return True
        # Dormant queue: resume normally; _force_online covers offline parking.
        logger.info("AI-Hints Force Start: resuming dormant queue with offline checks bypassed.")
        return bool(self.start_local_sequential_queue(card_ids=None))

    def discard_from_queue(self, cid: int):
        """Removes a specific card ID from the queue."""
        with self._db_lock:
             for job in getattr(self, "local_queue_jobs", []):
                  if cid in job.get("queue", []):
                       job["queue"].remove(cid)
                       job["total"] = max(0, job["total"] - 1)
                       self.save_state()
                       return True
                  if cid in job.get("failed_cards", []):
                       job["failed_cards"].remove(cid)
                       self.save_state()
                       return True
        return False

    @staticmethod
    def _missing_hint_cids_on_main(cid_list):
        """Return the subset of cid_list whose cards still lack AI hints.

        Runs the collection access on Anki's main thread (the collection is
        not thread-safe) and blocks the calling worker until the result is
        back. Falls back to reporting everything as missing if the main loop
        is unreachable, which conservatively triggers another pass.

        Only the on-disk note is consulted here -- never the in-memory
        pre-generation cache or the hint-block cache.  Those caches can be
        populated by an in-flight generation that never committed its write
        to the note, and trusting them made a single-card job report
        "All 1 cards successfully have hints now." with nothing actually
        written.  A card is "done" only when its note positively carries
        hints or options; anything unresolvable is treated as missing so it
        gets retried (or surfaced as an error) instead of being silently
        dropped.
        """
        import threading as _threading
        result = {}
        evt = _threading.Event()

        def _task():
            try:
                from .reviewer_hooks import _get_card_from_collection
                _parser = CardParser()
                missing = []
                for cid in cid_list:
                    card = _get_card_from_collection(cid)
                    if card is None:
                        # Unresolvable card: cannot confirm it has hints, so
                        # treat it as missing rather than silently "done".
                        missing.append(cid)
                        continue
                    try:
                        note = card.note()
                    except Exception:
                        missing.append(cid)
                        continue
                    # Consult the NOTE directly, bypassing the in-memory caches.
                    try:
                        block = _parser.find_hints_block(note, card)
                    except Exception:
                        block = None
                    has_hints = False
                    if block:
                        try:
                            import html
                            from .card_parser import _iter_hint_blocks
                            inner_payload = None
                            for _bm in _iter_hint_blocks(block):
                                inner_payload = _bm.group(1)
                                break
                            if inner_payload is not None:
                                parsed = _parser._parse_json_payload(html.unescape(inner_payload or ""))
                                if isinstance(parsed, dict):
                                    # Keyed payload (c1, c2, ...): check the
                                    # active cloze's entry; otherwise the flat
                                    # payload itself.
                                    card_ord = getattr(card, "ord", None)
                                    card_key = f"c{card_ord + 1}" if card_ord is not None else None
                                    data = parsed.get(card_key, parsed) if (card_key and card_key in parsed) else parsed
                                    if isinstance(data, dict) and (data.get("hints") or data.get("options")):
                                        has_hints = True
                                    elif (parsed.get("hints") or parsed.get("options")):
                                        has_hints = True
                        except Exception:
                            # Could not parse -> cannot confirm hints -> missing.
                            has_hints = False
                    # A skipped card is a legitimate "done" state (the user
                    # opted out), but only when we can positively confirm the
                    # skip marker on the note.  Otherwise treat as missing.
                    is_skipped = False
                    try:
                        is_skipped = bool(_parser.is_card_skipped(note, card))
                    except Exception:
                        is_skipped = False
                    if has_hints or is_skipped:
                        continue
                    missing.append(cid)
                result["value"] = missing
            except Exception as e:
                logger.error(f"AI-Hints: hint verification failed: {e}")
                result["value"] = list(cid_list)
            finally:
                evt.set()

        try:
            mw.taskman.run_on_main(_task)
        except Exception as e:
            logger.error(f"AI-Hints: could not schedule hint verification on main: {e}")
            return list(cid_list)
        evt.wait(timeout=120)
        return result.get("value", list(cid_list))

    @staticmethod
    def _missing_hint_cids_on_main_end():
        return None

    def _run_local_queue(self, config: Dict, provider_override: str, target_job_id: str = None):
        """Core iterative engine thread that drives the sequential queue, processing multiple jobs."""
        if not hasattr(self, "_db_lock"):
             self._db_lock = threading.RLock()
             
        while self.local_queue_active:
            with self._db_lock:
                if not getattr(self, "local_queue_jobs", []):
                    break
                # Fetch the active job
                if target_job_id:
                    job = None
                    for j in self.local_queue_jobs:
                        if j.get("id") == target_job_id:
                            job = j
                            break
                    if job is None:
                        break
                else:
                    # Never drive a job that a dedicated parallel thread owns.
                    dedicated = set(getattr(self, "_job_threads", {}) or {})
                    job = next((j for j in self.local_queue_jobs
                                if j.get("id") not in dedicated), None)
                    if job is None:
                        break
                current_job_id = job.get("id", "default")
                
            logger.info(
                f"STARTING local sequential queue job {current_job_id} for "
                f"{len(job.get('queue', []))} cards."
            )
            self._thread_local.job = job
            if isinstance(job, dict):
                job["card_attempts"] = {}
            # Clear only this job's worker statuses; parallel jobs keep theirs.
            self._clear_job_statuses(current_job_id)

            # Use job-specific config/provider when available (parallel jobs)
            job_config = (job.get("config") if job else None) or self.saved_config or {}
            if not isinstance(job_config, dict):
                job_config = {}
            else:
                job_config = dict(job_config)
            job_provider = (job.get("provider") if job else None) or self.saved_provider
            client = AIClient(job_config)
            parser = CardParser()
            original_request = list(self.local_queue)

            while self.local_queue_active:
                # Double check that we are still on the same job
                with self._db_lock:
                    if not self.local_queue_jobs:
                        break
                    if target_job_id:
                        if not any(j.get("id") == current_job_id for j in self.local_queue_jobs):
                            break
                    else:
                        if self.local_queue_jobs[0].get("id") != current_job_id:
                            break
                        
                use_multithread = job_config.get("multithread_providers", True)
                if use_multithread and (not job_provider or job_provider == "Standard Config (Follows Fallback Matrix)"):
                    primary = job_config.get("ai_provider", "openai")
                    # Preserve the queued job's snapshot. Only revive an old or
                    # incomplete snapshot from live config if provider metadata
                    # is missing; a wholly fresh settings change must not silently
                    # alter the providers assigned to an already queued job.
                    provider_fields = (
                        "ai_provider", "api_keys", "provider_priority",
                        "disabled_providers", "models", "model_fallbacks",
                        "custom_providers", "provider_overrides", "local_providers",
                        "local_endpoint",
                    )
                    api_keys = job_config.get("api_keys")
                    missing_provider_config = (
                        "provider_priority" not in job_config
                        or "disabled_providers" not in job_config
                        or not isinstance(api_keys, dict)
                        or not api_keys
                        or not job_config.get("provider_priority")
                        or not api_keys.get(primary)
                    )
                    if missing_provider_config:
                        try:
                            from .config_io import read_meta_config
                            live_config = read_meta_config()
                            if isinstance(live_config, dict):
                                for key in provider_fields:
                                    if key not in job_config or (
                                        key == "api_keys" and not job_config.get(key)
                                    ):
                                        if key in live_config:
                                            job_config[key] = live_config[key]
                            client = AIClient(job_config)
                            primary = job_config.get("ai_provider", primary)
                        except Exception as e:
                            logger.debug(
                                f"AI-Hints: Could not refresh provider config for batch job: {e}"
                            )
                    providers = client._candidate_providers(primary)
                    if providers and target_job_id:
                        # Dedicated parallel job: start on providers that are
                        # idle right now instead of duplicating ones still
                        # Processing in another job (e.g. "Waiting for peers"
                        # workers take this job's cards immediately). Busy
                        # providers join on this job's next verification pass.
                        busy_elsewhere = {
                            self._status_provider(_k, _info)
                            for _k, _info in list(self.active_threads_status.items())
                            if self._status_job_id(_k, _info) not in (None, current_job_id)
                            and _info.get("status") == "Processing"
                        }
                        idle_providers = [p for p in providers if p not in busy_elsewhere]
                        if idle_providers and len(idle_providers) != len(providers):
                            logger.info(
                                f"AI-Hints Batch: parallel job {current_job_id} starting on idle "
                                f"providers {idle_providers} (busy in other jobs: "
                                f"{sorted(set(providers) & busy_elsewhere)})."
                            )
                            providers = idle_providers
                    if not providers:
                        priority = job_config.get("provider_priority", [])
                        disabled = job_config.get("disabled_providers") or []
                        enabled_priority = [p for p in priority if p not in disabled]
                        logger.error(
                            "No configured providers are ready for multithreading "
                            f"(primary={primary!r}, enabled_priority={enabled_priority!r})."
                        )
                        self.local_queue_active = False
                        self.save_state()
                        return
                else:
                     target_prov = job_provider or job_config.get("ai_provider", "openai")
                     providers = [target_prov]
                     
                self.active_providers = providers
                # Parallel job threads need their own provider list when a
                # card fails; the manager-wide attribute belongs to whichever
                # thread wrote it last.
                self._thread_local.providers = providers
                if isinstance(job, dict):
                    job["_providers"] = list(providers)
                logger.info(f"Local Queue Pass #{self.local_queue_pass}: Running with {len(job.get('queue', []))} cards using providers: {providers}")

                # Reset this job's abort flag before (re)starting worker
                # threads so a stale signal from a previous pass can't
                # immediately cancel this one. Parallel jobs each own theirs.
                _job_abort = threading.Event()
                if isinstance(job, dict):
                    job["_abort_event"] = _job_abort
                self._abort_threads = _job_abort
                
                threads = []
                for prov in providers:
                     t = threading.Thread(
                          target=self._run_local_queue_thread,
                          args=(prov, parser, job_config, job),
                          daemon=True
                     )
                     threads.append(t)
                     t.start()
                     
                # Watchdog: don't let a single hung provider thread hold the whole
                # pass hostage. Once every card has been dispatched (queue empty)
                # and only one thread remains, give it a grace period measured from
                # the moment it became the lone survivor (not from pass start — a
                # fixed start-anchored deadline lapses during any normal run and
                # turns benign "Waiting for peers" threads into false "hung" hits,
                # and can abort a legitimately slow last request before it lands).
                # After that grace the pass is released; the leftover daemon thread
                # still lands its result (it exits on its own once the HTTP call
                # times out), and the Verification Pass below re-queues any card it
                # hadn't finished.
                drained_since = None
                while True:
                    alive = [t for t in threads if t.is_alive()]
                    if not alive:
                        break
                    with self._db_lock:
                        _job_alive = any(
                            j.get("id") == current_job_id
                            for j in list(getattr(self, "local_queue_jobs", []) or [])
                        )
                    if not _job_alive:
                        # Job discarded/stopped mid-pass: release the driver
                        # now instead of waiting out the drain grace. (Any
                        # mid-request worker still finishes its HTTP call on
                        # its own; the settle step below also exits early.)
                        logger.info(f"Local Queue watchdog: job {current_job_id} discarded; releasing pass.")
                        break
                    if self._abort_event(job).is_set():
                        break
                    with self._db_lock:
                        queue_empty = not self.local_queue
                    if queue_empty and len(alive) == 1:
                        now = time.time()
                        if drained_since is None:
                            drained_since = now
                        elif now - drained_since >= 45:
                            # Distinguish a genuinely busy request from an idle
                            # waiter so a normal "waiting for peers" thread isn't
                            # mislabeled as hung (such threads self-exit within ~2s).
                            with self._db_lock:
                                hung_state = any(
                                    info.get("cid") is not None
                                    and info.get("status") == "Processing"
                                    for _k, info in dict(self.active_threads_status).items()
                                    if self._status_job_id(_k, info) in (None, current_job_id)
                                )
                            detail = (
                                f"still busy with an empty queue"
                                if hung_state else
                                f"lingered idle with an empty queue"
                            )
                            logger.warning(
                                f"Local Queue watchdog: releasing pass; lone thread "
                                f"{alive[0].name} {detail}."
                            )
                            if not hung_state:
                                # Only abort idle waiters. A thread with a real
                                # in-flight request must be allowed to finish;
                                # the settle window below gives it time.
                                self._abort_event(job).set()
                            break
                    else:
                        drained_since = None
                    time.sleep(1)
                
                for t in threads:
                     t.join(timeout=1)

                # A released mid-request thread cannot be interrupted mid-HTTP; it
                # only stops at the next loop-top abort check after its request
                # resolves. Wait a bounded window for those to land so verification
                # sees the final state (no duplicate generation, no phantom errors).
                # In the normal path all threads have already exited, so this is
                # almost always a no-op.
                settle_timeout = self._max_batch_timeout(job_config) + 20
                self._await_workers_settled(threads, settle_timeout, job_id=current_job_id)
                
                # --- Verification Pass Logic ---
                if not self.local_queue_active:
                    break
                with self._db_lock:
                    if not self.local_queue_jobs:
                        break
                    if target_job_id:
                        if not any(j.get("id") == current_job_id for j in self.local_queue_jobs):
                            break
                    else:
                        if self.local_queue_jobs[0].get("id") != current_job_id:
                            break

                # Check if any cards from the original request are still missing hints
                # (collection access is marshalled to the main thread).
                missing_cids = self._missing_hint_cids_on_main(original_request)

                # Don't requeue cards whose request is STILL in flight on a released
                # worker thread. Such a thread cannot be interrupted and will apply
                # its result when the HTTP call resolves (or requeue the card itself
                # on failure). Requeuing now would trigger a duplicate (and billed)
                # generation of the same card.
                with self._db_lock:
                    in_flight_cids = {
                        info.get("cid")
                        for _k, info in dict(self.active_threads_status).items()
                        if self._status_job_id(_k, info) in (None, current_job_id)
                        and info.get("cid") is not None
                        and info.get("status") == "Processing"
                    }
                if in_flight_cids:
                    in_flight_missing = [c for c in missing_cids if c in in_flight_cids]
                    if in_flight_missing:
                        logger.info(
                            f"Verification Pass: {len(in_flight_missing)} card(s) still "
                            f"in flight on a worker thread; not requeueing (they will "
                            f"land on their own or be requeued on failure)."
                        )
                        missing_cids = [c for c in missing_cids if c not in in_flight_cids]

                if not missing_cids:
                    logger.info(f"Verification Pass: All {len(original_request)} cards successfully have hints now.")
                    break
                
                with self._db_lock:
                    self.local_queue = list(missing_cids)
                    self.local_queue_pass += 1
                    self._attempts_map(job).clear() # Reset attempts for new pass
                    self.save_state()
                
                logger.info(f"Verification Pass: {len(missing_cids)} cards still missing hints. Starting Pass #{self.local_queue_pass} in 3 seconds...")
                time.sleep(3) # Small cooldown between passes
                
                if self.local_queue_pass > 10:
                    logger.warning(f"Batch Sequential Queue reached maximum pass limit (10).")
                    break

            # Check if this job finished or was aborted/skipped.
            # Release _db_lock BEFORE calling _missing_hint_cids_on_main() so we
            # cannot ABBA-deadlock with the main thread acquiring _db_lock.
            with self._db_lock:
                job_still_present = any(j.get("id") == current_job_id for j in self.local_queue_jobs)
                finished_job_cfg = dict(
                    next((j.get("config") or {} for j in self.local_queue_jobs if j.get("id") == current_job_id), {})
                )
                finished_job_total = self.local_queue_total if job_still_present else 0

            if job_still_present:
                final_missing = self._missing_hint_cids_on_main(original_request)
                if final_missing is None:
                    final_missing = []

                with self._db_lock:
                    still_present_now = any(j.get("id") == current_job_id for j in self.local_queue_jobs)
                    if still_present_now:
                        self.last_run_stats = {
                            "total": finished_job_total,
                            "errors": len(final_missing),
                            "failed_cards": list(final_missing),
                            "time": time.time()
                        }
                        for i, j in enumerate(self.local_queue_jobs):
                            if j.get("id") == current_job_id:
                                self.local_queue_jobs.pop(i)
                                break
                        self.save_state()

                if still_present_now:
                    if len(final_missing) == 0:
                        logger.info(f"FINISHED local sequential queue job {current_job_id}. Successfully processed all {finished_job_total} cards.")
                        mw.taskman.run_on_main(lambda cid_count=finished_job_total: tooltip(f"✨ Batch Sequential Queue Finished! {cid_count} cards processed."))
                    else:
                        logger.info(f"FINISHED local sequential queue job {current_job_id}. Processed {finished_job_total - len(final_missing)} cards. {len(final_missing)} cards failed.")
                        mw.taskman.run_on_main(lambda m=len(final_missing): tooltip(f"✨ Batch Finished. {m} cards failed all retry attempts."))
                else:
                    logger.info(f"Job {current_job_id} was removed/discarded from queue during finalization.")
            else:
                logger.info(f"Job {current_job_id} was removed/discarded from queue.")

            # If there are more jobs, loop again
            if self.local_queue_active and getattr(self, "local_queue_jobs", []):
                logger.info("Transitioning to the next queued job...")
                time.sleep(1)
            else:
                break

        # For parallel (single-job) threads, don't deactivate the global
        # queue if other job threads are still running.
        if getattr(self, "_thread_local", None) and getattr(self._thread_local, "job", None):
            job_id = self._thread_local.job.get("id")
            self._job_threads.pop(job_id, None)
            with self._db_lock:
                still_active = bool(self._job_threads) or bool(self.local_queue_jobs)
            if not still_active:
                self.local_queue_active = False
                self._force_online = False
                self.active_threads_status = {}
                self.save_state()
                self._stop_sleep_inhibitor()
                try:
                    cfg = locals().get("finished_job_cfg") or get_cached_config(os.path.basename(ADDON_PATH)) or {}
                    if cfg.get("batch_sync_after", True):
                        import aqt as _aqt
                        _mw = _aqt.mw
                        def _do_sync():
                            if not _mw or not _mw.col or not getattr(_mw, "pm", None):
                                return
                            auth = _mw.pm.sync_auth()
                            if not auth:
                                return
                            def _on_sync_done(fut):
                                try:
                                    if not _mw or not _mw.col or not getattr(_mw, "pm", None):
                                        return
                                    out = fut.result()
                                    _mw.col._load_scheduler()
                                    _mw.pm.set_host_number(out.host_number)
                                    if out.new_endpoint:
                                        _mw.pm.set_current_sync_url(out.new_endpoint)
                                except Exception as e:
                                    logger.debug(f"Post-batch sync error: {e}")
                            _mw.taskman.run_in_background(
                                lambda: _mw.col.sync_collection(auth, _mw.pm.media_syncing_enabled()),
                                _on_sync_done
                            )
                        if _mw and getattr(_mw, "taskman", None):
                            _mw.taskman.run_on_main(_do_sync)
                except Exception as e:
                    logger.debug(f"Post-batch sync failed: {e}")
            return

        # A parallel thread may still be driving its own job; deactivating
        # the shared flag here would abort it at its next loop check.
        if getattr(self, "_job_threads", None):
            logger.info("Parallel job thread(s) still running; keeping the queue active.")
            return

        self.local_queue_active = False
        self._force_online = False
        self.active_threads_status = {}
        self.save_state()
        self._stop_sleep_inhibitor()
        try:
            cfg = locals().get("finished_job_cfg") or get_cached_config(os.path.basename(ADDON_PATH)) or {}
            if cfg.get("batch_sync_after", True):
                import aqt as _aqt
                _mw = _aqt.mw
                def _do_sync():
                    if not _mw or not _mw.col or not getattr(_mw, "pm", None):
                        return
                    auth = _mw.pm.sync_auth()
                    if not auth:
                        return
                    def _on_sync_done(fut):
                        try:
                            if not _mw or not _mw.col or not getattr(_mw, "pm", None):
                                return
                            out = fut.result()
                            _mw.col._load_scheduler()
                            _mw.pm.set_host_number(out.host_number)
                            if out.new_endpoint:
                                _mw.pm.set_current_sync_url(out.new_endpoint)
                        except Exception as e:
                            logger.debug(f"Post-batch sync error: {e}")
                    _mw.taskman.run_in_background(
                        lambda: _mw.col.sync_collection(auth, _mw.pm.media_syncing_enabled()),
                        _on_sync_done
                    )
                if _mw and getattr(_mw, "taskman", None):
                    _mw.taskman.run_on_main(_do_sync)
        except Exception as e:
            logger.debug(f"Post-batch sync failed: {e}")

    def _start_sleep_inhibitor(self):
        if self._sleep_inhibitor_active:
            return
        self._sleep_inhibitor_active = True
        threading.Thread(target=self._sleep_inhibitor_loop, daemon=True, name="ai-hints-sleep-inhibitor").start()

    def _sleep_inhibitor_loop(self):
        import platform
        system = platform.system()
        if system == "Windows":
            try:
                import ctypes
                ES_CONTINUOUS = 0x80000000
                ES_SYSTEM_REQUIRED = 0x00000001
                ES_DISPLAY_REQUIRED = 0x00000002
                while self._sleep_inhibitor_active and self.local_queue_active:
                    ctypes.windll.kernel32.SetThreadExecutionState(
                        ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                    )
                    time.sleep(30)
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
            except Exception as e:
                logger.debug(f"Sleep inhibitor (Windows) failed: {e}")
        elif system == "Darwin":
            try:
                import subprocess
                self._sleep_inhibitor_proc = subprocess.Popen(
                    ["caffeinate", "-dimsu"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                while self._sleep_inhibitor_active and self.local_queue_active:
                    time.sleep(5)
                if self._sleep_inhibitor_proc:
                    self._sleep_inhibitor_proc.terminate()
                    self._sleep_inhibitor_proc = None
            except Exception as e:
                logger.debug(f"Sleep inhibitor (macOS) failed: {e}")
        else:
            try:
                import subprocess
                self._sleep_inhibitor_proc = subprocess.Popen(
                    ["systemd-inhibit", "--what=sleep", "--who=AI-Hints", "--why=Batch generation",
                     "sleep", "infinity"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                while self._sleep_inhibitor_active and self.local_queue_active:
                    time.sleep(5)
                if self._sleep_inhibitor_proc:
                    self._sleep_inhibitor_proc.terminate()
                    self._sleep_inhibitor_proc = None
            except Exception as e:
                logger.debug(f"Sleep inhibitor (Linux) failed: {e}")

    def _stop_sleep_inhibitor(self):
        self._sleep_inhibitor_active = False
        if self._sleep_inhibitor_proc:
            try:
                self._sleep_inhibitor_proc.terminate()
            except Exception:
                pass
            self._sleep_inhibitor_proc = None

    def _handle_card_failure(self, cid: int, provider: str):
        if _is_model_test_context():
            return
        failed_provs = self._attempts_map().setdefault(cid, [])
        if provider not in failed_provs:
            failed_provs.append(provider)

        _job = getattr(self._thread_local, "job", None)
        providers = (
            getattr(self._thread_local, "providers", None)
            or (_job.get("_providers") if isinstance(_job, dict) else None)
            or self.active_providers
        )
        all_failed = all(p in failed_provs for p in providers)
        with self._db_lock:
            if all_failed:
                logger.warning(f"Card {cid} failed on all active providers {providers}. Counting as error.")
                self.local_queue_errors += 1
                if not hasattr(self, "local_queue_failed_cards"):
                    self.local_queue_failed_cards = []
                if cid not in self.local_queue_failed_cards:
                    self.local_queue_failed_cards.append(cid)
                self._save_state_throttled()
            else:
                logger.info(f"Card {cid} failed on {provider}. Requeuing for other providers to try.")
                self.local_queue.insert(0, cid)
                self._save_state_throttled()

    @staticmethod
    def _max_batch_timeout(config):
        """Largest effective request timeout, including per-model overrides."""
        try:
            best = int(config.get("batch_request_timeout", 120))
        except (TypeError, ValueError):
            best = 120
        for key in ("model_timeouts", "provider_timeouts"):
            group = config.get(key) or {}
            if not isinstance(group, dict):
                continue
            for value in group.values():
                values = value.values() if isinstance(value, dict) else [value]
                for raw in values:
                    try:
                        best = max(best, int(raw or 0))
                    except (TypeError, ValueError):
                        continue
        return best

    def _await_workers_settled(self, threads, wait: float, job_id=None):
        """Block up to `wait` seconds for the given worker threads to exit.

        Worker threads cannot be interrupted mid-HTTP by the watchdog — the abort
        flag is only checked at the top of each loop, so a released mid-request
        thread keeps running until its request resolves. Waiting a bounded window
        here lets in-flight results land (and be applied) before the Verification
        Pass runs, avoiding duplicate generation and phantom error counts. A truly
        hung request is bounded by the batch read timeout, and the pass force-
        proceeds after this cap regardless.
        """
        deadline = time.monotonic() + max(wait, 0)
        while time.monotonic() < deadline:
            if not any(t.is_alive() for t in threads):
                return
            if job_id is not None and not any(
                    j.get("id") == job_id
                    for j in list(getattr(self, "local_queue_jobs", []) or [])):
                # Job discarded/stopped mid-settle: don't hold the driver
                # for the full settle window (its workers exit on their own
                # after the in-flight request resolves).
                logger.info(f"Local Queue watchdog: job {job_id} discarded during settle; releasing driver.")
                return
            time.sleep(1)
        lingering = [t.name for t in threads if t.is_alive()]
        if lingering:
            logger.warning(
                f"Local Queue watchdog: {len(lingering)} worker thread(s) did not "
                f"settle within {int(wait)}s: {lingering}. Proceeding with the "
                f"Verification Pass; any still-running requests will be requeued if "
                f"their cards remain without hints."
            )

    def _cooldown_stall_cap(self) -> float:
        """How long a lone provider may wait on an all-blacklisted model set before
        ceding to the Verification Pass. Long enough to let a normal short cooldown
        expire, short enough that a genuinely dead key can't pin the pass open."""
        return float(self.saved_config.get("batch_request_timeout", 120)) + 60.0

    def _has_recent_peer_success(self, provider: str, now: Optional[float] = None) -> bool:
        now = time.monotonic() if now is None else now
        with self._db_lock:
            return any(
                timestamp > now - 60
                for peer, timestamp in self._provider_last_success.items()
                if peer != provider
            )

    def _run_local_queue_thread(self, provider: str, parser: CardParser, config: Dict, job: Dict = None):
        from .reviewer_hooks import _get_card_from_collection

        # Each worker thread gets its OWN AIClient instance. AIClient mutates
        # per-request state (_request_provider/_request_model) on the instance,
        # so sharing one client across threads corrupts timeout resolution.
        # is_batch selects batch_request_timeout (default 120s) instead of the
        # shorter foreground request_timeout — nobody watches a spinner here.
        client = AIClient(config or {}, is_batch=True)

        if job is not None:
            self._thread_local.job = job
        _job_id_for_status = (job.get("id") if isinstance(job, dict) else None) or "default"
        _status_key = f"{_job_id_for_status}\x00{provider}"

        try:
             models = client._provider_models(provider)
             current_model = models[0] if models else "Unknown"
        except Exception:
             current_model = "Unknown"

        logger.info(f"AI-Hints Thread for {provider} started.")
        self.active_threads_status[_status_key] = {
            "model": current_model,
            "cid": None,
            "status": "Starting"
        }

        # Tracks how long this provider has been stuck with every model on
        # cooldown while no peer is serving the queue (used to cap the stall).
        stall_started = None

        while self.local_queue_active:
            if self._abort_event(job).is_set():
                logger.info(f"AI-Hints Thread for {provider} aborting due to watchdog signal.")
                break
            if isinstance(job, dict) and job.get("id") and job.get("id") != "default":
                if not any(j.get("id") == job.get("id") for j in list(getattr(self, "local_queue_jobs", []) or [])):
                    logger.info(f"AI-Hints Thread for {provider} exiting: job {job.get('id')} was discarded.")
                    break
            if self.local_queue_paused:
                 self.active_threads_status[_status_key] = {
                     "model": current_model,
                     "cid": None,
                     "status": "⏸️ Paused"
                 }
                 time.sleep(1)
                 continue

            # Check if this provider has any available models (not blacklisted)
            try:
                available_models = client._provider_models(provider)
            except Exception:
                available_models = []

            if not client.is_network_available() and not getattr(self, "_force_online", False):
                # A peer merely "Processing" is NOT proof of connectivity —
                # during a real outage every peer sits in a slow request that
                # eventually times out. Only a RECENT SUCCESSFUL completion
                # justifies ignoring the offline verdict.
                peers_serving = self._has_recent_peer_success(provider)
                if peers_serving:
                    logger.info(
                        f"AI-Hints Thread for {provider}: ignoring offline verdict "
                        f"(a peer completed a request recently)."
                    )
                else:
                    self.active_threads_status[_status_key] = {
                        "model": current_model,
                        "cid": None,
                        "status": "🌐 Offline"
                    }
                    time.sleep(30)
                    continue
            
            if not available_models:
                 with self._db_lock:
                     queue_empty = not self.local_queue
                     peers_serving = any(
                         info.get("cid") is not None and info.get("status") == "Processing"
                         for pp, info in self.active_threads_status.items()
                         if self._status_provider(pp, info) != provider
                         and self._status_job_id(pp, info) in (None, _job_id_for_status)
                     )
                 if queue_empty:
                     break
                 if peers_serving:
                     # Every model for this provider is blacklisted/on cooldown and
                     # another worker is actively serving the queue, so this thread
                     # is redundant. It gets a fresh chance next pass (threads are
                     # always re-created per pass), so exiting just shrinks the idle
                     # fleet instead of spinning on the blacklist.
                     logger.info(
                         f"AI-Hints Thread for {provider} exiting: all models on "
                         f"cooldown while a peer is serving the queue."
                     )
                     break
                 self.active_threads_status[_status_key] = {
                     "model": current_model,
                     "cid": None,
                     "status": "⏳ Rate Limited / Cooldown"
                 }
                 # Every model is on cooldown and no peer is currently serving, so
                 # we are the only hope left for the queue. Wait for a cooldown to
                 # expire, but cap the stall so a hard-dead key set can't pin the
                 # pass open indefinitely — the Verification Pass requeues instead.
                 if stall_started is None:
                     stall_started = time.monotonic()
                 elif time.monotonic() - stall_started >= self._cooldown_stall_cap():
                     logger.warning(
                         f"AI-Hints Thread for {provider} giving up after "
                         f"cooldown stall; the Verification Pass will requeue."
                     )
                     break
                 # Sleep and check again later, do not pop a card!
                 # (5s idle poll: the models cache absorbs recompute cost.)
                 time.sleep(5)
                 continue

            cid = None
            should_break = False
            should_sleep = False
            with self._db_lock:
                if not self.local_queue:
                    any_processing = False
                    for prov, status_info in self.active_threads_status.items():
                        if self._status_provider(prov, status_info) != provider and self._status_job_id(prov, status_info) in (None, _job_id_for_status) and status_info.get("cid") is not None:
                            any_processing = True
                            break
                    if not any_processing:
                        should_break = True
                    else:
                        should_sleep = True
                else:
                    # Find first card that this provider hasn't failed yet
                    found_idx = -1
                    for idx, candidate_cid in enumerate(self.local_queue):
                        failed_provs = self._attempts_map(job).get(candidate_cid, [])
                        if provider not in failed_provs:
                            found_idx = idx
                            break
                    
                    if found_idx != -1:
                        cid = self.local_queue.pop(found_idx)
                        self._save_state_throttled()
                        stall_started = None
                    else:
                        # All remaining cards in the queue have been tried and failed by this provider.
                        # Sleep and try again later
                        should_sleep = True

            if should_break:
                break

            if should_sleep:
                self.active_threads_status[_status_key] = {
                    "model": current_model,
                    "cid": None,
                    "status": "⏳ Waiting for peers"
                }
                time.sleep(5)
                continue

            if not cid:
                break

            self.active_threads_status[_status_key] = {
                "model": current_model,
                "cid": cid,
                "status": "Processing",
                "since": time.monotonic()
            }

            try:
                # Retrieve the card payload strictly on Anki's main thread to prevent thread-safety/segfault issues
                payload = {"front": None, "back": None, "exists": False, "error": None}
                evt = threading.Event()

                def _fetch():
                    try:
                        card = _get_card_from_collection(cid)
                        if card:
                            note = card.note()
                            front, back = parser.get_note_content(note, card)
                            payload["front"] = front
                            payload["back"] = back
                            payload["exists"] = True
                        else:
                            payload["exists"] = False
                    except Exception as e:
                        payload["error"] = str(e)
                    finally:
                        evt.set()

                try:
                    mw.taskman.run_on_main(_fetch)
                except Exception as e:
                    payload["error"] = f"Main-thread dispatch failed: {e}"
                    evt.set()
                if not evt.wait(timeout=60):
                    payload["error"] = "Timed out waiting for main thread to fetch card content"

                if payload["error"]:
                    logger.error(f"Error fetching card {cid} content: {payload['error']}")
                    with self._db_lock:
                        self.local_queue_errors += 1
                        if not hasattr(self, "local_queue_failed_cards"):
                            self.local_queue_failed_cards = []
                        if cid not in self.local_queue_failed_cards:
                            self.local_queue_failed_cards.append(cid)
                    continue

                if not payload["exists"]:
                    continue

                if not payload["front"] and not payload["back"]:
                    logger.info(f"AI-Hints: Card {cid} has empty content (e.g. empty fields or missing Cloze deletion). Skipping card and marking as skipped in DB.")
                    resp_data = {"hints": [], "options": [], "_skipped": True, "_generation_type": "batch"}
                    def _apply_skipped_on_main(cid_val, data_dict):
                        try:
                            card = _get_card_from_collection(cid_val)
                            if not card:
                                return
                            note = card.note()
                            config_current = get_cached_config(os.path.basename(ADDON_PATH)) or {}
                            toggles = {
                                "show_hints_button": config_current.get("show_hints_button", True),
                                "show_options_button": config_current.get("show_options_button", True)
                            }
                            if parser.update_note_with_hints(note, data_dict, toggles, card, skip_if_exists=True):
                                mw.col.update_note(note)
                        except Exception as ex:
                            logger.error(f"Error applying skipped results for card {cid_val} on main: {ex}")

                    mw.taskman.run_on_main(lambda c=cid, d=resp_data: _apply_skipped_on_main(c, d))
                    time.sleep(1.5)
                    continue


                front_txt = payload["front"]
                back_txt = payload["back"]

                resp_data = client.generate_options(
                    front_txt, 
                    back_txt, 
                    override_provider=provider, 
                    only_this_provider=True
                )

                if resp_data and (resp_data.get("hints") or resp_data.get("options")):
                    resp_data["_generation_type"] = "batch"
                    with self._db_lock:
                        self._provider_last_success[provider] = time.monotonic()
                    actual_model = resp_data.get("_model")
                    if actual_model:
                        self.active_threads_status[_status_key]["model"] = actual_model
                    
                    def _apply_on_main(cid_val, data_dict):
                        try:
                            card = _get_card_from_collection(cid_val)
                            if not card:
                                return
                            note = card.note()
                            # Fetch current toggles from active config
                            config_current = get_cached_config(os.path.basename(ADDON_PATH)) or {}
                            toggles = {
                                "show_hints_button": config_current.get("show_hints_button", True),
                                "show_options_button": config_current.get("show_options_button", True)
                            }
                            if parser.update_note_with_hints(note, data_dict, toggles, card, skip_if_exists=True):
                                mw.col.update_note(note)
                                if mw.reviewer and mw.reviewer.card and mw.reviewer.card.id == cid_val:
                                    from .reviewer_hooks import refresh_current_card
                                    refresh_current_card()
                        except Exception as ex:
                            logger.error(f"Error applying results for card {cid_val} on main: {ex}")

                    mw.taskman.run_on_main(lambda c=cid, d=resp_data: _apply_on_main(c, d))
                else:
                    self._handle_card_failure(cid, provider)
            except Exception as e:
                logger.error(f"Local Queue thread ({provider}) error on card {cid}: {e}")
                self._handle_card_failure(cid, provider)

            time.sleep(1.5)

        if _status_key in self.active_threads_status:
            try:
                del self.active_threads_status[_status_key]
            except Exception:
                pass
        logger.info(f"AI-Hints Thread for {provider} stopped.")

# Global instance singleton
batch_manager = BatchManager()

def initialize_batch_manager():
    """Call on addon setup to resume outstanding polling or restore the local sequential queue."""
    # The singleton may have loaded state at import time, before the profile
    # (and thus the canonical data-dir path) was known. Reload if the path
    # has since changed so migrated state in the profile bin dir is seen.
    try:
        if batch_manager._state_file_path() != getattr(batch_manager, "_loaded_state_path", None):
            batch_manager.load_state()
    except Exception as e:
        logger.error(f"AI-Hints: Failed to reload batch state on startup: {e}")
    batch_manager.start_timer_if_needed()
    # An interrupted queue (Anki was closed mid-run) is restored in a PAUSED
    # state so the user consciously resumes it — previously this branch said
    # "PAUSED" but immediately resumed unpaused.
    if batch_manager.local_queue and batch_manager.local_queue_active:
        logger.info("AI-Hints: Restored interrupted local sequential queue in a PAUSED state. Click Resume to continue.")
        batch_manager.local_queue_active = False
        batch_manager.local_queue_paused = True
        batch_manager.save_state()
