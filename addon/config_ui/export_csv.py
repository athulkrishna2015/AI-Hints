"""Export Cards as CSV dialog (AI Hints context-menu entry).

Opened from the AI Hints submenus in the card browser, the browser
sidebar (deck/tag groups) and the home-screen deck browser. The user
picks a scope (selected cards / deck incl. subdecks / tag / search),
which note fields to include, and export options; AI-Hints payloads
embedded in the fields are stripped unless explicitly kept. The actual
CSV writing lives in ``addon.csv_export`` (Qt-free, unit-tested).
"""
import os
import re
from datetime import datetime

from aqt.qt import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStandardPaths,
    Qt,
    QVBoxLayout,
    QWidget,
)

from ..csv_export import (
    SCOPE_DECK,
    SCOPE_SEARCH,
    SCOPE_SELECTED,
    SCOPE_TAG,
    ExportOptions,
    card_ids_for_scope,
    discover_fields,
    list_deck_names,
    list_tag_names,
    load_export_prefs,
    normalize_tag,
    save_export_prefs,
    write_csv,
)
from ..logger import logger, tooltip


class _NoWheelComboBox(QComboBox):
    """Combo that ignores wheel scrolling while its popup is closed."""

    def wheelEvent(self, event):  # noqa: N802 (Qt override)
        event.ignore()


def default_download_dir() -> str:
    """The user's Downloads folder (QStandardPaths), falling back to
    ~/Downloads when it exists, else the home directory."""
    try:
        loc = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DownloadLocation)
        if loc:
            return str(loc)
    except Exception:
        pass
    home = os.path.expanduser("~")
    cand = os.path.join(home, "Downloads")
    return cand if os.path.isdir(cand) else home


def _sanitize_file_base(text, fallback: str) -> str:
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", str(text or "").strip())
    base = re.sub(r"_+", "_", base).strip("._")
    return base[:80] or fallback


# Same separator set Anki's importer and CSV Import+ auto-detect.
_DELIMITERS = [(",", "Comma (,)"), (";", "Semicolon (;)"), ("\t", "Tab"), ("|", "Pipe (|)")]

_active_dialog = None


def _current_deck_name(col):
    decks = getattr(col, "decks", None) if col is not None else None
    for meth in ("current_id", "get_current_id"):
        fn = getattr(decks, meth, None) if decks is not None else None
        if callable(fn):
            try:
                did = fn()
            except Exception:
                continue
            name_fn = getattr(decks, "name", None)
            if did is not None and callable(name_fn):
                try:
                    return str(name_fn(did))
                except Exception:
                    return ""
    return ""


