import os
import threading
import time
from aqt import mw
from aqt.utils import askUser
from aqt.qt import *
from ..logger import logger, info, tooltip
from .widgets import ADDON_PACKAGE, NoWheelComboBox

from ..config_io import atomic_write_json, read_json_file, _ADDON_DIR, escape_search_quoted

ENTIRE_COLLECTION = "🗂️ Entire Collection"


def _safe_timer_call(fn, owner):
    """Run a deferred QTimer callback unless its owner dialog was deleted
    (e.g. focus/scroll helpers scheduled 200-500ms out)."""
    try:
        from aqt.qt import sip as _sip
        if _sip.isdeleted(owner):
            return
    except Exception:
        pass
    try:
        fn()
    except RuntimeError:
        pass

# Per-deck incremental-scan cursors used to be stored inside meta.json. They are
# written on every batch run, so they now live in their own sidecar file to keep
# that high-frequency write off meta.json (which holds api_keys/providers).
SCAN_CURSORS_FILENAME = "batch_scan_cursors.json"


def _scan_cursors_path():
    """Cursor sidecar lives in the profile data dir so it survives updates."""
    try:
        from ..config_io import resolve_data_file

        return resolve_data_file(SCAN_CURSORS_FILENAME)
    except Exception:
        return os.path.join(_ADDON_DIR, SCAN_CURSORS_FILENAME)


def _load_scan_cursors():
    """Load per-deck scan cursors from the sidecar file, migrating from meta.json
    on first run so existing cursors are preserved."""
    data = read_json_file(_scan_cursors_path())
    if isinstance(data, dict):
        return data
    try:
        from ..config_io import read_meta_config
        legacy = (read_meta_config() or {}).get("deck_last_scan_nid")
        if isinstance(legacy, dict):
            atomic_write_json(_scan_cursors_path(), legacy)
            return legacy
    except Exception:
        pass
    return {}


def _save_scan_cursors(cursors):
    atomic_write_json(_scan_cursors_path(), cursors)


def _subtree_deck_names(deck_name):
    """Return deck_name plus every deck directly or indirectly beneath it."""
    try:
        names = mw.col.decks.all_names()
    except Exception:
        return [deck_name]
    prefix = deck_name + "::"
    return [deck_name] + [d for d in names if d.startswith(prefix)]

