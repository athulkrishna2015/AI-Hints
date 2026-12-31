import os
import json
import re
import time
from aqt import mw
from aqt.qt import *
from ..logger import info, tooltip
from ..ai_client import (DEFAULT_MODELS, MODEL_FALLBACKS, PROVIDER_ORDER, MODEL_SUGGESTIONS,
                         AIClient, BUILTIN_PROVIDER_URLS, LAST_FETCH_ERROR)


def _get_blacklist_remaining(provider, model, config=None):
    """Return a human-readable remaining cooldown string, or None if not blacklisted."""
    try:
        from ..ai_client import FAILED_COMBOS_CACHE
        now = time.time()
        min_remaining = None
        for (p, m, _key), expiry in FAILED_COMBOS_CACHE.items():
            if p == provider and m == model:
                remaining = max(0, expiry - now)
                if min_remaining is None or remaining < min_remaining:
                    min_remaining = remaining
        if min_remaining is not None and min_remaining > 0:
            mins = int(min_remaining // 60)
            secs = int(min_remaining % 60)
            if mins >= 60:
                hours = mins // 60
                mins %= 60
                return f"{hours}h {mins}m remaining"
            return f"{mins}m {secs}s remaining"
    except Exception:
        pass
    return None

# Resolve the top-level addon package name (e.g. 'ai_hints_dev' or 'AI-Hints')
ADDON_PACKAGE = __name__.split(".")[0]


class NoWheelComboBox(QComboBox):
    """QComboBox that ignores mouse-wheel scrolling so scrolling the settings
    page never silently changes a dropdown value. The popup list itself still
    scrolls normally; the wheel is only eaten while the popup is closed."""

    def wheelEvent(self, event):  # noqa: N802 (Qt override naming)
        event.ignore()

PERSISTENT_TEST_STATUSES = {}
FETCH_CANCELLATIONS = {}
# provider -> set of model names added by the most recent "fetch all" so the
# UI can highlight them until the config dialog is saved/closed.
NEWLY_ADDED_MODELS = {}
# provider -> set of model names that were in the fallback list before the most
# recent fetch but were NOT returned by the API (i.e. no longer available).
MISSING_FROM_FETCH = {}
# Global advanced-fallback fetches must not share highlighting state with the
# per-provider fallback dialogs, even when they contain the same provider/model.
GLOBAL_NEWLY_ADDED_MODELS = {}
GLOBAL_MISSING_FROM_FETCH = {}

def transient_skip_kwargs(owner, provider):
    """CustomProviderDialog kwargs wiring Skip-on checkboxes to the owner's live
    transient_skip_data dict (created if missing)."""
    data = getattr(owner, "transient_skip_data", None)
    if data is None:
        data = owner.transient_skip_data = {}
    return {"skip_data": data, "skip_provider": provider}


class CustomProviderDialog(QDialog):
    def __init__(self, parent, name="", data=None, config=None, skip_data=None, skip_provider=None):
        super().__init__(parent)
        self.config = config or {}
        self.original_name = name.strip() if isinstance(name, str) else ""
        self.setWindowTitle("Custom Provider")
        layout = QFormLayout(self)

        builtin_defaults = {}
        if self.original_name in BUILTIN_PROVIDER_URLS:
            try:
                with open(os.path.join(os.path.dirname(__file__), "..", "config.json"), "r", encoding="utf-8") as f:
                    shipped_config = json.load(f)
                builtin_defaults = {
                    "model": (shipped_config.get("models", {}) or {}).get(self.original_name, ""),
                }
            except Exception:
                pass
        
        self.name_edit = QLineEdit(name)
        
        default_url = BUILTIN_PROVIDER_URLS.get(self.original_name, "") if self.original_name else ""
        self.default_data = {
            "url": default_url,
            "models_url": "",
            "api_key": "",
            "model": builtin_defaults.get("model", ""),
            "headers": {},
            "body_params": {},
        }
        current_data = data if data else {}
        self.url_edit = QLineEdit((current_data.get("url") or "").strip() or default_url)
        self.key_edit = QLineEdit((current_data.get("api_key") or "").strip() or self.default_data["api_key"])
        self.key_edit.setPlaceholderText("Enter API Key(s)...")
        self.key_edit.setToolTip(
            "Enter one or more API keys separated by commas, semicolons, or newlines.\n"
            "To name/label your keys, use formats:\n"
            "  - name:key (e.g. primary:sk-xxx)\n"
            "  - key (name) (e.g. sk-xxx (backup))"
        )
        
        self.manage_keys_btn = QPushButton("🔑")
        self.manage_keys_btn.setToolTip("Manage Multiple API Keys...")
        self.manage_keys_btn.setFixedWidth(30)
        self.manage_keys_btn.setStyleSheet("padding: 2px;")
        self.manage_keys_btn.clicked.connect(self.on_manage_keys)
        
        key_layout = QHBoxLayout()
        key_layout.addWidget(self.key_edit, 1)
        key_layout.addWidget(self.manage_keys_btn)

        self.model_edit = QLineEdit(current_data.get("model", ""))
        self.models_url_edit = QLineEdit(current_data.get("models_url", ""))
        self.models_url_edit.setPlaceholderText("Optional: URL to fetch models list (defaults to endpoint + /models)")
        self.headers_edit = QTextEdit()
        self.headers_edit.setPlainText(json.dumps(current_data.get("headers", {}), indent=2))
        self.headers_edit.setMaximumHeight(60)

        self.body_params_edit = QTextEdit()
        self.body_params_edit.setPlainText(json.dumps(current_data.get("body_params", {}), indent=2))
        self.body_params_edit.setMaximumHeight(60)
        self.body_params_edit.setToolTip(
            "Extra JSON fields to include in the request body.\n"
            "E.g., {\"think\": false} to disable model reasoning.\n"
            "For GPT-OSS, use levels: {\"think\": \"low\"} (minimal) / \"medium\" / \"high\"."
        )
        
        layout.addRow("Provider Name (ID):", self.name_edit)
        layout.addRow("Endpoint URL:", self.url_edit)
        layout.addRow("API Key:", key_layout)
        
        model_row = QHBoxLayout()
        self.model_edit = QLineEdit(current_data.get("model") or self.default_data["model"])
        model_row.addWidget(self.model_edit)
        self.fetch_btn = QPushButton("Fetch")
        self.fetch_btn.setFixedWidth(50)
        self.fetch_btn.clicked.connect(self.on_fetch)
        model_row.addWidget(self.fetch_btn)
        layout.addRow("Model Name:", model_row)
        
        layout.addRow("Models URL (optional):", self.models_url_edit)
        layout.addRow("Headers (JSON):", self.headers_edit)
        layout.addRow("Body Params (JSON):", self.body_params_edit)

        # Transient provider-skip (per provider x per code, checkbox-driven).
        # Only shown when the caller wires the live transient_skip_data dict.
        self._skip_data = skip_data
        self._skip_provider = (skip_provider or "").strip() if isinstance(skip_provider, str) else ""
        self._skip_dirty = False
        self._skip_reset = False
        self.skip_cbs = {}
        self._skip_custom = set()
        self._skip_row = None
        if self._skip_data is not None and self._skip_provider:
            skip_row = QHBoxLayout()
            self._skip_row = skip_row
            for code in self._skip_code_palette():
                self._add_skip_checkbox(code, checked=(code in self._effective_skip_codes()),
                                        removable=(code not in self._SKIP_CODE_CHOICES))
            skip_reset_btn = QPushButton("↺")
            skip_reset_btn.setFixedWidth(30)
            skip_reset_btn.setStyleSheet("padding: 2px;")
            skip_reset_btn.setToolTip("Reset to the global default skip codes.")
            skip_reset_btn.clicked.connect(self._on_skip_reset)
            skip_row.addWidget(skip_reset_btn)
            self.skip_add_edit = QLineEdit()
            self.skip_add_edit.setPlaceholderText("+ code")
            self.skip_add_edit.setFixedWidth(64)
            self.skip_add_edit.setToolTip("Type an HTTP status code and press Enter to add it.")
            self.skip_add_edit.returnPressed.connect(self._on_skip_add)
            skip_row.addWidget(self.skip_add_edit)
            skip_add_btn = QPushButton("+")
            skip_add_btn.setFixedWidth(30)
            skip_add_btn.setStyleSheet("padding: 2px;")
            skip_add_btn.setToolTip("Add the typed HTTP status code.")
            skip_add_btn.clicked.connect(self._on_skip_add)
            skip_row.addWidget(skip_add_btn)
            skip_row.addStretch()
            skip_row_widget = QWidget()
            skip_row_widget.setLayout(skip_row)
            skip_row_widget.setToolTip(
                "HTTP error codes that stop trying this whole provider for the current "
                "card (one key attempt per card) instead of burning every key/model "
                "on a dead service. The failed key sits out, so the next card "
                "rotates to the next key."
            )
            layout.addRow("Skip on:", skip_row_widget)
        
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.validate_and_accept)
        btns.rejected.connect(self.reject)
        
        restore_btn = QPushButton("Restore Default")
        restore_btn.clicked.connect(self.on_restore_default)
        btns.addButton(restore_btn, QDialogButtonBox.ButtonRole.ResetRole)
        
        layout.addRow(btns)

    def on_manage_keys(self):
        provider = self.name_edit.text().strip() or "custom"
        dlg = ManageKeysDialog(provider, self, self.key_edit.text().strip())
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                self.key_edit.setText(dlg.get_keys_string())
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()

    def on_fetch(self):
        url = self.url_edit.text().strip()
        models_url = self.models_url_edit.text().strip()
        api_key = self.key_edit.text().strip()
        if not url:
            info("Please enter an endpoint URL first.")
            return
            
        try:
            headers = json.loads(self.headers_edit.toPlainText() or "{}")
        except:
            headers = {}
        try:
            body_params = json.loads(self.body_params_edit.toPlainText() or "{}")
        except:
            body_params = {}

        # Use the provider's real name (no fake "TEMP" provider) so logs and
        # error messages refer to the actual provider being edited.
        provider_name = self.name_edit.text().strip() or "custom"
        temp_config = self.config.copy()
        temp_config["custom_providers"] = {
            provider_name: {
                "url": url,
                "models_url": models_url or "",
                "api_key": api_key,
                "headers": headers,
                "body_params": body_params
            }
        }
        
        client = AIClient(temp_config)
        self.fetch_btn.setEnabled(False)
        tooltip("Fetching models...")

        # Fetch on a background thread (like every other fetch/test path):
        # fetch_models makes network calls that can take many seconds, and
        # running them here froze the whole config dialog.
        def _done(models, err):
            try:
                from aqt.qt import sip as _sip
                if _sip.isdeleted(self):
                    return  # dialog closed while the fetch was in flight
            except Exception:
                pass
            try:
                if err is not None:
                    info(f"Fetch failed: {err}")
                elif models:
                    # If model field is empty, automatically set first fetched model as default
                    if not self.model_edit.text().strip():
                        self.model_edit.setText(sorted(models)[0])
                    # Use a menu for selection
                    menu = QMenu(self)
                    for m in sorted(models):
                        action = menu.addAction(m)
                        action.triggered.connect(lambda chk, val=m: self.model_edit.setText(val))
                    menu.exec(self.fetch_btn.mapToGlobal(QPoint(0, self.fetch_btn.height())))
                else:
                    reason = LAST_FETCH_ERROR.get(provider_name) or "check the models URL and API key"
                    info(f"No models found. {reason}")
            finally:
                try:
                    self.fetch_btn.setEnabled(True)
                except RuntimeError:
                    pass  # dialog deleted mid-fetch

        def _runner():
            models, err = None, None
            try:
                models = client.fetch_models(provider_name)
            except Exception as e:
                err = str(e)
            mw.taskman.run_on_main(lambda: _done(models, err))

        import threading
        threading.Thread(target=_runner, daemon=True).start()

    def get_data(self) -> dict:
        return {
            "url": self.url_edit.text().strip(),
            "models_url": self.models_url_edit.text().strip(),
            "api_key": self.key_edit.text().strip(),
            "model": self.model_edit.text().strip(),
            "headers": json.loads(self.headers_edit.toPlainText() or "{}"),
            "body_params": json.loads(self.body_params_edit.toPlainText() or "{}"),
        }

    # Transient provider-skip (per provider x per code, checkbox-driven)
    _SKIP_CODE_CHOICES = (429, 500, 502, 503, 504)

    def _default_skip_codes(self):
        from ..ai_client import TRANSIENT_PROVIDER_ERROR_CODES, _coerce_skip_codes
        codes = (self.config or {}).get("transient_skip_error_codes")
        if codes is None:
            return set(TRANSIENT_PROVIDER_ERROR_CODES)
        coerced = _coerce_skip_codes(codes)
        # A non-empty but unparseable configured value falls back to the
        # defaults instead of silently disabling transient-skip entirely;
        # an explicit empty collection stays empty.
        if not coerced and codes:
            return set(TRANSIENT_PROVIDER_ERROR_CODES)
        return coerced

    def _effective_skip_codes(self):
        from ..ai_client import _coerce_skip_codes
        saved = (self._skip_data or {}).get(self._skip_provider)
        if saved is not None:
            return _coerce_skip_codes(saved)
        return self._default_skip_codes()

    def _skip_code_palette(self):
        palette = list(self._SKIP_CODE_CHOICES)
        for c in sorted(self._default_skip_codes() | self._effective_skip_codes()):
            if c not in palette:
                palette.append(c)
        return palette

    def _on_skip_code_toggled(self):
        self._skip_dirty = True
        self._skip_reset = False

    def _add_skip_checkbox(self, code, checked=True, removable=False):
        existing = self.skip_cbs.get(code)
        if existing is not None:
            existing.setChecked(True)
            return
        cb = QCheckBox(str(code))
        cb.setChecked(checked)
        cb.setToolTip(
            f"Stop trying this provider for the current card when it "
            f"returns HTTP {code} (one key attempt per card). The failed key "
            f"sits out, so the next card rotates to the next key. Uncheck "
            f"all to keep trying every key within one card."
        )
        cb.toggled.connect(self._on_skip_code_toggled)
        self.skip_cbs[code] = cb
        widget = cb
        if removable:
            self._skip_custom.add(code)
            container = QWidget()
            h = QHBoxLayout(container)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(2)
            h.addWidget(cb)
            rm = QPushButton("×")
            rm.setFixedWidth(22)
            rm.setStyleSheet("padding: 2px;")
            rm.setToolTip(f"Remove {code} from this list.")
            rm.clicked.connect(lambda _c=False, c=code, w=container: self._remove_skip_code(c, w))
            h.addWidget(rm)
            widget = container
        if self._skip_row is not None and hasattr(self, "skip_add_edit"):
            self._skip_row.insertWidget(self._skip_row.indexOf(self.skip_add_edit), widget)
        elif self._skip_row is not None:
            self._skip_row.addWidget(widget)

    def _on_skip_add(self):
        try:
            code = int(self.skip_add_edit.text().strip())
        except (TypeError, ValueError):
            return
        self.skip_add_edit.clear()
        if not 100 <= code <= 599:
            return
        self._add_skip_checkbox(code, checked=True, removable=(code not in self._SKIP_CODE_CHOICES))
        self._skip_dirty = True
        self._skip_reset = False

    def _remove_skip_code(self, code, container):
        container.setParent(None)
        container.deleteLater()
        self.skip_cbs.pop(code, None)
        self._skip_custom.discard(code)
        self._skip_dirty = True
        self._skip_reset = False

    def _on_skip_reset(self):
        defaults = self._default_skip_codes()
        for c, cb in self.skip_cbs.items():
            cb.blockSignals(True)
            cb.setChecked(c in defaults)
            cb.blockSignals(False)
        self._skip_dirty = True
        self._skip_reset = True

    def on_restore_default(self):
        if not self.original_name or self.original_name not in BUILTIN_PROVIDER_URLS:
            return
        self.name_edit.setText(self.original_name)
        self.url_edit.setText(self.default_data["url"])
        self.models_url_edit.setText(self.default_data["models_url"])
        self.key_edit.setText(self.default_data["api_key"])
        self.model_edit.setText(self.default_data["model"])
        self.headers_edit.setPlainText(json.dumps(self.default_data["headers"], indent=2))
        self.body_params_edit.setPlainText(json.dumps(self.default_data["body_params"], indent=2))
        tooltip("Restored built-in provider defaults.")

    def validate_and_accept(self):
        if not self.name_edit.text().strip():
            info("Provider name cannot be empty.")
            return
        for field, label in [
            (self.headers_edit, "Headers"),
            (self.body_params_edit, "Body Params"),
        ]:
            try:
                json.loads(field.toPlainText() or "{}")
            except Exception:
                info(f"{label} must be valid JSON.")
                return

        def _finish_accept():
            if self._skip_data is not None and self._skip_provider and self._skip_dirty:
                if self._skip_reset:
                    self._skip_data.pop(self._skip_provider, None)
                else:
                    self._skip_data[self._skip_provider] = sorted(
                        c for c, cb in self.skip_cbs.items() if cb.isChecked()
                    )
            self.accept()

        # If model name is not filled, attempt auto-fallback via fetch_models.
        # That is a network call: run it in the background and accept only
        # once it lands, instead of freezing the dialog on the UI thread.
        if not self.model_edit.text().strip() and self.url_edit.text().strip():
            try:
                temp_config = self.config.copy()
                temp_config["custom_providers"] = {
                    self.name_edit.text().strip() or "custom": {
                        "url": self.url_edit.text().strip(),
                        "models_url": self.models_url_edit.text().strip() or "",
                        "api_key": self.key_edit.text().strip(),
                        "headers": json.loads(self.headers_edit.toPlainText() or "{}"),
                        "body_params": json.loads(self.body_params_edit.toPlainText() or "{}")
                    }
                }
                client = AIClient(temp_config)
            except Exception:
                _finish_accept()
                return

            snapped_provider_name = self.name_edit.text().strip() or "custom"

            def _runner():
                models = None
                try:
                    models = client.fetch_models(snapped_provider_name)
                except Exception:
                    models = None

                def _done():
                    try:
                        from aqt.qt import sip as _sip
                        if _sip.isdeleted(self):
                            return  # dialog closed while the fetch was in flight
                    except Exception:
                        pass
                    if models:
                        self.model_edit.setText(sorted(models)[0])
                    _finish_accept()

                mw.taskman.run_on_main(_done)

            import threading
            threading.Thread(target=_runner, daemon=True).start()
            return

        _finish_accept()