class ExportCsvDialog(QDialog):
    def __init__(self, parent=None, col=None, card_ids=None, scope=None,
                 scope_value=None):
        super().__init__(parent)
        self.setWindowTitle("Export Cards as CSV")
        # Modeless: Anki stays fully usable while this window is open.
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setMinimumSize(560, 480)

        if col is None:
            try:
                from aqt import mw
                col = getattr(mw, "col", None)
            except Exception:
                col = None
        self._col = col
        self._selected_ids = list(card_ids or [])
        self._prefs = load_export_prefs()
        self._opt_prefs = ExportOptions.from_prefs(self._prefs)
        self._field_checks = {}
        self._last_card_ids = []
        self._last_auto_path = None
        self._initializing = True

        # Whole dialog content scrolls (short screens / many fields);
        # the Cancel/Export buttons stay pinned below the scroll area.
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.addWidget(self._build_scope_group(scope, scope_value))
        content_layout.addWidget(self._build_fields_group())
        content_layout.addWidget(self._build_options_group())
        content_layout.addWidget(self._build_file_row())
        content_layout.addStretch(1)

        self._scroll_area = QScrollArea()
        self._scroll_area.setWidgetResizable(True)
        # Vertical scrolling only: a wide child (e.g. a very long deck
        # name) must clip inside its layout, never force a horizontal
        # scrollbar over the dialog content.
        self._scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll_area.setWidget(content)

        root = QVBoxLayout(self)
        root.addWidget(self._scroll_area, 1)
        root.addLayout(self._build_buttons_row())

        self._initializing = False
        self.refresh_scope()
        # Remember last-used choices even when the dialog is cancelled.
        self.finished.connect(lambda *_args: self._persist_prefs())

    # -- UI construction ----------------------------------------------------

    def _build_scope_group(self, scope_arg, scope_value):
        group = QGroupBox("Export scope")
        layout = QVBoxLayout(group)

        self.radio_selected = QRadioButton("Selected cards")
        self.radio_selected.toggled.connect(self._on_scope_toggled)
        row = QHBoxLayout()
        row.addWidget(self.radio_selected)
        row.addWidget(QLabel("(from the card browser selection)"))
        row.addStretch(1)
        layout.addLayout(row)

        self.radio_deck = QRadioButton("Deck (including subdecks)")
        self.radio_deck.toggled.connect(self._on_scope_toggled)
        self.deck_combo = _NoWheelComboBox()
        # Don't let a very long deck name dictate the combo's width.
        self.deck_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.deck_combo.currentIndexChanged.connect(self._on_scope_value_changed)
        row = QHBoxLayout()
        row.addWidget(self.radio_deck)
        row.addWidget(self.deck_combo, 1)
        layout.addLayout(row)

        self.radio_tag = QRadioButton("Tag")
        self.radio_tag.toggled.connect(self._on_scope_toggled)
        self.tag_edit = QLineEdit()
        self.tag_edit.setPlaceholderText("e.g. marked or parent::child")
        self.tag_edit.editingFinished.connect(self._on_scope_value_changed)
        try:
            completer = QCompleter(list_tag_names(self._col))
            completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            self.tag_edit.setCompleter(completer)
        except Exception:
            pass
        row = QHBoxLayout()
        row.addWidget(self.radio_tag)
        row.addWidget(self.tag_edit, 1)
        layout.addLayout(row)

        self.radio_search = QRadioButton("Custom search")
        self.radio_search.toggled.connect(self._on_scope_toggled)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText('e.g. deck:"Japanese" tag:marked')
        self.search_edit.editingFinished.connect(self._on_scope_value_changed)
        row = QHBoxLayout()
        row.addWidget(self.radio_search)
        row.addWidget(self.search_edit, 1)
        layout.addLayout(row)

        self.count_label = QLabel("Cards in scope: —")
        layout.addWidget(self.count_label)

        # Preselect: explicit caller argument wins, then prefs, then current deck.
        deck_names = list_deck_names(self._col)
        scope = scope_arg
        value = scope_value
        if scope is None:
            if self._selected_ids:
                scope = SCOPE_SELECTED
            elif self._prefs.get("scope") in (SCOPE_DECK, SCOPE_TAG, SCOPE_SEARCH):
                scope = self._prefs["scope"]
                value = value or self._prefs.get("scope_value")
            else:
                scope = SCOPE_DECK
                value = value or _current_deck_name(self._col)
        if scope == SCOPE_DECK:
            value = value or self._current_deck_pref() or _current_deck_name(self._col)
            self.radio_deck.setChecked(True)
        elif scope == SCOPE_TAG:
            self.radio_tag.setChecked(True)
            if value:
                self.tag_edit.setText(str(value))
        elif scope == SCOPE_SEARCH:
            self.radio_search.setChecked(True)
            if value:
                self.search_edit.setText(str(value))
        else:
            self.radio_selected.setChecked(True)
        if value and scope == SCOPE_DECK:
            # Combo is still empty here; check the names list itself or
            # the preselected deck ends up duplicated in the dropdown.
            if str(value) not in deck_names:
                deck_names.append(str(value))
        self.deck_combo.addItems(deck_names)
        if value and scope == SCOPE_DECK:
            idx = self.deck_combo.findText(str(value))
            if idx >= 0:
                self.deck_combo.setCurrentIndex(idx)
        elif self._prefs.get("scope_value") and self._prefs.get("scope") == SCOPE_DECK:
            idx = self.deck_combo.findText(str(self._prefs["scope_value"]))
            if idx >= 0:
                self.deck_combo.setCurrentIndex(idx)
        return group

    def _current_deck_pref(self):
        if self._prefs.get("scope") == SCOPE_DECK:
            return self._prefs.get("scope_value") or ""
        return ""

    def _build_fields_group(self):
        group = QGroupBox("Fields to export")
        layout = QVBoxLayout(group)
        btn_row = QHBoxLayout()
        select_all = QPushButton("Select all")
        select_all.clicked.connect(lambda: self._set_all_fields(True))
        select_none = QPushButton("Select none")
        select_none.clicked.connect(lambda: self._set_all_fields(False))
        btn_row.addWidget(select_all)
        btn_row.addWidget(select_none)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

        self._fields_host = QWidget()
        self._fields_layout = QVBoxLayout(self._fields_host)
        self._fields_layout.addStretch(1)
        # No nested scroll area: the dialog-level scroll area governs,
        # so mouse-wheel scrolling works consistently over the whole window.
        layout.addWidget(self._fields_host)
        return group

    def _build_options_group(self):
        group = QGroupBox("Options")
        layout = QVBoxLayout(group)
        prefs = self._opt_prefs

        self.chk_remove_ai = QCheckBox("Remove AI-Hints data from fields")
        self.chk_remove_ai.setChecked(prefs.remove_ai_hints)
        self.chk_remove_ai.setToolTip(
            "Strip embedded AI-Hints hint/option payloads from the exported "
            "field text. The stored notes are never modified.")
        layout.addWidget(self.chk_remove_ai)

        self.chk_plain = QCheckBox("Strip HTML (plain text)")
        self.chk_plain.setChecked(prefs.plain_text)
        self.chk_plain.setToolTip(
            "Convert field HTML to plain text (<br> and block breaks become newlines).")
        layout.addWidget(self.chk_plain)

        self.chk_per_note = QCheckBox("One row per note (instead of per card)")
        self.chk_per_note.setChecked(prefs.per_note)
        layout.addWidget(self.chk_per_note)

        self.chk_header = QCheckBox("Include header row")
        self.chk_header.setChecked(prefs.include_header)
        layout.addWidget(self.chk_header)

        delim_row = QHBoxLayout()
        delim_row.addWidget(QLabel("Delimiter:"))
        self.delim_combo = _NoWheelComboBox()
        self.delim_combo.setToolTip(
            "Field separator. Anki's importer and CSV Import+ auto-detect "
            "comma, semicolon, tab, and pipe; cells containing the separator "
            "are quoted per the CSV standard, so either side round-trips.")
        for value, label in _DELIMITERS:
            self.delim_combo.addItem(label, value)
        for idx, (value, _label) in enumerate(_DELIMITERS):
            if value == prefs.delimiter:
                self.delim_combo.setCurrentIndex(idx)
                break
        delim_row.addWidget(self.delim_combo)
        delim_row.addStretch(1)
        layout.addLayout(delim_row)

        meta_row = QVBoxLayout()
        self.chk_tags = QCheckBox("Include Tags column")
        self.chk_tags.setChecked(prefs.include_tags)
        self.chk_deck = QCheckBox("Include Deck column")
        self.chk_deck.setChecked(prefs.include_deck)
        self.chk_note_type = QCheckBox("Include Note Type column")
        self.chk_note_type.setChecked(prefs.include_note_type)
        self.chk_card_id = QCheckBox("Include Card ID column")
        self.chk_card_id.setChecked(prefs.include_card_id)
        self.chk_note_id = QCheckBox("Include Note ID column")
        self.chk_note_id.setChecked(prefs.include_note_id)
        self.chk_guid = QCheckBox("Include GUID column")
        self.chk_guid.setChecked(prefs.include_guid)
        self.chk_guid.setToolTip(
            "Anki's importer can match existing notes by GUID when this "
            "column is mapped, enabling round-trip updates instead of duplicates.")
        for chk in (self.chk_tags, self.chk_deck, self.chk_note_type,
                    self.chk_card_id, self.chk_note_id, self.chk_guid):
            meta_row.addWidget(chk)
        layout.addLayout(meta_row)
        return group

    def _initial_export_dir(self) -> str:
        last = str(self._prefs.get("last_dir") or "")
        if last and os.path.isdir(last):
            return last
        return default_download_dir()

    def _auto_filename(self) -> str:
        scope, value = self.current_scope()
        if scope == SCOPE_DECK:
            base = _sanitize_file_base(value, "deck")
        elif scope == SCOPE_TAG:
            base = "tag_" + _sanitize_file_base(normalize_tag(value), "tag")
        elif scope == SCOPE_SEARCH:
            base = "search_results"
        else:
            base = "selected_cards"
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        return f"{base}_{stamp}.csv"

    def _refresh_auto_path(self):
        """Fill the output path with an auto-generated filename unless the
        user typed/picked their own path (detected by divergence from the
        last auto-generated value)."""
        current = self.path_edit.text().strip()
        if current and self._last_auto_path is not None and current != self._last_auto_path:
            return  # user-edited path wins; never clobber it
        directory = os.path.dirname(current) if current else ""
        if not directory or not os.path.isdir(directory):
            directory = self._initial_export_dir()
        new_path = os.path.join(directory, self._auto_filename())
        self._last_auto_path = new_path
        self.path_edit.setText(new_path)

    def _persist_prefs(self):
        """Save current dialog choices as the last-used configuration."""
        try:
            options = self.collect_options()
            prefs = options.to_prefs()
            scope, value = self.current_scope()
            prefs["scope"] = scope
            prefs["scope_value"] = value
            path = self.path_edit.text().strip()
            if path:
                prefs["last_dir"] = os.path.dirname(path)
                prefs["last_filename"] = os.path.basename(path)
            save_export_prefs(prefs)
        except Exception:
            pass

    def _build_file_row(self):
        group = QGroupBox("Output file")
        layout = QHBoxLayout(group)
        # Auto-filled by _refresh_auto_path (Downloads/last-used folder +
        # scope-based timestamped filename) during refresh_scope().
        self.path_edit = QLineEdit("")
        browse = QPushButton("Browse...")
        browse.clicked.connect(self._on_browse)
        layout.addWidget(self.path_edit, 1)
        layout.addWidget(browse)
        return group

    def _build_buttons_row(self):
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.export_btn = QPushButton("Export")
        self.export_btn.setDefault(True)
        self.export_btn.clicked.connect(self._on_export)
        row.addWidget(cancel)
        row.addWidget(self.export_btn)
        return row

    # -- Scope handling -----------------------------------------------------

    def _on_scope_toggled(self, _checked=False):
        if not self._initializing:
            self.refresh_scope()

    def _on_scope_value_changed(self, *_args):
        if not self._initializing:
            self.refresh_scope()

    def current_scope(self):
        if self.radio_deck.isChecked():
            return SCOPE_DECK, self.deck_combo.currentText().strip()
        if self.radio_tag.isChecked():
            return SCOPE_TAG, self.tag_edit.text()
        if self.radio_search.isChecked():
            return SCOPE_SEARCH, self.search_edit.text()
        return SCOPE_SELECTED, None

    def resolve_ids(self):
        scope, value = self.current_scope()
        if self._col is None:
            return []
        try:
            return card_ids_for_scope(self._col, scope, value, self._selected_ids)
        except Exception as e:
            logger.error(f"AI-Hints: Export scope resolution failed: {e}")
            return []

    def refresh_scope(self):
        scope, _value = self.current_scope()
        self.radio_selected.setText(
            f"Selected cards ({len(self._selected_ids)})"
            if self._selected_ids else "Selected cards")
        self.radio_selected.setEnabled(bool(self._selected_ids))
        self.deck_combo.setEnabled(scope == SCOPE_DECK)
        self.tag_edit.setEnabled(scope == SCOPE_TAG)
        self.search_edit.setEnabled(scope == SCOPE_SEARCH)

        self._last_card_ids = self.resolve_ids()
        self.count_label.setText(f"Cards in scope: {len(self._last_card_ids)}")
        self._repopulate_fields()
        self._refresh_auto_path()

    def _repopulate_fields(self):
        fields = []
        if self._col is not None and self._last_card_ids:
            try:
                fields = discover_fields(self._col, self._last_card_ids)
            except Exception as e:
                logger.error(f"AI-Hints: Export field discovery failed: {e}")
        previous = {name: chk.isChecked() for name, chk in self._field_checks.items()}
        pref_fields = self._opt_prefs.fields

        # Clear existing checkboxes (keep the trailing stretch last).
        while self._fields_layout.count() > 1:
            item = self._fields_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._field_checks = {}
        use_prefs = pref_fields is not None and not previous
        for name in fields:
            chk = QCheckBox(name)
            if name in previous:
                chk.setChecked(previous[name])
            elif use_prefs:
                chk.setChecked(name in pref_fields)
            else:
                chk.setChecked(True)
            self._fields_layout.insertWidget(self._fields_layout.count() - 1, chk)
            self._field_checks[name] = chk

    def _set_all_fields(self, checked):
        for chk in self._field_checks.values():
            chk.setChecked(checked)

    def selected_fields(self):
        return [name for name, chk in self._field_checks.items() if chk.isChecked()]

    # -- Export -------------------------------------------------------------

    def collect_options(self):
        return ExportOptions(
            fields=self.selected_fields(),
            remove_ai_hints=self.chk_remove_ai.isChecked(),
            plain_text=self.chk_plain.isChecked(),
            per_note=self.chk_per_note.isChecked(),
            include_tags=self.chk_tags.isChecked(),
            include_deck=self.chk_deck.isChecked(),
            include_note_type=self.chk_note_type.isChecked(),
            include_card_id=self.chk_card_id.isChecked(),
            include_note_id=self.chk_note_id.isChecked(),
            include_guid=self.chk_guid.isChecked(),
            include_header=self.chk_header.isChecked(),
            delimiter=self.delim_combo.currentData() or ",",
        )

    def _on_browse(self):
        current = self.path_edit.text().strip()
        start_dir = os.path.dirname(current) if current else default_download_dir()
        path, _filter = QFileDialog.getSaveFileName(
            self, "Export Cards as CSV", start_dir, "CSV Files (*.csv)")
        if path:
            if not path.lower().endswith(".csv"):
                path += ".csv"
            self.path_edit.setText(path)

    def _on_export(self):
        options = self.collect_options()
        if not options.fields and not any((
            options.include_tags, options.include_deck, options.include_note_type,
            options.include_card_id, options.include_note_id, options.include_guid,
        )):
            tooltip("AI-Hints: Select at least one field to export.")
            return
        card_ids = self.resolve_ids()
        if not card_ids:
            scope, value = self.current_scope()
            tooltip("AI-Hints: No cards found in the selected export scope"
                    f" ({value or scope}).")
            return
        path = self.path_edit.text().strip()
        if not path:
            self._on_browse()
            path = self.path_edit.text().strip()
            if not path:
                return
        if not path.lower().endswith(".csv"):
            path += ".csv"
        self.path_edit.setText(path)
        parent_dir = os.path.dirname(path)
        if parent_dir:
            try:
                os.makedirs(parent_dir, exist_ok=True)
            except Exception:
                pass
        self._persist_prefs()

        def on_done(stats):
            self.export_btn.setEnabled(True)
            if isinstance(stats, dict) and stats.get("error"):
                on_failure(stats["error"])
                return
            rows = stats.get("rows", 0) if isinstance(stats, dict) else 0
            tooltip(f"AI-Hints: Exported {rows} row(s) to CSV.")
            self.accept()

        def on_failure(exc):
            self.export_btn.setEnabled(True)
            logger.error(f"AI-Hints: CSV export to {path} failed: {exc}")
            tooltip("AI-Hints: CSV export failed — see the AI-Hints log for details.")

        # Background export WITHOUT QueryOp.with_progress(): its progress
        # dialog is application-modal and would block Anki for the whole
        # run. Without it the main window stays usable; completion is
        # reported by tooltip. Errors are returned as a dict so on_done
        # (the only QueryOp callback) can surface them and re-enable.
        self.export_btn.setEnabled(False)
        try:
            from aqt.operations import QueryOp

            def _op(col):
                try:
                    return write_csv(col, card_ids, path, options)
                except Exception as e:
                    return {"error": f"{type(e).__name__}: {e}"}

            QueryOp(parent=self, op=_op, success=on_done).run_in_background()
        except Exception:
            try:
                on_done(write_csv(self._col, card_ids, path, options))
            except Exception as e:
                on_failure(e)


def open_export_csv_dialog(parent=None, card_ids=None, scope=None, scope_value=None):
    """Show the export dialog (modeless, one instance at a time)."""
    global _active_dialog
    if _active_dialog is not None:
        try:
            _active_dialog.close()
        except Exception:
            pass
        _active_dialog = None
    dlg = ExportCsvDialog(parent, card_ids=card_ids, scope=scope,
                          scope_value=scope_value)
    _active_dialog = dlg

    def _clear(_result=0, _dlg=dlg):
        global _active_dialog
        if _active_dialog is _dlg:
            _active_dialog = None

    try:
        dlg.finished.connect(_clear)
    except Exception:
        pass
    dlg.show()
    return dlg