class BatchTabMixin:
    def _on_batch_multithread_toggled(self, _checked):
        """Remember explicit user intent so a value written by another path is
        not reverted by a stale checkbox when this dialog saves its snapshot."""
        if getattr(self, "_suppress_multithread_touch", False):
            return
        self._multithread_user_touched = True

    def sync_batch_multithread_from_disk(self):
        """Refresh the multithread checkbox from disk when the user has not
        touched it. Called when an already-open config dialog is re-shown."""
        if getattr(self, "_multithread_user_touched", False):
            return
        cb = getattr(self, "batch_multithread_cb", None)
        if cb is None:
            return
        from ..config_io import read_meta_config

        disk = read_meta_config()
        if not isinstance(disk, dict) or "multithread_providers" not in disk:
            return
        value = bool(disk.get("multithread_providers"))
        if cb.isChecked() == value:
            return
        self._suppress_multithread_touch = True
        try:
            cb.setChecked(value)
        finally:
            self._suppress_multithread_touch = False

    def _create_batch_tab(self):
        """Constructs the Tab 5: Batch Generation UI"""
        tab = QWidget()
        layout = QVBoxLayout()
        layout.setSpacing(0)
        layout.setContentsMargins(6, 6, 6, 6)

        # -- 1. START GROUP --
        start_group = QGroupBox("Start New Batch Generation")
        s_layout = QFormLayout()

        # 🔄 Generation Method Toggle Group
        method_widget = QWidget()
        method_layout = QHBoxLayout(method_widget)
        method_layout.setContentsMargins(0,0,0,0)
        
        self.method_bg_grp = QButtonGroup(self)
        
        self.rb_local_queue = QRadioButton("Sequential Local Queue (Recommended)")
        self.rb_local_queue.setChecked(True)
        self.rb_local_queue.setToolTip("Processes cards one-by-one in the background. Supports ALL providers and honors full fallback settings. Free-tier friendly!")
        
        self.rb_native_async = QRadioButton("Native Async API (Cloud)")
        self.rb_native_async.setToolTip("Bundles requests to cloud provider. Faster, but requires paid tier/billing linked and excludes fallbacks.")
        
        self.method_bg_grp.addButton(self.rb_local_queue)
        self.method_bg_grp.addButton(self.rb_native_async)
        method_layout.addWidget(self.rb_local_queue)
        method_layout.addWidget(self.rb_native_async)
        
        s_layout.addRow("Method Type:", method_widget)
        
        # ℹ️ Info Warning label that flips based on choice
        self.batch_desc_label = QLabel("💡 Uses standard local background loop. Perfectly respects your fallback tree and works on all free keys.")
        self.batch_desc_label.setStyleSheet("color: #6c757d; font-style: italic; font-size: 11px; margin-bottom: 5px;")
        self.batch_desc_label.setWordWrap(True)
        s_layout.addRow("", self.batch_desc_label)

        # 🚀 Provider Override Selector
        self.batch_provider_cb = NoWheelComboBox()
        self.batch_provider_cb.addItem("⚡ Standard Config (Follows Fallback Matrix)")
        # Load list of active providers
        from ..ai_client import PROVIDER_ORDER
        seen = set()
        for prov in PROVIDER_ORDER:
             if prov in seen:
                  continue
             seen.add(prov)
             self.batch_provider_cb.addItem(prov.capitalize(), prov)
        # Include user-configured custom providers (e.g. coherence, cline, kilo)
        # so the Force Provider dropdown reflects the active provider set rather
        # than only the built-in defaults.
        custom_providers = self.config.get("custom_providers") if isinstance(self.config, dict) else None
        if isinstance(custom_providers, dict):
            for prov in custom_providers.keys():
                if prov and prov not in seen:
                    seen.add(prov)
                    self.batch_provider_cb.addItem(str(prov).capitalize(), prov)
        if "local" not in seen:
             self.batch_provider_cb.addItem("Local", "local")
        
        s_layout.addRow("Force Provider:", self.batch_provider_cb)

        # 🎯 Specific Model Override Selector
        self.batch_model_cb = NoWheelComboBox()
        self.batch_model_cb.setEditable(True)
        self.batch_model_cb.addItem("⚡ System Default (Configured Primary Model)")
        self.batch_model_cb.setToolTip("Choose a specific model to use for this batch. Leaves blank to use your configured default for the provider.")
        s_layout.addRow("Force Model:", self.batch_model_cb)
        
        # Dynamic Model Suggestions connector
        self.batch_provider_cb.currentIndexChanged.connect(self._update_batch_model_suggestions)

        # 📦 Searchable Embedded Deck Selector
        self.batch_deck_chooser = NoWheelComboBox()
        self.batch_deck_chooser.setEditable(True)
        self.batch_deck_chooser.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        # Cap the popup so a large deck list never spans the whole screen; typing
        # still searches via the completer below.
        self.batch_deck_chooser.setMaxVisibleItems(16)
        self.batch_deck_chooser.setToolTip(
            "Type to search decks (substring, case-insensitive) or pick from the "
            "list. A deck includes all of its sub-decks for batching."
        )
        try:
            self.batch_deck_chooser.lineEdit().setPlaceholderText("Search decks…")
        except Exception:
            pass

        # Load decks once, then populate both the chooser and its completer with
        # the same list so the special "Entire Collection" entry is searchable too.
        try:
            all_decks = list(mw.col.decks.all_names())
        except Exception:
            all_decks = []

        self.batch_deck_chooser.addItem(ENTIRE_COLLECTION)
        self.batch_deck_chooser.addItems(all_decks)
        # Pre-select current active deck in main window
        if curr := getattr(self, "selected_deck_name", None) or self._current_deck_name():
            if curr in all_decks or curr == ENTIRE_COLLECTION:
                self.batch_deck_chooser.setCurrentText(curr)

        # Searchable autocomplete: filters the deck list by substring as you type.
        # Uses a dedicated model (Entire Collection + all decks) with an explicit
        # Popup completion mode so typed substrings reliably narrow the list.
        completer = QCompleter([ENTIRE_COLLECTION] + all_decks, self)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        completer.setMaxVisibleItems(16)
        try:
            completer.popup().setMaximumHeight(320)
        except Exception:
            pass
        self.batch_deck_chooser.setCompleter(completer)
        self.batch_deck_chooser.currentTextChanged.connect(self._on_deck_chooser_changed)

        s_layout.addRow("Source Deck:", self.batch_deck_chooser)
        
        self.batch_skip_existing_cb = QCheckBox("Skip cards that already have AI Hints generated")
        self.batch_skip_existing_cb.setChecked(True)
        s_layout.addRow(self.batch_skip_existing_cb)

        # ⏱ Incremental scan: by default only cards created since this deck's last FULL batch
        # scan are processed (per-deck cursor, so sub-decks each get a fresh start). The optional
        # FULL scan checkbox ignores the cursor and re-checks every card in the deck.
        self.batch_full_scan_cb = QCheckBox("🧹 Force FULL scan (ignore last-scan cursor)")
        self.batch_full_scan_cb.setToolTip(
            "Fast mode (default) skips cards that were created before this deck's most recent "
            "FULL batch scan, making batch scanning nearly instant.\n\n"
            "The last-scan cursor is tracked PER-DECK, so each sub-deck is scanned independently "
            "and older notes moved into a sub-deck are never wrongly skipped by another deck's "
            "scan time.\n\n"
            "Use this checkbox to force a FULL scan that ignores the cursor and re-checks every "
            "card in the selected deck."
        )
        self.batch_full_scan_cb.setChecked(self.config.get("batch_full_scan", False))
        s_layout.addRow(self.batch_full_scan_cb)

        # Version-gated Batch Regeneration control
        self.batch_regen_version_cb = QCheckBox("└─ Except if Generated Version < ")
        self.batch_regen_version_cb.setStyleSheet("margin-left: 15px;")
        self.batch_regen_version_cb.setToolTip("If checked, cards with hints will still be queued for batching if their stored version is older than the target.")
        self.batch_regen_version_cb.setChecked(False)
        
        self.batch_regen_min_version_edit = QLineEdit()
        self.batch_regen_min_version_edit.setPlaceholderText("e.g. 1.4.2")
        self.batch_regen_min_version_edit.setFixedWidth(80)
        
        # Load initial default from current main config values
        self.batch_regen_min_version_edit.setText(self.config.get("auto_regenerate_min_version", ""))

        batch_version_row = QHBoxLayout()
        batch_version_row.setContentsMargins(15, 0, 0, 0)
        batch_version_row.addWidget(self.batch_regen_version_cb)
        batch_version_row.addWidget(self.batch_regen_min_version_edit)
        batch_version_row.addStretch()
        s_layout.addRow(batch_version_row)
        
        # 🔢 Batch Limit
        self.batch_limit_spin = QSpinBox()
        self.batch_limit_spin.setRange(1, 1000000)
        self.batch_limit_spin.setValue(self.config.get("batch_limit", 1000))
        self.batch_limit_spin.setSuffix(" cards")
        s_layout.addRow("Batch Limit:", self.batch_limit_spin)
        
        # 🧵 Multithreading
        self.batch_multithread_cb = QCheckBox("Concurrent Multi-Provider Generation (Multithreaded)")
        self.batch_multithread_cb.setToolTip("Generates cards in parallel using all of your ready and enabled providers. Bypasses provider overrides.")
        self.batch_multithread_cb.setChecked(self.config.get("multithread_providers", True))
        self._multithread_user_touched = False
        self.batch_multithread_cb.toggled.connect(self._on_batch_multithread_toggled)
        s_layout.addRow(self.batch_multithread_cb)

        # ⏹ Sync after batch
        self.batch_sync_after_cb = QCheckBox("Trigger AnkiWeb sync after batch generation completes")
        self.batch_sync_after_cb.setToolTip("Automatically sync your collection with AnkiWeb once the batch finishes (default: on).")
        self.batch_sync_after_cb.setChecked(self.config.get("batch_sync_after", True))
        s_layout.addRow(self.batch_sync_after_cb)

        # 💤 Prevent sleep during batch
        self.batch_prevent_sleep_cb = QCheckBox("Prevent computer sleep during batch generation")
        self.batch_prevent_sleep_cb.setToolTip("Keeps the system awake while a batch is running (default: off).")
        self.batch_prevent_sleep_cb.setChecked(self.config.get("batch_prevent_sleep", False))
        s_layout.addRow(self.batch_prevent_sleep_cb)
        
        self.batch_regen_version_cb.toggled.connect(
            lambda enabled: self.batch_regen_min_version_edit.setEnabled(enabled)
        )
        self.batch_regen_min_version_edit.setEnabled(False)
        
        self.batch_skip_existing_cb.toggled.connect(
            lambda checked: self.batch_regen_version_cb.setEnabled(checked)
        )
        
        self.method_bg_grp.buttonClicked.connect(self._on_batch_method_changed)
        
        start_group.setLayout(s_layout)
        layout.addWidget(start_group)
        
        # -- 1.5 REGENERATE BY MODEL GROUP --
        regen_group = QGroupBox("🎯 Regenerate Cards by Stored Model")
        regen_group.setStyleSheet("QGroupBox { margin-bottom: 0px; padding-bottom: 0px; }")
        rg_layout = QFormLayout()
        rg_layout.setContentsMargins(6, 0, 6, 0)
        rg_layout.setVerticalSpacing(2)

        self.regen_model_edit = QLineEdit()
        self.regen_model_edit.setPlaceholderText("e.g. gpt-oss-120b")
        self.regen_model_edit.setToolTip(
            "Model name that was used to generate hints on the cards you want to regenerate. "
            "The collection is only scanned when you click 'Scan & Queue Regeneration', so "
            "there is no up-front full-collection scan when opening this window."
        )
        rg_layout.addRow("Stored Model:", self.regen_model_edit)

        self.regen_force_model_edit = QLineEdit()
        self.regen_force_model_edit.setPlaceholderText("(blank = use Force Model above)")
        self.regen_force_model_edit.setToolTip(
            "Optional. If set, regenerated cards force this exact model (it is fused into the "
            "Force Model / provider override above). Leave blank to use the batch Force Model settings."
        )
        rg_layout.addRow("Regenerate with:", self.regen_force_model_edit)

        self.regen_scan_btn = QPushButton("🔁 Scan & Queue Regeneration")
        self.regen_scan_btn.setAutoDefault(False)
        self.regen_scan_btn.setStyleSheet("font-weight: bold;")
        self.regen_scan_btn.clicked.connect(self.on_regen_by_model_clicked)
        rg_layout.addRow(self.regen_scan_btn)

        self.regen_progress_bar = QProgressBar()
        self.regen_progress_bar.setRange(0, 0)  # indeterminate busy animation
        self.regen_progress_bar.setFormat("Scanning… (%v of %m)")
        self.regen_progress_bar.setVisible(False)
        rg_layout.addRow("", self.regen_progress_bar)

        self.regen_status_label = QLabel("")
        self.regen_status_label.setStyleSheet("color: #6c757d; font-size: 11px;")
        self.regen_status_label.setWordWrap(True)
        rg_layout.addRow("", self.regen_status_label)

        regen_group.setLayout(rg_layout)
        layout.addWidget(regen_group)
        
        # NOTE: no auto-scan of the collection at dialog open — a synchronous
        # full-collection scan on the GUI thread freezes the config window.
        # The collection is only scanned on demand when the user clicks the
        # "Scan & Queue Regeneration" button.
        
        # -- 2. ACTIVE GROUP --
        active_group = QGroupBox("Running & Pending Batches")
        a_layout = QVBoxLayout()
        a_layout.setContentsMargins(4, 0, 4, 4)
        a_layout.setSpacing(2)

        # Batch queue control buttons sit on top of the batch job logs, above the
        # status list. Created here (not the footer) so the batch tab's state logic
        # (_refresh_batch_controls) can reference them during construction.
        batch_btn_row = QHBoxLayout()
        batch_btn_row.setSpacing(4)
        self.batch_run_btn = QPushButton("🚀 Initiate Queue")
        self.batch_run_btn.setAutoDefault(False)
        self.batch_run_btn.setMinimumHeight(30)
        self.batch_run_btn.setStyleSheet("font-weight: bold; background-color: #198754; color: white; border-radius: 4px; padding-left: 10px; padding-right: 10px;")
        self.batch_run_btn.clicked.connect(self.on_batch_control_clicked)
        batch_btn_row.addWidget(self.batch_run_btn)

        self.batch_force_btn = QPushButton("⚡ Force Start")
        self.batch_force_btn.setAutoDefault(False)
        self.batch_force_btn.setMinimumHeight(30)
        self.batch_force_btn.setStyleSheet("font-weight: bold; background-color: #6f42c1; color: white; border-radius: 4px; padding-left: 10px; padding-right: 10px;")
        self.batch_force_btn.setToolTip("If a job is running/stuck: resumes THAT job and bypasses offline parking (no duplicate queue). If idle: starts a fresh run bypassing the API-key check and offline detection. One run only — saved settings untouched.")
        self.batch_force_btn.clicked.connect(self.on_force_start_batch)
        batch_btn_row.addWidget(self.batch_force_btn)

        self.pause_local_btn = QPushButton("⏸️ Pause Queue")
        self.pause_local_btn.setAutoDefault(False)
        self.pause_local_btn.setMinimumHeight(30)
        self.pause_local_btn.setVisible(False)
        self.pause_local_btn.clicked.connect(self.on_toggle_pause_local_queue)
        batch_btn_row.addWidget(self.pause_local_btn)

        self.stop_local_btn = QPushButton("🛑 Stop & Discard Queue")
        self.stop_local_btn.setAutoDefault(False)
        self.stop_local_btn.setMinimumHeight(30)
        self.stop_local_btn.setStyleSheet("color: #dc3545; font-weight: bold;")
        self.stop_local_btn.clicked.connect(self.on_stop_local_queue)
        batch_btn_row.addWidget(self.stop_local_btn)

        self.refresh_status_btn = QPushButton("🔄 Refresh Status")
        self.refresh_status_btn.setAutoDefault(False)
        self.refresh_status_btn.setMinimumHeight(30)
        self.refresh_status_btn.clicked.connect(self.update_batch_status_tab)
        batch_btn_row.addWidget(self.refresh_status_btn)

        batch_btn_row.addStretch()
        a_layout.addLayout(batch_btn_row)

        self.batch_list_view = QTextBrowser()
        self.batch_list_view.setReadOnly(True)
        self.batch_list_view.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | 
            Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.batch_list_view.setPlaceholderText("No active native batch tracking handles found.")
        self.batch_list_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.batch_list_view.setOpenExternalLinks(False)
        self.batch_list_view.anchorClicked.connect(self._on_log_link_clicked)
        a_layout.addWidget(self.batch_list_view)
        active_group.setLayout(a_layout)
        layout.addWidget(active_group)
        
        layout.addStretch()
        
        self._on_batch_method_changed()
        
        self._batch_scroll = QScrollArea()
        self._batch_scroll.setWidgetResizable(True)
        self._batch_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll_content = QWidget()
        scroll_content.setLayout(layout)
        self._batch_scroll.setWidget(scroll_content)
        
        main_layout = QVBoxLayout(tab)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self._batch_scroll)
        
        return tab

    def _update_batch_model_suggestions(self):
        """Populate the Force Model dropdown with the configured/active models for the selected provider."""
        self.batch_model_cb.clear()
        self.batch_model_cb.addItem("⚡ System Default (Configured Primary Model)")
        
        combo_idx = self.batch_provider_cb.currentIndex()
        if combo_idx <= 0:
             return
             
        prov = self.batch_provider_cb.itemData(combo_idx)
        if not prov:
             return

        cfg = self.config if isinstance(getattr(self, "config", None), dict) else {}
        seen_models = set()
        collected = []

        def _add_model(model):
            m = str(model).strip() if model is not None else ""
            if m and m not in seen_models:
                seen_models.add(m)
                collected.append(m)

        models_cfg = cfg.get("models") or {}
        if isinstance(models_cfg, dict):
            _add_model(models_cfg.get(prov, ""))

        fallbacks_cfg = cfg.get("model_fallbacks") or {}
        fb = fallbacks_cfg.get(prov) if isinstance(fallbacks_cfg, dict) else None
        if isinstance(fb, str):
            _add_model(fb)
        elif isinstance(fb, list):
            for m in fb:
                _add_model(m)

        custom = cfg.get("custom_providers") or {}
        if isinstance(custom, dict) and prov in custom:
            cp = custom.get(prov) or {}
            if isinstance(cp, dict):
                _add_model(cp.get("model", ""))
                fb2 = cp.get("model_fallbacks") or []
                if isinstance(fb2, str):
                    _add_model(fb2)
                elif isinstance(fb2, list):
                    for m in fb2:
                        _add_model(m)

        if prov == "local":
            local_cfg = cfg.get("local_providers") or {}
            if isinstance(local_cfg, dict):
                for lc in local_cfg.values():
                    if isinstance(lc, dict):
                        _add_model(lc.get("model", ""))

        for m in collected:
            self.batch_model_cb.addItem(m)

    def _on_batch_method_changed(self):
        """Updates descriptions, buttons, and valid providers when toggle flips."""
        self._refresh_batch_controls()

    def _refresh_batch_controls(self):
        """Unified UI state manager for the main batch button and descriptions."""
        from ..batch_manager import batch_manager
        
        is_cloud = self.rb_native_async.isChecked()
        is_active = getattr(batch_manager, "local_queue_active", False)
        is_paused = getattr(batch_manager, "local_queue_paused", False)
        has_saved = bool(getattr(batch_manager, "local_queue", []))

        if is_cloud:
            self.batch_desc_label.setText("⚠️ Uses Cloud Native API. Requires **PAID ACCOUNT** / linked billing. Currently ONLY Gemini supports this schema. Closes fast.")
            self.batch_desc_label.setStyleSheet("color: #dc3545; font-weight: bold; font-size: 11px; margin-bottom: 5px;")
            self.pause_local_btn.setVisible(False)
            self.batch_run_btn.setEnabled(True)
            self.batch_run_btn.setText("🚀 Submit Cloud Batch")
            self.batch_run_btn.setStyleSheet("font-weight: bold; background-color: #0d6efd; color: white; border-radius: 4px; padding-left: 10px; padding-right: 10px;")
            return

        # Local Queue Logic: the Initiate/Resume button and the Pause button are
        # separate controls. Initiating is always allowed — while a queue is running
        # or paused it adds another batch to the job list (processed in order), and
        # the Pause button is the only pause/resume toggle.
        if is_active:
            self.batch_run_btn.setEnabled(True)
            self.batch_run_btn.setText("🚀 Initiate Queue")
            self.batch_run_btn.setStyleSheet("font-weight: bold; background-color: #198754; color: white; border-radius: 4px; padding-left: 10px; padding-right: 10px;")
            self.batch_run_btn.setToolTip("Starts another batch and appends it to the running queue; it is processed after the current work finishes.")
            self.pause_local_btn.setVisible(True)
            if is_paused:
                self.pause_local_btn.setText("▶️ Resume Queue")
                self.pause_local_btn.setStyleSheet("font-weight: bold; background-color: #198754; color: white; border-radius: 4px; padding-left: 10px; padding-right: 10px;")
            else:
                self.pause_local_btn.setText("⏸️ Pause Queue")
                self.pause_local_btn.setStyleSheet("font-weight: bold; background-color: #ffc107; color: black; border-radius: 4px; padding-left: 10px; padding-right: 10px;")
            
            self.batch_desc_label.setText("💡 Uses standard local background loop. Perfectly respects your fallback tree, works on all free keys! (Anki must stay open)")
            self.batch_desc_label.setStyleSheet("color: #6c757d; font-style: italic; font-size: 11px; margin-bottom: 5px;")
        
        elif has_saved:
            self.batch_run_btn.setEnabled(True)
            self.batch_run_btn.setText("⏯️ Resume Saved Queue")
            self.batch_run_btn.setStyleSheet("font-weight: bold; background-color: #fd7e14; color: white; border-radius: 4px; padding-left: 10px; padding-right: 10px;")
            self.pause_local_btn.setVisible(False)
            self.batch_desc_label.setText("💾 Found an unfinished offline batch from a previous session! Click below to Resume.")
            self.batch_desc_label.setStyleSheet("color: #6c757d; font-style: italic; font-size: 11px; margin-bottom: 5px;")
        
        else:
            self.batch_run_btn.setEnabled(True)
            self.batch_run_btn.setText("🚀 Initiate Queue")
            self.batch_run_btn.setStyleSheet("font-weight: bold; background-color: #198754; color: white; border-radius: 4px; padding-left: 10px; padding-right: 10px;")
            self.pause_local_btn.setVisible(False)
            self.batch_desc_label.setText("💡 Uses standard local background loop. Perfectly respects your fallback tree, works on all free keys! (Anki must stay open)")
            self.batch_desc_label.setStyleSheet("color: #6c757d; font-style: italic; font-size: 11px; margin-bottom: 5px;")

    def update_batch_status_tab(self):
        try:
            from ..batch_manager import batch_manager
            
            # Sync Unified Button UI State
            self._refresh_batch_controls()

            summary = batch_manager.get_status_summary()
            
            # 🚦 Selection Safety: If user is currently selecting text, DO NOT update
            # as it will clear their selection and make navigation/copying impossible.
            if self.batch_list_view.textCursor().hasSelection():
                return

            if hasattr(self, "selected_card_ids") and self.selected_card_ids and not batch_manager.local_queue_active:
                count = len(self.selected_card_ids)
                selection_html = (
                    f"<div style='font-size:12px; padding-bottom:4px;'>"
                    f"<span style='color:#0d6efd;'><b>📋 PENDING SELECTION</b></span>"
                    f"</div>"
                    f"Ready to process <b>{count}</b> selected cards from browser.<br/>"
                    f"<i>Click 'Initiate Queue' or 'Start' to begin.</i><br/>"
                    f"<hr style='border:0; border-top:1px solid #ccc; margin:8px 0;'/>"
                )
                if summary and "No active batch jobs" not in summary:
                    summary = selection_html + summary
                else:
                    summary = selection_html

            if not summary:
                  summary = "<i>(Ready to initialize)</i>"
                  
            self._set_batch_log_preserving_scroll(summary)

        except Exception as e:
            # Never silent: a swallowed render error freezes the whole status
            # view (this hid the queued-jobs crash for the 2nd-job case).
            logger.debug(f"AI-Hints Batch status update failed: {e}")

    def _set_batch_log_preserving_scroll(self, summary):
        """Render the batch log without snapping the view to the top.

        If the user had already scrolled to the bottom we keep them pinned to the
        bottom (so newly appended lines stay visible); otherwise we keep their
        current scrolled position untouched.
        """
        try:
            bar = self.batch_list_view.verticalScrollBar()
            max_before = bar.maximum()
            val_before = bar.value()
            # Fractional position survives content height changes; absolute
            # values don't (setHtml resets layout, maximum is stale until the
            # next event-loop pass — restoring synchronously is what snapped
            # the view to the top on every update).
            frac = (val_before / max_before) if max_before > 0 else 1.0
            was_at_bottom = max_before <= 0 or val_before >= max_before - 2
            self.batch_list_view.setHtml(summary)
            state = {"done": False, "target": None}
            def _restore():
                try:
                    b = self.batch_list_view.verticalScrollBar()
                    if state["done"] and b.value() != state["target"]:
                        return  # user scrolled meanwhile; leave it alone
                    target = b.maximum() if was_at_bottom else round(frac * b.maximum())
                    b.setValue(target)
                    state["done"] = True
                    state["target"] = target
                except Exception:
                    pass
            QTimer.singleShot(0, _restore)
            QTimer.singleShot(150, _restore)
        except Exception:
            try:
                self.batch_list_view.setHtml(summary)
            except Exception:
                pass

    def _on_log_link_clicked(self, qurl):
        """Intercepts clicks on anchor tags and routes to native Anki Browser actions."""
        url = qurl.toString().strip()
        if url.startswith("browse:"):
             query = url.split(":", 1)[1] 
             from aqt import dialogs
             browser = dialogs.open("Browser", mw)
             try:
                  browser.search_for(query)
             except AttributeError:
                  try:
                       browser.search(query)
                  except (AttributeError, TypeError):
                       try:
                            try: browser.form.searchEdit.lineEdit().setText(query)
                            except AttributeError: browser.form.searchEdit.setText(query)
                            try: browser.search() 
                            except (AttributeError, TypeError): browser.onSearchActivated()
                       except Exception: pass
             browser.setFocus()
             browser.activateWindow()
             browser.raise_()
        
        elif url.startswith("discard:"):
             try:
                  cid = int(url.split(":")[2])
                  from ..batch_manager import batch_manager
                  if batch_manager.discard_from_queue(cid):
                       tooltip(f"🗑️ Card {cid} discarded from queue.")
                       self.update_batch_status_tab()
             except Exception as e:
                  logger.error(f"Failed to discard card from batch UI: {e}")

        elif url.startswith("job_cancel:"):
             try:
                  job_id = url.split(":", 1)[1]
                  from ..batch_manager import batch_manager
                  if batch_manager.discard_job(job_id):
                       tooltip("🗑️ Queued job canceled.")
                       self.update_batch_status_tab()
             except Exception as e:
                  logger.error(f"Failed to cancel job from batch UI: {e}")
                  
        elif url.startswith("job_up:"):
             try:
                  job_id = url.split(":", 1)[1]
                  from ..batch_manager import batch_manager
                  if batch_manager.move_job_up(job_id):
                       self.update_batch_status_tab()
             except Exception as e:
                  logger.error(f"Failed to move job up: {e}")
                  
        elif url.startswith("job_down:"):
             try:
                  job_id = url.split(":", 1)[1]
                  from ..batch_manager import batch_manager
                  if batch_manager.move_job_down(job_id):
                       self.update_batch_status_tab()
             except Exception as e:
                  logger.error(f"Failed to move job down: {e}")
                  
        elif url == "job_clear_all":
             try:
                  from ..batch_manager import batch_manager
                  from aqt.utils import askUser
                  from .main_dialog import _confirm_modeless
                  def _proceed():
                           batch_manager.clear_all_queued_jobs()
                           tooltip("🗑️ All queued jobs cleared.")
                           self.update_batch_status_tab()
                  _confirm_modeless(self, "AI-Hints", "Are you sure you want to clear all queued jobs?", _proceed)
             except Exception as e:
                  logger.error(f"Failed to clear all queued jobs: {e}")

    def on_batch_control_clicked(self):
        # Start/resume always works — while a queue is running or paused clicking
        # Initiate appends a new batch to the job list. Pause/resume lives on the
        # dedicated pause button.
        self.on_start_config_batch()

    def on_force_start_batch(self):
        """Force start: if a job is live or dormant, resume/unstick THAT job
        (clears pause, bypasses offline parking) instead of queueing another
        one. Only when idle does it start a fresh forced run."""
        from ..batch_manager import batch_manager
        if batch_manager.local_queue_active or batch_manager.local_queue:
            if batch_manager.force_resume_current():
                tooltip("⚡ Forced: current job resumed, offline checks bypassed.")
            else:
                info("There is no active queue, saved queue, or pending selection.")
            self._refresh_batch_controls()
            self.update_batch_status_tab()
            return
        self._batch_force = True
        self.on_start_config_batch()

    def on_toggle_pause_local_queue(self):
        from ..batch_manager import batch_manager
        
        if self.rb_native_async.isChecked() or not batch_manager.local_queue_active:
            return
        new_pause = not batch_manager.local_queue_paused
        batch_manager.set_pause_local_queue(new_pause)
        tooltip("⏸️ Local Queue Paused" if new_pause else "▶️ Local Queue Resumed")
        self._refresh_batch_controls()

    def on_stop_local_queue(self):
        from ..batch_manager import batch_manager
        has_pending = hasattr(self, "selected_card_ids") and self.selected_card_ids
        if not batch_manager.local_queue_active and not batch_manager.local_queue and not has_pending:
             info("There is no active queue, saved queue, or pending selection.")
             return
             
        confirm_msg = "Are you sure you want to STOP and CLEAR the local sequential queue?\n\nRemaining queued cards will be discarded."
        if has_pending and not batch_manager.local_queue_active and not batch_manager.local_queue:
             confirm_msg = "Discard the pending card selection from the browser?"
             
        from .main_dialog import _confirm_modeless
        def _proceed():
                 batch_manager.stop_local_queue()
                 self.selected_card_ids = None
                 self.batch_deck_chooser.setEnabled(True)
                 self.batch_deck_chooser.setEditable(True)
                 self._refresh_deck_list()
                 self._refresh_batch_controls()
                 self.update_batch_status_tab()
        _confirm_modeless(self, "AI-Hints", confirm_msg, _proceed)
    def _refresh_deck_list(self):
        try:
            current_text = self.batch_deck_chooser.currentText()
            self.batch_deck_chooser.clear()
            all_decks = mw.col.decks.all_names()
            self.batch_deck_chooser.addItem(ENTIRE_COLLECTION)
            self.batch_deck_chooser.addItems(all_decks)
            try:
                comp = self.batch_deck_chooser.completer()
                if comp is not None:
                    from PyQt6.QtCore import QStringListModel
                    comp.setModel(QStringListModel([ENTIRE_COLLECTION] + all_decks))
                    comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
                    comp.setFilterMode(Qt.MatchFlag.MatchContains)
            except Exception:
                pass
            
            # 1. First, check if currentText is a valid deck name
            #    (no early returns here: the searchable-state restore below
            #    must run on every path, or the chooser stays a plain
            #    non-editable dropdown after callers toggle it off)
            saved_deck = getattr(self, "selected_deck_name", None)
            if current_text in all_decks:
                 self.batch_deck_chooser.setCurrentText(current_text)
            elif saved_deck in all_decks:
                 self.batch_deck_chooser.setCurrentText(saved_deck)
            else:
                 # 3. Last fallback: Anki's current selected deck
                 curr = mw.col.decks.current().get('name', '')
                 if curr in all_decks:
                     self.batch_deck_chooser.setCurrentText(curr)
        except: pass
        # Ensure searchable state is restored even after a clear
        try:
            self.batch_deck_chooser.setEditable(True)
            self.batch_deck_chooser.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            if not self.batch_deck_chooser.completer():
                from PyQt6.QtCore import QStringListModel
                all_decks = mw.col.decks.all_names() if hasattr(mw, "col") and mw.col else []
                comp = QCompleter([ENTIRE_COLLECTION] + all_decks, self)
                comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
                comp.setFilterMode(Qt.MatchFlag.MatchContains)
                comp.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
                comp.setMaxVisibleItems(16)
                try:
                    comp.popup().setMaximumHeight(320)
                except Exception:
                    pass
                self.batch_deck_chooser.setCompleter(comp)
        except Exception:
            pass

    def _current_deck_name(self):
        """Return the name of the deck currently active in Anki's main window, or ''."""
        try:
            cur = mw.col.decks.current()
            if cur:
                return cur.get("name", "") or ""
        except Exception:
            pass
        return ""

    def _on_deck_chooser_changed(self, text):
        text = text.strip()
        # Avoid saving the temporary "Selected Cards" or "(Selected: X cards)" values
        if text and not text.startswith("Selected") and not text.startswith("(Selected:"):
            try:
                all_decks = mw.col.decks.all_names()
                if text in all_decks:
                    self.selected_deck_name = text
            except:
                pass

    def _record_batch_scan_cursor(self, deck_name):
        """Persist a per-deck "last full scan" cursor (max note id) for this deck + all its
        sub-decks. Called on a full, eligible batch pass so each deck keeps an independent
        timestamp and a later scan of a sub-deck never skips its older cards wrongly."""
        if not deck_name or deck_name in ("Selected Cards", ENTIRE_COLLECTION):
            return
        try:
            max_nid = 0
            try:
                max_nid = int(mw.col.db.scalar("SELECT COALESCE(MAX(id), 0) FROM notes") or 0)
            except Exception:
                max_nid = 0
            if max_nid <= 0:
                return
            cursors = dict(_load_scan_cursors())
            for name in _subtree_deck_names(deck_name):
                cursors[name] = max_nid
            _save_scan_cursors(cursors)
            logger.info(f"AI-Hints Batch: advanced per-deck scan cursor to {max_nid} for {deck_name}")
        except Exception as e:
            logger.error(f"Failed to record batch scan cursor: {e}")

    def set_selected_deck(self, deck_name):
        """External hook to select a specific deck in the Batch tab."""
        self.selected_deck_name = deck_name
        self.selected_card_ids = None
        
        self.batch_deck_chooser.setEnabled(True)
        self.batch_deck_chooser.setEditable(True)
        self._refresh_deck_list()
        
        all_decks = []
        try:
            all_decks = mw.col.decks.all_names()
        except: pass
        
        if deck_name in all_decks:
            self.batch_deck_chooser.setCurrentText(deck_name)
            
        self.update_batch_status_tab()

    def update_batch_ui_for_selection(self):
        """Called when external cards are passed into the dialog from browser."""
        if not hasattr(self, "selected_card_ids") or not self.selected_card_ids:
            return
            
        count = len(self.selected_card_ids)
        # Update Deck Chooser to reflect selection
        self.batch_deck_chooser.setEditable(True)
        self.batch_deck_chooser.lineEdit().setText(f"(Selected: {count} cards)")
        self.batch_deck_chooser.setEnabled(False)
        
        # Switch method to Local Queue by default for broad compatibility
        # unless user already specifically chose Cloud
        if not self.rb_native_async.isChecked():
            self.rb_local_queue.setChecked(True)
            self._on_batch_method_changed()

        self.update_batch_status_tab()

    def on_regen_by_model_clicked(self):
        # While a scan is running, this button acts as Cancel.
        if getattr(self, "_regen_scan_running", False):
            self._regen_scan_cancelled = True
            return
        from ..batch_manager import batch_manager
        from ..reviewer_hooks import _iter_stored_model_matches, clear_ai_hints_for_cards
        from .main_dialog import _confirm_modeless
        from aqt.qt import QTimer
        import time as _time

        model = self.regen_model_edit.text().strip()
        if not model:
            info("Type the model name used to generate the hints you want to regenerate.")
            return

        # Scope the scan to the chosen source: the browser selection, or the
        # deck selected in the Batch Generation deck chooser.
        scope_note_ids = None
        scope_card_ids = None
        scope_label = "collection"
        if hasattr(self, "selected_card_ids") and self.selected_card_ids:
            scope_card_ids = set(self.selected_card_ids)
            try:
                nids = set()
                for cid in self.selected_card_ids:
                    c = mw.col.get_card(cid)
                    if c:
                        nids.add(c.nid)
                scope_note_ids = list(nids)
            except Exception as e:
                logger.error(f"AI-Hints: Failed to resolve selected card notes: {e}")
                scope_card_ids = None
            scope_label = f"selection ({len(self.selected_card_ids)} cards)"
        else:
            deck_name = self.batch_deck_chooser.currentText().strip()
            valid_decks = mw.col.decks.all_names()
            if deck_name == ENTIRE_COLLECTION:
                scope_note_ids = None
                scope_label = "entire collection"
            elif deck_name and deck_name in valid_decks:
                try:
                    scope_note_ids = mw.col.find_notes(f'deck:"{escape_search_quoted(deck_name)}"')
                except Exception as e:
                    logger.error(f"AI-Hints: Deck lookup failed for scan scope: {e}")
                    scope_note_ids = None
                scope_label = f'deck "{deck_name}"'


        # Chunked scan: drive the match generator in QTimer slices so
        # Anki stays usable while a collection-wide scan runs.
        self._regen_scan_running = True
        self._regen_scan_cancelled = False
        self.regen_status_label.setText(f"Scanning collection for model '{model}'…")
        self.regen_scan_btn.setText("Cancel Scan")
        self.regen_progress_bar.setVisible(True)
        self.regen_progress_bar.setMaximum(0)
        self.regen_progress_bar.setValue(0)

        gen = _iter_stored_model_matches(model, note_ids=scope_note_ids, card_ids=scope_card_ids)
        scan_state = {"scanned": 0, "total": 0, "matched": 0}

        def _finish_regen_scan(card_ids):
            self._regen_scan_running = False
            self.regen_scan_btn.setText("🔁 Scan & Queue Regeneration")
            self.regen_scan_btn.setEnabled(True)
            self.regen_progress_bar.setVisible(False)
            if card_ids is None:
                self.regen_status_label.setText("Cancelled.")
                return
            if not card_ids:
                self.regen_status_label.setText(f"No cards found generated with '{model}'.")
                info(f"No cards found generated with model '{model}'.")
                return

            force_model = self.regen_force_model_edit.text().strip()

            limit = self.batch_limit_spin.value()
            chunked = card_ids[:limit]
            excess = len(card_ids) - limit

            confirm = (
                f"Found <b>{len(card_ids)}</b> card(s) generated with model "
                f"<b>{model}</b> (in {scope_label}).\n\n"
                f"This will CLEAR their current AI hints and queue them for regeneration "
                f"via the local background queue."
            )
            if force_model:
                confirm += f"\n\nForce model: <b>{force_model}</b>"
            else:
                confirm += f"\n\nModel: leave the batch **Force Model** selection to decide."
            if excess > 0:
                confirm += f"\n\n(Note: only the first {limit} will be queued; {excess} skipped by the limit.)"
            confirm += "\n\nProceed with scanning & queuing?"


            def _proceed_regen():
                if hasattr(self, "save_config"):
                    try:
                        self.save_config(close=False)
                    except Exception:
                        pass

                # 1. Clear the stored hints so the batch queue can write fresh data.
                try:
                    cleared_res = clear_ai_hints_for_cards(chunked)
                except Exception as e:
                    logger.error(f"AI-Hints: Failed to clear hints for regenerate-by-model: {e}")
                    info(f"Failed to clear AI hints: {e}")
                    return

                # 2. Build config with an optional model override (mirrors the main batch path).
                config = self.config.copy()
                config["multithread_providers"] = self.batch_multithread_cb.isChecked()
                config["batch_sync_after"] = self.batch_sync_after_cb.isChecked()
                config["batch_prevent_sleep"] = self.batch_prevent_sleep_cb.isChecked()

                combo_idx = self.batch_provider_cb.currentIndex()
                prov_override = None
                if combo_idx > 0:
                    prov_override = self.batch_provider_cb.itemData(combo_idx)
                target_prov = prov_override or config.get("ai_provider", "openai")

                chosen_force = force_model or (
                    self.batch_model_cb.currentText().strip()
                    if self.batch_model_cb.currentText().strip() and "⚡" not in self.batch_model_cb.currentText()
                    else ""
                )
                if chosen_force:
                    current_models = config.get("models", {})
                    if not isinstance(current_models, dict):
                        current_models = {}
                    else:
                        current_models = current_models.copy()
                    current_models[target_prov] = chosen_force
                    config["models"] = current_models
                    logger.info(f"AI-Hints Regenerate-by-model: forcing {target_prov} -> {chosen_force}")

                from ..ai_client import AIClient
                client = AIClient(config)
                if not client.has_any_ready_provider():
                    info("No configured API Keys found! Visit Provider settings first.")
                    return

                started = batch_manager.start_local_sequential_queue(
                    chunked, config, provider_override=prov_override
                )
                if started:
                    self.regen_status_label.setText("")
                    QTimer.singleShot(500, lambda _fn=self._focus_batch_log, _o=self: _safe_timer_call(_fn, _o))
                else:
                    self.regen_status_label.setText("Failed to start the regeneration queue.")

            _confirm_modeless(
                self, "Regenerate by model", confirm, _proceed_regen,
                on_cancel=lambda: self.regen_status_label.setText("Cancelled."))

        def _regen_chunk():
            try:
                from aqt.qt import sip as _sip
                if _sip.isdeleted(self):
                    gen.close()
                    return
            except Exception:
                pass
            if not getattr(mw, "col", None) or getattr(self, "_regen_scan_cancelled", False):
                gen.close()
                _finish_regen_scan(None)
                return
            deadline = _time.monotonic() + 0.008
            while _time.monotonic() < deadline:
                try:
                    scanned, total, matched = next(gen)
                except StopIteration as done:
                    _finish_regen_scan(done.value or [])
                    return
                except Exception as e:
                    logger.error(f"AI-Hints: Regenerate-by-model scan failed: {e}")
                    _finish_regen_scan([])
                    return
                scan_state.update(scanned=scanned, total=total, matched=matched)
            try:
                self.regen_progress_bar.setMaximum(scan_state["total"] or 1)
                self.regen_progress_bar.setValue(scan_state["scanned"])
                self.regen_status_label.setText(
                    f"Scanning for '{model}'… {scan_state['scanned']}/{scan_state['total']} (matched {scan_state['matched']})")
            except RuntimeError:
                gen.close()
                return
            QTimer.singleShot(0, _regen_chunk)

        QTimer.singleShot(0, _regen_chunk)

    def _focus_batch_log(self):
        """Switch to the Batch tab and scroll its live log to the bottom so the
        running activity is immediately visible (used right after starting a queue)."""
        try:
            for i in range(self.tabs.count()):
                if self.tabs.tabText(i) == "Batch Generation":
                    self.tabs.setCurrentIndex(i)
                    break
        except Exception:
            pass
        self.update_batch_status_tab()
        QTimer.singleShot(200, lambda _fn=self._scroll_batch_log_to_bottom, _o=self: _safe_timer_call(_fn, _o))

    def _scroll_batch_log_to_bottom(self):
        try:
            sb = self.batch_list_view.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass
        # Scroll the outer tab scroll area so the "Running & Pending Batches"
        # panel (with the live logs) is actually on screen after starting a queue.
        try:
            outer = getattr(self, "_batch_scroll", None)
            if outer is not None:
                osb = outer.verticalScrollBar()
                osb.setValue(osb.maximum())
        except Exception:
            pass

    def on_start_config_batch(self):
        from ..batch_manager import batch_manager

        tag_filter_msg = ""
        # Set to True when the source scan covered the WHOLE (eligible) deck, i.e. it was
        # not a cursor-limited fast scan. A full pass lets us advance the per-deck cursor so
        # the next run can be incremental. Never advanced for "Selected Cards"/"Entire Collection".
        full_scan_done = False

        # 1. Handle selection from browser if present
        _from_deck = False

        def _fresh_start(from_deck_path):
            nonlocal source_cids, deck_name, tag_filter_msg, full_scan_done
            if from_deck_path:
                deck_name = self.batch_deck_chooser.currentText().strip()
                is_entire = deck_name == ENTIRE_COLLECTION
                all_valid_decks = mw.col.decks.all_names()
                if not is_entire and deck_name not in all_valid_decks:
                     info(f"⚠️ Deck not found: '{deck_name}'\nPlease select a valid deck from the list.")
                     return

                if not deck_name:
                     info("Please select a deck first.")
                     return
                 
                tag_filter_msg = ""
                if is_entire:
                    try:
                        source_cids = mw.col.find_cards("")
                    except Exception as e:
                        logger.error(f"Full collection search failed: {e}")
                        source_cids = []
                    tag_filter_msg = f" (entire collection: {len(source_cids)} cards)"
                else:
                    try:
                        source_cids = mw.col.find_cards(f"deck:\"{escape_search_quoted(deck_name)}\"")
                    except Exception as e:
                        logger.error(f"Deck search failed: {e}")
                        source_cids = []

                    # ⏱️ Incremental fast scan: skip notes created before this deck's last FULL batch scan.
                    # The cursor is tracked per-deck (and per-sub-deck), so sub-decks are never wrongly
                    # skipped by other deck's (or a global) scan timestamp.
                    #
                    # NOTE: Anki's search syntax only accepts exact numbers (or a comma-separated list)
                    # for `nid:` / `cid:` — operators like `nid:>` or `nid:1-5` are REJECTED with
                    # "expected only digits and commas in nid:". So we resolve the new note ids in
                    # Python and filter via the valid comma-list form.
                    try:
                        cursors = _load_scan_cursors()
                        cursor = int(cursors.get(deck_name, 0) or 0)
                        want_full = hasattr(self, "batch_full_scan_cb") and self.batch_full_scan_cb.isChecked()
                        if want_full:
                            # Forced FULL pass: covers the whole deck, so it may advance the cursor.
                            full_scan_done = True
                            tag_filter_msg = ""
                        elif cursor:
                            new_nids = [n for n in mw.col.find_notes(f'deck:"{escape_search_quoted(deck_name)}"') if n > cursor]
                            if new_nids:
                                source_cids = mw.col.find_cards(f'deck:"{escape_search_quoted(deck_name)}" nid:{",".join(map(str, new_nids))}')
                                tag_filter_msg = f" (fast scan: {len(source_cids)} candidates - notes created since the last full scan of this deck)"
                            else:
                                source_cids = []
                                tag_filter_msg = " (fast scan: no new notes since the last full scan of this deck)"
                        else:
                            # No cursor yet (first scan of this deck): full pass, may advance the cursor.
                            full_scan_done = True
                            tag_filter_msg = ""
                    except Exception as e:
                        logger.error(f"Cursor-based batch filtering failed, falling back to full scan: {e}")
                        # Do NOT advance the cursor on a failed cursor read.
                        tag_filter_msg = " (cursor read failed → full scan)"

            try:
                if not source_cids:
                    logger.info(f"AI-Hints Batch Scan: deck='{deck_name}' total_scanned=0 found_for_generation=0 (no matching cards)")
                    info(f"No cards found for processing ({deck_name}).")
                    return
                
                def _continue_after_scan(final_ids, skipped_count):
                    logger.info(
                        f"AI-Hints Batch Scan: deck='{deck_name}' total_scanned={len(source_cids)} "
                        f"found_for_generation={len(final_ids)} skipped={skipped_count}"
                        f"{tag_filter_msg}"
                    )

                    if not final_ids:
                        # A full pass found nothing new to generate. The deck was still completely
                        # scanned, so advance the per-deck cursor here too — otherwise the NEXT run
                        # would re-scan the whole deck again (the deck never gets a cursor because
                        # the early return below skips the normal post-queue cursor recording).
                        if full_scan_done and deck_name not in ("Selected Cards", ENTIRE_COLLECTION):
                            self._record_batch_scan_cursor(deck_name)
                        info("No cards need hint generation (all selected have hints already).")
                        return

                    limit = self.batch_limit_spin.value()
                    chunked_ids = final_ids[:limit]
                    excess = len(final_ids) - limit

                    # Only a full, eligible pass advances the per-deck scan cursor: the deck is wholly
                    # scanned (no cards dropped to the safety limit) and it is not a selection run.
                    record_cursor = (excess <= 0) and deck_name not in ("Selected Cards", ENTIRE_COLLECTION)

                    is_native = self.rb_native_async.isChecked()
                    mode_str = "Native Cloud Batch" if is_native else "Local Background Queue"

                    confirm_msg = f"Ready to process {len(chunked_ids)} cards using **{mode_str}**."
                    if tag_filter_msg:
                        confirm_msg += f"\n\n{tag_filter_msg}."
                    if excess > 0:
                        confirm_msg += f"\n\n(Note: {excess} remaining skipped due to safety limits.)"
                    confirm_msg += "\n\nProceed with execution?"
                    if getattr(self, "_batch_force", False):
                        confirm_msg += "\n\n⚡ Forced: readiness + offline checks bypassed for this run."

                    # 3-way confirm: Proceed / View in Browser / Cancel so the user can
                    # inspect the exact queued cards before running. Modeless + NonModal:
                    # Anki stays fully usable while it is open, the dialog never closes
                    # on View, and the scan result is kept in self._pending_batch —
                    # no rescan to Proceed.
                    self._pending_batch = {
                        "chunked_ids": list(chunked_ids),
                        "deck_name": deck_name,
                        "record_cursor": record_cursor,
                        "is_native": is_native,
                        "force": getattr(self, "_batch_force", False),
                    }
                    self._batch_force = False
                    try:
                        from aqt.qt import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
                        dlg = QDialog(self)
                        dlg.setWindowTitle("AI Hints - Confirm Batch")
                        # NonModal: never blocks Anki input and never yanks focus.
                        try:
                            dlg.setWindowModality(Qt.WindowModality.NonModal)
                        except Exception:
                            pass
                        lay = QVBoxLayout(dlg)
                        lbl = QLabel(confirm_msg)
                        lbl.setWordWrap(True)
                        lay.addWidget(lbl)
                        row = QHBoxLayout()
                        proceed_btn = QPushButton("Proceed")
                        proceed_btn.setDefault(True)
                        view_btn = QPushButton("View in Browser")
                        cancel_btn = QPushButton("Cancel")
                        row.addWidget(proceed_btn)
                        row.addWidget(view_btn)
                        row.addWidget(cancel_btn)
                        lay.addLayout(row)
                        dlg.setLayout(lay)
                        # Keep a ref so the modeless dialog isn't garbage-collected.
                        self._batch_confirm_dlg = dlg
                        view_btn.clicked.connect(lambda _checked=False: self._open_batch_cards_in_browser(
                            (self._pending_batch or {}).get("chunked_ids", [])))
                        cancel_btn.clicked.connect(dlg.reject)
                        proceed_btn.clicked.connect(dlg.accept)
                        dlg.accepted.connect(self._finish_batch_start)
                        dlg.rejected.connect(lambda: setattr(self, "_pending_batch", None))
                        dlg.show()
                        return
                    except Exception:
                        from .main_dialog import _confirm_modeless

                        def _finish_after_confirm():
                            self._finish_batch_start()

                        def _cancel_after_confirm():
                            self._pending_batch = None

                        _confirm_modeless(self, "AI-Hints", confirm_msg,
                                           _finish_after_confirm,
                                           on_cancel=_cancel_after_confirm)
                        return


                if self.batch_skip_existing_cb.isChecked():
                    from aqt.qt import Qt, QProgressDialog, QApplication
                    from ..card_parser import CardParser

                    final_ids = []
                    use_ver_gate = self.batch_regen_version_cb.isChecked()
                    min_ver = self.batch_regen_min_version_edit.text().strip()

                    try:
                        _cfg = self.config if isinstance(getattr(self, "config", None), dict) else {}
                        _parser = CardParser(
                            mathjax_format=_cfg.get("mathjax_format", "delimiters"),
                            fix_latex=_cfg.get("fix_latex", False),
                        )
                    except Exception:
                        from ..reviewer_hooks import card_has_hints as _fallback_has_hints
                        _parser = None

                    progress = QProgressDialog("Scanning deck for eligible cards...", "Cancel", 0, len(source_cids), mw)
                    progress.setWindowTitle("AI Hints - Card Scanner")
                    # NonModal + main-window parent: the scan pumps the event
                    # loop on a throttle, so Anki stays usable meanwhile.
                    progress.setWindowModality(Qt.WindowModality.NonModal)
                    progress.setMinimumDuration(0)
                    # Prevent spurious wasCanceled() from window-close/ESC — handle
                    # only explicit Cancel clicks; keep dialog responsive via processEvents
                    try:
                        progress.setCancelButton(None)
                    except Exception:
                        pass
                    try:
                        progress.setAutoClose(False)
                        progress.setAutoReset(False)
                    except Exception:
                        pass

                    def _fast_scan_gen():
                        final_ids = []
                        skipped_count = 0
                    # Fast path: group sibling cloze cards by note so each note is
                    # loaded and parsed once. Falls back to per-card checks on error.
                        # Build cid -> (nid, ord) via a single batched SQL query.
                        cid_to_nid_ord = {}
                        if source_cids:
                            chunk_sz = 900
                            for s in range(0, len(source_cids), chunk_sz):
                                chunk = source_cids[s:s+chunk_sz]
                                placeholders = ",".join("?" for _ in chunk)
                                try:
                                    rows = mw.col.db.all(f"SELECT id, nid, ord FROM cards WHERE id IN ({placeholders})", *chunk)
                                except Exception:
                                    rows = []
                                    for cid in chunk:
                                        try:
                                            c = mw.col.get_card(cid)
                                            if c:
                                                rows.append((c.id, c.nid, c.ord))
                                        except Exception:
                                            pass
                                for r in rows:
                                    try:
                                        cid_to_nid_ord[int(r[0])] = (int(r[1]), int(r[2]))
                                    except Exception:
                                        pass

                        # Invert to nid -> [(cid, ord)]
                        from collections import defaultdict
                        nid_to_cids = defaultdict(list)
                        orphan_cids = []
                        for cid in source_cids:
                            tup = cid_to_nid_ord.get(cid)
                            if tup is None:
                                orphan_cids.append(cid)
                            else:
                                nid_to_cids[tup[0]].append((cid, tup[1]))

                        total_notes = len(nid_to_cids) + len(orphan_cids)
                        processed_notes = 0
                        processed_cards = 0
                        last_pump = time.time()

                        # Pre-import version helper lazily
                        _need_version = bool(use_ver_gate and min_ver)
                        if _need_version:
                            from ..reviewer_hooks import _version_less_than as _v_lt
                        else:
                            _v_lt = None

                        for nid, cid_ord_list in list(nid_to_cids.items()):
                            processed_notes += 1
                            processed_cards += len(cid_ord_list)

                            try:
                                note = mw.col.get_note(nid)
                            except Exception:
                                # Note missing -> all its cards are eligible (nothing to skip)
                                for cid, _ in cid_ord_list:
                                    final_ids.append(cid)
                                yield ("note", 0, 0)
                                continue

                            # Fast prefilter: if no ai-hints marker at all, skip parsing
                            try:
                                fields = getattr(note, "fields", None)
                                if fields is None and hasattr(note, "values"):
                                    fields = list(note.values())
                                has_marker = False
                                if isinstance(fields, (list, tuple)):
                                    for f in fields:
                                        if isinstance(f, str) and "ai-hints-json" in f:
                                            has_marker = True
                                            break
                                if not has_marker:
                                    for cid, _ in cid_ord_list:
                                        final_ids.append(cid)
                                    yield ("note", 0, 0)
                                    continue
                            except Exception:
                                pass

                            # Per-card check reusing the same note object
                            for cid, ord_ in cid_ord_list:
                                # Lightweight fake card for parser matching
                                class _FC:
                                    __slots__ = ("id","ord","nid","_note")
                                    def __init__(self, _id,_ord,_nid,_note):
                                        self.id=_id; self.ord=_ord; self.nid=_nid; self._note=_note
                                    def note(self): return self._note
                                fc = _FC(cid, ord_, nid, note)
                                try:
                                    block = _parser.find_hints_block(note, fc) if _parser else None
                                    has_hints = bool(block)
                                except Exception:
                                    # Fallback to legacy helper
                                    try:
                                        from ..reviewer_hooks import card_has_hints as _ch
                                        has_hints = bool(_ch(fc))
                                    except Exception:
                                        has_hints = False

                                should_process = not has_hints
                                if should_process:
                                    # Already marked skipped (manual or auto): not
                                    # missing, so don't re-queue it every bulk run.
                                    try:
                                        if _parser is not None and _parser.is_card_skipped(note, fc):
                                            should_process = False
                                    except Exception:
                                        pass
                                if has_hints and _need_version:
                                    try:
                                        # Inline version extraction without extra DB hop
                                        import re as _re, html as _html
                                        from ..card_parser import _safe_loads
                                        saved_ver = ""
                                        for fval in (fields or []):
                                            if not isinstance(fval, str):
                                                continue
                                            from ..card_parser import _iter_hint_blocks as _cp_iter_hint_blocks
                                            for _bm in _cp_iter_hint_blocks(fval):
                                                raw = _html.unescape(_bm.group(1) or "")
                                                try:
                                                    parsed = _safe_loads(raw)
                                                except Exception:
                                                    continue
                                                if isinstance(parsed, dict):
                                                    card_key = f"c{ord_+1}"
                                                    if card_key in parsed and isinstance(parsed[card_key], dict):
                                                        saved_ver = str(parsed[card_key].get("_version",""))
                                                        break
                                                    elif "_version" in parsed:
                                                        saved_ver = str(parsed.get("_version",""))
                                                        break
                                            if saved_ver:
                                                break
                                        if _v_lt and _v_lt(saved_ver, min_ver):
                                            should_process = True
                                    except Exception:
                                        pass

                                if should_process:
                                    final_ids.append(cid)
                                else:
                                    skipped_count += 1
                                    if skipped_count < 5:
                                        logger.debug(f"AI-Hints Batch: Skipping card {cid} (already has hints).")

                            yield ("note", processed_notes, processed_cards)
                        # Orphan cids that had no cards row (deleted) - treat via fallback
                        for cid in orphan_cids:
                            processed_cards += 1
                            # Let legacy path decide (will be skipped if card missing)
                            try:
                                from ..reviewer_hooks import _get_card_from_collection, card_has_hints
                                c = _get_card_from_collection(cid)
                                if not c:
                                    yield ("note", 0, 0)
                                    continue
                                has_hints = card_has_hints(c)
                                should_process = not has_hints
                                if should_process:
                                    try:
                                        if _parser is not None and _parser.is_card_skipped(c.note(), c):
                                            should_process = False
                                    except Exception:
                                        pass
                                if has_hints and _need_version:
                                    from ..reviewer_hooks import _card_saved_version, _version_less_than
                                    if _version_less_than(_card_saved_version(c), min_ver):
                                        should_process = True
                                if should_process:
                                    final_ids.append(cid)
                                else:
                                    skipped_count += 1
                            except Exception:
                                final_ids.append(cid)

                            yield ("card", processed_cards, processed_cards)
                        return (final_ids, skipped_count)
                    def _fallback_scan_gen():
                        from ..reviewer_hooks import (
                            _get_card_from_collection,
                            card_has_hints,
                            _card_saved_version,
                            _version_less_than,
                        )
                        final_ids = []
                        skipped_count = 0
                        for i, cid in enumerate(source_cids):
                            c = _get_card_from_collection(cid)
                            if not c:
                                yield ("note", 0, 0)
                                continue
                            has_hints = card_has_hints(c)
                            should_process = not has_hints
                            if should_process:
                                try:
                                    if _parser is not None and _parser.is_card_skipped(c.note(), c):
                                        should_process = False
                                except Exception:
                                    pass
                            if has_hints and use_ver_gate and min_ver:
                                saved_ver = _card_saved_version(c)
                                if _version_less_than(saved_ver, min_ver):
                                    should_process = True
                            if should_process:
                                final_ids.append(cid)
                            else:
                                skipped_count += 1
                            yield ("card", len(source_cids), len(source_cids))
                        return (final_ids, skipped_count)
                    scan_gen = _fast_scan_gen()
                    scan_mode = {"mode": "fast"}

                    def _scan_chunk():
                        nonlocal scan_gen
                        try:
                            from aqt.qt import sip as _sip
                            if _sip.isdeleted(self) or _sip.isdeleted(progress):
                                return
                        except Exception:
                            pass
                        if not getattr(mw, "col", None):
                            try:
                                progress.close()
                            except Exception:
                                pass
                            return
                        if progress.wasCanceled():
                            logger.info("AI-Hints Batch: Scanning canceled by user.")
                            progress.close()
                            return
                        deadline = time.monotonic() + 0.008
                        _b = 0
                        while time.monotonic() < deadline:
                            try:
                                _kind, _a, _b = next(scan_gen)
                            except StopIteration as _done:
                                progress.setValue(len(source_cids))
                                try:
                                    progress.close()
                                except Exception:
                                    pass
                                _fid, _skip = _done.value
                                logger.info(f"AI-Hints Batch Filtering: Filtered {len(source_cids)} cards -> {len(_fid)} cards to process ({_skip} skipped).")
                                _continue_after_scan(_fid, _skip)
                                return
                            except Exception as _e:
                                if scan_mode["mode"] == "fast":
                                    logger.warning(f"AI-Hints Batch fast scan failed ({_e}), falling back to per-card scan.")
                                    scan_gen = _fallback_scan_gen()
                                    scan_mode["mode"] = "fallback"
                                    break
                                logger.error(f"Config UI Batch Start Master Error: {_e}")
                                try:
                                    progress.close()
                                except Exception:
                                    pass
                                info(f"Launch failed: {_e}")
                                return
                            progress.setValue(min(_b, len(source_cids)))
                        progress.setLabelText(f"Scanning deck for eligible cards... ({min(_b, len(source_cids))}/{len(source_cids)} cards)")
                        QTimer.singleShot(0, _scan_chunk)

                    QTimer.singleShot(0, _scan_chunk)
                    return
                else:
                    final_ids = list(source_cids)
                    _continue_after_scan(final_ids, 0)
            except Exception as e:
                logger.error(f"Config UI Batch Start Master Error: {e}")
                info(f"Launch failed: {e}")


        if hasattr(self, "selected_card_ids") and self.selected_card_ids:
            source_cids = list(self.selected_card_ids)
            deck_name = "Selected Cards"
        else:
            # Traditional deck-based search
            if not self.rb_native_async.isChecked() and not batch_manager.local_queue_active and batch_manager.local_queue:
                count = len(batch_manager.local_queue)

                def _resume_old():
                    started = batch_manager.start_local_sequential_queue(card_ids=None)
                    if started:
                        QTimer.singleShot(500, lambda _fn=self._focus_batch_log, _o=self: _safe_timer_call(_fn, _o))
                        self._on_batch_method_changed()

                def _discard_and_fresh():
                    batch_manager.stop_local_queue()
                    _fresh_start(True)

                from .main_dialog import _confirm_modeless
                _confirm_modeless(
                    self, "AI-Hints",
                    f"💾 **UNFINISHED BATCH DETECTED**\n\n"
                    f"Found {count} cards waiting from your previous session.\n\n"
                    f"Proceed to RESUME processing these cards.\n"
                    f"Cancel to DISCARD the old queue and start a fresh batch.",
                    _resume_old, on_cancel=_discard_and_fresh)
                return
            _from_deck = True
        _fresh_start(_from_deck)
    def _open_batch_cards_in_browser(self, card_ids):
        """Show the exact queued cards in Anki's Browser. Never touches the
        confirm dialog or the pending scan, so no rescan is needed."""
        if not card_ids:
            return
        try:
            from aqt import dialogs
            query = "cid:" + ",".join(map(str, card_ids))
            browser = dialogs.open("Browser", mw)
            try:
                browser.search_for(query)
            except AttributeError:
                try:
                    browser.search(query)
                except (AttributeError, TypeError):
                    try:
                        try:
                            browser.form.searchEdit.lineEdit().setText(query)
                        except AttributeError:
                            browser.form.searchEdit.setText(query)
                        try:
                            browser.search()
                        except (AttributeError, TypeError):
                            browser.onSearchActivated()
                    except Exception:
                        pass
            # No setFocus/activateWindow/raise_: never steal focus from the
            # user's current app or yank the Browser to the foreground.
        except Exception as e:
            logger.error(f"Failed to open batch cards in browser: {e}")

    def _finish_batch_start(self):
        """Proceed handler for the modeless confirm dialog. Consumes the
        stashed scan result — the dialog stays open for View clicks and is
        already accepted by the time this runs."""
        from ..batch_manager import batch_manager
        pending = getattr(self, "_pending_batch", None) or {}
        self._pending_batch = None
        chunked_ids = pending.get("chunked_ids", [])
        deck_name = pending.get("deck_name", "")
        record_cursor = pending.get("record_cursor", False)
        is_native = pending.get("is_native", False)
        force = pending.get("force", False)
        if not chunked_ids:
            return
        try:
            # Save configuration automatically to persist all settings from UI to disk before starting
            if hasattr(self, "save_config"):
                saved = self.save_config(close=False)
                if saved is False:
                    raise RuntimeError("Configuration could not be saved; batch was not started.")

            combo_idx = self.batch_provider_cb.currentIndex()
            prov_override = None
            if combo_idx > 0:
                prov_override = self.batch_provider_cb.itemData(combo_idx)

            chosen_model = self.batch_model_cb.currentText().strip()
            model_override = None
            if chosen_model and "⚡" not in chosen_model:
                 model_override = chosen_model

            config = self.config.copy()
            # The dialog now keeps self.config in sync with the normalized
            # persisted config. Keep the UI's batch toggles from this snapshot.
            config["multithread_providers"] = self.batch_multithread_cb.isChecked()
            config["batch_sync_after"] = self.batch_sync_after_cb.isChecked()
            config["batch_prevent_sleep"] = self.batch_prevent_sleep_cb.isChecked()
            if force:
                # Forced run: ignore offline detection so wrongly-parked
                # 🌐 Offline queues proceed. Transient, not saved.
                config["ignore_network_checks"] = True
                logger.info("AI-Hints Batch: force start — readiness + offline checks bypassed for this run.")
            target_prov = prov_override or config.get("ai_provider", "openai")

            if model_override:
                 current_models = config.get("models", {})
                 if not isinstance(current_models, dict): current_models = {}
                 else: current_models = current_models.copy()
                 current_models[target_prov] = model_override
                 config["models"] = current_models
                 logger.info(f"Applying transient Batch Model Override: {target_prov} -> {model_override}")

            from ..ai_client import AIClient

            client = AIClient(config)
            if not force and not client.has_any_ready_provider():
                 info("No configured API Keys found! Visit Provider settings first.")
                 return

            if not is_native:
                started = batch_manager.start_local_sequential_queue(
                    chunked_ids,
                    config,
                    provider_override=prov_override
                )
                if started:
                    if record_cursor:
                        self._record_batch_scan_cursor(deck_name)
                    self.selected_card_ids = None
                    self.batch_deck_chooser.setEnabled(True)
                    self.batch_deck_chooser.setEditable(True)
                    self._refresh_deck_list()
                    QTimer.singleShot(500, lambda _fn=self._focus_batch_log, _o=self: _safe_timer_call(_fn, _o))
                return

            else:
                target_prov = prov_override or "gemini"
                if target_prov != "gemini":
                    info(f"❌ Native Cloud Batch is currently NOT supported for provider '{target_prov.upper()}'.\n\nPlease either select 'Gemini' OR switch your Method back to 'Sequential Local Queue'.")
                    return

                from ..card_parser import CardParser
                from ..reviewer_hooks import _get_card_from_collection

                parser = CardParser(
                    mathjax_format=config.get("mathjax_format", "delimiters"),
                    fix_latex=config.get("fix_latex", False)
                )

                items = []
                actual_cids = []

                for cid in chunked_ids:
                    try:
                        card = _get_card_from_collection(cid)
                        if not card: continue
                        f, b = parser.get_note_content(card.note(), card)
                        if not f and not b:
                            continue

                        items.append({
                            "key": str(cid),
                            "system_prompt": config.get("system_prompt", ""),
                            "user_prompt": f"FRONT:\n{f}\n\nBACK:\n{b}"
                        })
                        actual_cids.append(cid)
                    except Exception as e:
                        logger.debug(f"AI-Hints: Native batch payload assembly skipped card {cid}: {e}")

                if not items:
                    info("Failed to assemble content payload.")
                    return

                def _bg_run():
                    try:
                        mw.taskman.run_on_main(lambda: tooltip("Transmitting payload to Google..."))
                        resp = client.submit_gemini_batch(items)
                        jname = resp.get("name")
                        if jname:
                            batch_manager.register_job(jname, actual_cids)
                            def _on_success():
                                if record_cursor:
                                    self._record_batch_scan_cursor(deck_name)
                                self.selected_card_ids = None
                                self.batch_deck_chooser.setEnabled(True)
                                self.batch_deck_chooser.setEditable(True)
                                self._refresh_deck_list()
                                self.update_batch_status_tab()
                                info(f"✅ Cloud Batch Initiated: {jname}\nMonitoring setup.")
                            from .main_dialog import _safe_main
                            mw.taskman.run_on_main(lambda: _safe_main(_on_success, self))
                        else:
                            mw.taskman.run_on_main(lambda: info("Unknown transmission fault. No tracking ID returned."))
                    except Exception as e:
                        err_msg = str(e)
                        mw.taskman.run_on_main(lambda msg=err_msg: info(msg))

                threading.Thread(target=_bg_run, daemon=True).start()
        except Exception as e:
            logger.error(f"Config UI Batch Start Master Error: {e}")
            info(f"Launch failed: {e}")
