import os
import json
import time
from aqt import mw
from aqt.utils import askUser
from aqt.qt import *
from ..logger import logger, info, tooltip
from ..ai_client import (
    DEFAULT_MODELS, 
    LEGACY_MODEL_REPLACEMENTS, 
    MODEL_FALLBACKS, 
    PROVIDER_ORDER, 
    AIClient,
    derive_active_provider,
    BUILTIN_PROVIDER_NAMES,
)


def _split_provider_configs(cfg):
    """Custom providers + built-in edits, migrating legacy shadow entries."""
    custom = dict((cfg or {}).get("custom_providers") or {})
    overrides = dict((cfg or {}).get("provider_overrides") or {})
    for name in list(custom):
        if name in BUILTIN_PROVIDER_NAMES:
            overrides.setdefault(name, custom.pop(name))
    return custom, overrides

# Import Tab Mixins
from .tab_general import GeneralTabMixin
from .tab_providers import ProvidersTabMixin
from .tab_advanced import AdvancedTabMixin
from .tab_shortcuts import ShortcutsTabMixin
from .tab_batch import BatchTabMixin
from .tab_support import SupportTabMixin
from .tab_logs import LogTabMixin
from .tab_mobile import MobileTabMixin

# Import Support Widgets
from .widgets import (CustomProviderDialog, ProviderRowWidget, ADDON_PACKAGE,
                      PERSISTENT_TEST_STATUSES, FETCH_CANCELLATIONS,
                      NEWLY_ADDED_MODELS, MISSING_FROM_FETCH,
                      GLOBAL_NEWLY_ADDED_MODELS, GLOBAL_MISSING_FROM_FETCH)
from .tab_providers import (
    cancel_other_model_tests, TEST_CANCELLATIONS,
    DEFAULT_TEST_QUESTION, DEFAULT_TEST_ANSWER,
)
from ..config_io import write_pretty_config_preserve_keys

LAST_ACTIVE_TAB_INDEX = 7  # Fallback static state (Logs is the last tab)

def _set_test_status(status_label, provider, st, tt, col, model_name):
    PERSISTENT_TEST_STATUSES[provider] = (st, tt, col, model_name)
    status_label.setText(st)
    status_label.setToolTip(tt)
    status_label.setStyleSheet(f"font-weight: bold; color: {col}; margin-left: 5px;")

