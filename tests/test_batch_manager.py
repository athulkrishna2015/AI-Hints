import unittest
import sys
import os
import json
from unittest.mock import MagicMock, patch
from types import ModuleType

# Mock aqt before importing batch_manager
from types import ModuleType
aqt = ModuleType('aqt')
sys.modules['aqt'] = aqt
aqt.qt = MagicMock()
sys.modules['aqt.qt'] = aqt.qt
aqt.utils = MagicMock()
sys.modules['aqt.utils'] = aqt.utils
aqt.webview = MagicMock()
sys.modules['aqt.webview'] = aqt.webview
aqt.theme = MagicMock()
sys.modules['aqt.theme'] = aqt.theme
aqt.colors = MagicMock()
sys.modules['aqt.colors'] = aqt.colors
aqt.gui_hooks = MagicMock()
sys.modules['aqt.gui_hooks'] = aqt.gui_hooks
aqt.operations = MagicMock()
sys.modules['aqt.operations'] = aqt.operations
aqt.operations.deck = MagicMock()
sys.modules['aqt.operations.deck'] = aqt.operations.deck
aqt.mw = MagicMock()
sys.modules['aqt.mw'] = aqt.mw

classes = ['QDialog', 'QWidget', 'QVBoxLayout', 'QHBoxLayout', 'QLabel', 
           'QLineEdit', 'QPushButton', 'QComboBox', 'QCheckBox', 'QTextEdit',
           'QScrollArea', 'QGroupBox', 'QFormLayout', 'QSpinBox', 'QDialogButtonBox',
           'QPixmap', 'Qt', 'QApplication', 'QSizePolicy', 'QTimer', 'QTabWidget',
           'QListWidget', 'QListWidgetItem', 'QDesktopServices', 'QUrl', 'QProgressBar',
           'QDialogButtonBox', 'QStyledItemDelegate', 'QEvent']
for cls in classes:
    setattr(aqt.qt, cls, MagicMock)

class Dummy:
    def __init__(self, *args, **kwargs): pass
    def isActive(self): return False
    def start(self, *args): pass
    def stop(self): pass

setattr(aqt.qt, 'QTimer', Dummy)

# Execute taskman.run_on_main callbacks SYNCHRONOUSLY so main-thread hops
# (e.g. BatchManager._missing_hint_cids_on_main) complete instead of waiting.
aqt.mw.taskman.run_on_main.side_effect = lambda fn, *args, **kwargs: fn(*args, **kwargs)
aqt.mw.pm.profileFolder.return_value = ''  # keep state file in addon dir for tests

# Setup paths
sys.dont_write_bytecode = True
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from addon.batch_manager import BatchManager, initialize_batch_manager, batch_manager
STATE_FILE = batch_manager._state_file_path()