PROVIDER_URLS = {
    "openai": "https://platform.openai.com/api-keys",
    "anthropic": "https://console.anthropic.com/",
    "gemini": "https://aistudio.google.com/app/apikey",
    "groq": "https://console.groq.com/keys",
    "deepseek": "https://platform.deepseek.com/api_keys",
    "openrouter": "https://openrouter.ai/keys",
    "mistral": "https://console.mistral.ai/api-keys/",
    "huggingface": "https://huggingface.co/settings/tokens",
    "sambanova": "https://cloud.sambanova.ai/apis",
    "cerebras": "https://cloud.cerebras.ai/",
    "grok": "https://console.x.ai/",
    "nvidia": "https://build.nvidia.com/explore/discover"
}

class ProviderRowWidget(QWidget):
    def __init__(self, provider, parent_dialog):
        super().__init__()
        self.provider = provider
        self.parent_dialog = parent_dialog
        
        # Give the widget a styled frame/border to group the provider settings beautifully
        self.setStyleSheet("""
            ProviderRowWidget {
                background-color: rgba(0, 0, 0, 0.02);
                border: 1px solid rgba(0, 0, 0, 0.08);
                border-radius: 6px;
            }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(4)
        main_layout.setContentsMargins(8, 8, 8, 8)

        # 1. Top row: Checkbox, Name, API Key, Eye button, Up/Down reorder buttons
        top_layout = QHBoxLayout()
        top_layout.setSpacing(6)

        # Checkbox
        self.enabled_cb = QCheckBox()
        disabled_list = parent_dialog.config.get("disabled_providers", [])
        self.enabled_cb.setChecked(provider not in disabled_list)
        self.enabled_cb.setToolTip(f"Enable or disable fallback to {provider.capitalize()}")
        top_layout.addWidget(self.enabled_cb)

        # Label/Title
        self.label = QLabel(f"<b>{provider.capitalize()}</b>")
        self.label.setMinimumWidth(80)
        top_layout.addWidget(self.label)
        
        # Edit Provider button
        self.edit_provider_btn = QPushButton("✏️")
        self.edit_provider_btn.setAccessibleName(f"Edit {provider.capitalize()} provider")
        self.edit_provider_btn.setToolTip(f"Edit {provider.capitalize()} provider settings (endpoint, key, model, headers, body params)")
        self.edit_provider_btn.setFixedWidth(30)
        self.edit_provider_btn.setStyleSheet("padding: 2px;")
        self.edit_provider_btn.clicked.connect(self.on_edit_provider)
        top_layout.addWidget(self.edit_provider_btn)
        
        # Remove Provider button
        self.remove_provider_btn = QPushButton("🗑️")
        self.remove_provider_btn.setAccessibleName(f"Remove {provider.capitalize()} provider")
        self.remove_provider_btn.setToolTip(f"Remove {provider.capitalize()} provider")
        self.remove_provider_btn.setFixedWidth(30)
        self.remove_provider_btn.setStyleSheet("padding: 2px;")
        self.remove_provider_btn.clicked.connect(self.on_remove_provider)
        top_layout.addWidget(self.remove_provider_btn)
        
        # API Key Label (Clickable link if URL exists)
        url = PROVIDER_URLS.get(provider)
        if url:
            key_label_text = f"<a href='{url}' style='color: #008CBA; text-decoration: none;'>API Key:</a>"
        else:
            key_label_text = "API Key:"
        
        self.key_label = QLabel(key_label_text)
        self.key_label.setOpenExternalLinks(True)
        self.key_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top_layout.addWidget(self.key_label)

        # API Key Input field
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("Enter API Key(s)...")
        self.key_edit.setToolTip(
            "Enter one or more API keys separated by commas, semicolons, or newlines.\n"
            "To name/label your keys, use formats:\n"
            "  - name:key (e.g. primary:sk-xxx)\n"
            "  - key (name) (e.g. sk-xxx (backup))"
        )
        
        # Load existing API key
        keys = parent_dialog.config.get("api_keys", {}) or {}
        self.key_edit.setText(keys.get(provider, ""))
        top_layout.addWidget(self.key_edit, 1)

        # Keys Management Button
        self.manage_keys_btn = QPushButton("🔑")
        self.manage_keys_btn.setAccessibleName(f"Manage {provider.capitalize()} API keys")
        self.manage_keys_btn.setToolTip("Manage Multiple API Keys...")
        self.manage_keys_btn.setFixedWidth(30)
        self.manage_keys_btn.setStyleSheet("padding: 2px;")
        self.manage_keys_btn.clicked.connect(self.on_manage_keys)
        top_layout.addWidget(self.manage_keys_btn)

        # Register key edit in parent_dialog dict for backwards compatibility/saving!
        if not hasattr(parent_dialog, "api_key_edits"):
            parent_dialog.api_key_edits = {}
        parent_dialog.api_key_edits[provider] = self.key_edit

        # Eye Button
        self.eye_btn = QPushButton("👁️")
        self.eye_btn.setAccessibleName(f"Toggle {provider.capitalize()} API key visibility")
        self.eye_btn.setToolTip("Toggle API Key visibility")
        self.eye_btn.setFixedWidth(30)
        self.eye_btn.setStyleSheet("padding: 2px;")
        self.eye_btn.clicked.connect(lambda checked=False, e=self.key_edit: e.setEchoMode(
            QLineEdit.EchoMode.Normal if e.echoMode() == QLineEdit.EchoMode.Password else QLineEdit.EchoMode.Password
        ))
        top_layout.addWidget(self.eye_btn)

        # Up button
        self.up_btn = QPushButton("▲")
        self.up_btn.setAccessibleName(f"Move {provider.capitalize()} up")
        self.up_btn.setToolTip(f"Move {provider.capitalize()} higher in fallback priority")
        self.up_btn.setFixedWidth(30)
        self.up_btn.setStyleSheet("padding: 2px;")
        self.up_btn.clicked.connect(lambda: self.parent_dialog.move_provider_row(self, -1))
        top_layout.addWidget(self.up_btn)

        # Down button
        self.down_btn = QPushButton("▼")
        self.down_btn.setAccessibleName(f"Move {provider.capitalize()} down")
        self.down_btn.setToolTip(f"Move {provider.capitalize()} lower in fallback priority")
        self.down_btn.setFixedWidth(30)
        self.down_btn.setStyleSheet("padding: 2px;")
        self.down_btn.clicked.connect(lambda: self.parent_dialog.move_provider_row(self, 1))
        top_layout.addWidget(self.down_btn)

        main_layout.addLayout(top_layout)

        # 2. Bottom row: Active Model label, Model Selection combo box, Fetch, Test, Fallbacks
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(6)

        # Indent spacer to align with top inputs
        indent_spacer = QSpacerItem(20, 20, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Minimum)
        bottom_layout.addItem(indent_spacer)

        self.model_label = QLabel("Active Model:")
        self.model_label.setStyleSheet("font-weight: bold;")
        bottom_layout.addWidget(self.model_label)

        # Combobox
        self.edit = NoWheelComboBox()
        self.edit.setEditable(True)
        self.edit.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        # Build priority-ordered suggestion list
        default = DEFAULT_MODELS.get(provider, "")
        fallbacks = MODEL_FALLBACKS.get(provider, [])
        suggestions = MODEL_SUGGESTIONS.get(provider, [])

        all_items = []
        seen = set()

        def _add_if_new(model_name):
            if not model_name or model_name in seen: return
            seen.add(model_name)
            all_items.append(model_name)

        # Current saved model first, then the provider's enabled
        # fallback-priority models so the dropdown lists every
        # usable model, not just the active one.
        _cfg = getattr(parent_dialog, "config", {}) or {}
        _add_if_new(str((_cfg.get("models", {}) or {}).get(provider, "") or "").strip())
        _fb = (getattr(parent_dialog, "model_fallbacks_data", {}) or {}).get(provider, []) or []
        _disabled = set((getattr(parent_dialog, "disabled_fallback_models_data", {}) or {}).get(provider, []) or [])
        if isinstance(_fb, list):
            for m in _fb:
                if m not in _disabled:
                    _add_if_new(m)

        _add_if_new(default)
        for m in fallbacks: _add_if_new(m)
        for m in suggestions: _add_if_new(m)
            
        self.edit.addItems(all_items)
        bottom_layout.addWidget(self.edit, 1)

        # Fetch button
        self.fetch_btn = QPushButton("Fetch")
        self.fetch_btn.setFixedWidth(75)
        self.fetch_btn.setStyleSheet("padding: 2px;")
        self.fetch_btn.setToolTip(f"Fetch latest models from {provider.capitalize()} API (requires API key)")
        self.fetch_btn.clicked.connect(lambda: self.parent_dialog.on_fetch_models(self.provider, self.edit, fetch_btn=self.fetch_btn))
        bottom_layout.addWidget(self.fetch_btn)

        # Test button
        self.test_btn = QPushButton("Test")
        self.test_btn.setFixedWidth(65)
        self.test_btn.setStyleSheet("padding: 2px;")
        self.test_btn.setToolTip(f"Run a test generation with the selected {provider.capitalize()} model")
        bottom_layout.addWidget(self.test_btn)

        # Fallbacks button
        self.fallbacks_btn = QPushButton("Fallbacks")
        self.fallbacks_btn.setFixedWidth(90)
        self.fallbacks_btn.setStyleSheet("padding: 2px;")
        self.fallbacks_btn.setToolTip(f"Configure and prioritize fallback models for {provider.capitalize()}")
        self.fallbacks_btn.clicked.connect(self.on_fallbacks_clicked)
        bottom_layout.addWidget(self.fallbacks_btn)

        # Timeout spin
        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(0, 300)
        self.timeout_spin.setSuffix(" s")
        self.timeout_spin.setFixedWidth(75)
        self.timeout_spin.setToolTip("Request timeout in seconds. 0 = use global API request timeout.")
        bottom_layout.addWidget(self.timeout_spin)

        # Default thinking mode for this provider's models (per-model
        # variant columns override it; Auto = provider's own default).
        self.thinking_label = QLabel("Think:")
        bottom_layout.addWidget(self.thinking_label)
        self.thinking_combo = NoWheelComboBox()
        self.thinking_combo.addItems(["Auto", "Off", "Low", "Medium", "High"])
        self.thinking_combo.setFixedWidth(78)
        self.thinking_combo.setToolTip(
            f"Default thinking/reasoning level for {provider.capitalize()} models. "
            "Per-model variant columns override this; Auto = provider's own default."
        )
        _provider_modes = parent_dialog.config.get("provider_thinking_modes") or {}
        _init_mode = str(_provider_modes.get(provider, "auto")).strip().capitalize() if isinstance(_provider_modes, dict) else "Auto"
        _idx = self.thinking_combo.findText(_init_mode)
        if _idx >= 0:
            self.thinking_combo.setCurrentIndex(_idx)
        bottom_layout.addWidget(self.thinking_combo)

        # Status Label
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("font-weight: bold; margin-left: 5px;")
        bottom_layout.addWidget(self.status_label)

        self.edit.currentTextChanged.connect(self.update_blacklist_status)
        self.update_blacklist_status()

        self.test_btn.clicked.connect(lambda: self.parent_dialog.on_test_model(self.provider, self.edit, status_label=self.status_label))

        main_layout.addLayout(bottom_layout)
        
        self.enabled_cb.toggled.connect(self.on_enabled_toggled)
        self.on_enabled_toggled(self.enabled_cb.isChecked())

    def on_enabled_toggled(self, checked):
        self.key_edit.setEnabled(checked)
        self.manage_keys_btn.setEnabled(checked)
        self.eye_btn.setEnabled(checked)
        self.model_label.setEnabled(checked)
        self.edit.setEnabled(checked)
        self.fetch_btn.setEnabled(checked)
        self.test_btn.setEnabled(checked)
        self.up_btn.setEnabled(checked)
        self.down_btn.setEnabled(checked)
        self.fallbacks_btn.setEnabled(checked)
        self.timeout_spin.setEnabled(checked)
        self.edit_provider_btn.setEnabled(checked)
        self.remove_provider_btn.setEnabled(checked)

    def on_edit_provider(self):
        from .tab_providers import CustomProviderDialog
        from ..ai_client import BUILTIN_PROVIDER_NAMES
        custom_providers = getattr(self.parent_dialog, "custom_providers_data", {}) or {}
        is_builtin = self.provider in BUILTIN_PROVIDER_NAMES
        cp_data = None
        if is_builtin:
            cp_data = (getattr(self.parent_dialog, "provider_overrides_data", {}) or {}).get(self.provider)
        else:
            cp_data = custom_providers.get(self.provider)
        if not cp_data:
            cp_data = {
                "url": "",
                "models_url": "",
                "api_key": self.parent_dialog.config.get("api_keys", {}).get(self.provider, ""),
                "model": self.edit.currentText().strip(),
                "headers": {},
                "body_params": {},
            }
        dlg = CustomProviderDialog(self, name=self.provider, data=cp_data, config=self.parent_dialog.config,
                                   **transient_skip_kwargs(self.parent_dialog, self.provider))
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                new_data = dlg.get_data()
                new_name = dlg.name_edit.text().strip()
                if not new_name:
                    return
                if new_name != self.provider and is_builtin:
                    info("Built-in providers cannot be renamed. Edit the built-in provider in place.")
                    return
                if new_name in BUILTIN_PROVIDER_NAMES and new_name != self.provider:
                    info("A provider with that built-in name already exists. Choose a different name.")
                    return
                if new_name != self.provider:
                    if self.provider in custom_providers:
                        del custom_providers[self.provider]
                    custom_providers[new_name] = new_data
                    if not hasattr(self.parent_dialog, "custom_providers_data"):
                        self.parent_dialog.custom_providers_data = {}
                    self.parent_dialog.custom_providers_data.update(custom_providers)
                    if hasattr(self.parent_dialog, "api_key_edits") and self.provider in self.parent_dialog.api_key_edits:
                        del self.parent_dialog.api_key_edits[self.provider]
                    if hasattr(self.parent_dialog, "_rename_provider"):
                        self.parent_dialog._rename_provider(self.provider, new_name)
                    self.provider = new_name
                    self.label.setText(f"<b>{new_name.capitalize()}</b>")
                    self.parent_dialog.api_key_edits[new_name] = self.key_edit
                else:
                    if is_builtin:
                        # Built-in edits never create a custom provider entry.
                        if not hasattr(self.parent_dialog, "provider_overrides_data"):
                            self.parent_dialog.provider_overrides_data = {}
                        self.parent_dialog.provider_overrides_data[self.provider] = new_data
                        custom_providers.pop(self.provider, None)
                    else:
                        custom_providers[self.provider] = new_data
                        if not hasattr(self.parent_dialog, "custom_providers_data"):
                            self.parent_dialog.custom_providers_data = {}
                        self.parent_dialog.custom_providers_data[self.provider] = new_data
                if new_data.get("api_key"):
                    if "api_keys" not in self.parent_dialog.config:
                        self.parent_dialog.config["api_keys"] = {}
                    self.parent_dialog.config["api_keys"][new_name] = new_data["api_key"]
                    self.key_edit.setText(new_data["api_key"])
                tooltip(f"Updated provider: {new_name}")
                if hasattr(self.parent_dialog, "refresh_custom_list"):
                    self.parent_dialog.refresh_custom_list()
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()

    def on_remove_provider(self):
        if self.provider in ("local", "openai", "anthropic", "gemini", "groq", "deepseek", "grok", "openrouter", "mistral", "nvidia", "sambanova", "cerebras", "huggingface"):
            tooltip("Cannot remove built-in providers.")
            return
        def _do_remove():
            custom_providers = getattr(self.parent_dialog, "custom_providers_data", {}) or {}
            custom_providers.pop(self.provider, None)
            if hasattr(self.parent_dialog, "custom_providers_data"):
                self.parent_dialog.custom_providers_data = custom_providers
            (self.parent_dialog.config.get("api_keys") or {}).pop(self.provider, None)
            if hasattr(self.parent_dialog, "api_key_edits") and self.provider in self.parent_dialog.api_key_edits:
                del self.parent_dialog.api_key_edits[self.provider]
            self.setParent(None)
            self.deleteLater()
            if hasattr(self.parent_dialog, "refresh_custom_list"):
                self.parent_dialog.refresh_custom_list()

        from .main_dialog import _confirm_modeless
        _confirm_modeless(
            self, "Remove provider",
            f"Remove provider '{self.provider.capitalize()}' and all its models?",
            _do_remove)

    def on_manage_keys(self):
        dlg = ManageKeysDialog(self.provider, self, self.key_edit.text().strip())
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                self.key_edit.setText(dlg.get_keys_string())
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()

    def update_blacklist_status(self):
        model = self.edit.currentText().strip()
        status_info = PERSISTENT_TEST_STATUSES.get(self.provider)
        if status_info:
            status_text, tooltip_text, style_color, tested_model = status_info
            if tested_model == model:
                self.status_label.setText(status_text)
                self.status_label.setToolTip(tooltip_text)
                self.status_label.setStyleSheet(f"font-weight: bold; color: {style_color}; margin-left: 5px;")
                return
            elif not getattr(self.parent_dialog, "ui_initializing", False):
                # User changed the model, clear stale persistent status
                PERSISTENT_TEST_STATUSES.pop(self.provider, None)
                
        from ..ai_client import is_model_blacklisted
        if model and is_model_blacklisted(self.provider, model):
            self.status_label.setText("🚫 Blacklisted")
            remaining = _get_blacklist_remaining(self.provider, model, getattr(self.parent_dialog, "config", None))
            tooltip_text = "This model is currently blacklisted on cooldown due to recent failures."
            if remaining:
                tooltip_text += f"<br/><i>{remaining} left</i>"
            self.status_label.setToolTip(tooltip_text)
            self.status_label.setStyleSheet("font-weight: bold; color: red; margin-left: 5px;")
        else:
            self.status_label.setText("")
            self.status_label.setToolTip("")

    def on_fallbacks_clicked(self):
        from .tab_providers import FallbackOrderDialog
        
        # Get currently configured fallbacks for this provider
        # Note: We need to pull from the current live config in the parent dialog
        current_fallbacks = self.parent_dialog.model_fallbacks_data.get(self.provider, [])
        
        # We also want to provide some smart suggestions for adding new ones
        suggestions = MODEL_SUGGESTIONS.get(self.provider, [])
        
        active_model = self.edit.currentText().strip()
        self.fallback_dialog = FallbackOrderDialog(self.parent_dialog, self.provider, active_model, current_fallbacks, suggestions)
        self.fallback_dialog.setWindowFlag(Qt.WindowType.Window, True)
        self.fallback_dialog.setWindowModality(Qt.WindowModality.NonModal)
        
        def _save_data():
            try:
                new_active = self.fallback_dialog.get_active_model()
                if new_active and hasattr(self, "edit"):
                    self.edit.setCurrentText(new_active)
                    
                # The full list must keep disabled rows too (they live in the
                # Disabled table now); the disabled map marks which are off.
                new_disabled = self.fallback_dialog.get_disabled_list()
                new_fallbacks = self.fallback_dialog.get_ordered_list() + new_disabled
                if hasattr(self, "parent_dialog") and hasattr(self.parent_dialog, "model_fallbacks_data"):
                    self.parent_dialog.model_fallbacks_data[self.provider] = new_fallbacks

                # Save disabled fallback models
                if hasattr(self, "parent_dialog") and hasattr(self.parent_dialog, "disabled_fallback_models_data"):
                    self.parent_dialog.disabled_fallback_models_data[self.provider] = new_disabled
                
                # Save model timeouts
                new_timeouts = self.fallback_dialog.get_model_timeouts()
                if hasattr(self, "parent_dialog") and hasattr(self.parent_dialog, "model_timeouts_data"):
                    self.parent_dialog.model_timeouts_data[self.provider] = new_timeouts

                # Per-model parameters edited in the dialog's Model Parameters panel
                # Merge only this provider's keys so concurrent edits to other providers are preserved.
                if hasattr(self.parent_dialog, "model_variants_data"):
                    existing_variants = dict(self.parent_dialog.model_variants_data or {})
                    updated_variants = self.fallback_dialog.get_variant_overrides() or {}
                    prefix = f"{self.provider}:"
                    for k in [k for k in existing_variants if str(k).startswith(prefix)]:
                        existing_variants.pop(k, None)
                    for k, v in updated_variants.items():
                        if str(k).startswith(prefix):
                            existing_variants[k] = v
                    self.parent_dialog.model_variants_data = existing_variants
                tooltip(f"Updated fallback priority for {self.provider.capitalize()}")
            except (RuntimeError, AttributeError):
                pass
            
        self.fallback_dialog.accepted.connect(_save_data)
        self.fallback_dialog.show()


class ManageKeysDialog(QDialog):
    def __init__(self, provider, parent_widget, raw_keys_str):
        super().__init__(parent_widget)
        self.setWindowTitle(f"Manage API Keys - {provider.capitalize()}")
        self.resize(550, 300)
        
        layout = QVBoxLayout(self)
        
        # Add instruction label
        label = QLabel("Manage multiple API keys for rotation. Order determines failover priority.")
        label.setStyleSheet("font-style: italic; color: gray;")
        layout.addWidget(label)
        
        # Table widget to show keys
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Enabled", "Name / Label (Optional)", "API Key"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        layout.addWidget(self.table)
        
        # Action Buttons Layout (Add, Remove, Move Up, Move Down)
        btn_layout = QHBoxLayout()
        
        self.add_btn = QPushButton("＋ Add Row")
        self.add_btn.clicked.connect(self.on_add_row)
        btn_layout.addWidget(self.add_btn)
        
        self.remove_btn = QPushButton("－ Remove Row")
        self.remove_btn.clicked.connect(self.on_remove_row)
        btn_layout.addWidget(self.remove_btn)
        
        self.up_btn = QPushButton("▲ Move Up")
        self.up_btn.clicked.connect(self.on_move_up)
        btn_layout.addWidget(self.up_btn)
        
        self.down_btn = QPushButton("▼ Move Down")
        self.down_btn.clicked.connect(self.on_move_down)
        btn_layout.addWidget(self.down_btn)
        
        layout.addLayout(btn_layout)
        
        # Dialog buttons (OK, Cancel)
        dialog_btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        dialog_btns.accepted.connect(self.accept)
        dialog_btns.rejected.connect(self.reject)
        layout.addWidget(dialog_btns)
        
        # Parse and populate existing keys
        self.populate_keys(provider, raw_keys_str)

    def populate_keys(self, provider, raw_keys_str):
        client = AIClient({})
        parsed = client._parse_all_keys(provider, raw_keys_str)
        for item in parsed:
            self.add_key_row(item["name"], item["key"], item["enabled"])

    def add_key_row(self, name, key, enabled):
        row = self.table.rowCount()
        self.table.insertRow(row)
        
        # Checkbox item in column 0
        enabled_item = QTableWidgetItem()
        enabled_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
        enabled_item.setCheckState(Qt.CheckState.Checked if enabled else Qt.CheckState.Unchecked)
        
        name_item = QTableWidgetItem(name)
        key_item = QTableWidgetItem(key)
        
        self.table.setItem(row, 0, enabled_item)
        self.table.setItem(row, 1, name_item)
        self.table.setItem(row, 2, key_item)

    def on_add_row(self):
        self.add_key_row("", "", True)
        row = self.table.rowCount() - 1
        self.table.setCurrentCell(row, 2)
        self.table.editItem(self.table.item(row, 2))

    def on_remove_row(self):
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def _move(self, delta: int):
        row = self.table.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.table.rowCount():
            return

        def _cell(r, c):
            item = self.table.item(r, c)
            if c == 0:
                return item.checkState() == Qt.CheckState.Checked if item else True
            return item.text() if item else ""

        cur = [_cell(row, c) for c in [0, 1, 2]]
        other = [_cell(target, c) for c in [0, 1, 2]]
        for r in [row, target]:
            for c in [0, 1, 2]:
                if not self.table.item(r, c):
                    self.table.setItem(r, c, QTableWidgetItem())
        for r, vals in ((row, other), (target, cur)):
            for c, val in enumerate(vals):
                if c == 0:
                    self.table.item(r, c).setCheckState(Qt.CheckState.Checked if val else Qt.CheckState.Unchecked)
                else:
                    self.table.item(r, c).setText(val)
        self.table.setCurrentCell(target, 0)

    def on_move_up(self):
        self._move(-1)

    def on_move_down(self):
        self._move(1)

    def get_keys_string(self) -> str:
        rows = []
        for row in range(self.table.rowCount()):
            enabled_item = self.table.item(row, 0)
            name_item = self.table.item(row, 1)
            key_item = self.table.item(row, 2)

            enabled = enabled_item.checkState() == Qt.CheckState.Checked if enabled_item else True
            name = name_item.text().strip() if name_item else ""
            key = key_item.text().strip() if key_item else ""

            if not key:
                continue
            rows.append((name, key, enabled))

        def _plain_safe(name, key):
            # The plain format splits entries on , ; and newlines, splits
            # name/key on the first colon, treats a trailing "(name)"/"[name]"
            # as the name, and reads a leading disabled: marker. Entries
            # that would mis-parse under those rules (e.g. a name containing
            # ":", or a key ending in "(x)") must not be serialized plain —
            # doing so silently corrupts the key on the next parse.
            if any(ch in key for ch in ",;\n\r"):
                return False
            if any(ch in name for ch in ":,;\n\r"):
                return False
            if name.lower().startswith(("disabled:", "[disabled]")):
                return False
            if not name and (":" in key or key.lower().startswith(("disabled:", "[disabled]"))):
                return False
            if re.search(r'\s*\([^()]*\)\s*$', key) or re.search(r'\s*\[[^\[\]]*\]\s*$', key):
                return False
            return True

        if all(_plain_safe(name, key) for name, key, _ in rows):
            entries = []
            for name, key, enabled in rows:
                prefix = "" if enabled else "disabled:"
                entries.append(f"{prefix}{name}:{key}" if name else f"{prefix}{key}")
            return ", ".join(entries)

        # JSON list format is accepted by _parse_all_keys and round-trips
        # arbitrary names/keys exactly.
        return json.dumps(
            [{"name": name, "key": key, "enabled": enabled} for name, key, enabled in rows],
            ensure_ascii=False,
        )