class ConfigDialog(QDialog, GeneralTabMixin, ProvidersTabMixin, AdvancedTabMixin,
                   ShortcutsTabMixin, BatchTabMixin, SupportTabMixin, LogTabMixin,
                   MobileTabMixin):
    
    def __init__(self, parent, card_ids=None, deck_name=None):
        super().__init__(parent)
        self.ui_initializing = True
        self.setWindowTitle("AI-Hints Configuration")
        self.setModal(False)
        self.setMinimumSize(600, 700)
        self.addon_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        
        self.selected_card_ids = card_ids
        self.selected_deck_name = deck_name
        self._deferred_load_done = False
        # Prefer the on-disk meta.json: addonManager.getConfig() falls back to
        # config.json defaults when the addon package name does not resolve to
        # this addon's folder, and a defaults-based snapshot would then destroy
        # the user's real config on the next save.
        from ..config_io import read_meta_config
        disk_config = read_meta_config()
        if isinstance(disk_config, dict) and disk_config:
            self.config = self._normalize_config(disk_config)
        else:
            self.config = self._normalize_config(mw.addonManager.getConfig(ADDON_PACKAGE) or {})
        
        # Load default config for restoration
        try:
            with open(os.path.join(self.addon_dir, "config.json"), "r", encoding="utf-8") as f:
                self.default_config = json.load(f)
        except Exception as e:
            logger.error(f"Could not load default config: {e}")
            self.default_config = {}

        self.custom_providers_data, self.provider_overrides_data = _split_provider_configs(self.config)
        self.local_providers_data = (self.config.get("local_providers", {}) or {}).copy()
        
        NEWLY_ADDED_MODELS.clear()
        MISSING_FROM_FETCH.clear()
        GLOBAL_NEWLY_ADDED_MODELS.clear()
        GLOBAL_MISSING_FROM_FETCH.clear()
        
        self.setup_ui()
        if hasattr(self, "raw_toggle"):
            self.raw_toggle.toggled.connect(self._on_raw_toggle_changed)
        # Defer config loading so the dialog appears immediately; tabs are
        # built (and their config applied) shortly after via lazy loading.
        QTimer.singleShot(0, self._deferred_load_config)

        self._migration_running = False
        self._migration_stop_requested = False

        # Live Log Timer
        self.log_timer = QTimer(self)
        self.log_timer.timeout.connect(self.load_log)
        
        # Batch Status Timer
        self.batch_timer = QTimer(self)
        self.batch_timer.timeout.connect(self.update_batch_status_tab)
        
        # Provider Status Timer
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.update_provider_status)
        
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.ui_initializing = False

        # Wire the "Update Now" button for model lists (if present).
        if hasattr(self, "update_models_now_btn"):
            self.update_models_now_btn.clicked.connect(self._update_models_now)

        # Unsaved-changes tracking for the close warning.
        self._dirty = False
        self._connect_dirty_tracking()

        # Defer initial tab handler so it runs AFTER the dialog is displayed.
        # Running it synchronously here would call load_log() (file I/O) on the
        # main thread during construction, causing Anki to freeze.
        QTimer.singleShot(0, lambda: self.on_tab_changed(self.tabs.currentIndex()))

    def _mark_dirty(self, *args):
        self._dirty = True

    def _connect_dirty_tracking(self):
        """Mark the dialog as dirty when the user edits any config control."""
        for i in range(self.tabs.count()):
            tab = self.tabs.widget(i)
            if tab is None:
                continue
            # The live Logs tab updates its text constantly; ignore it.
            if self.tabs.tabText(i) == "Logs":
                continue
            for w in tab.findChildren(QWidget):
                try:
                    if isinstance(w, QCheckBox):
                        w.toggled.connect(self._mark_dirty)
                    elif isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit, QKeySequenceEdit)):
                        if hasattr(w, "isReadOnly") and w.isReadOnly():
                            continue
                        w.textChanged.connect(self._mark_dirty)
                    elif isinstance(w, QComboBox):
                        w.currentIndexChanged.connect(self._mark_dirty)
                        w.currentTextChanged.connect(self._mark_dirty)
                    elif isinstance(w, (QSpinBox, QDoubleSpinBox, QDateTimeEdit)):
                        w.valueChanged.connect(self._mark_dirty)
                except Exception:
                    pass


    def _connect_dirty_tracking_for_tab(self, tab):
        """Connect dirty tracking for widgets in a single tab."""
        if tab is None:
            return
        # The live Logs tab updates its text constantly; ignore it.
        tab_text = ""
        try:
            idx = self.tabs.indexOf(tab)
            if idx >= 0:
                tab_text = self.tabs.tabText(idx)
        except Exception:
            pass
        if tab_text == "Logs":
            return
        for w in tab.findChildren(QWidget):
            try:
                if isinstance(w, QCheckBox):
                    w.toggled.connect(self._mark_dirty)
                elif isinstance(w, (QLineEdit, QTextEdit, QPlainTextEdit, QKeySequenceEdit)):
                    if hasattr(w, "isReadOnly") and w.isReadOnly():
                        continue
                    w.textChanged.connect(self._mark_dirty)
                elif isinstance(w, QComboBox):
                    w.currentIndexChanged.connect(self._mark_dirty)
                    w.currentTextChanged.connect(self._mark_dirty)
                elif isinstance(w, (QSpinBox, QDoubleSpinBox, QDateTimeEdit)):
                    w.valueChanged.connect(self._mark_dirty)
            except Exception:
                pass
    def reject(self):
        super().reject()

    def closeEvent(self, event):
        # Stop periodic timers: the dialog is hidden (not deleted) on
        # close, so a still-running log/batch/status timer would keep
        # firing on an invisible dialog for the rest of the session.
        for _timer_name in ("log_timer", "batch_timer", "status_timer"):
            _timer = getattr(self, _timer_name, None)
            if _timer is not None:
                try:
                    _timer.stop()
                except Exception:
                    pass
        event.accept()

    def set_selected_cards(self, card_ids):
        """External hook to pass cards from browser into the Batch tab."""
        self.selected_card_ids = card_ids
        if hasattr(self, "update_batch_ui_for_selection"):
            self.update_batch_ui_for_selection()

    def on_tab_changed(self, index):
        tab_name = self.tabs.tabText(index)
        
        # Handle Log timer
        if tab_name == "Logs":
            self.load_log()
            self.log_timer.start(1000)
            if hasattr(self, "live_label"):
                self.live_label.setVisible(True)
        else:
            self.log_timer.stop()
            if hasattr(self, "live_label"):
                self.live_label.setVisible(False)
                
        # Handle Batch timer
        if tab_name == "Batch Generation":
            self.update_batch_status_tab()
            self.batch_timer.start(5000) # Update batch list every 5 seconds when viewing
        else:
            self.batch_timer.stop()

        # Handle Provider Status timer
        if tab_name == "AI Providers":
            self.update_provider_status()
            self.status_timer.start(3000) # Update status every 3 seconds
        else:
            self.status_timer.stop()

    def update_provider_status(self):
        """Proxy integration removed; keep this as a no-op for compatibility."""
        return

    def setup_ui(self):

        layout = QVBoxLayout()
        self.tabs = QTabWidget()
        
        # Lazy tab builders: build each tab on first selection to avoid
        # paying the construction cost of all 8 tabs up front (the Providers
        # tab alone is ~3000 lines).  Only the initially selected tab and its
        # immediate neighbours are built eagerly.
        self._tab_builders = [
            ("General", self._create_general_tab),
            ("AI Providers", self._create_providers_tab),
            ("Advanced", self._create_advanced_tab),
            ("Shortcuts", self._create_shortcuts_tab),
            ("Batch Generation", self._create_batch_tab),
            ("Mobile Support", self._create_mobile_tab),
            ("Support Authors", self._create_support_tab),
            ("Logs", self._create_log_tab),
        ]
        self._tab_widgets = [None] * len(self._tab_builders)
        self._tab_built = [False] * len(self._tab_builders)

        # Restore the last tab by NAME so adding/removing tabs can never shift
        # the saved position. Older numeric values are indices in the current
        # layout — used as-is, never re-shifted on every open.
        saved = self.config.get("last_active_tab", "General")
        if isinstance(saved, (int, float)) or (isinstance(saved, str) and str(saved).isdigit()):
            saved_index = int(saved)
        else:
            saved_index = next(
                (i for i, (name, _) in enumerate(self._tab_builders) if name == saved), 0
            )
        if not (0 <= saved_index < len(self._tab_builders)):
            saved_index = 0

        # Build the selected tab + adjacent tabs eagerly so switching is instant.
        for idx in {saved_index, max(0, saved_index - 1), min(len(self._tab_builders) - 1, saved_index + 1)}:
            self._ensure_tab_built(idx)

        # Add placeholder tabs for the rest (built on demand).
        for idx, (name, _) in enumerate(self._tab_builders):
            if self._tab_widgets[idx] is not None:
                self.tabs.addTab(self._tab_widgets[idx], name)
            else:
                placeholder = QWidget()
                placeholder.setLayout(QVBoxLayout())
                placeholder.layout().addWidget(QLabel(f"Loading {name}..."))
                self.tabs.addTab(placeholder, name)

        if 0 <= saved_index < self.tabs.count():
             self.tabs.setCurrentIndex(saved_index)

        self.tabs.currentChanged.connect(self._on_lazy_tab_changed)
        
        # Set tracking connector
        self.tabs.currentChanged.connect(self._on_tab_changed_tracker)

        layout.addWidget(self.tabs)
        
        # Bottom Action Bar
        btn_layout = QHBoxLayout()
        
        restore_btn = QPushButton("Restore Defaults")
        restore_btn.setToolTip("Restores default values ONLY for the currently selected tab.")
        restore_btn.clicked.connect(self.on_restore_current_tab)
        btn_layout.addWidget(restore_btn)

        stop_all_btn = QPushButton("🛑 Stop All")
        stop_all_btn.setToolTip("Emergency stop for all background tasks and batch generations.")
        stop_all_btn.setStyleSheet("color: white; background-color: #d9534f; font-weight: bold; padding: 3px 10px;")
        stop_all_btn.clicked.connect(self.emergency_stop)
        btn_layout.addWidget(stop_all_btn)

        btn_layout.addStretch()
        
        save_only_btn = QPushButton("Save")
        save_only_btn.setToolTip("Saves configuration and syncs mobile without closing the window.")
        save_only_btn.clicked.connect(lambda: self.save_config(close=False))
        save_only_btn.setDefault(True)
        btn_layout.addWidget(save_only_btn)

        save_close_btn = QPushButton("Save && Close")
        save_close_btn.setToolTip("Saves configuration and syncs mobile, then closes the window.")
        save_close_btn.clicked.connect(lambda: self.save_config(close=True))
        btn_layout.addWidget(save_close_btn)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setToolTip("Close without saving.")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        layout.addLayout(btn_layout)

        # Migration Progress Section (Hidden by default)
        self.mig_progress_box = QGroupBox("Collection Migration Progress")
        self.mig_progress_box.setVisible(False)
        mig_prog_layout = QVBoxLayout()
        
        self.mig_progress_bar = QProgressBar()
        self.mig_progress_bar.setRange(0, 100)
        mig_prog_layout.addWidget(self.mig_progress_bar)
        
        mig_status_layout = QHBoxLayout()
        self.mig_status_label = QLabel("Scanning collection...")
        mig_status_layout.addWidget(self.mig_status_label)
        
        mig_status_layout.addStretch()
        
        self.mig_stop_btn = QPushButton("🛑 Stop Migration")
        self.mig_stop_btn.clicked.connect(self.stop_migration)
        mig_status_layout.addWidget(self.mig_stop_btn)
        
        mig_prog_layout.addLayout(mig_status_layout)
        self.mig_progress_box.setLayout(mig_prog_layout)
        layout.addWidget(self.mig_progress_box)

        self.setLayout(layout)

        # Apply initial selection if any
        if self.selected_card_ids:
            QTimer.singleShot(100, self.update_batch_ui_for_selection)

    def _on_raw_toggle_changed(self, checked):
        """The raw editor must show current state, not the load-time snapshot."""
        if not checked:
            return
        config = dict(self.config)
        config["model_variants"] = self.model_variants_data
        self.raw_editor.setPlainText(json.dumps(config, indent=4, ensure_ascii=False))

    def _deferred_load_config(self):
        """Build all tabs and load config into them after the dialog is shown."""
        for idx in range(len(self._tab_builders)):
            self._ensure_tab_built(idx)
        self.load_config_into_ui()
        self._deferred_load_done = True

    def load_config_into_ui(self):
        """Load configuration values into UI elements."""
        c = self.config
        # Provider rows read these during construction — assign before
        # refresh_custom_list() builds them.
        self.model_fallbacks_data = (c.get("model_fallbacks", {}) or {}).copy()
        disabled_models = c.get("disabled_fallback_models", {}) or {}
        if not isinstance(disabled_models, dict):
            disabled_models = {}
        self.disabled_fallback_models_data = disabled_models.copy()
        transient_skip = c.get("transient_skip_providers", {}) or {}
        if not isinstance(transient_skip, dict):
            transient_skip = {}
        self.transient_skip_data = {p: list(v or []) for p, v in transient_skip.items()}
        self.refresh_custom_list()
        self.options_count_sb.setValue(c.get("options_count", 4))
        self.fix_latex_cb.setChecked(c.get("fix_latex", False))
        self.answer_display_position_cb.setCurrentText(c.get("answer_display_position", "between"))
        self.show_hints_cb.setChecked(c.get("show_hints_button", True))
        self.show_options_cb.setChecked(c.get("show_options_button", True))
        self.show_on_card_cb.setChecked(c.get("show_on_card", True))
        if hasattr(self, "show_in_bottom_bar_cb"):
            self.show_in_bottom_bar_cb.setChecked(c.get("show_in_bottom_bar", False))
        if hasattr(self, "show_in_popup_cb"):
            self.show_in_popup_cb.setChecked(c.get("show_in_popup", False))
        
        if hasattr(self, 'auto_clear_cb'):
            self.auto_clear_cb.setChecked(c.get("auto_clear_logs", True))
        if hasattr(self, 'debug_logging_cb'):
            self.debug_logging_cb.setChecked(c.get("debug_logging", False))
            
        self.auto_generate_new_cb.setChecked(c.get("auto_generate_new", False))
        self.auto_regenerate_if_modified_cb.setChecked(c.get("auto_regenerate_if_modified", False))
        self.auto_regenerate_if_modified_cb.setEnabled(self.auto_generate_new_cb.isChecked())
        self.auto_regenerate_all_cb.setChecked(c.get("auto_regenerate_all", False))
        self.auto_regenerate_all_cb.setEnabled(self.auto_generate_new_cb.isChecked())
        auto_gen_on = self.auto_generate_new_cb.isChecked()
        self.auto_regenerate_old_version_cb.setChecked(c.get("auto_regenerate_if_old_version", False))
        self.auto_regenerate_old_version_cb.setEnabled(auto_gen_on)
        self.auto_regenerate_min_version_edit.setText(c.get("auto_regenerate_min_version", ""))
        self.auto_regenerate_min_version_edit.setEnabled(
            auto_gen_on and self.auto_regenerate_old_version_cb.isChecked()
        )
        self.auto_regenerate_old_time_cb.setChecked(c.get("auto_regenerate_if_old_time", False))
        self.auto_regenerate_old_time_cb.setEnabled(auto_gen_on)
        self.auto_regenerate_min_time_edit.setText(c.get("auto_regenerate_min_time", ""))
        self.auto_regenerate_min_time_edit.setEnabled(
            auto_gen_on and self.auto_regenerate_old_time_cb.isChecked()
        )
        self.pre_generate_next_cb.setChecked(c.get("pre_generate_next", True))
        self.pre_generate_next_cb.setEnabled(auto_gen_on)
        self.pre_generate_count_spin.setValue(c.get("pre_generate_count", 3))
        self.pre_generate_count_spin.setEnabled(auto_gen_on and self.pre_generate_next_cb.isChecked())
        if hasattr(self, "pregen_direct_save_cb"):
            self.pregen_direct_save_cb.setChecked(c.get("pregen_direct_save", False))
            self.pregen_direct_save_cb.setEnabled(auto_gen_on and self.pre_generate_next_cb.isChecked())

        self.generate_hints_enabled_cb.setChecked(c.get("generate_hints_enabled", True))
        self.generate_options_enabled_cb.setChecked(c.get("generate_options_enabled", True))
        self.mnemonic_hint_enabled_cb.setChecked(c.get("mnemonic_hint_enabled", False))
        
        self.auto_show_hints_cb.setChecked(c.get("auto_show_hints", True))
        self.auto_show_options_cb.setChecked(c.get("auto_show_options", True))
        self.auto_show_hints_answer_cb.setChecked(c.get("auto_show_hints_answer", True))
        self.auto_show_options_answer_cb.setChecked(c.get("auto_show_options_answer", True))
        if hasattr(self, "options_before_hints_cb"):
            self.options_before_hints_cb.setChecked(c.get("options_before_hints", True))
        if hasattr(self, "rate_good_on_correct_cb"):
            self.rate_good_on_correct_cb.setChecked(c.get("rate_good_on_correct", False))
            self.rate_good_delay_spin.setValue(c.get("rate_good_delay_ms", 0) / 1000.0)
            self.rate_good_delay_spin.setEnabled(self.rate_good_on_correct_cb.isChecked())
        if hasattr(self, "rate_again_on_wrong_cb"):
            self.rate_again_on_wrong_cb.setChecked(c.get("rate_again_on_wrong", False))
            self.rate_again_delay_spin.setValue(c.get("rate_again_delay_ms", 1000) / 1000.0)
            self.rate_again_delay_spin.setEnabled(self.rate_again_on_wrong_cb.isChecked())
        if hasattr(self, "tag_hinted_notes_cb"):
            self.tag_hinted_notes_cb.setChecked(c.get("tag_hinted_notes", True))
            self.hint_tag_edit.setText(c.get("hint_tag", "ai-hints"))
            self.hint_tag_edit.setEnabled(self.tag_hinted_notes_cb.isChecked())
        if hasattr(self, "auto_update_models_cb"):
            self.auto_update_models_cb.setChecked(c.get("auto_update_models", True))
        if hasattr(self, "tag_skipped_notes_cb"):
            self.tag_skipped_notes_cb.setChecked(c.get("tag_skipped_notes", True))
            self.skip_tag_edit.setText(c.get("skip_tag", "ai-hints::skipped"))
            self.skip_tag_edit.setEnabled(self.tag_skipped_notes_cb.isChecked())
        self.manual_show_hints_cb.setChecked(c.get("manual_show_hints", True))
        self.manual_show_options_cb.setChecked(c.get("manual_show_options", False))
        if hasattr(self, "maint_only_modified_cb"):
            self.maint_only_modified_cb.setChecked(c.get("maint_only_modified", True))
        
        shortcuts = c.get("shortcuts", {}) or {}
        # Parse primary shortcuts modifier
        prim_mods = [m.strip().lower() for m in shortcuts.get("modifier", "alt").split("+") if m.strip()]
        self.mod_ctrl.setChecked("ctrl" in prim_mods)
        self.mod_alt.setChecked("alt" in prim_mods)
        self.mod_shift.setChecked("shift" in prim_mods)
        self.mod_meta.setChecked("meta" in prim_mods)

        for key, edit in self.shortcut_edits.items():
            edit.setText(shortcuts.get(key, ""))
        
        # Parse options selection modifier
        opt_mods = [m.strip().lower() for m in shortcuts.get("select-options-modifier", "none").split("+") if m.strip()]
        self.opt_ctrl.setChecked("ctrl" in opt_mods)
        self.opt_alt.setChecked("alt" in opt_mods)
        self.opt_shift.setChecked("shift" in opt_mods)
        self.opt_meta.setChecked("meta" in opt_mods)

        self.select_options_keys_edit.setText(shortcuts.get("select-options-keys", "1-9"))

        keys = c.get("api_keys", {}) or {}
        for p, edit in self.api_key_edits.items():
            edit.setText(keys.get(p, ""))
        models = c.get("models", {}) or {}
        for p, edit in self.model_edits.items():
            model_name = models.get(p, DEFAULT_MODELS.get(p, ""))
            if edit.findText(model_name) == -1:
                edit.addItem(model_name)
            edit.setCurrentText(model_name)

        # Mobile Support Tab
        self.mobile_emojis_cb.setChecked(c.get("mobile_use_emojis", False))
        self.mobile_extra_cb.setChecked(c.get("mobile_show_extra_buttons", False))
        self.update_mobile_script_view()

        # AI Provider Logic (fallback/disabled maps already assigned at the
        # top of load_config_into_ui so provider rows can read them)

        self.global_model_priority_data = list(c.get("global_model_priority", []))
        self.disabled_global_model_priority_data = list(c.get("disabled_global_model_priority", []))
        self.local_providers_data = (c.get("local_providers", {}) or {}).copy()
        self.custom_providers_data, self.provider_overrides_data = _split_provider_configs(c)
        self.model_timeouts_data = (c.get("model_timeouts", {}) or {}).copy()
        self.global_model_timeouts_data = (c.get("global_model_timeouts", {}) or {}).copy()
        # Per-model overrides are edited inside the two fallback dialogs and
        # stored here; the standalone Model Variants table was removed.
        self.model_variants_data = (c.get("model_variants", {}) or {}).copy()
        self.fallback_column_order = list(c.get("fallback_column_order") or [])
        self.global_fallback_column_order = list(c.get("global_fallback_column_order") or [])
        self.advanced_fallback_cb.setChecked(c.get("use_global_model_priority", False))
        self.update_fallback_ui_states()
        if hasattr(self, "refresh_local_providers_list"):
            self.refresh_local_providers_list()
        
        self.system_prompt_edit.setPlainText(c.get("additional_system_instructions", ""))
        
        from .tab_providers import DEFAULT_TEST_QUESTION, DEFAULT_TEST_ANSWER
        self.test_question_edit.setText(c.get("test_question_front", DEFAULT_TEST_QUESTION))
        self.test_answer_edit.setText(c.get("test_question_back", DEFAULT_TEST_ANSWER))
        
        self.raw_editor.setPlainText(json.dumps(c, indent=4))
        
        if hasattr(self, "cooldown_spin"):
            self.cooldown_spin.setValue(c.get("model_cooldown_minutes", 10))
            
        if hasattr(self, "backoff_spin"):
            self.backoff_spin.setValue(c.get("rate_limit_backoff_seconds", 2))

        if hasattr(self, "ignore_net_cb"):
            self.ignore_net_cb.setChecked(c.get("ignore_network_checks", False))
            
        if hasattr(self, "timeout_spin"):
            self.timeout_spin.setValue(c.get("request_timeout", 60))
            
        if hasattr(self, "pregen_timeout_spin"):
            self.pregen_timeout_spin.setValue(c.get("pregen_request_timeout", 60))
        if hasattr(self, "batch_timeout_spin"):
            self.batch_timeout_spin.setValue(c.get("batch_request_timeout", 120))
        if hasattr(self, "batch_linger_cb"):
            self.batch_linger_cb.setChecked(c.get("batch_linger_on_timeout", False))
        if hasattr(self, "provider_timeout_spins"):
            for provider, spin in self.provider_timeout_spins.items():
                spin.setValue(int((c.get("provider_timeouts", {}) or {}).get(provider, 0) or 0))
            
        if hasattr(self, "font_size_combo"):
            font_size = c.get("hints_font_size", "")
            if not font_size:
                font_size = "inherit"
            self.font_size_combo.setCurrentText(font_size)
        
        if hasattr(self, "refresh_blacklist_list"):
            self.refresh_blacklist_list()
            
        if hasattr(self, "batch_limit_spin"):
            self.batch_limit_spin.setValue(c.get("batch_limit", 1000))
        if hasattr(self, "batch_multithread_cb"):
            self._suppress_multithread_touch = True
            try:
                self.batch_multithread_cb.setChecked(c.get("multithread_providers", True))
            finally:
                self._suppress_multithread_touch = False
            self._multithread_user_touched = False
        if hasattr(self, "batch_full_scan_cb"):
            self.batch_full_scan_cb.setChecked(c.get("batch_full_scan", False))
        if hasattr(self, "batch_sync_after_cb"):
            self.batch_sync_after_cb.setChecked(c.get("batch_sync_after", True))
        if hasattr(self, "batch_prevent_sleep_cb"):
            self.batch_prevent_sleep_cb.setChecked(c.get("batch_prevent_sleep", False))

    def _update_models_now(self):
        """Manually trigger a model-list fetch + prune in the background."""
        import threading

        def _tooltip(msg):
            try:
                from aqt import mw as _mw
                if _mw is not None and getattr(_mw, "taskman", None) is not None:
                    _mw.taskman.run_on_main(lambda: tooltip(msg))
                    return
            except Exception:
                pass
            # Never call Qt tooltip() from a background thread when taskman is unavailable.
            logger.info(f"AI-Hints model update: {msg}")

        def _run():
            try:
                from ..model_updater import run_auto_update
                summary = run_auto_update(silent=True)
                errors = summary.get("errors", [])
                if errors:
                    _tooltip("Model update had errors: " + "; ".join(str(e) for e in errors[:3]))
                elif summary.get("changed"):
                    removed = summary.get("removed", 0)
                    _tooltip(f"Model lists updated. Pruned {removed} stale entr{'y' if removed == 1 else 'ies'}.")
                else:
                    _tooltip("Model lists checked; nothing to prune.")
            except Exception as e:
                _tooltip(f"Model update failed: {e}")

        threading.Thread(target=_run, daemon=True, name="ai-hints-model-update-now").start()
        try:
            tooltip("Checking model lists in the background...")
        except Exception:
            pass

    def copy_to_clipboard(self, text):
        QApplication.clipboard().setText(text)
        tooltip("Copied to clipboard")

    def refresh_custom_list(self):
        if hasattr(self, "custom_list"):
            self.custom_list.clear()
            self.custom_list.addItems(self.custom_providers_data.keys())

        # 1. Determine priority order first
        custom_names = list(self.custom_providers_data.keys())
        current_priority = []
        current_models_state = {}

        if hasattr(self, 'models_layout') and self.models_layout is not None:
            for i in range(self.models_layout.count()):
                item = self.models_layout.itemAt(i)
                if not item: continue
                w = item.widget()
                if isinstance(w, ProviderRowWidget):
                    current_priority.append(w.provider)
                    current_models_state[w.provider] = w.edit.currentText()

        if not current_priority:
            current_priority = self.config.get("provider_priority", [])
            if not current_priority:
                current_priority = PROVIDER_ORDER + custom_names

        available = set(PROVIDER_ORDER + custom_names)
        new_priority = [p for p in current_priority if p in available]
        for p in PROVIDER_ORDER + custom_names:
            if p not in new_priority:
                new_priority.append(p)

        # 2. (removed Active Provider dropdown; primary is auto-derived)
        # 3. Rebuild Providers Tab layout
        if hasattr(self, 'models_layout') and self.models_layout is not None:
            while self.models_layout.count():
                item = self.models_layout.takeAt(0)
                if item:
                    w = item.widget()
                    if w: w.deleteLater()

            self.model_edits = {}
            self.api_key_edits = {}
            self.provider_widgets = {}
            for p in new_priority:
                w = ProviderRowWidget(p, self)
                if p in current_models_state:
                    w.edit.setCurrentText(current_models_state[p])
                elif p in self.config.get("models", {}):
                    w.edit.setCurrentText(self.config["models"][p])
                self.model_edits[p] = w.edit
                self.provider_widgets[p] = w
                self.models_layout.addWidget(w)
            self.provider_timeout_spins = {p: w.timeout_spin for p, w in self.provider_widgets.items()}
            

    def _ensure_tab_built(self, index):
        """Build a tab on demand if it hasn't been built yet."""
        if index < 0 or index >= len(self._tab_builders):
            return
        if self._tab_built[index]:
            return
        name, builder = self._tab_builders[index]
        try:
            widget = builder()
        except Exception as e:
            logger.error(f"AI-Hints: failed to build tab '{name}': {e}")
            widget = QWidget()
            widget.setLayout(QVBoxLayout())
            widget.layout().addWidget(QLabel(f"Error loading {name}: {e}"))
        self._tab_widgets[index] = widget
        self._tab_built[index] = True
        # Replace placeholder if present
        if index < self.tabs.count():
            # removeTab() on the CURRENT tab shifts the current index to a
            # neighbor (e.g. opening "Batch Generation" from the browser
            # right-click landed on "Mobile Support"). Swap the placeholder
            # with signals blocked and restore the current index afterwards.
            prev_current = self.tabs.currentIndex()
            self.tabs.blockSignals(True)
            try:
                self.tabs.removeTab(index)
                self.tabs.insertTab(index, widget, name)
                if 0 <= prev_current < self.tabs.count():
                    self.tabs.setCurrentIndex(prev_current)
            finally:
                self.tabs.blockSignals(False)
        # Connect dirty tracking for this tab's widgets
        if hasattr(self, "_connect_dirty_tracking_for_tab"):
            self._connect_dirty_tracking_for_tab(widget)

    def _on_lazy_tab_changed(self, index):
        self._ensure_tab_built(index)
        # Also pre-build adjacent tabs for instant switching
        for adj in (index - 1, index + 1):
            if 0 <= adj < len(self._tab_builders):
                QTimer.singleShot(0, lambda a=adj: self._ensure_tab_built(a))
        if hasattr(self, "_on_tab_changed_tracker"):
            self._on_tab_changed_tracker(index)

    def _on_tab_changed_tracker(self, index):
        global LAST_ACTIVE_TAB_INDEX
        LAST_ACTIVE_TAB_INDEX = index
        if index == 2 and hasattr(self, "refresh_blacklist_list"):
            self.refresh_blacklist_list()
        if hasattr(self, 'config'):
            saved_name = self.tabs.tabText(index)
            if self.config.get("last_active_tab") == saved_name:
                return
            self.config["last_active_tab"] = saved_name
            try:
                from ..config_io import write_pretty_config_preserve_keys
                # Persist ONLY the tab name. Writing the whole self.config
                # snapshot here silently saved unsaved edits on every tab
                # switch and rewrote meta.json even when nothing changed.
                write_pretty_config_preserve_keys(
                    ADDON_PACKAGE, {"last_active_tab": saved_name}
                )
            except Exception:
                pass

    def on_delete_binary(self):
        pass

    def on_fetch_all_models(self):
        if getattr(self, "batch_fetch_active", False):
            # Cancel all active fetches
            for provider in list(self.active_batch_providers):
                FETCH_CANCELLATIONS[f"{provider}_main"] = True
            if hasattr(self, "fetch_all_btn"):
                self.fetch_all_btn.setText("Fetch All")
            if hasattr(self, "global_fallback_dlg") and self.global_fallback_dlg:
                self.global_fallback_dlg.list_fetch_btn.setText("Fetch All")
            self.batch_fetch_active = False
            self.active_batch_providers.clear()
            tooltip("Batch model fetch cancelled.")
            return

        # Determine which providers we will fetch for
        providers_to_fetch = []
        for provider, combobox in self.model_edits.items():
            api_key = self.api_key_edits[provider].text().strip() if provider in self.api_key_edits else ""
            if api_key or provider == "local":
                providers_to_fetch.append((provider, combobox))
        
        # Also local
        if hasattr(self, 'local_model_edit'):
            providers_to_fetch.append(("local", self.local_model_edit))

        # Skip disabled providers: they are never used for generation, so
        # refreshing their model lists is pointless API traffic.
        disabled_raw = self.config.get("disabled_providers") or []
        disabled = set(disabled_raw) if isinstance(disabled_raw, list) else set()
        providers_to_fetch = [(p, cb) for p, cb in providers_to_fetch if p not in disabled]

        if not providers_to_fetch:
            tooltip("No enabled providers to fetch.")
            return
            
        self.batch_fetch_active = True
        self.active_batch_providers = {provider for provider, _ in providers_to_fetch}
        if hasattr(self, "fetch_all_btn"):
            self.fetch_all_btn.setText("Stop Fetch All")
        if hasattr(self, "global_fallback_dlg") and self.global_fallback_dlg:
            self.global_fallback_dlg.list_fetch_btn.setText("Stop Fetch All")
        tooltip("Starting batch model fetch...")
        
        def _check_batch_done(provider_done):
            if not getattr(self, "batch_fetch_active", False):
                return
            self.active_batch_providers.discard(provider_done)
            if not self.active_batch_providers:
                self.batch_fetch_active = False
                if hasattr(self, "fetch_all_btn"):
                    self.fetch_all_btn.setText("Fetch All")
                if hasattr(self, "global_fallback_dlg") and self.global_fallback_dlg:
                    self.global_fallback_dlg.list_fetch_btn.setText("Fetch All")
                tooltip("Finished fetching models for all configured providers.")
                
        for provider, combobox in providers_to_fetch:
            # Clear any stale cancel flag for this provider. Do NOT pre-seed
            # `FETCH_CANCELLATIONS[key] = False` here: on_fetch_models treats
            # *any present key* as "user clicked again to cancel" and would
            # return without ever starting the fetch (Stop Fetch All instantly).
            FETCH_CANCELLATIONS.pop(f"{provider}_main", None)
            
            # Find the corresponding fetch button if it exists
            fetch_btn = None
            if provider == "local" and hasattr(self, "local_fetch_btn"):
                fetch_btn = self.local_fetch_btn
            elif hasattr(self, "provider_widgets") and provider in self.provider_widgets:
                fetch_btn = self.provider_widgets[provider].fetch_btn
                
            self.on_fetch_models(provider, combobox, silent=True, fetch_btn=fetch_btn, on_done_callback=_check_batch_done)

    def _local_test_endpoint(self, model_name):
        """Return the active local-provider endpoint for model testing."""
        endpoint = dict(self.config.get("local_endpoint", {}) or {})
        providers = self.local_providers_data or {}

        # Prefer the named legacy/default entry, then the first configured
        # local provider. This keeps tests compatible with both config shapes.
        provider_data = providers.get("local")
        if not provider_data:
            provider_data = next(iter(providers.values()), {}) if providers else {}
        provider_data = provider_data or {}

        endpoint["base_url"] = (
            provider_data.get("url")
            or provider_data.get("base_url")
            or endpoint.get("base_url")
            or "http://localhost:11434/v1"
        )
        endpoint["api_key"] = provider_data.get("api_key", endpoint.get("api_key", ""))
        endpoint["model"] = model_name
        return endpoint

    def on_test_model(self, provider, combobox, status_label=None):
        """Runs a real-world test generation using the currently selected model."""
        model_name = combobox.currentText().strip()
        if not model_name:
            if status_label:
                st, tt, col = "❌ No Model", "Please select or enter a model name first.", "red"
                _set_test_status(status_label, provider, st, tt, col, "")
            else:
                info(f"Please select or enter a model name for {provider.capitalize()} first.")
            return

        api_key = self.api_key_edits[provider].text().strip() if provider in self.api_key_edits else ""
        local_providers = self.local_providers_data or {}
        if not api_key and provider not in ["local"] and provider not in self.custom_providers_data and provider not in local_providers:
            if status_label:
                st, tt, col = "❌ No API Key", "Please enter an API key first.", "red"
                _set_test_status(status_label, provider, st, tt, col, model_name)
            else:
                info(f"Please enter an API key for {provider.capitalize()} first.")
            return

        # Prepare temporary config for the test
        temp_config = self.config.copy()
        # Only override the key when the edit field actually has a value; otherwise
        # keep the saved (correct) key from the config copy.
        if api_key:
            if "api_keys" not in temp_config: temp_config["api_keys"] = {}
            temp_config["api_keys"][provider] = api_key
        # Include in-memory (unsaved) custom/local providers so a freshly added
        # provider tests with the current URL/key before Save.
        if hasattr(self, "local_providers_data"):
            temp_config["local_providers"] = self.local_providers_data
        if hasattr(self, "custom_providers_data"):
            temp_config["custom_providers"] = self.custom_providers_data
        
        if "models" not in temp_config: temp_config["models"] = {}
        temp_config["models"][provider] = model_name

        if provider == "local":
            temp_config["local_endpoint"] = self._local_test_endpoint(model_name)
        
        client = AIClient(temp_config)
        combobox.setEnabled(False)
        if status_label:
            status_label.setText("⏳ Testing...")
            status_label.setToolTip(f"Testing model: {model_name}")
            status_label.setStyleSheet("font-weight: bold; color: orange; margin-left: 5px;")
        else:
            tooltip(f"Testing {provider.capitalize()} model: {model_name}...")

        from .tab_providers import DEFAULT_TEST_QUESTION, DEFAULT_TEST_ANSWER
        snapped_test_front = self.test_question_edit.text().strip() or DEFAULT_TEST_QUESTION
        snapped_test_back = self.test_answer_edit.text().strip() or DEFAULT_TEST_ANSWER

        def _run_test():
            from ..logger import log_context
            log_context.source = "model_test"
            test_front = snapped_test_front
            test_back = snapped_test_back
            try:
                
                # We use generate_options directly to test the full pipeline
                res = client.generate_options(test_front, test_back, override_provider=provider, only_this_provider=True)
                
                def _done():
                    combobox.setEnabled(True)
                    if res and (res.get("hints") or res.get("options")):
                        import json
                        formatted_res = json.dumps(res, indent=2, ensure_ascii=False)
                        if status_label:
                            st, tt, col = "✅ Success", (
                                f"<div style='width: 450px;'>"
                                f"<b>Question:</b> {test_front}<br/>"
                                f"<b>Answer:</b> {test_back}<br/><br/>"
                                f"<b>Model Response:</b><br/>"
                                f"<pre style='font-family: monospace; font-size: 11px; white-space: pre-wrap; word-wrap: break-word;'>{formatted_res}</pre>"
                                f"</div>"
                            ), "green"
                            _set_test_status(status_label, provider, st, tt, col, model_name)
                        else:
                            info(f"✅ Success! {provider.capitalize()} is working.\n\n"
                                 f"Model: {model_name}\n"
                                 f"Result: Generated {len(res.get('hints', []))} hints and {len(res.get('options', []))} options.")
                    else:
                        if status_label:
                            st, tt, col = "❌ Failed", f"<div style='width: 350px;'><b>Question:</b> {test_front}<br/><b>Answer:</b> {test_back}<br/><br/>The provider returned an empty response. Check API key, model name, balance.</div>", "red"
                            _set_test_status(status_label, provider, st, tt, col, model_name)
                        else:
                            info(f"❌ Test Failed for {provider.capitalize()}.\n\n"
                                 f"The provider returned an empty response. Check your API key, "
                                 f"model name, and account balance.")
                mw.taskman.run_on_main(lambda: _safe_main(_done, self))

            except Exception as e:
                err_msg = str(e)
                st_text = "⏳ Timeout" if ("timed out" in err_msg.lower() or "timeout" in err_msg.lower()) else "❌ Failed"
                def _fail():
                    combobox.setEnabled(True)
                    if status_label:
                        st, tt, col = st_text, (
                            f"<div style='width: 350px;'>"
                            f"<b>Question:</b> {test_front}<br/>"
                            f"<b>Answer:</b> {test_back}<br/><br/>"
                            f"<b>Error:</b> {err_msg}<br/>"
                            f"{'<i>Tip: Endpoint timed out. You can increase request timeout in Advanced tab.</i>' if st_text == '⏳ Timeout' else ''}"
                            f"</div>"
                        ), "red"
                        _set_test_status(status_label, provider, st, tt, col, model_name)
                    else:
                        info(f"❌ Test Error ({provider.capitalize()}):\\n\\n{err_msg}")
                mw.taskman.run_on_main(lambda: _safe_main(_fail, self))

        import threading
        threading.Thread(target=_run_test, daemon=True).start()

    def on_test_all_models(self):
        """Runs test checks sequentially for all provider rows that are configured or enabled."""
        test_key = "batch_model_test"
        cancel_other_model_tests(test_key)
        TEST_CANCELLATIONS[test_key] = False
        tooltip("Starting batch model testing...")
        
        # Collect all rows (providers) and their associated widgets
        targets = []
        
        # 1. Standard provider widgets
        if hasattr(self, 'models_layout') and self.models_layout is not None:
            for i in range(self.models_layout.count()):
                item = self.models_layout.itemAt(i)
                if not item: continue
                w = item.widget()
                if isinstance(w, ProviderRowWidget):
                    targets.append((w.provider, w.edit, w.status_label))
                    
        # 2. Local AI widget
        if hasattr(self, 'local_model_edit') and hasattr(self, 'local_test_status_label'):
            targets.append(("local", self.local_model_edit, self.local_test_status_label))

        # Snapshot all Qt widget values on the main thread before spawning worker.
        from .tab_providers import DEFAULT_TEST_QUESTION, DEFAULT_TEST_ANSWER
        snapped_test_front = self.test_question_edit.text().strip() or DEFAULT_TEST_QUESTION
        snapped_test_back = self.test_answer_edit.text().strip() or DEFAULT_TEST_ANSWER
        snapped_config = dict(self.config or {})
        snapped_local_providers = dict(self.local_providers_data or {}) if hasattr(self, "local_providers_data") else {}
        snapped_custom_providers = dict(self.custom_providers_data or {}) if hasattr(self, "custom_providers_data") else {}
        snapped_targets = []
        for provider, combobox, status_label in targets:
            api_key = self.api_key_edits[provider].text().strip() if provider in getattr(self, "api_key_edits", {}) else ""
            if not api_key and provider not in ["local"] and provider not in snapped_custom_providers and provider not in snapped_local_providers:
                continue
            snapped_targets.append((provider, combobox, status_label, api_key, combobox.currentText().strip()))

        # Run tests sequentially in a background thread
        import threading
        def _runner():
            from ..logger import log_context
            log_context.source = "model_test"
            for provider, combobox, status_label, api_key, model_name in snapped_targets:
                if TEST_CANCELLATIONS.get(test_key):
                    break
                
                # Update UI to Testing...
                def _start(c=combobox, s=status_label, m=model_name):
                    try:
                        c.setEnabled(False)
                        if s:
                            s.setText("⏳ Testing...")
                            s.setToolTip(f"Testing model: {m}")
                            s.setStyleSheet("font-weight: bold; color: orange; margin-left: 5px;")
                    except RuntimeError:
                        pass
                mw.taskman.run_on_main(lambda _fn=_start: _safe_main(_fn, self))
                
                status = "✅ Success"
                detail = ""
                test_front = snapped_test_front
                test_back = snapped_test_back

                try:
                    temp_config = dict(snapped_config)
                    if api_key:
                        temp_config["api_keys"] = dict(temp_config.get("api_keys") or {})
                        temp_config["api_keys"][provider] = api_key
                    if snapped_local_providers:
                        temp_config["local_providers"] = snapped_local_providers
                    if snapped_custom_providers:
                        temp_config["custom_providers"] = snapped_custom_providers
                    temp_config["models"] = dict(temp_config.get("models") or {})
                    temp_config["models"][provider] = model_name

                    if provider == "local":
                        temp_config["local_endpoint"] = self._local_test_endpoint(model_name)
                    
                    client = AIClient(temp_config)
                    res = client.generate_options(test_front, test_back, override_provider=provider, only_this_provider=True)
                    if not (res and (res.get("hints") or res.get("options"))):
                        status = "❌ Failed"
                        detail = f"<div style='width: 350px;'><b>Question:</b> {test_front}<br/><b>Answer:</b> {test_back}<br/><br/>Returned empty response.</div>"
                    else:
                        import json
                        formatted_res = json.dumps(res, indent=2, ensure_ascii=False)
                        detail = (
                            f"<div style='width: 450px;'>"
                            f"<b>Question:</b> {test_front}<br/>"
                            f"<b>Answer:</b> {test_back}<br/><br/>"
                            f"<b>Model Response:</b><br/>"
                            f"<pre style='font-family: monospace; font-size: 11px; white-space: pre-wrap; word-wrap: break-word;'>{formatted_res}</pre>"
                            f"</div>"
                        )
                except Exception as e:
                    err_msg = str(e)
                    status = "⏳ Timeout" if ("timed out" in err_msg.lower() or "timeout" in err_msg.lower()) else "❌ Failed"
                    detail = (
                        f"<div style='width: 350px;'>"
                        f"<b>Question:</b> {test_front}<br/>"
                        f"<b>Answer:</b> {test_back}<br/><br/>"
                        f"<b>Error:</b> {err_msg}<br/>"
                        f"{'<i>Tip: Endpoint timed out. You can increase the timeout limit in Advanced tab.</i>' if status == '⏳ Timeout' else ''}"
                        f"</div>"
                    )
                    
                # Update UI to result
                def _end(c=combobox, s=status_label, st=status, d=detail, m=model_name, p=provider):
                    color = "green" if "Success" in st else "red"
                    PERSISTENT_TEST_STATUSES[p] = (st, d, color, m)
                    try:
                        c.setEnabled(True)
                        if s:
                            s.setText(st)
                            s.setToolTip(d)
                            s.setStyleSheet(f"font-weight: bold; color: {color}; margin-left: 5px;")
                    except RuntimeError:
                        pass
                mw.taskman.run_on_main(lambda _fn=_end: _safe_main(_fn, self))
                
            def _done_all():
                tooltip("Finished batch model testing.")
                TEST_CANCELLATIONS.pop(test_key, None)
            mw.taskman.run_on_main(_done_all)
            
        threading.Thread(target=_runner, daemon=True).start()

    def on_fetch_models(self, provider, combobox, silent=False, fetch_btn=None, on_done_callback=None):
        fetch_key = f"{provider}_main"
        if fetch_key in FETCH_CANCELLATIONS:
            # User clicked again to Stop/Cancel
            FETCH_CANCELLATIONS[fetch_key] = True
            if fetch_btn:
                fetch_btn.setText("Fetch")
            return
            
        FETCH_CANCELLATIONS[fetch_key] = False
        if fetch_btn:
            fetch_btn.setText("Stop Fetch")
            
        api_key = self.api_key_edits[provider].text().strip() if provider in self.api_key_edits else ""
        local_providers = self.local_providers_data or {}
        if not api_key and provider not in ["local"] and provider not in self.custom_providers_data and provider not in local_providers:
            if not silent:
                info(f"Please enter an API key for {provider.capitalize()} first.")
            if fetch_btn:
                fetch_btn.setText("Fetch")
            del FETCH_CANCELLATIONS[fetch_key]
            if on_done_callback:
                on_done_callback(provider)
            return
            
        temp_config = self.config.copy()
        if api_key:
            if "api_keys" not in temp_config: temp_config["api_keys"] = {}
            temp_config["api_keys"][provider] = api_key
        if hasattr(self, "local_providers_data"):
            temp_config["local_providers"] = self.local_providers_data
        if hasattr(self, "custom_providers_data"):
            temp_config["custom_providers"] = self.custom_providers_data
            
        client = AIClient(temp_config)
        combobox.setEnabled(False)
        if not silent: tooltip(f"Fetching models for {provider.capitalize()}...")
        
        import threading
        def _runner():
            try:
                if FETCH_CANCELLATIONS.get(fetch_key):
                    return
                models = client.fetch_models(provider)
                if FETCH_CANCELLATIONS.get(fetch_key):
                    return
                    
                def _done():
                    if models:
                        current_text = combobox.currentText()
                        combobox.clear()
                        clean_models = sorted(list(set(models)))
                        if current_text and current_text not in clean_models: clean_models.insert(0, current_text)
                        combobox.addItems(clean_models)
                        if current_text: combobox.setCurrentText(current_text)
                        
                        # Update fallback list data
                        if hasattr(self, 'model_fallbacks_data') and hasattr(self, 'disabled_fallback_models_data'):
                            current_fallbacks = self.model_fallbacks_data.get(provider, [])
                            if not isinstance(current_fallbacks, list):
                                current_fallbacks = list(current_fallbacks)
                            
                            disabled_models = self.disabled_fallback_models_data.get(provider, [])
                            if not isinstance(disabled_models, list):
                                disabled_models = list(disabled_models)
                                
                            current_set = set(current_fallbacks)
                            newly = NEWLY_ADDED_MODELS.setdefault(provider, set())
                            for m in clean_models:
                                if m and m not in current_set:
                                    current_fallbacks.append(m)
                                    disabled_models.append(m)
                                    newly.add(m)
                            
                            fetched_set = set(clean_models)
                            missed = {m for m in current_set if m and m not in fetched_set}
                            if missed:
                                MISSING_FROM_FETCH[provider] = missed
                            elif provider in MISSING_FROM_FETCH:
                                MISSING_FROM_FETCH.pop(provider, None)
                                    
                            self.model_fallbacks_data[provider] = current_fallbacks
                            self.disabled_fallback_models_data[provider] = disabled_models
                        
                        # Refresh global fallback dialog if active
                        if hasattr(self, "global_fallback_dlg") and self.global_fallback_dlg:
                            try:
                                self.global_fallback_dlg.refresh_statuses()
                            except: pass

                        if not silent: tooltip(f"Found {len(clean_models)} models for {provider.capitalize()}")
                    else:
                        if not silent:
                            from ..ai_client import LAST_FETCH_ERROR
                            reason = LAST_FETCH_ERROR.get(provider) or "check connection / API key"
                            info(f"Could not fetch models for {provider.capitalize()}: {reason}.")
                mw.taskman.run_on_main(lambda: _safe_main(_done, self))
            except Exception as e:
                logger.error(f"Fetch error: {e}")
                err_msg = str(e)
                def _fail():
                    if not silent: info(f"Error fetching models: {err_msg}")
                mw.taskman.run_on_main(_fail)
            finally:
                if fetch_key in FETCH_CANCELLATIONS:
                    del FETCH_CANCELLATIONS[fetch_key]
                def _enable():
                    combobox.setEnabled(True)
                    if fetch_btn:
                        fetch_btn.setText("Fetch")
                    if on_done_callback:
                        on_done_callback(provider)
                mw.taskman.run_on_main(lambda: _safe_main(_enable, self))
                
        threading.Thread(target=_runner, daemon=True).start()

    def _rename_provider(self, old_name, new_name):
        """Carry every provider-keyed setting across a custom provider rename.

        Without this, rows keyed by the old name look orphaned and get
        dropped the next time a fallback dialog is accepted.
        """
        if not old_name or not new_name or old_name == new_name:
            return
        cfg = self.config if isinstance(getattr(self, "config", None), dict) else {}
        for key in ("models", "api_keys"):
            section = cfg.get(key)
            if isinstance(section, dict) and old_name in section:
                section[new_name] = section.pop(old_name)
        priority = cfg.get("provider_priority")
        if isinstance(priority, list):
            cfg["provider_priority"] = [new_name if p == old_name else p for p in priority]

        def _move_key(obj, attr):
            data = getattr(obj, attr, None)
            if isinstance(data, dict) and old_name in data:
                data[new_name] = data.pop(old_name)

        for attr in ("model_fallbacks_data", "disabled_fallback_models_data",
                     "model_timeouts_data", "global_model_timeouts_data",
                     "transient_skip_data"):
            _move_key(self, attr)

        dialog = getattr(self, "global_fallback_dlg", None)
        if dialog is not None and hasattr(dialog, "rename_provider"):
            dialog.rename_provider(old_name, new_name)

        def _rewrite_pairs(obj, attr):
            pairs = getattr(obj, attr, None)
            if isinstance(pairs, list) and all(
                    isinstance(p, (list, tuple)) and len(p) == 2 for p in pairs):
                setattr(obj, attr, [type(p)([new_name if p[0] == old_name else p[0], p[1]])
                                    for p in pairs])

        _rewrite_pairs(self, "global_model_priority_data")
        _rewrite_pairs(self, "disabled_global_model_priority_data")

    def _save_custom_dialog(self, dlg, old_name=None):
        name = dlg.name_edit.text().strip()
        api_key = dlg.key_edit.text().strip()
        if old_name and old_name != name:
            self.custom_providers_data.pop(old_name, None)
            if hasattr(self, "api_key_edits"):
                self.api_key_edits.pop(old_name, None)
            self._rename_provider(old_name, name)
        self.custom_providers_data[name] = {
            "url": dlg.url_edit.text().strip(),
            "models_url": dlg.models_url_edit.text().strip(),
            "api_key": api_key,
            "model": dlg.model_edit.text().strip(),
            "headers": json.loads(dlg.headers_edit.toPlainText() or "{}"),
            "body_params": json.loads(dlg.body_params_edit.toPlainText() or "{}")
        }
        if "api_keys" not in self.config or not isinstance(self.config["api_keys"], dict):
            self.config["api_keys"] = {}
        if api_key:
            self.config["api_keys"][name] = api_key
        if hasattr(self, "api_key_edits") and name in self.api_key_edits:
            self.api_key_edits[name].setText(api_key)
        self.refresh_custom_list()

    def on_add_custom(self):
        dlg = CustomProviderDialog(self, config=self.config)
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                self._save_custom_dialog(dlg)
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()

    def on_edit_custom(self):
        item = self.custom_list.currentItem()
        if not item: return
        name = item.text()
        data = self.custom_providers_data.get(name, {})
        dlg = CustomProviderDialog(self, name=name, data=data, config=self.config)
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                self._save_custom_dialog(dlg, old_name=name)
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()

    def on_remove_custom(self):
        item = self.custom_list.currentItem()
        if not item: return
        name = item.text()
        self.custom_providers_data.pop(name, None)
        self.refresh_custom_list()
        
    def on_restore_current_tab(self):
        if not self.default_config: return
        tab_text = self.tabs.tabText(self.tabs.currentIndex())
        if tab_text == "General":
            _confirm_modeless(self, "AI-Hints", "⚠️ WARNING: This will immediately restore all General settings. Continue?", self.on_restore_general)
        elif tab_text == "AI Providers":
            _confirm_modeless(self, "AI-Hints", "⚠️ WARNING: This will immediately restore all model names and priorities. Continue?", self.on_restore_providers)
        elif tab_text == "Advanced":
            _confirm_modeless(self, "AI-Hints", "⚠️ WARNING: This will immediately restore system prompt and field settings. Continue?", self.on_restore_advanced)
        else:
            tooltip("No defaults to restore for this tab.")

    def on_restore_models_only(self):
        if not self.default_config: return
        def _proceed():
            c = self.default_config
            models = c.get("models", {}) or {}
            for p, edit in self.model_edits.items():
                model_name = models.get(p, DEFAULT_MODELS.get(p, ""))
                if edit.findText(model_name) == -1: edit.addItem(model_name)
                edit.setCurrentText(model_name)
            local_model = c.get("local_endpoint", {}).get("model", "")
            if self.local_model_edit.findText(local_model) == -1: self.local_model_edit.addItem(local_model)
            self.local_model_edit.setCurrentText(local_model)
            tooltip("Default models restored.")
        _confirm_modeless(self, "AI-Hints", "⚠️ WARNING: This will restore model selections. Continue?", _proceed)
    def on_restore_general(self):
        if not self.default_config: return
        c = self.default_config
        self.options_count_sb.setValue(c.get("options_count", 4))
        self.fix_latex_cb.setChecked(c.get("fix_latex", False))
        self.answer_display_position_cb.setCurrentText(c.get("answer_display_position", "between"))
        self.show_hints_cb.setChecked(c.get("show_hints_button", True))
        self.show_options_cb.setChecked(c.get("show_options_button", True))
        self.show_on_card_cb.setChecked(c.get("show_on_card", True))
        if hasattr(self, "show_in_bottom_bar_cb"):
            self.show_in_bottom_bar_cb.setChecked(c.get("show_in_bottom_bar", False))
        if hasattr(self, "show_in_popup_cb"):
            self.show_in_popup_cb.setChecked(c.get("show_in_popup", False))
        if hasattr(self, 'auto_clear_cb'): self.auto_clear_cb.setChecked(c.get("auto_clear_logs", True))
        if hasattr(self, 'debug_logging_cb'): self.debug_logging_cb.setChecked(c.get("debug_logging", False))
        self.auto_generate_new_cb.setChecked(c.get("auto_generate_new", False))
        self.auto_regenerate_if_modified_cb.setChecked(c.get("auto_regenerate_if_modified", False))
        self.auto_regenerate_if_modified_cb.setEnabled(self.auto_generate_new_cb.isChecked())
        self.auto_regenerate_all_cb.setChecked(c.get("auto_regenerate_all", False))
        self.auto_regenerate_all_cb.setEnabled(self.auto_generate_new_cb.isChecked())
        auto_gen_on = self.auto_generate_new_cb.isChecked()
        self.auto_regenerate_old_version_cb.setChecked(c.get("auto_regenerate_if_old_version", False))
        self.auto_regenerate_old_version_cb.setEnabled(auto_gen_on)
        self.auto_regenerate_min_version_edit.setText(c.get("auto_regenerate_min_version", ""))
        self.auto_regenerate_min_version_edit.setEnabled(auto_gen_on and self.auto_regenerate_old_version_cb.isChecked())
        self.auto_regenerate_old_time_cb.setChecked(c.get("auto_regenerate_if_old_time", False))
        self.auto_regenerate_old_time_cb.setEnabled(auto_gen_on)
        self.auto_regenerate_min_time_edit.setText(c.get("auto_regenerate_min_time", ""))
        self.auto_regenerate_min_time_edit.setEnabled(auto_gen_on and self.auto_regenerate_old_time_cb.isChecked())
        self.auto_show_hints_cb.setChecked(c.get("auto_show_hints", True))
        self.auto_show_options_cb.setChecked(c.get("auto_show_options", True))
        self.auto_show_hints_answer_cb.setChecked(c.get("auto_show_hints_answer", True))
        self.auto_show_options_answer_cb.setChecked(c.get("auto_show_options_answer", True))
        if hasattr(self, "options_before_hints_cb"):
            self.options_before_hints_cb.setChecked(c.get("options_before_hints", True))
        self.manual_show_hints_cb.setChecked(c.get("manual_show_hints", True))
        self.manual_show_options_cb.setChecked(c.get("manual_show_options", False))
        tooltip("General defaults restored.")

    def on_restore_providers(self):
        if not self.default_config: return
        c = self.default_config
        models = c.get("models", {}) or {}
        default_priority = c.get("provider_priority", PROVIDER_ORDER)
        while self.models_layout.count():
            item = self.models_layout.takeAt(0)
            if item:
                w = item.widget()
                if w: w.deleteLater()
        self.model_edits = {}
        self.api_key_edits = {}
        self.provider_widgets = {}
        if hasattr(self, "provider_timeout_spins"):
            self.provider_timeout_spins = {}
        for p in default_priority:
            w = ProviderRowWidget(p, self)
            model_name = models.get(p, DEFAULT_MODELS.get(p, ""))
            if w.edit.findText(model_name) == -1: w.edit.addItem(model_name)
            w.edit.setCurrentText(model_name)
            self.model_edits[p] = w.edit
            self.provider_widgets[p] = w
            if hasattr(self, "provider_timeout_spins"):
                self.provider_timeout_spins[p] = w.timeout_spin
            self.models_layout.addWidget(w)
        tooltip("Provider defaults restored.")

    def on_restore_advanced(self):
        if not self.default_config: return
        c = self.default_config
        self.system_prompt_edit.setPlainText(c.get("additional_system_instructions", ""))
        tooltip("Advanced defaults restored.")

    def stop_migration(self):
        if self._migration_running:
            self._migration_stop_requested = True
            self.mig_status_label.setText("Stopping... finishing current note")
            self.mig_stop_btn.setEnabled(False)

    def move_provider_row(self, row_widget, delta):
        curr_index = self.models_layout.indexOf(row_widget)
        if curr_index == -1: return
        target_index = curr_index + delta
        if 0 <= target_index < self.models_layout.count():
            self.models_layout.removeWidget(row_widget)
            self.models_layout.insertWidget(target_index, row_widget)

    def save_config(self, close=True):
        try:
            if hasattr(self, 'raw_toggle') and self.raw_toggle.isChecked():
                raw_config = json.loads(self.raw_editor.toPlainText() or "{}")
                # Keep per-model overrides even while the raw editor is open.
                raw_config["model_variants"] = self.model_variants_data
                normalized_config = self._normalize_config(raw_config)
                if not write_pretty_config_preserve_keys(ADDON_PACKAGE, normalized_config):
                    raise RuntimeError("Configuration could not be saved to disk.")
                self.config = normalized_config
                NEWLY_ADDED_MODELS.clear()
                MISSING_FROM_FETCH.clear()
                GLOBAL_NEWLY_ADDED_MODELS.clear()
                GLOBAL_MISSING_FROM_FETCH.clear()
                self._dirty = False
                if close: self.accept()
                else: tooltip("Configuration saved.")
                return True
            new_config = self.config.copy()
            new_config["options_count"] = self.options_count_sb.value()
            new_config["fix_latex"] = self.fix_latex_cb.isChecked()
            new_config["answer_display_position"] = self.answer_display_position_cb.currentText()
            new_config["show_hints_button"] = self.show_hints_cb.isChecked()
            new_config["show_options_button"] = self.show_options_cb.isChecked()
            new_config["show_on_card"] = self.show_on_card_cb.isChecked()
            if hasattr(self, "show_in_bottom_bar_cb"):
                new_config["show_in_bottom_bar"] = self.show_in_bottom_bar_cb.isChecked()
            else:
                new_config["show_in_bottom_bar"] = False
            if hasattr(self, "show_in_popup_cb"):
                new_config["show_in_popup"] = self.show_in_popup_cb.isChecked()
            else:
                new_config["show_in_popup"] = False
            if hasattr(self, 'auto_clear_cb'):
                new_config["auto_clear_logs"] = self.auto_clear_cb.isChecked()
            if hasattr(self, 'debug_logging_cb'):
                new_config["debug_logging"] = self.debug_logging_cb.isChecked()
            new_config["auto_generate_new"] = self.auto_generate_new_cb.isChecked()
            new_config["auto_regenerate_if_modified"] = self.auto_regenerate_if_modified_cb.isChecked()
            new_config["auto_regenerate_all"] = self.auto_regenerate_all_cb.isChecked()
            new_config["auto_regenerate_if_old_version"] = self.auto_regenerate_old_version_cb.isChecked()
            new_config["auto_regenerate_min_version"] = self.auto_regenerate_min_version_edit.text().strip()
            new_config["auto_regenerate_if_old_time"] = self.auto_regenerate_old_time_cb.isChecked()
            new_config["auto_regenerate_min_time"] = self.auto_regenerate_min_time_edit.text().strip()
            new_config["pre_generate_next"] = self.pre_generate_next_cb.isChecked()
            new_config["pre_generate_count"] = self.pre_generate_count_spin.value()
            new_config["pregen_direct_save"] = self.pregen_direct_save_cb.isChecked()
            new_config["generate_hints_enabled"] = self.generate_hints_enabled_cb.isChecked()
            new_config["generate_options_enabled"] = self.generate_options_enabled_cb.isChecked()
            new_config["mnemonic_hint_enabled"] = self.mnemonic_hint_enabled_cb.isChecked()
            new_config["auto_show_hints"] = self.auto_show_hints_cb.isChecked()
            new_config["auto_show_options"] = self.auto_show_options_cb.isChecked()
            new_config["auto_show_hints_answer"] = self.auto_show_hints_answer_cb.isChecked()
            new_config["auto_show_options_answer"] = self.auto_show_options_answer_cb.isChecked()
            if hasattr(self, "options_before_hints_cb"):
                new_config["options_before_hints"] = self.options_before_hints_cb.isChecked()
            if hasattr(self, "rate_good_on_correct_cb"):
                new_config["rate_good_on_correct"] = self.rate_good_on_correct_cb.isChecked()
                new_config["rate_good_delay_ms"] = int(self.rate_good_delay_spin.value() * 1000)
            if hasattr(self, "rate_again_on_wrong_cb"):
                new_config["rate_again_on_wrong"] = self.rate_again_on_wrong_cb.isChecked()
                new_config["rate_again_delay_ms"] = int(self.rate_again_delay_spin.value() * 1000)
            if hasattr(self, "tag_hinted_notes_cb"):
                new_config["tag_hinted_notes"] = self.tag_hinted_notes_cb.isChecked()
                new_config["hint_tag"] = self.hint_tag_edit.text().strip() or "ai-hints"
            if hasattr(self, "auto_update_models_cb"):
                new_config["auto_update_models"] = self.auto_update_models_cb.isChecked()
            if hasattr(self, "tag_skipped_notes_cb"):
                new_config["tag_skipped_notes"] = self.tag_skipped_notes_cb.isChecked()
                new_config["skip_tag"] = self.skip_tag_edit.text().strip() or "ai-hints::skipped"
            new_config["manual_show_hints"] = self.manual_show_hints_cb.isChecked()
            new_config["manual_show_options"] = self.manual_show_options_cb.isChecked()
            if hasattr(self, "maint_only_modified_cb"):
                new_config["maint_only_modified"] = self.maint_only_modified_cb.isChecked()
            new_config["shortcuts"] = {key: edit.text().strip() for key, edit in self.shortcut_edits.items()}
            
            # Save primary shortcut modifiers
            prim_list = []
            if self.mod_ctrl.isChecked(): prim_list.append("ctrl")
            if self.mod_alt.isChecked(): prim_list.append("alt")
            if self.mod_shift.isChecked(): prim_list.append("shift")
            if self.mod_meta.isChecked(): prim_list.append("meta")
            new_config["shortcuts"]["modifier"] = "+".join(prim_list) if prim_list else "none"

            # Save select options modifier
            opt_list = []
            if self.opt_ctrl.isChecked(): opt_list.append("ctrl")
            if self.opt_alt.isChecked(): opt_list.append("alt")
            if self.opt_shift.isChecked(): opt_list.append("shift")
            if self.opt_meta.isChecked(): opt_list.append("meta")
            new_config["shortcuts"]["select-options-modifier"] = "+".join(opt_list) if opt_list else "none"
            new_config["shortcuts"]["select-options-keys"] = self.select_options_keys_edit.text().strip()
            def _safe_key(p, edit):
                try:
                    return edit.text().strip()
                except RuntimeError:
                    return self.config.get("api_keys", {}).get(p, "")
            def _safe_model(p, edit):
                try:
                    return edit.currentText().strip() or DEFAULT_MODELS.get(p, "")
                except RuntimeError:
                    return self.config.get("models", {}).get(p, DEFAULT_MODELS.get(p, ""))
            _existing_keys = self.config.get("api_keys", {}) or {}
            if not isinstance(_existing_keys, dict):
                _existing_keys = {}
            _edited_keys = {p: _safe_key(p, edit) for p, edit in self.api_key_edits.items()}
            for _p, _e in _edited_keys.items():
                if not _e and _existing_keys.get(_p):
                    _edited_keys[_p] = _existing_keys.get(_p)
            # Preserve any stored keys whose provider is not shown as an edit row.
            for _p, _e in _existing_keys.items():
                _edited_keys.setdefault(_p, _e)
            new_config["api_keys"] = _edited_keys
            new_config["models"] = {p: _safe_model(p, edit) for p, edit in self.model_edits.items()}
            new_config["local_providers"] = self.local_providers_data
            new_config["system_prompt"] = self.default_config.get("system_prompt", "")
            new_config["additional_system_instructions"] = self.system_prompt_edit.toPlainText()
            new_config["custom_providers"] = self.custom_providers_data
            new_config["provider_overrides"] = getattr(self, "provider_overrides_data", {})
            new_config["model_fallbacks"] = self.model_fallbacks_data
            new_config["disabled_fallback_models"] = self.disabled_fallback_models_data
            new_config["transient_skip_providers"] = getattr(self, "transient_skip_data", {})
            new_config["model_timeouts"] = self.model_timeouts_data
            new_config["global_model_priority"] = self.global_model_priority_data
            new_config["disabled_global_model_priority"] = self.disabled_global_model_priority_data
            new_config["global_model_timeouts"] = self.global_model_timeouts_data
            new_config["model_variants"] = self.model_variants_data
            new_config["fallback_column_order"] = getattr(self, "fallback_column_order", [])
            new_config["global_fallback_column_order"] = getattr(self, "global_fallback_column_order", [])
            new_config["use_global_model_priority"] = self.advanced_fallback_cb.isChecked()
            new_config["test_question_front"] = self.test_question_edit.text().strip()
            new_config["test_question_back"] = self.test_answer_edit.text().strip()
            if hasattr(self, "cooldown_spin"):
                new_config["model_cooldown_minutes"] = self.cooldown_spin.value()
                
            if hasattr(self, "backoff_spin"):
                new_config["rate_limit_backoff_seconds"] = self.backoff_spin.value()

            if hasattr(self, "ignore_net_cb"):
                new_config["ignore_network_checks"] = self.ignore_net_cb.isChecked()
                
            if hasattr(self, "timeout_spin"):
                new_config["request_timeout"] = self.timeout_spin.value()
                
            if hasattr(self, "pregen_timeout_spin"):
                new_config["pregen_request_timeout"] = self.pregen_timeout_spin.value()
            if hasattr(self, "batch_timeout_spin"):
                new_config["batch_request_timeout"] = self.batch_timeout_spin.value()
            if hasattr(self, "batch_linger_cb"):
                new_config["batch_linger_on_timeout"] = self.batch_linger_cb.isChecked()
            if hasattr(self, "provider_timeout_spins"):
                new_config["provider_timeouts"] = {
                    provider: spin.value()
                    for provider, spin in self.provider_timeout_spins.items()
                    if spin.value() > 0
                }
                
            if hasattr(self, "font_size_combo"):
                font_size = self.font_size_combo.currentText().strip()
                if font_size == "inherit":
                    font_size = ""
                new_config["hints_font_size"] = font_size

            if hasattr(self, "batch_limit_spin"):
                new_config["batch_limit"] = self.batch_limit_spin.value()
                
            if hasattr(self, "batch_multithread_cb"):
                new_config["multithread_providers"] = self.batch_multithread_cb.isChecked()
            if hasattr(self, "batch_full_scan_cb"):
                new_config["batch_full_scan"] = self.batch_full_scan_cb.isChecked()
            if hasattr(self, "batch_sync_after_cb"):
                new_config["batch_sync_after"] = self.batch_sync_after_cb.isChecked()
            if hasattr(self, "batch_prevent_sleep_cb"):
                new_config["batch_prevent_sleep"] = self.batch_prevent_sleep_cb.isChecked()

            # Mobile Config
            new_config["mobile_use_emojis"] = self.mobile_emojis_cb.isChecked()
            new_config["mobile_show_extra_buttons"] = self.mobile_extra_cb.isChecked()
            new_config["mobile_setup_completed"] = self.config.get("mobile_setup_completed", False)

            priority = []
            disabled = []
            thinking_modes = {}
            for i in range(self.models_layout.count()):
                item = self.models_layout.itemAt(i)
                if not item: continue
                w = item.widget()
                if isinstance(w, ProviderRowWidget):
                    priority.append(w.provider)
                    if hasattr(w, "enabled_cb") and not w.enabled_cb.isChecked():
                        disabled.append(w.provider)
                    _tc = getattr(w, "thinking_combo", None)
                    if _tc is not None:
                        _mode = _tc.currentText().strip().lower()
                        if _mode and _mode != "auto":
                            thinking_modes[w.provider] = _mode
            new_config["provider_priority"] = priority
            new_config["disabled_providers"] = disabled
            new_config["provider_thinking_modes"] = thinking_modes
            from ..config_io import write_pretty_config_preserve_keys
            normalized_config = self._normalize_config(new_config)
            if not write_pretty_config_preserve_keys(ADDON_PACKAGE, normalized_config):
                raise RuntimeError("Configuration could not be saved to disk.")
            NEWLY_ADDED_MODELS.clear()
            MISSING_FROM_FETCH.clear()
            GLOBAL_NEWLY_ADDED_MODELS.clear()
            GLOBAL_MISSING_FROM_FETCH.clear()
            try:
                from ..mobile_sync import auto_update_mobile_setup
                auto_update_mobile_setup() # Silently update if setup was already completed
            except Exception: pass
            # Apply debug_logging level change immediately (no restart needed)
            try:
                import logging
                from ..logger import logger as _aih_logger
                _aih_logger.setLevel(logging.DEBUG if new_config.get("debug_logging", False) else logging.INFO)
            except Exception: pass
            # The batch worker snapshots this config immediately after the
            # modeless confirmation is accepted. Keep the in-memory snapshot
            # identical to what was actually persisted (not the pre-normalized
            # UI payload), so provider readiness/priority cannot fall back to
            # stale defaults in the queued job.
            self.config = normalized_config
            self._dirty = False
            if close: self.accept()
            else: tooltip("Configuration saved.")
            return True
        except Exception as e:
            info(f"Error saving configuration: {e}")
            return False

    def refresh_local_providers_list(self):
        if hasattr(ProvidersTabMixin, "refresh_local_providers_list"):
            return ProvidersTabMixin.refresh_local_providers_list(self)

    def update_local_provider_labels(self):
        if hasattr(ProvidersTabMixin, "update_local_provider_labels"):
            return ProvidersTabMixin.update_local_provider_labels(self)

    def _normalize_config(self, config):
        config = dict(config or {})
        raw_api_keys = config.get("api_keys", {}) or {}
        api_keys = dict(raw_api_keys) if isinstance(raw_api_keys, dict) else {}
        for provider in PROVIDER_ORDER:
            if provider != "local": api_keys.setdefault(provider, "")
        config["api_keys"] = api_keys
        models = dict(DEFAULT_MODELS)
        raw_models = config.get("models", {}) or {}
        if isinstance(raw_models, dict): models.update(raw_models)
        for provider, model in list(models.items()):
            # Hand-edited configs may carry non-string model values (list,
            # number, null); coercing here keeps the legacy-replacement
            # lookup (which needs a hashable key) from crashing save/load.
            if isinstance(model, (list, tuple)):
                model = next((str(m) for m in model if m), "")
            elif model is None:
                model = ""
            elif not isinstance(model, str):
                model = str(model)
            models[provider] = LEGACY_MODEL_REPLACEMENTS.get((provider, model), model)
        config["models"] = models
        model_fallbacks = {p: list(f) for p, f in MODEL_FALLBACKS.items()}
        raw_model_fallbacks = config.get("model_fallbacks", {}) or {}
        if isinstance(raw_model_fallbacks, dict): model_fallbacks.update(raw_model_fallbacks)
        config["model_fallbacks"] = model_fallbacks
        custom_providers = config.get("custom_providers", {})
        if not isinstance(custom_providers, dict): custom_providers = {}
        custom_names = list(custom_providers.keys())
        priority = config.get("provider_priority", [])
        if not isinstance(priority, list): priority = PROVIDER_ORDER + custom_names
        available = set(PROVIDER_ORDER + custom_names)
        _seen_priority = set()
        _deduped_priority = []
        for p in priority:
            if p in available and p not in _seen_priority:
                _seen_priority.add(p)
                _deduped_priority.append(p)
        priority = _deduped_priority
        for p in PROVIDER_ORDER + custom_names:
            if p not in priority: priority.append(p)
        config["provider_priority"] = priority
        # Coerce alternative hand-edited shapes to a list: a bare string
        # would otherwise be treated as a set of characters by
        # derive_active_provider (silently not disabling anything), and a
        # dict form should keep only its truthy keys.
        _disabled = config.get("disabled_providers", [])
        if isinstance(_disabled, str):
            _disabled = [p.strip() for p in _disabled.replace(";", ",").replace("\n", ",").replace("\r", ",").split(",") if p.strip()]
        elif isinstance(_disabled, dict):
            _disabled = [str(k) for k, v in _disabled.items() if v]
        elif not isinstance(_disabled, (list, tuple)):
            _disabled = []
        config["disabled_providers"] = [str(p) for p in _disabled if p]
        _ptm = config.get("provider_thinking_modes")
        if not isinstance(_ptm, dict):
            _ptm = {}
        config["provider_thinking_modes"] = {
            str(p): m for p, m in ((str(p), str(m).strip().lower()) for p, m in _ptm.items())
            if m in ("off", "low", "medium", "high")
        }
        # The former global default_thinking_mode layer was removed (per-
        # provider and per-model settings cover it); drop the stale key.
        config.pop("default_thinking_mode", None)
        derived = derive_active_provider(config)
        if derived:
            config["ai_provider"] = derived
        local = {"enabled": False, "base_url": "http://localhost:11434/v1", "model": DEFAULT_MODELS.get("local", ""), "api_key": ""}
        raw_local = config.get("local_endpoint", {}) or {}
        if isinstance(raw_local, dict): local.update(raw_local)
        config["local_endpoint"] = local
        local_providers = config.get("local_providers", {}) or {}
        if not isinstance(local_providers, dict):
            local_providers = {}
        if not local_providers and local.get("base_url"):
            local_providers = {
                "local": {
                    "url": local.get("base_url", "http://localhost:11434/v1"),
                    "base_url": local.get("base_url", "http://localhost:11434/v1"),
                    "api_key": local.get("api_key", ""),
                    "model": local.get("model", DEFAULT_MODELS.get("local", "")),
                    "headers": {},
                    "enabled": local.get("enabled", False),
                }
            }
        config["local_providers"] = local_providers
        config.setdefault("ai_provider", "openai")
        config.setdefault("mathjax_format", "delimiters")
        config.setdefault("fix_latex", False)
        config.setdefault("answer_display_position", "between")
        config.setdefault("system_prompt", "")
        config.setdefault("additional_system_instructions", "")
        config.setdefault("show_hints_button", True)
        config.setdefault("show_options_button", True)
        if not isinstance(config.get("custom_providers", {}), dict): config["custom_providers"] = {}
        else: config.setdefault("custom_providers", {})
        if not isinstance(config.get("local_providers", {}), dict): config["local_providers"] = {}
        else: config.setdefault("local_providers", {})
        try: config["options_count"] = max(1, min(int(config.get("options_count", 4)), 10))
        except: config["options_count"] = 4
        config.setdefault("show_on_card", True)
        config.setdefault("show_in_bottom_bar", False)
        config.setdefault("show_in_popup", False)
        config.setdefault("auto_clear_logs", True)
        config.setdefault("debug_logging", False)
        config.setdefault("request_timeout", 60)
        config.setdefault("pregen_request_timeout", 60)
        config.setdefault("batch_request_timeout", 120)
        config.setdefault("provider_timeouts", {})
        config.setdefault("auto_generate_new", False)
        config.setdefault("auto_regenerate_if_modified", False)
        config.setdefault("auto_regenerate_all", False)
        config.setdefault("auto_regenerate_if_old_version", False)
        config.setdefault("auto_regenerate_min_version", "")
        config.setdefault("auto_regenerate_if_old_time", False)
        config.setdefault("auto_regenerate_min_time", "")
        config.setdefault("config_version", 3)
        config.setdefault("auto_show_hints", True)
        config.setdefault("auto_show_options", True)
        config.setdefault("auto_show_hints_answer", True)
        config.setdefault("auto_show_options_answer", True)
        config.setdefault("options_before_hints", True)
        config.setdefault("generate_hints_enabled", True)
        config.setdefault("generate_options_enabled", True)
        config.setdefault("mnemonic_hint_enabled", False)
        config.setdefault("provider_overrides", {})
        config.setdefault("fallback_column_order", [])
        config.setdefault("global_fallback_column_order", [])
        config.setdefault("manual_show_hints", True)
        config.setdefault("manual_show_options", False)
        config.setdefault("maint_only_modified", True)
        config.setdefault("batch_full_scan", False)
        config.setdefault("tag_hinted_notes", True)
        config.setdefault("tag_skipped_notes", True)
        config.setdefault("auto_update_models", True)
        
        # Mobile Support Defaults
        config.setdefault("mobile_use_emojis", False)
        config.setdefault("mobile_show_extra_buttons", False)
        config.setdefault("mobile_setup_completed", False)

        default_shortcuts = {
            "modifier": "alt", 
            "generate": "1", 
            "toggle-options": "3", 
            "toggle-hints": "2", 
            "clear": "4", 
            "refresh": "5", 
            "show-json": "6",
            "select-options-modifier": "none",
            "select-options-keys": "1-9"
        }
        shortcuts = dict(default_shortcuts)
        raw_shortcuts = config.get("shortcuts", {}) or {}
        if isinstance(raw_shortcuts, dict): shortcuts.update(raw_shortcuts)
        config["shortcuts"] = shortcuts
        return config

    def on_convert_unicode_escapes(self):
        """Scans all notes and converts legacy compact/escaped JSON blocks to pretty raw Unicode."""
        from aqt.qt import Qt, QProgressDialog, QApplication
        from aqt.utils import askUser, showInfo
        from ..card_parser import CardParser

        query = self._get_maint_search_query()
        scope_str = "your entire collection" if not query else f"the deck '{self.maint_deck_cb.currentText()}'"

        def _proceed():

            mw.checkpoint("Convert Unicode Escapes")

            parser = CardParser(
                mathjax_format=self.config.get("mathjax_format", "delimiters"),
                fix_latex=self.config.get("fix_latex", False)
            )

            nids = mw.col.find_notes(query)
            total = len(nids)
            if total == 0:
                _show_info_nonmodal(self, "AI-Hints", f"No notes found in the selected scope ({scope_str})!")
                return

            # Non-blocking scan: runs in QTimer slices behind a modeless
            # progress dialog so Anki stays usable while it converts.
            changed = {"count": 0}
            logger.info(f"AI-Hints: Starting Unicode conversion for {scope_str}.")

            def _convert_one(i):
                nid = nids[i]
                try:
                    note = mw.col.get_note(nid)
                    if parser.format_unformatted_blocks_in_note(note):
                        mw.col.update_note(note)
                        changed["count"] += 1
                except Exception as note_err:
                    logger.error(f"Error converting note {nid} Unicode escapes: {note_err}")

            def _convert_done(cancelled, processed):
                mw.reset()
                if cancelled:
                    logger.info(f"AI-Hints: Unicode conversion CANCELLED by user. Processed {processed} notes, updated {changed['count']}.")
                    _show_info_nonmodal(
                        self, "AI-Hints",
                        f"Conversion cancelled.\n\n"
                        f"Processed {processed} notes; updated {changed['count']} before cancelling.",
                    )
                    return
                logger.info(f"AI-Hints: Unicode conversion COMPLETED. Successfully updated and pretty-printed AI hints in {changed['count']} notes.")
                _show_info_nonmodal(
                    self, "AI-Hints",
                    f"🎉 Conversion Complete!\n\n"
                    f"Successfully updated and pretty-printed AI hints in {changed['count']} notes.",
                )

            _run_chunked_progress(
                self, f"Converting Unicode escapes in {scope_str}...", total,
                _convert_one, _convert_done, scan_key="unicode_convert")

        _confirm_modeless(self, "AI-Hints", f"This will scan {scope_str} and convert any legacy AI hints JSON data with hex escape codes (like \\uXXXX) into readable text and apply pretty formatting.\n\nContinue?", _proceed)
    def on_scan_orphans(self):
        """Scans the entire collection to find and list orphaned AI hints in JSON blocks."""

        query = self._get_maint_search_query()
        scope_str = "entire collection" if not query else f"deck '{self.maint_deck_cb.currentText()}'"

        from ..config_io import get_orphans_check_time
        last_check = get_orphans_check_time()
        
        # Only check modified notes if checkbox is checked and we have a previous clean timestamp
        only_modified = hasattr(self, "maint_only_modified_cb") and self.maint_only_modified_cb.isChecked()
        
        time_filter_msg = ""
        if only_modified and last_check > 0:
            elapsed_seconds = max(0.0, time.time() - last_check)
            elapsed_days = int(elapsed_seconds / 86400) + 1
            if query:
                query = f"({query}) edited:{elapsed_days}"
            else:
                query = f"edited:{elapsed_days}"
            time_filter_msg = f" (modified in the last {elapsed_days} day(s))"

        _start_orphaned_hints_scan(
            self, query, scope_str, time_filter_msg,
            only_modified=only_modified, last_check=last_check,
            is_standalone=False,
            empty_message=f"No notes found in the selected scope ({scope_str}){time_filter_msg}!",
        )

    def _show_orphans_cleanup_dialog(self, orphaned_hints, parser):
        """Displays a dialog showing all orphaned hints found and allows safe cleanup."""
        _build_orphans_cleanup_dialog(self, orphaned_hints, parser)

    def on_tag_all_hinted(self):
        """Tags every note that already contains AI-Hints data with the configured hint tag,
        so the fast batch-scan mode can skip them. Skips and cleared cards aren't tagged."""
        from aqt.qt import Qt, QProgressDialog, QApplication, QMessageBox
        from aqt.utils import askUser
        from ..reviewer_hooks import _note_set_tag

        hint_tag = self.hint_tag_edit.text().strip() or "ai-hints"
        query = self._get_maint_search_query()
        scope_str = "your entire collection" if not query else f"the deck '{self.maint_deck_cb.currentText()}'"

        def _proceed():

            nids = mw.col.find_notes(query)
            total = len(nids)
            if total == 0:
                _show_info_nonmodal(self, "Tag All", "No notes found in the selected scope!")
                return

            # Non-blocking scan in QTimer slices (see _run_chunked_progress).
            tagged = {"count": 0}

            def _tag_one(i):
                nid = nids[i]
                try:
                    note = mw.col.get_note(nid)
                    if hint_tag in note.tags:
                        return
                    has_hint_data = any(
                        "ai-hints-json" in value or "ai-hints-container" in value
                        for value in note.values()
                    )
                    if not has_hint_data:
                        return
                    if _note_set_tag(note, hint_tag, True):
                        mw.col.update_note(note)
                        tagged["count"] += 1
                except Exception as e:
                    logger.error(f"AI-Hints: Error tagging note {nid}: {e}")

            def _tag_done(cancelled, processed):
                mw.reset()
                if cancelled:
                    logger.info(f"AI-Hints: Tagging CANCELLED by user. Tagged {tagged['count']} notes before cancelling.")
                    _show_info_nonmodal(
                        self, "Tagging Cancelled",
                        f"Tagging cancelled. Tagged {tagged['count']} notes before cancelling.",
                    )
                    return
                if tagged["count"]:
                    logger.info(f"AI-Hints: Tagged {tagged['count']} notes with '{hint_tag}'.")
                    _show_info_nonmodal(
                        self, "Tagging Complete",
                        f"🏷️ Tagged {tagged['count']} existing notes with '{hint_tag}'."
                        "\n\nFast batch scanning can now skip these cards.",
                    )
                else:
                    _show_info_nonmodal(
                        self, "Tagging Complete",
                        "No notes with existing AI-Hints data needed tagging.",
                    )

            _run_chunked_progress(
                self, f"Scanning {scope_str} for existing AI-Hints data...", total,
                _tag_one, _tag_done, scan_key="tag_all_hinted")

        _confirm_modeless(self, "AI-Hints", f"This will scan {scope_str} and tag every note that already contains saved AI-Hints "
            f"data with the tag '{hint_tag}'. Skipped and cleared notes are NOT tagged.\n\n"
            f"Run this once to enable fast batch scanning on cards created before tagging was on.\n\nContinue?", _proceed)
    def on_clean_naked_json(self):
        """Scans all notes and safely removes raw, naked JSON blocks not wrapped in AI div containers."""
        from aqt.qt import Qt, QProgressDialog, QApplication, QMessageBox
        from aqt.utils import askUser, showInfo
        import json
        import html
        import re

        query = self._get_maint_search_query()
        scope_str = "your entire collection" if not query else f"the deck '{self.maint_deck_cb.currentText()}'"

        def _proceed():

            mw.checkpoint("Purge Naked JSON Blocks")

            nids = mw.col.find_notes(query)
            total = len(nids)
            if total == 0:
                _show_info_nonmodal(self, "AI-Hints", f"No notes found in the selected scope ({scope_str})!")
                return

            # Non-blocking scan in QTimer slices (see _run_chunked_progress).
            changed = {"count": 0}
            logger.info(f"AI-Hints: Starting purge of naked JSON blocks in {scope_str}.")
            div_pattern = re.compile(
                r'<div\b[^>]*class=["\'][^"\']*(?:ai-hints-json|ai-hints-container)[^"\']*["\'][^>]*>.*?</div>',
                flags=re.DOTALL | re.IGNORECASE,
            )

            from ..card_parser import find_json_candidates

            def _purge_one(i):
                nid = nids[i]
                try:
                    note = mw.col.get_note(nid)
                    note_changed = False

                    for f_name in note.keys():
                        field_val = note[f_name]
                        if not isinstance(field_val, str) or '{' not in field_val:
                            continue

                        wrapped_ranges = [(m.start(), m.end()) for m in div_pattern.finditer(field_val)]
                        candidates = find_json_candidates(field_val)
                        if not candidates:
                            continue

                        field_changed = False
                        for start_idx, end_idx, candidate in reversed(candidates):
                            # Verify if this candidate is wrapped inside any ai-hints divs
                            is_wrapped = any(w_start <= start_idx and end_idx <= w_end for w_start, w_end in wrapped_ranges)
                            if is_wrapped:
                                continue

                            # Clean candidate of HTML tags and unescape for validation
                            clean_candidate = re.sub(r'<[^>]+>', '', candidate)
                            clean_candidate = html.unescape(clean_candidate).strip()

                            try:
                                parsed = json.loads(clean_candidate)
                                if isinstance(parsed, dict):
                                    is_ai_hints = False
                                    if "hints" in parsed or "options" in parsed or "correct_answer" in parsed:
                                        is_ai_hints = True
                                    elif any(isinstance(val, dict) and ("hints" in val or "options" in val) for val in parsed.values()):
                                        is_ai_hints = True

                                    if is_ai_hints:
                                        # Purge the naked JSON block and its surrounding whitespace/BR tags
                                        left_str = field_val[:start_idx]
                                        right_str = field_val[end_idx:]

                                        left_str = re.sub(r'(?:<br\s*/?>|\s|&nbsp;)+$', '', left_str, flags=re.IGNORECASE)
                                        right_str = re.sub(r'^(?:<br\s*/?>|\s|&nbsp;)+', '', right_str, flags=re.IGNORECASE)

                                        field_val = left_str + right_str
                                        field_changed = True
                            except Exception:
                                pass

                        if field_changed:
                            field_val = re.sub(r'(?:<br\s*/?>|\s|&nbsp;)+$', '', field_val, flags=re.IGNORECASE)
                            note[f_name] = field_val.strip()
                            note_changed = True

                    if note_changed:
                        mw.col.update_note(note)
                        changed["count"] += 1

                except Exception as note_err:
                    logger.error(f"Error purging naked JSON from note {nid}: {note_err}")


            def _purge_done(cancelled, processed):
                mw.reset()
                if cancelled:
                    logger.info(f"AI-Hints: Naked JSON purge CANCELLED by user. Processed {processed} notes, cleaned {changed['count']}.")
                    _show_info_nonmodal(
                        self, "AI-Hints",
                        f"Purge cancelled.\n\n"
                        f"Processed {processed} notes; cleaned {changed['count']} before cancelling.",
                    )
                    return
                logger.info(f"AI-Hints: Naked JSON purge COMPLETED. Successfully cleaned naked JSON blocks from {changed['count']} notes.")
                _show_info_nonmodal(
                    self, "AI-Hints",
                    f"🎉 Purge Complete!\n\n"
                    f"Successfully scanned your collection and cleaned naked JSON blocks from {changed['count']} notes.",
                )

            _run_chunked_progress(
                self, f"Scanning and purging naked JSON in {scope_str}...", total,
                _purge_one, _purge_done, scan_key="purge_naked_json")

        _confirm_modeless(self, "AI-Hints", f"This will scan {scope_str} and safely remove only legacy, un-wrapped ('naked/raw') JSON text blocks, while keeping the proper wrapped AI data completely untouched.\n\nContinue?", _proceed)
    def on_clear_pregen_cache(self):
        """Clears the transient pre-generation disk cache."""
        try:
            from ..reviewer_hooks import _pregenerated_data
            count = len(_pregenerated_data)
            if count == 0:
                tooltip("Pregen cache is already empty.")
                return
            
            def _proceed():
                
                _pregenerated_data.clear()
                tooltip(f"Successfully cleared {count} items from pregen cache.")
            _confirm_modeless(self, "AI-Hints", f"Are you sure you want to clear {count} pre-generated hints from the disk cache?", _proceed)
        except Exception as e:
            logger.error(f"Failed to clear pregen cache: {e}")
            info(f"Failed to clear pregen cache: {e}")