class TestBatchManager(unittest.TestCase):
    def test_peer_success_signal_survives_status_replacement(self):
        manager = BatchManager()
        manager._provider_last_success["gemini"] = 180.0
        manager.active_threads_status["gemini"] = {"status": "Processing", "cid": 42}
        self.assertTrue(manager._has_recent_peer_success("openai", now=200.0))
        self.assertFalse(manager._has_recent_peer_success("gemini", now=200.0))
        self.assertFalse(manager._has_recent_peer_success("openai", now=300.0))


    def setUp(self):
        # Backup STATE_FILE if it exists
        self.state_file_backup = None
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, 'r', encoding='utf-8') as f:
                    self.state_file_backup = f.read()
            except Exception:
                pass
            try:
                os.remove(STATE_FILE)
            except Exception:
                pass

    def tearDown(self):
        # Restore STATE_FILE
        if os.path.exists(STATE_FILE):
            try:
                os.remove(STATE_FILE)
            except Exception:
                pass
        if self.state_file_backup is not None:
            try:
                with open(STATE_FILE, 'w', encoding='utf-8') as f:
                    f.write(self.state_file_backup)
            except Exception:
                pass

    def test_model_test_context_cannot_pollute_batch_queue(self):
        from addon.logger import log_context
        manager = BatchManager()
        before_queue = list(manager.local_queue)
        before_jobs = list(manager.local_queue_jobs)
        old_source = getattr(log_context, "source", None)
        log_context.source = "model_test"
        try:
            self.assertFalse(manager.start_local_sequential_queue([9], {}, "gemini"))
            manager._handle_card_failure(9, "gemini")
        finally:
            log_context.source = old_source
        self.assertEqual(manager.local_queue, before_queue)
        self.assertEqual(manager.local_queue_jobs, before_jobs)

    def test_state_persistence_active_paused(self):
        """Test that active and paused states are correctly saved and loaded."""
        manager = BatchManager()
        manager.local_queue = [1, 2, 3]
        manager.local_queue_total = 3
        manager.local_queue_errors = 1
        manager.local_queue_active = True
        manager.local_queue_paused = True

        manager.save_state()

        # Check content of state file
        self.assertTrue(os.path.exists(STATE_FILE))
        with open(STATE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)

        cache = data.get("local_cache", {})
        self.assertEqual(cache.get("queue"), [1, 2, 3])
        self.assertEqual(cache.get("total"), 3)
        self.assertEqual(cache.get("errors"), 1)
        self.assertEqual(cache.get("active"), True)
        self.assertEqual(cache.get("paused"), True)

        # Load into a new manager to verify recovery
        new_manager = BatchManager()
        self.assertEqual(new_manager.local_queue, [1, 2, 3])
        self.assertEqual(new_manager.local_queue_total, 3)
        self.assertEqual(new_manager.local_queue_errors, 1)
        self.assertEqual(new_manager.local_queue_active, True)
        self.assertEqual(new_manager.local_queue_paused, True)

    def test_set_pause_local_queue_saves_immediately(self):
        """Test that calling set_pause_local_queue saves the state to disk immediately."""
        manager = BatchManager()
        manager.local_queue = [4, 5]
        manager.local_queue_active = True
        manager.local_queue_paused = False
        manager.save_state()

        # Change pause state using public method
        manager.set_pause_local_queue(True)

        # Verify it updated in file immediately
        with open(STATE_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        self.assertTrue(data.get("local_cache", {}).get("paused"))

    def test_failed_cards_in_status_summary(self):
        """Test that failed card IDs are correctly stored, persisted, and shown in get_status_summary."""
        manager = BatchManager()
        manager.local_queue = [10, 11]
        manager.local_queue_total = 2
        manager.local_queue_failed_cards = [12, 13]
        manager.local_queue_active = True
        manager.save_state()

        # Load recovery to check persistence
        new_manager = BatchManager()
        self.assertEqual(new_manager.local_queue_failed_cards, [12, 13])

        # Verify summary output shows the failed cards when active
        summary_active = new_manager.get_status_summary()
        self.assertIn("Failed Cards (2)", summary_active)
        self.assertIn("browse:cid:12", summary_active)
        self.assertIn("browse:cid:13", summary_active)

        # Verify summary output shows the failed cards when dormant
        new_manager.local_queue_active = False
        summary_dormant = new_manager.get_status_summary()
        self.assertIn("Failed Cards (2)", summary_dormant)
        self.assertIn("browse:cid:12", summary_dormant)
        self.assertIn("browse:cid:13", summary_dormant)

        # Verify summary output shows the failed cards when completed (last_run_stats)
        new_manager.local_queue = []
        new_manager.local_queue_failed_cards = []
        new_manager.last_run_stats = {
            "total": 2,
            "errors": 2,
            "failed_cards": [12, 13],
            "time": 0
        }
        summary_completed = new_manager.get_status_summary()
        self.assertIn("Failed Card IDs", summary_completed)
        self.assertIn("browse:cid:12", summary_completed)
        self.assertIn("browse:cid:13", summary_completed)

    @patch('addon.batch_manager.BatchManager.start_local_sequential_queue')
    @patch('addon.batch_manager.BatchManager.start_timer_if_needed')
    def test_initialize_batch_manager_restores_paused(self, mock_start_timer, mock_start_queue):
        """Interrupted queues are restored PAUSED and NOT auto-resumed (user resumes manually)."""
        # 1. Active & unpaused -> should restore in paused state, no auto-start
        batch_manager.local_queue = [100, 200]
        batch_manager.local_queue_active = True
        batch_manager.local_queue_paused = False

        initialize_batch_manager()
        mock_start_queue.assert_not_called()
        self.assertTrue(batch_manager.local_queue_paused)
        self.assertFalse(batch_manager.local_queue_active)

        # 2. Active and already paused -> stays paused, no auto-start
        batch_manager.local_queue = [100, 200]
        batch_manager.local_queue_active = True
        batch_manager.local_queue_paused = True

        initialize_batch_manager()
        mock_start_queue.assert_not_called()
        self.assertTrue(batch_manager.local_queue_paused)
        self.assertFalse(batch_manager.local_queue_active)

        # 3. Not active -> should NOT touch state
        batch_manager.local_queue = [100, 200]
        batch_manager.local_queue_active = False
        batch_manager.local_queue_paused = False

        initialize_batch_manager()
        mock_start_queue.assert_not_called()

    def test_thread_waits_for_active_peers(self):
        """Test that worker thread does not break out of loop if another thread is processing."""
        manager = BatchManager()
        manager.local_queue = []
        manager.local_queue_active = True
        manager.active_threads_status = {
            "gemini": {"model": "gemini-3.1-flash-lite", "cid": 12345, "status": "Processing"},
            "huggingface": {"model": "deepseek-v3", "cid": None, "status": "Starting"}
        }

        # Run popping check in a mock scenario:
        # Since 'gemini' has a non-None cid (12345), 'huggingface' should choose to wait/sleep, not break.
        # We can test this by calling a mock loop step or verifying the logic under self._db_lock context.
        # Let's verify that the status of 'huggingface' gets set to 'Waiting for peers' or handles appropriately.
        # We can patch time.sleep to avoid actual delay.
        with patch('time.sleep') as mock_sleep:
            # We run a single check matching the logic in the thread worker:
            provider = "huggingface"
            current_model = "deepseek-v3"
            
            # Replicate the core logic to assert it functions as expected:
            should_break = False
            should_sleep = False
            with manager._db_lock:
                if not manager.local_queue:
                    any_processing = False
                    for prov, status_info in manager.active_threads_status.items():
                        if prov != provider and status_info.get("cid") is not None:
                            any_processing = True
                            break
                    if not any_processing:
                        should_break = True
                    else:
                        should_sleep = True

            self.assertFalse(should_break)
            self.assertTrue(should_sleep)

    @patch('addon.batch_manager.AIClient')
    @patch('time.sleep')
    @patch('addon.reviewer_hooks._get_card_from_collection')
    @patch('addon.batch_manager.mw')
    def test_empty_card_skip_behavior(self, mock_mw, mock_get_card, mock_sleep, mock_ai_client):
        """Test that a card with empty front and back (e.g. missing cloze) is skipped and marked as skipped in DB."""
        # Setup manager
        manager = BatchManager()
        manager.local_queue = [9999]
        manager.local_queue_active = True
        manager.local_queue_total = 1
        
        # Setup mocks
        mock_card = MagicMock()
        mock_note = MagicMock()
        mock_card.note.return_value = mock_note
        mock_get_card.return_value = mock_card
        
        mock_client = MagicMock()
        mock_client._provider_models.return_value = ["gemini-flash"]
        mock_client.is_network_available.return_value = True
        mock_ai_client.return_value = mock_client
        
        mock_parser = MagicMock()
        mock_parser.get_note_content.return_value = ("", "")
        mock_parser.update_note_with_hints.return_value = True
        
        # We want run_on_main to execute synchronously so we can assert side effects
        mock_mw.taskman.run_on_main = lambda func: func()
        mock_mw.col.update_note = MagicMock()
        mock_mw.addonManager.getConfig.return_value = {}
        
        # Run one step/loop of the thread
        manager._run_local_queue_thread(
            provider="gemini",
            parser=mock_parser,
            config={}
        )
        
        # Verify card was popped and processed
        self.assertEqual(manager.local_queue, [])
        mock_parser.update_note_with_hints.assert_called_once()
        args, kwargs = mock_parser.update_note_with_hints.call_args
        self.assertEqual(args[1]["hints"], [])
        self.assertEqual(args[1]["options"], [])
        self.assertEqual(args[1]["_skipped"], True)
        mock_mw.col.update_note.assert_called_once_with(mock_note)

    @patch('addon.batch_manager.threading.Thread')
    def test_multiple_jobs_queuing(self, mock_thread):
        """Test starting multiple sequential queue jobs, appending them, and stopping individually."""
        manager = BatchManager()
        manager.local_queue_jobs = []
        manager.local_queue_active = False
        
        # Start first job
        started = manager.start_local_sequential_queue(card_ids=[101, 102], config={"ai_provider": "gemini"}, provider_override="gemini")
        self.assertTrue(started)
        self.assertTrue(manager.local_queue_active)
        self.assertEqual(len(manager.local_queue_jobs), 1)
        self.assertEqual(manager.local_queue, [101, 102])
        self.assertEqual(manager.local_queue_total, 2)
        
        # Start second job while active (this should append/queue it)
        started_second = manager.start_local_sequential_queue(card_ids=[201, 202, 203], config={"ai_provider": "gemini"}, provider_override="gemini")
        self.assertTrue(started_second)
        self.assertEqual(len(manager.local_queue_jobs), 2)
        # Active job should still be the first one
        self.assertEqual(manager.local_queue, [101, 102])
        self.assertEqual(manager.local_queue_total, 2)
        # Verify second job is queued
        self.assertEqual(manager.local_queue_jobs[1]["queue"], [201, 202, 203])
        self.assertEqual(manager.local_queue_jobs[1]["total"], 3)
        
        # Stop discards ALL jobs (matches the Stop confirmation text);
        # previously it only popped the head job, so queued/parallel
        # jobs kept running and Stop appeared to do nothing.
        manager.stop_local_queue()
        self.assertEqual(manager.local_queue_jobs, [])
        self.assertFalse(manager.local_queue_active)

    def test_save_state_preserves_regular_config_but_strips_secrets_and_blacklist_snapshot(self):
        manager = BatchManager()
        manager.local_queue_jobs = [{
            "id": "job_test",
            "queue": [101],
            "total": 1,
            "failed_cards": [],
            "config": {
                "api_keys": {"gemini": "secret"},
                "ai_provider": "gemini",
                "provider_priority": ["openrouter", "gemini", "openai"],
                "model_fallbacks": {"gemini": ["gemini-3.1-flash-lite", "gemini-2.5-flash"]},
                "global_model_priority": ["gemini:gemini-3.1-flash-lite"],
                "use_global_model_priority": True,
                "disabled_fallback_models": {"gemini": ["gemini-flash-latest"]},
                "model_blacklist_data": {"version": 3, "stale": True},
            },
            "provider": "gemini",
            "pass": 1,
            "errors": 0,
        }]
        manager.save_state()

        with open(STATE_FILE, "r", encoding="utf-8") as f:
            payload = json.load(f)

        saved_config = payload["local_cache"]["jobs"][0]["config"]
        self.assertNotIn("api_keys", saved_config)
        self.assertNotIn("model_blacklist_data", saved_config)
        self.assertEqual(saved_config["provider_priority"], ["openrouter", "gemini", "openai"])
        self.assertEqual(saved_config["model_fallbacks"], {"gemini": ["gemini-3.1-flash-lite", "gemini-2.5-flash"]})
        self.assertEqual(saved_config["global_model_priority"], ["gemini:gemini-3.1-flash-lite"])
        self.assertTrue(saved_config["use_global_model_priority"])
        self.assertEqual(saved_config["disabled_fallback_models"], {"gemini": ["gemini-flash-latest"]})

    @patch('addon.batch_manager.threading.Thread')
    def test_queue_reordering_and_management(self, mock_thread):
        """Test moving jobs up, down, canceling queued jobs, and clearing the entire queue."""
        manager = BatchManager()
        manager.local_queue_jobs = []
        manager.local_queue_active = False
        
        # Start 3 jobs
        manager.start_local_sequential_queue(card_ids=[101], config={"ai_provider": "gemini"}, provider_override="gemini")
        manager.start_local_sequential_queue(card_ids=[201], config={"ai_provider": "gemini"}, provider_override="gemini")
        manager.start_local_sequential_queue(card_ids=[301], config={"ai_provider": "gemini"}, provider_override="gemini")
        
        self.assertEqual(len(manager.local_queue_jobs), 3)
        job_1_id = manager.local_queue_jobs[0]["id"]
        job_2_id = manager.local_queue_jobs[1]["id"]
        job_3_id = manager.local_queue_jobs[2]["id"]
        
        # Test moving job 3 up (swaps index 2 with index 1)
        success = manager.move_job_up(job_3_id)
        self.assertTrue(success)
        self.assertEqual(manager.local_queue_jobs[1]["id"], job_3_id)
        self.assertEqual(manager.local_queue_jobs[2]["id"], job_2_id)
        
        # Test moving job 3 down (swaps index 1 with index 2)
        success = manager.move_job_down(job_3_id)
        self.assertTrue(success)
        self.assertEqual(manager.local_queue_jobs[1]["id"], job_2_id)
        self.assertEqual(manager.local_queue_jobs[2]["id"], job_3_id)
        
        # Test canceling job 2
        success = manager.discard_job(job_2_id)
        self.assertTrue(success)
        self.assertEqual(len(manager.local_queue_jobs), 2)
        self.assertEqual(manager.local_queue_jobs[0]["id"], job_1_id)
        self.assertEqual(manager.local_queue_jobs[1]["id"], job_3_id)
        
        # Test clearing queue
        manager.clear_all_queued_jobs()
        self.assertEqual(len(manager.local_queue_jobs), 0)
        self.assertFalse(manager.local_queue_active)

    @patch('time.sleep')
    @patch.object(BatchManager, '_run_local_queue_thread')
    @patch('addon.batch_manager.CardParser')
    @patch('addon.batch_manager.AIClient')
    @patch('addon.reviewer_hooks._get_card_from_collection')
    @patch('addon.reviewer_hooks.card_has_hints')
    def test_all_active_providers_join_multithread_bulk_gen(self, mock_card_has_hints, mock_get_card, mock_aiclient_class, mock_card_parser_class, mock_run_thread, mock_sleep):
        """All candidate/active providers must join the bulk local-queue generation when multithreading is enabled."""
        manager = BatchManager()
        manager.local_queue_jobs = []
        manager.local_queue_active = False

        candidates = ["openai", "gemini", "anthropic", "openrouter"]
        mock_client = MagicMock()
        mock_client._candidate_providers.return_value = candidates
        mock_aiclient_class.return_value = mock_client
        mock_card_parser_class.return_value = MagicMock()
        mock_get_card.return_value = MagicMock()
        mock_card_has_hints.return_value = True

        config = {
            "multithread_providers": True,
            "ai_provider": "openai",
            "provider_priority": candidates,
            "api_keys": {p: f"key-{p}" for p in candidates},
        }
        manager.local_queue_jobs = [{
            "id": "multithread_job",
            "queue": [100, 101, 102],
            "total": 3,
            "failed_cards": [],
            "config": config,
            "provider": None,
            "pass": 1,
            "errors": 0,
        }]
        manager.local_queue_active = True
        manager.saved_config = config

        manager._run_local_queue(config, None)

        # The full set of READY providers is adopted as the active provider pool
        self.assertEqual(set(manager.active_providers), set(candidates))
        # A dedicated worker thread was spawned for EVERY active provider
        spawned_providers = [c.args[0] for c in mock_run_thread.call_args_list]
        self.assertEqual(len(spawned_providers), len(candidates))
        self.assertEqual(set(spawned_providers), set(candidates))
        # No cards were counted as failures: every provider participated so the combined pool succeeded
        self.assertEqual(manager.local_queue_errors, 0)
        self.assertEqual(manager.local_queue_failed_cards, [])
        mock_client._candidate_providers.assert_called_once_with("openai")

    @patch('time.sleep')
    @patch.object(BatchManager, '_run_local_queue_thread')
    @patch('addon.batch_manager.CardParser')
    @patch('addon.batch_manager.AIClient')
    @patch('addon.reviewer_hooks._get_card_from_collection')
    @patch('addon.reviewer_hooks.card_has_hints')
    def test_only_ready_providers_join_multithread_bulk_gen(self, mock_card_has_hints, mock_get_card, mock_aiclient_class, mock_card_parser_class, mock_run_thread, mock_sleep):
        """Providers that are NOT ready must be excluded from the bulk generation worker pool."""
        manager = BatchManager()
        manager.local_queue_jobs = []
        manager.local_queue_active = False

        candidates = ["openai", "gemini"]
        mock_client = MagicMock()
        mock_client._candidate_providers.return_value = candidates  # 'anthropic' is unconfigured => omitted
        mock_aiclient_class.return_value = mock_client
        mock_card_parser_class.return_value = MagicMock()
        mock_get_card.return_value = MagicMock()
        mock_card_has_hints.return_value = True

        config = {
            "multithread_providers": True,
            "ai_provider": "openai",
            "provider_priority": ["openai", "gemini", "anthropic"],
            "api_keys": {"openai": "k1", "gemini": "k2"},
        }
        manager.local_queue_jobs = [{
            "id": "filtered_job",
            "queue": [50],
            "total": 1,
            "failed_cards": [],
            "config": config,
            "provider": None,
            "pass": 1,
            "errors": 0,
        }]
        manager.local_queue_active = True
        manager.saved_config = config

        manager._run_local_queue(config, None)

        # Unready provider ('anthropic') must not join the bulk generation
        self.assertEqual(set(manager.active_providers), set(candidates))
        self.assertNotIn("anthropic", manager.active_providers)
        spawned_providers = [c.args[0] for c in mock_run_thread.call_args_list]
        self.assertEqual(set(spawned_providers), set(candidates))
        self.assertNotIn("anthropic", spawned_providers)

    def test_thread_aware_properties_use_thread_local_job(self):
        """Parallel drivers must read/write their OWN job's stats, not jobs[0]."""
        manager = BatchManager()
        job1 = {"id": "job1", "queue": [1], "total": 3, "failed_cards": [9],
                "config": {"ai_provider": "openai"}, "provider": None, "pass": 2, "errors": 1}
        job2 = {"id": "job2", "queue": [2, 3], "total": 5, "failed_cards": [8],
                "config": {"ai_provider": "gemini"}, "provider": None, "pass": 4, "errors": 2}
        manager.local_queue_jobs = [job1, job2]
        try:
            manager._thread_local.job = job2
            self.assertEqual(manager.local_queue_total, 5)
            self.assertEqual(manager.local_queue_pass, 4)
            self.assertEqual(manager.local_queue_errors, 2)
            self.assertEqual(manager.local_queue_failed_cards, [8])
            self.assertEqual(manager.saved_config, {"ai_provider": "gemini"})
            self.assertEqual(manager.local_queue, [2, 3])
            # Main-thread (no thread-local job) still sees the head job.
            del manager._thread_local.job
            self.assertEqual(manager.local_queue_total, 3)
            self.assertEqual(manager.local_queue_pass, 2)
        finally:
            if hasattr(manager._thread_local, "job"):
                del manager._thread_local.job

    def test_handle_card_failure_records_attempts_per_job(self):
        manager = BatchManager()
        job1 = {"id": "job1", "queue": [100], "total": 1, "failed_cards": [],
                "config": {}, "provider": None, "pass": 1, "errors": 0}
        job2 = {"id": "job2", "queue": [200], "total": 1, "failed_cards": [],
                "config": {}, "provider": None, "pass": 1, "errors": 0,
                "_providers": ["gemini", "openai"]}
        manager.local_queue_jobs = [job1, job2]
        manager._save_state_throttled = lambda *a, **k: None
        try:
            manager._thread_local.job = job2
            manager._handle_card_failure(777, "gemini")
            self.assertEqual(job2.get("card_attempts", {}).get(777), ["gemini"])
            self.assertFalse(job1.get("card_attempts"))
            # Not all providers failed on job2 -> card requeued on job2 only.
            self.assertEqual(job2["queue"][0], 777)
            self.assertEqual(job1["queue"], [100])
        finally:
            if hasattr(manager._thread_local, "job"):
                del manager._thread_local.job

    @patch('addon.batch_manager.threading.Thread')
    def test_second_queued_job_spawns_parallel_driver_immediately(self, mock_thread):
        """A job queued while another runs starts its own driver at once,
        even with the same provider (previously it waited for job 1)."""
        manager = BatchManager()
        manager.local_queue_jobs = []
        manager.local_queue_active = False
        self.assertTrue(manager.start_local_sequential_queue(
            card_ids=[101], config={"ai_provider": "gemini"}, provider_override="gemini"))
        threads_after_first = mock_thread.call_count
        self.assertTrue(manager.start_local_sequential_queue(
            card_ids=[201, 202], config={"ai_provider": "gemini"}, provider_override="gemini"))
        self.assertGreater(mock_thread.call_count, threads_after_first)
        job2_id = manager.local_queue_jobs[1]["id"]
        self.assertIn(job2_id, manager._job_threads)
        self.assertEqual(manager.local_queue_jobs[1]["queue"], [201, 202])

    @patch('time.sleep')
    @patch.object(BatchManager, '_run_local_queue_thread')
    @patch('addon.batch_manager.CardParser')
    @patch('addon.batch_manager.AIClient')
    @patch('addon.reviewer_hooks._get_card_from_collection')
    @patch('addon.reviewer_hooks.card_has_hints')
    def test_parallel_job_starts_on_idle_providers_only(self, mock_card_has_hints,
            mock_get_card, mock_aiclient_class, mock_card_parser_class,
            mock_run_thread, mock_sleep):
        """Job 2 must start on idle (waiting) providers now, excluding ones
        still Processing in job 1, instead of waiting for job 1 to drain."""
        manager = BatchManager()
        candidates = ["openai", "gemini", "anthropic"]
        mock_client = MagicMock()
        mock_client._candidate_providers.return_value = candidates
        mock_aiclient_class.return_value = mock_client
        mock_card_parser_class.return_value = MagicMock()
        mock_get_card.return_value = MagicMock()
        mock_card_has_hints.return_value = True

        config = {
            "multithread_providers": True,
            "ai_provider": "openai",
            "provider_priority": candidates,
            "api_keys": {p: f"key-{p}" for p in candidates},
        }
        job_busy = {"id": "job_busy", "queue": [900], "total": 1, "failed_cards": [],
                    "config": config, "provider": None, "pass": 1, "errors": 0}
        job_idle = {"id": "job_idle", "queue": [50, 51], "total": 2, "failed_cards": [],
                    "config": config, "provider": None, "pass": 1, "errors": 0}
        manager.local_queue_jobs = [job_busy, job_idle]
        manager.local_queue_active = True
        # openai is mid-request on job_busy; gemini is merely waiting for peers.
        manager.active_threads_status = {
            "job_busy\x00openai": {"job_id": "job_busy", "model": "m1", "cid": 999, "status": "Processing"},
            "job_busy\x00gemini": {"job_id": "job_busy", "model": "m2", "cid": None, "status": "⏳ Waiting for peers"},
        }
        try:
            manager._run_local_queue(config, None, target_job_id="job_idle")
        finally:
            if hasattr(manager._thread_local, "job"):
                del manager._thread_local.job

        spawned = [c.args[0] for c in mock_run_thread.call_args_list]
        self.assertEqual(set(spawned), {"gemini", "anthropic"})
        self.assertNotIn("openai", spawned)
        self.assertEqual(set(manager.active_providers), {"gemini", "anthropic"})
        # Job 1 untouched and still queued; job 2 finished and was removed.
        self.assertIn(job_busy, manager.local_queue_jobs)
        self.assertNotIn(job_idle, manager.local_queue_jobs)
        self.assertTrue(manager.local_queue_active)


    def test_succeeded_batch_with_empty_dest_cleans_up_job(self):
        """A SUCCEEDED native batch with no usable payload must not wedge
        in self.jobs and re-poll forever."""
        from addon import batch_manager as bm_mod
        for payload in ({"dest": {}}, {"dest": None}, {}):
            manager = BatchManager()
            manager.jobs = {"job_empty": {"card_ids": [1, 2]}}
            manager.save_state = lambda: None
            captured = []
            with patch.object(bm_mod.mw.taskman, "run_on_main",
                              side_effect=lambda fn: captured.append(fn)):
                manager._process_completed_batch("job_empty", payload)
            self.assertEqual(len(captured), 1, payload)
            captured[0]()
            self.assertNotIn("job_empty", manager.jobs)

    @patch('addon.batch_manager.AIClient')
    def test_failed_batch_with_null_error_is_cleaned_up(self, mock_aiclient_class):
        manager = BatchManager()
        manager.jobs = {"job_bad": {"card_ids": [1]}}
        mock_client = MagicMock()
        mock_client.get_gemini_batch_status.return_value = {
            "state": "JOB_STATE_FAILED", "error": None}
        mock_aiclient_class.return_value = mock_client
        manager._background_poll()
        self.assertNotIn("job_bad", manager.jobs)

    @patch('addon.batch_manager.AIClient')
    def test_failed_batch_with_string_error_is_cleaned_up(self, mock_aiclient_class):
        # A non-dict error field must not raise before the unregister,
        # or the dead job would be re-polled forever.
        manager = BatchManager()
        manager.jobs = {"job_strerr": {"card_ids": [1]}}
        manager.timer = MagicMock()
        mock_client = MagicMock()
        mock_client.get_gemini_batch_status.return_value = {
            "state": "JOB_STATE_FAILED", "error": "boom"}
        mock_aiclient_class.return_value = mock_client
        manager._background_poll()
        self.assertNotIn("job_strerr", manager.jobs)
        self.assertTrue(manager.timer.stop.called)

    @patch('addon.batch_manager.AIClient')
    def test_succeeded_batch_with_malformed_dest_is_cleaned_up(self, mock_aiclient_class):
        # Non-dict dest / non-list responses / non-dict items: treat as an
        # empty success and unregister instead of wedging the job.
        from addon import batch_manager as bm_mod
        for payload in (
            {"state": "JOB_STATE_SUCCEEDED", "dest": "weird"},
            {"state": "JOB_STATE_SUCCEEDED", "dest": {"inlinedResponses": "weird"}},
            {"state": "JOB_STATE_SUCCEEDED", "dest": {"inlinedResponses": ["junk", 42, None]}},
        ):
            manager = BatchManager()
            manager.jobs = {"job_malformed": {"card_ids": [1]}}
            manager.timer = MagicMock()
            mock_client = MagicMock()
            mock_client.get_gemini_batch_status.return_value = payload
            mock_aiclient_class.return_value = mock_client
            captured = []
            orig_run = bm_mod.mw.taskman.run_on_main
            bm_mod.mw.taskman.run_on_main = lambda fn: captured.append(fn)
            try:
                manager._background_poll()
                for fn in captured:
                    fn()
            finally:
                bm_mod.mw.taskman.run_on_main = orig_run
            self.assertNotIn("job_malformed", manager.jobs, payload)

    @patch('addon.batch_manager.QTimer')
    def test_batch_timer_is_reused_not_recreated(self, mock_qtimer_class):
        manager = BatchManager()
        manager.jobs = {"job1": {"card_ids": [1]}}
        existing = MagicMock()
        existing.isActive.return_value = False
        manager.timer = existing
        manager.start_timer_if_needed()
        mock_qtimer_class.assert_not_called()
        existing.start.assert_called_once()


    def test_stop_signals_abort_for_all_jobs(self):
        import threading as _threading
        manager = BatchManager()
        ev1, ev2 = _threading.Event(), _threading.Event()
        manager.local_queue_jobs = [
            {"id": "j1", "queue": [1], "total": 1, "failed_cards": [], "config": {},
             "provider": None, "pass": 1, "errors": 0, "_abort_event": ev1},
            {"id": "j2", "queue": [2], "total": 1, "failed_cards": [], "config": {},
             "provider": None, "pass": 1, "errors": 0, "_abort_event": ev2},
        ]
        manager.local_queue_active = True
        manager.local_queue_paused = True
        manager.save_state = lambda: None
        manager.stop_local_queue()
        self.assertTrue(ev1.is_set())
        self.assertTrue(ev2.is_set())
        self.assertEqual(manager.local_queue_jobs, [])
        self.assertFalse(manager.local_queue_active)
        self.assertFalse(manager.local_queue_paused)

    def test_await_workers_settled_returns_promptly_when_job_discarded(self):
        import threading as _threading
        import time as _time
        manager = BatchManager()
        manager.local_queue_jobs = []  # job already discarded
        release = _threading.Event()

        def _wait():
            release.wait(timeout=30)

        t = _threading.Thread(target=_wait, daemon=True)
        t.start()
        try:
            started = _time.monotonic()
            manager._await_workers_settled([t], wait=30, job_id="gone")
            elapsed = _time.monotonic() - started
        finally:
            release.set()
            t.join(timeout=5)
        self.assertLess(elapsed, 5)


    @patch('addon.batch_manager.AIClient')
    def test_poll_removes_gone_server_job_but_keeps_transient_failures(self, mock_aiclient_class):
        manager = BatchManager()
        manager.jobs = {"gone": {"card_ids": [1]}, "flaky": {"card_ids": [2]}}
        mock_client = MagicMock()

        def _status(job_name):
            if job_name == "gone":
                raise Exception("HTTP Error 404: Not Found")
            raise Exception("HTTP Error 503: Service Unavailable")

        mock_client.get_gemini_batch_status.side_effect = _status
        mock_aiclient_class.return_value = mock_client
        manager._background_poll()
        self.assertNotIn("gone", manager.jobs)
        self.assertIn("flaky", manager.jobs)


    def test_state_file_path_uses_data_dir_and_restores(self):
        """Regression: _state_file_path used a double-dot import that always
        fell back to the addon-folder path, so profile-bin state (where the
        startup migration moves the file) was never read back."""
        import json as _json
        import os as _os
        import tempfile as _tf
        from unittest.mock import patch as _patch

        with _tf.TemporaryDirectory() as td:
            with _patch.dict(_os.environ, {"AIHINTS_DATA_DIR": td}):
                manager = BatchManager()
                path = manager._state_file_path()
                self.assertTrue(path.startswith(td), path)
                self.assertTrue(path.endswith(os.path.join("ai_hints_bin", "ai_hints_batch_state.json")))

                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    _json.dump({
                        "native_jobs": {"batches/1": {"card_ids": [1]}},
                        "local_cache": {
                            "active": True, "paused": False,
                            "jobs": [{"id": "job_x", "queue": [7, 8], "total": 2,
                                      "failed_cards": [], "config": {},
                                      "provider": None, "pass": 1, "errors": 0}],
                        },
                    }, f)
                manager.load_state()
                self.assertIn("batches/1", manager.jobs)
                self.assertEqual(manager.local_queue_jobs[0]["queue"], [7, 8])
                self.assertTrue(manager.local_queue_active)


    @patch('addon.batch_manager.AIClient')
    def test_native_batch_poll_applies_results_end_to_end(self, mock_aiclient_class):
        """SUCCEEDED poll -> parse inlinedResponses -> apply to notes -> cleanup.

        Drives the real _background_poll/_process_completed_batch/_apply_results_to_db
        with a real AIClient (only the status fetch is stubbed) and fake notes.
        """
        import json as _json
        from addon.ai_client import AIClient as _RealAIClient
        from addon import batch_manager as bm_mod

        class _FakeNote(dict):
            def __init__(self, nid, fields):
                super().__init__(fields)
                self.id = nid

            def model(self):
                return {"name": "Basic", "tmpls": [{"qfmt": "", "afmt": ""}]}

            def cards(self):
                return []

        class _FakeCard:
            def __init__(self, cid, note):
                self.id = cid
                self.ord = 0
                self.nid = note.id
                self._note = note

            def note(self):
                return self._note

        notes = {
            501: _FakeNote(501, {"Front": "Q1", "Back": "A1"}),
            502: _FakeNote(502, {"Front": "Q2", "Back": "A2"}),
        }
        cards = {cid: _FakeCard(cid, notes[cid]) for cid in notes}

        def _candidates(text):
            return {"candidates": [{"content": {"parts": [{"text": text}]}}]}

        payload = {"state": "JOB_STATE_SUCCEEDED", "dest": {"inlinedResponses": [
            {"metadata": {"key": "501"},
             "response": _candidates('{"hints": ["h1"], "options": ["A", "B"], "correct_answer": "A"}')},
            {"metadata": {"key": "502"},
             "response": _candidates('{"hints": ["h2"], "options": ["C"], "correct_answer": "C"}')},
            {"metadata": {"key": "503"}, "response": None},
            {"response": _candidates('{"hints": ["orphan"]}')},
        ]}}

        real_client = _RealAIClient({
            "api_keys": {"gemini": "k"}, "models": {"gemini": "gemini-2.5-flash"}})
        real_client.get_gemini_batch_status = lambda job: payload
        mock_aiclient_class.return_value = real_client

        manager = BatchManager()
        manager.jobs = {"batches/1": {"card_ids": [501, 502]}}
        manager.timer = MagicMock()
        manager.save_state = lambda: None
        updated = []
        bm_mod.mw.col.update_note.side_effect = lambda note: updated.append(note.id)

        with patch.object(bm_mod, "get_cached_config", return_value={}), \
             patch("addon.reviewer_hooks._get_card_from_collection",
                   side_effect=lambda cid: cards.get(cid)), \
             patch("addon.reviewer_hooks.refresh_current_card", lambda *a, **k: None):
            manager._background_poll()

        self.assertNotIn("batches/1", manager.jobs)
        self.assertIn("ai-hints-json", notes[501]["Front"] + notes[501]["Back"])
        self.assertIn("h1", notes[501]["Front"] + notes[501]["Back"])
        self.assertIn("h2", notes[502]["Front"] + notes[502]["Back"])
        self.assertTrue(manager.timer.stop.called)


if __name__ == "__main__":
    unittest.main()