# --- Module Global Lifecycle functions ---
_config_dialog_instance = None

def on_config_dialog(parent=None, tab_index=None, card_ids=None, deck_name=None):
    global _config_dialog_instance
    dialog_parent = parent or mw
    if _config_dialog_instance is not None:
        try:
            if _config_dialog_instance.isVisible():
                 if tab_index is not None:
                     _config_dialog_instance.tabs.setCurrentIndex(tab_index)
                 if card_ids is not None:
                     _config_dialog_instance.set_selected_cards(card_ids)
                 if deck_name is not None:
                     _config_dialog_instance.set_selected_deck(deck_name)
                 try:
                     _config_dialog_instance.sync_batch_multithread_from_disk()
                 except Exception:
                     pass
                 _config_dialog_instance.raise_()
                 _config_dialog_instance.activateWindow()
                 return
        except (RuntimeError, AttributeError):
            _config_dialog_instance = None
        else:
            # Stale hidden instance (dialog closed but not deleted):
            # dispose of it before replacing, or hidden dialogs and
            # their timers accumulate under mw on every reopen.
            try:
                _config_dialog_instance.deleteLater()
            except Exception:
                pass
            _config_dialog_instance = None

    _config_dialog_instance = ConfigDialog(dialog_parent, card_ids=card_ids, deck_name=deck_name)
    _config_dialog_instance.setWindowFlag(Qt.WindowType.Window, True)
    _config_dialog_instance.setWindowModality(Qt.WindowModality.NonModal)
    
    if tab_index is not None:
        _config_dialog_instance.tabs.setCurrentIndex(tab_index)
        
    QTimer.singleShot(50, lambda _d=_config_dialog_instance: _safe_main(_d.show, _d))

def _close_config_dialog_on_shutdown():
    global _config_dialog_instance
    if _config_dialog_instance:
        try:
            _config_dialog_instance.close()
        except Exception:
            pass
        _config_dialog_instance = None

def check_support_on_update():
    """Automatically opens the Support tab once after an update, unless opted out."""
    try:
        # 1. Get current version from VERSION file
        addon_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        version_path = os.path.join(addon_dir, "VERSION")
        if not os.path.exists(version_path):
            return
        with open(version_path, "r", encoding="utf-8") as f:
            current_version = f.read().strip()

        # 2. Get meta state
        meta = mw.addonManager.addonMeta(ADDON_PACKAGE)
        last_version = meta.get("last_seen_version", "")
        opt_out = meta.get("supporter_opt_out", False)

        # 3. Trigger if version changed
        if current_version != last_version:
            meta["last_seen_version"] = current_version
            mw.addonManager.writeAddonMeta(ADDON_PACKAGE, meta)
            
            if not opt_out:
                # Delay the automatic window opening to ensure Anki is stable
                def _open_support():
                    if not mw or not mw.col:
                        return
                    # Open dialog and switch to Support tab (by name, so
                    # reordering tabs cannot break this).
                    on_config_dialog(mw)
                    def _switch_tab():
                        if _config_dialog_instance:
                            tabs = _config_dialog_instance.tabs
                            for i in range(tabs.count()):
                                if tabs.tabText(i) == "Support Authors":
                                    tabs.setCurrentIndex(i)
                                    break
                    QTimer.singleShot(1000, _switch_tab) # Wait for UI to stabilize
                
                QTimer.singleShot(5000, _open_support)
    except Exception as e:
        logger.error(f"AI-Hints: Update check failed: {e}")

def _build_orphans_cleanup_dialog(parent, orphaned_hints, parser):
    """Shared orphaned-hints cleanup dialog behind the config tab and the Tools-menu entry."""
    from aqt.qt import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QMessageBox
    from ..config_io import set_orphans_check_time
    import re

    dialog = QDialog(parent)
    dialog.setWindowTitle("🧹 Orphaned Hints Cleanup")
    dialog.resize(600, 450)
    layout = QVBoxLayout(dialog)

    desc = QLabel(
        "The following orphaned AI hints were detected. These exist in your cards' "
        "JSON data but do not correspond to any active cards (likely because "
        "cloze deletions were removed or note types were changed)."
    )
    desc.setWordWrap(True)
    layout.addWidget(desc)

    list_widget = QListWidget()
    layout.addWidget(list_widget)

    for item in orphaned_hints:
        keys_str = ", ".join([opt[1] for opt in item["orphans"]])
        preview_text = f"📝 {item['preview']}\n   ❌ Orphaned Card Keys: {keys_str}"
        list_widget.addItem(QListWidgetItem(preview_text))

    tip_label = QLabel("💡 <i>Double-click an item or click 'Show in Browser' to view the note in Anki's Browser.</i>")
    tip_label.setWordWrap(True)
    tip_label.setStyleSheet("color: #666; font-size: 11px; margin-top: 2px; margin-bottom: 2px;")
    layout.addWidget(tip_label)

    btn_layout = QHBoxLayout()
    show_btn = QPushButton("🔍 Show in Browser")
    show_btn.setStyleSheet("padding: 6px; border-radius: 4px;")
    show_btn.setEnabled(False)
    clean_btn = QPushButton(f"🔥 Remove {len(orphaned_hints)} Orphaned Hints")
    clean_btn.setStyleSheet("font-weight: bold; background-color: #dc3545; color: white; padding: 6px; border-radius: 4px;")
    btn_layout.addWidget(show_btn)
    btn_layout.addStretch()
    btn_layout.addWidget(clean_btn)
    layout.addLayout(btn_layout)

    def on_show_card():
        selected_row = list_widget.currentRow()
        if selected_row < 0 or selected_row >= len(orphaned_hints):
            return
        query_str = f"nid:{orphaned_hints[selected_row]['note_id']}"
        from aqt import dialogs
        browser = dialogs.open("Browser", mw)
        try:
            browser.search_for(query_str)
        except AttributeError:
            try:
                browser.search(query_str)
            except (AttributeError, TypeError):
                try:
                    try: browser.form.searchEdit.lineEdit().setText(query_str)
                    except AttributeError: browser.form.searchEdit.setText(query_str)
                    try: browser.search()
                    except (AttributeError, TypeError): browser.onSearchActivated()
                except Exception: pass
        browser.setFocus()
        browser.activateWindow()
        browser.raise_()

    def on_selection_changed():
        show_btn.setEnabled(list_widget.currentRow() >= 0)

    list_widget.currentRowChanged.connect(on_selection_changed)
    list_widget.itemDoubleClicked.connect(on_show_card)
    show_btn.clicked.connect(on_show_card)

    def do_clean():
        mw.checkpoint("Clean Orphaned Hints")
        cleaned_count = 0
        logger.info(f"AI-Hints: Starting cleanup of orphaned hints in {len(orphaned_hints)} notes.")
        for item in orphaned_hints:
            note = item["note"]
            fields = list(note.keys())
            if not fields:
                continue
            note_changed = False
            for f_name in fields:
                val = note[f_name]
                if not isinstance(val, str) or parser.json_class not in val:
                    continue
                from ..card_parser import _iter_hint_blocks as _cp_iter_hint_blocks
                new_val = val
                field_changed = False
                matches = list(_cp_iter_hint_blocks(val))
                for match in reversed(matches):
                    block_html = match.group(0)
                    raw_payload = match.group(1)
                    try:
                        parsed = parser._parse_json_payload(raw_payload)
                        if isinstance(parsed, dict) and parser._is_keyed_payload(parsed):
                            keys_removed = 0
                            for opt in item["orphans"]:
                                orphan_block = opt[0]
                                orphan_key = opt[1]
                                if block_html == orphan_block and orphan_key in parsed:
                                    del parsed[orphan_key]
                                    keys_removed += 1
                            if keys_removed > 0:
                                if parsed:
                                    new_payload = parser.serialize_json_payload(parsed)
                                    new_val = new_val[:match.start(1)] + new_payload + new_val[match.end(1):]
                                    field_changed = True
                                else:
                                    new_val = new_val[:match.start()] + new_val[match.end():]
                                    field_changed = True
                    except Exception as e:
                        logger.error(f"Error cleaning orphaned hint block in note {note.id}: {e}")
                if field_changed:
                    # Write back to the field the block actually lives in.
                    # (Previously the last-processed field's text was written
                    # into fields[0], corrupting it when the block was
                    # stored in a later field.)
                    new_val = re.sub(r'(?:<br\s*/?>|\s|&nbsp;)+$', '', new_val, flags=re.IGNORECASE)
                    note[f_name] = new_val.strip()
                    note_changed = True
            if note_changed:
                mw.col.update_note(note)
                cleaned_count += 1

        dialog.accept()
        mw.reset()
        set_orphans_check_time(int(time.time()))
        logger.info(f"AI-Hints: Orphaned hints cleanup COMPLETED. Cleaned data in {cleaned_count} notes.")
        _show_info_nonmodal(
            parent, "Cleanup Complete",
            f"🎉 Successfully cleaned up orphaned AI hints from {cleaned_count} notes!"
        )

    clean_btn.clicked.connect(do_clean)
    dialog.setModal(False)
    dialog.show()
    mw._orphaned_hints_dialog = dialog
    return dialog


def _show_info_nonmodal(parent, title, text):
    """Show an information box without blocking Anki.

    Static QMessageBox.information() is application-modal; scan results
    should be readable (or ignorable) while the user keeps reviewing.
    Parented to the main window so it survives the config dialog closing.
    """
    from aqt.qt import Qt, QMessageBox
    box = QMessageBox(mw)
    box.setWindowTitle(title)
    box.setText(text)
    box.setIcon(QMessageBox.Icon.Information)
    box.setModal(False)
    box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    box.show()
    return box


_chunked_progress_state = {}


def _run_chunked_progress(parent, label, total, process_one, on_done, scan_key="scan"):
    """Run process_one(i) for i in range(total) in short QTimer slices.

    Behind a modeless progress dialog, so Anki stays usable while a
    collection scan runs. process_one handles its own per-item errors.
    on_done(cancelled, processed) runs on the main thread at the end
    (also on cancel). Returns False without starting if a scan with the
    same key is already running.
    """
    from aqt.qt import Qt, QProgressDialog, QTimer

    if _chunked_progress_state.get(scan_key, {}).get("running"):
        prog = _chunked_progress_state[scan_key].get("progress")
        if prog is not None:
            try:
                prog.raise_()
                prog.activateWindow()
            except Exception:
                pass
        _show_info_nonmodal(parent, "AI-Hints", "A similar scan is already running.")
        return False

    progress = QProgressDialog(label, "Cancel", 0, total, mw)
    progress.setWindowModality(Qt.WindowModality.NonModal)
    progress.setMinimumDuration(200)
    progress.setAutoClose(False)
    progress.setAutoReset(False)
    progress.setValue(0)
    progress.show()
    _chunked_progress_state[scan_key] = {"running": True, "progress": progress}
    state = {"i": 0}

    def _finish(cancelled):
        _chunked_progress_state[scan_key] = {"running": False, "progress": None}
        try:
            progress.close()
        except Exception:
            pass
        on_done(cancelled, state["i"])

    def _chunk():
        if progress.wasCanceled():
            _finish(cancelled=True)
            return
        deadline = time.monotonic() + 0.008
        i = state["i"]
        while i < total and time.monotonic() < deadline:
            cur = i
            i += 1
            try:
                process_one(cur)
            except Exception as e:
                logger.error(f"AI-Hints: chunked scan ({scan_key}) item {cur} failed: {e}")
        state["i"] = i
        progress.setValue(i)
        if i < total:
            if progress.wasCanceled():
                _finish(cancelled=True)
                return
            progress.setLabelText(f"{label} ({i} of {total})")
            QTimer.singleShot(0, _chunk)
        else:
            _finish(cancelled=False)

    QTimer.singleShot(0, _chunk)
    return True


_orphan_scan_state = {"running": False, "progress": None}


def _live_widget(widget):
    """Return widget while it still exists (the config dialog may be closed
    mid-scan), otherwise the main window."""
    if widget is None:
        return mw
    try:
        widget.objectName()
        return widget
    except Exception:
        return mw


def _safe_main(fn, owner=None):
    """Run a main-thread callback unless its owner dialog was deleted.

    Background fetch/test workers deliver results via run_on_main long
    after the user may have closed the config (or fallback) dialog;
    touching the dead widgets raises RuntimeError. Callbacks that must
    always run their cleanup (cancellation-flag pops) should not be
    wrapped, or should do cleanup outside the wrapped section.
    """
    try:
        if owner is not None:
            from aqt.qt import sip as _sip
            if _sip.isdeleted(owner):
                return
        fn()
    except RuntimeError:
        pass


def _confirm_modeless(parent, title, text, on_proceed, on_cancel=None, destructive=None):
    """Show a Proceed/Cancel confirmation without blocking Anki.

    Replacement for askUser gates on long operations: nothing runs
    until Proceed is clicked, but the reviewer/browser stay usable
    while the confirmation sits open. Uses QDialogButtonBox so button
    ordering adapts to KDE, GNOME, macOS, and Windows HIG conventions,
    and routes Escape/window-close to ``on_cancel``.
    """
    from aqt.qt import QDialog, QVBoxLayout, QLabel, QDialogButtonBox, Qt
    dlg = QDialog(_live_widget(parent))
    dlg.setWindowTitle(title)
    dlg.setModal(False)
    dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
    layout = QVBoxLayout(dlg)
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    layout.addWidget(lbl)

    if destructive is None:
        _low = f"{title} {text}".lower()
        destructive = any(tok in _low for tok in ("warning", "remove", "delete", "clear", "reset", "restore", "discard"))

    btn_box = QDialogButtonBox(dlg)
    proceed_btn = btn_box.addButton("Proceed", QDialogButtonBox.ButtonRole.AcceptRole)
    cancel_btn = btn_box.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
    if destructive:
        # HIG standard: default focus on Cancel for destructive/reset actions.
        cancel_btn.setDefault(True)
        cancel_btn.setFocus()
    else:
        proceed_btn.setDefault(True)
    layout.addWidget(btn_box)
    dlg.setLayout(layout)

    handled = {"done": False}

    def _on_accept():
        if handled["done"]:
            return
        handled["done"] = True
        dlg.accept()
        on_proceed()

    def _on_reject():
        if handled["done"]:
            return
        handled["done"] = True
        if on_cancel is not None:
            on_cancel()

    proceed_btn.clicked.connect(_on_accept)
    cancel_btn.clicked.connect(dlg.reject)
    dlg.rejected.connect(_on_reject)
    dlg.show()
    return dlg


def _start_orphaned_hints_scan(parent, query, scope_str, time_filter_msg="",
                               only_modified=False, last_check=0,
                               is_standalone=False, empty_message=""):
    """Scan for orphaned hints without blocking Anki.

    The scan runs in short QTimer slices on the main thread behind a
    modeless progress dialog: the event loop stays free between slices,
    so the user can keep reviewing/browsing while it runs. All collection
    access stays on the main thread (no background-thread collection use).
    Cancelling discards the partial results, matching the previous
    synchronous behavior.
    """
    from aqt.qt import Qt, QProgressDialog, QTimer, QMessageBox
    from ..card_parser import CardParser
    from ..config_io import set_orphans_check_time

    if _orphan_scan_state["running"]:
        prog = _orphan_scan_state.get("progress")
        if prog is not None:
            try:
                prog.raise_()
                prog.activateWindow()
            except Exception:
                pass
        _show_info_nonmodal(parent, "AI-Hints",
                            "An orphaned-hints scan is already running.")
        return

    parser = CardParser()
    nids = mw.col.find_notes(query)
    total = len(nids)
    if total == 0:
        if only_modified and last_check > 0:
            set_orphans_check_time(int(time.time()))
        _show_info_nonmodal(parent, "AI-Hints", empty_message)
        return

    # Modeless and parented to the main window (not the config dialog), so
    # neither the reviewer nor the deck browser/browser windows are blocked.
    progress = QProgressDialog(
        f"Scanning {scope_str}{time_filter_msg} for orphaned hints...",
        "Cancel", 0, total, mw)
    progress.setWindowModality(Qt.WindowModality.NonModal)
    progress.setMinimumDuration(200)
    progress.setAutoClose(False)
    progress.setAutoReset(False)
    progress.show()

    _orphan_scan_state["running"] = True
    _orphan_scan_state["progress"] = progress
    orphaned_hints = []
    logger.info(f"AI-Hints: Starting {'standalone ' if is_standalone else ''}scan for orphaned AI hints in {scope_str}{time_filter_msg}.")
    state = {"i": 0}

    def _finish(cancelled):
        _orphan_scan_state["running"] = False
        _orphan_scan_state["progress"] = None
        try:
            progress.close()
        except Exception:
            pass
        if cancelled:
            logger.info(f"AI-Hints: Orphaned hints scan CANCELLED by user. Processed {state['i']} notes.")
            return
        _log_orphaned_results(orphaned_hints, is_standalone=is_standalone)
        effective_parent = _live_widget(parent)
        if not orphaned_hints:
            set_orphans_check_time(int(time.time()))
            _show_info_nonmodal(effective_parent, "Scan Complete",
                                "🎉 No orphaned hints found! Your collection is perfectly clean.")
            return
        _build_orphans_cleanup_dialog(effective_parent, orphaned_hints, parser)

    def _chunk():
        if progress.wasCanceled():
            _finish(cancelled=True)
            return
        deadline = time.monotonic() + 0.008
        i = state["i"]
        while i < total and time.monotonic() < deadline:
            nid = nids[i]
            i += 1
            try:
                note = mw.col.get_note(nid)
                note_orphans = parser.get_orphaned_hints(note)
                if note_orphans:
                    first_field_val = list(note.values())[0] if note.values() else ""
                    preview = parser._clean_html(first_field_val)[:60]
                    if len(first_field_val) > 60:
                        preview += "..."
                    orphaned_hints.append({
                        "note_id": nid,
                        "preview": preview or f"Note ID {nid}",
                        "orphans": note_orphans,
                        "note": note,
                    })
            except Exception as e:
                logger.error(f"Error scanning note {nid} for orphans: {e}")
        state["i"] = i
        progress.setValue(i)
        if i < total:
            if progress.wasCanceled():
                _finish(cancelled=True)
                return
            progress.setLabelText(f"Scanning note {i + 1} of {total}...")
            QTimer.singleShot(0, _chunk)
        else:
            _finish(cancelled=False)

    QTimer.singleShot(0, _chunk)


def on_clean_orphaned_hints(query="", scope_str="entire collection", full_scan=False):
    """Run the orphaned-hints scan and show the cleanup dialog without opening the config window.

    full_scan=True (Shift+click on the Tools-menu item) bypasses the
    modified-since-last-check filter and always scans the full scope.
    """
    if not isinstance(query, str):
        query = ""
    if not isinstance(scope_str, str):
        scope_str = "entire collection"
    _show_orphans_cleanup_dialog_standalone(mw, query, scope_str, full_scan=full_scan)


def _show_orphans_cleanup_dialog_standalone(parent, query="", scope_str="entire collection", full_scan=False):
    """Standalone version of the orphan scan + cleanup dialog that does not require ConfigDialog."""
    if not isinstance(query, str):
        query = ""
    if not isinstance(scope_str, str):
        scope_str = "entire collection"
    from aqt.qt import Qt, QProgressDialog, QApplication, QMessageBox, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton
    from ..card_parser import CardParser
    import json, html, re

    from .widgets import ADDON_PACKAGE
    from ..config_io import get_orphans_check_time, set_orphans_check_time
    config = mw.addonManager.getConfig(ADDON_PACKAGE) or {}
    last_check = get_orphans_check_time()
    
    # Check config settings first to respect user checkbox preference at all times
    only_modified = config.get("maint_only_modified", True)
    from .main_dialog import _config_dialog_instance
    if _config_dialog_instance and hasattr(_config_dialog_instance, "maint_only_modified_cb"):
        only_modified = _config_dialog_instance.maint_only_modified_cb.isChecked()
    if full_scan:
        # Shift+click on the Tools-menu item: always a full-scope scan.
        only_modified = False
    
    time_filter_msg = ""
    if only_modified and last_check > 0:
        elapsed_seconds = max(0.0, time.time() - last_check)
        elapsed_days = int(elapsed_seconds / 86400) + 1
        if query:
            query = f"({query}) edited:{elapsed_days}"
        else:
            query = f"edited:{elapsed_days}"
        time_filter_msg = f" (modified in the last {elapsed_days} day(s))"

    _start_orphaned_hints_scan(
        parent, query, scope_str, time_filter_msg,
        only_modified=only_modified, last_check=last_check,
        is_standalone=True,
        empty_message=f"No notes found in {scope_str}{time_filter_msg}!",
    )

def _log_orphaned_results(orphaned_hints, is_standalone=False):
    prefix = "Standalone orphan scan" if is_standalone else "Orphaned hints scan"
    if not orphaned_hints:
        logger.info(f"AI-Hints: {prefix} COMPLETED. Found orphans in 0 notes.")
        return

    orphaned_details = []
    for item in orphaned_hints:
        nid = item["note_id"]
        note_obj = item["note"]
        card_info = []
        for block, key, val in item["orphans"]:
            try:
                ord_idx = int(key[1:]) - 1
                cid = None
                if hasattr(note_obj, "cards") and callable(note_obj.cards):
                    for c in note_obj.cards():
                        if c.ord == ord_idx:
                            cid = c.id
                            break
                if cid is not None:
                    card_info.append(f"{key} (Card ID: {cid})")
                else:
                    card_info.append(f"{key} (No Card ID)")
            except Exception:
                card_info.append(key)
        orphaned_details.append(f"Note ID: {nid} -> {', '.join(card_info)}")

    details_str = "\n  - " + "\n  - ".join(orphaned_details)
    logger.info(f"AI-Hints: {prefix} COMPLETED. Found orphans in {len(orphaned_hints)} notes.{details_str}")

def init_config_ui():
    from aqt import gui_hooks
    gui_hooks.profile_will_close.append(_close_config_dialog_on_shutdown)
    gui_hooks.profile_did_open.append(check_support_on_update)
    
    mw.addonManager.setConfigAction(ADDON_PACKAGE, on_config_dialog)

    from aqt.qt import QAction
    orphan_action = QAction("Clean Orphaned Hints", mw)
    try:
        orphan_action.setToolTip("Hold Shift while clicking for a full scan (ignores the modified-since-last-check filter)")
    except AttributeError:
        pass

    def _on_orphan_triggered(_checked=False):
        from aqt.qt import QApplication, Qt
        full_scan = bool(QApplication.queryKeyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        on_clean_orphaned_hints(full_scan=full_scan)

    orphan_action.triggered.connect(_on_orphan_triggered)
    
    # Try to find actionEmpty_Cards or search text
    inserted = False
    try:
        tools_menu = mw.form.menuTools
        for action in tools_menu.actions():
            # Check for standard "Empty Cards..." text
            if action.text().replace("&", "") == "Empty Cards...":
                # Find the action AFTER it
                actions = tools_menu.actions()
                idx = actions.index(action)
                if idx + 1 < len(actions):
                    tools_menu.insertAction(actions[idx+1], orphan_action)
                else:
                    tools_menu.addAction(orphan_action)
                inserted = True
                break
    except Exception as e:
        logger.error(f"AI-Hints: Failed to insert menu item at specific location: {e}")

    if not inserted:
        # Fallback to appending if search fails
        mw.form.menuTools.addAction(orphan_action)

    # 2. Add Tools menu entry so the window can be opened any time
    action = mw.form.menuTools.addAction("AI-Hints Config")
    action.triggered.connect(lambda: on_config_dialog(mw))
