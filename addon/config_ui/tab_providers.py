import json
import os
import re
from aqt import mw
from aqt.qt import *
from ..logger import info, tooltip
from ..ai_client import DEFAULT_MODELS, MODEL_SUGGESTIONS, MODEL_FALLBACKS, PROVIDER_ORDER
from ..ai_client import is_model_blacklisted, is_model_deprecated
from .widgets import (CustomProviderDialog, ProviderRowWidget, NoWheelComboBox, PERSISTENT_TEST_STATUSES,
                      FETCH_CANCELLATIONS, NEWLY_ADDED_MODELS, MISSING_FROM_FETCH,
                      GLOBAL_NEWLY_ADDED_MODELS, GLOBAL_MISSING_FROM_FETCH,
                      transient_skip_kwargs,
                      _get_blacklist_remaining)
from .variant_columns import (
    HEADERS as VARIANT_HEADERS, WIDTHS as VARIANT_WIDTHS,
    install_variant_columns, set_variant_cells, harvest_variant_cells,
)

DEFAULT_TEST_QUESTION = "Why does a rotating magnet fall slower through a copper tube than a non-magnetic mass of the same size?"
DEFAULT_TEST_ANSWER = "Due to Faraday's law of induction and Lenz's law, the falling magnet induces eddy currents in the copper tube, creating an opposing magnetic field that exerts an upward electromagnetic braking force."

TEST_CANCELLATIONS = {}


def cancel_other_model_tests(keep_key):
    """Cancel every other in-flight model-test run so two tests from different
    dialogs (e.g. a per-provider fallback test and the global priority test)
    never run at the same time and interleave their log output."""
    for k in list(TEST_CANCELLATIONS.keys()):
        if k != keep_key:
            TEST_CANCELLATIONS[k] = True


# Highlight colours for newly added vs missing vs deprecated models in fallback lists.
# Kept as hex strings and resolved lazily so imports stay safe in headless tests.
COL_NEW_BG = "#d9f2cd"
COL_NEW_FG = "#1e7e34"
COL_MISSING_BG = "#fff0c8"
COL_MISSING_FG = "#8a6d1a"
COL_DEP_BG = "#ffe1e1"
COL_DEP_FG = "#b71c1c"

def _build_remove_menu(callback):
    menu = QMenu()
    menu.addAction("Remove Selected", lambda: callback("selected"))
    menu.addAction("Remove Deprecated", lambda: callback("deprecated"))
    menu.addAction("Remove No Longer Returned", lambda: callback("missing"))
    menu.addAction("Remove Deprecated & No Longer Returned", lambda: callback("flagged"))
    return menu


def _build_test_menu(callback):
    menu = QMenu()
    menu.addAction("Test Checked", lambda: callback("checked"))
    menu.addAction("Test Row", lambda: callback("row"))
    menu.addAction("Test Newly Fetched", lambda: callback("new"))
    menu.addAction("Test All", lambda: callback("all"))
    return menu


def normalized_model_key(model):
    name = (model or "").strip().casefold()
    if name.endswith(":free"):
        name = name[: -len(":free")]
    if "/" in name:
        name = name.rsplit("/", 1)[-1]
    return re.sub(r"[^a-z0-9]", "", name)


def cluster_pairs_by_model(pairs):
    seen = {}
    for _, model in pairs:
        key = normalized_model_key(model)
        if key not in seen:
            seen[key] = len(seen)
    return [pairs[i] for i in sorted(range(len(pairs)), key=lambda i: (seen[normalized_model_key(pairs[i][1])], i))]


def sort_pairs_by(pairs, kind):
    if kind == "model":
        return sorted(pairs, key=lambda p: (normalized_model_key(p[1]), p[1].casefold(), p[0].casefold()))
    return sorted(pairs, key=lambda p: (p[0].casefold(), p[1].casefold()))


def prune_orphan_pairs(pairs, known_providers):
    current, orphaned = [], 0
    for item in pairs or []:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            if item[0] in known_providers:
                current.append((item[0], item[1]))
            else:
                orphaned += 1
    return current, orphaned


def merge_provider_into_global(global_on, global_off, provider, enabled_models, all_models):
    """Acting per-provider window wins, WITHOUT reshuffling global order.

    Existing pairs keep their exact positions; only brand-new pairs are
    appended. The user's Advanced Fallback Priority order is authoritative
    for ordering even when membership comes from the per-provider window.
    """
    enabled = set(enabled_models)
    wanted = {m: (m in enabled) for m in all_models}

    def rebuild(lst, want_enabled):
        out = []
        seen = set()
        for entry in lst or []:
            pair = tuple(entry)
            if pair[0] != provider:
                out.append(list(pair))
                continue
            model = pair[1]
            if model not in wanted or wanted[model] != want_enabled:
                continue
            out.append(list(pair))
            seen.add(model)
        for model, is_enabled in wanted.items():
            if model not in seen and is_enabled == want_enabled:
                out.append([provider, model])
        return out

    return rebuild(global_on, True), rebuild(global_off, False)


def merge_global_into_provider(fallbacks, disabled_fallbacks, pair_states):
    """Acting global window wins: pair_states maps (provider, model) -> enabled bool."""
    result_fb = dict(fallbacks or {})
    result_off = dict(disabled_fallbacks or {})
    by_provider = {}
    for (provider, model), enabled in pair_states.items():
        by_provider.setdefault(provider, []).append((model, enabled))
    for provider, items in by_provider.items():
        all_models = [model for model, _ in items]
        enabled = [model for model, on in items if on]
        enabled_set = set(enabled)
        # Enabled rows first (in the acting window's order), then disabled —
        # matches the existing get_ordered_list() + get_disabled_list() save.
        result_fb[provider] = enabled + [m for m in all_models if m not in enabled_set]
        result_off[provider] = [m for m in all_models if m not in enabled_set]
    return result_fb, result_off


def remove_pair_from_lists(fallbacks, disabled_fallbacks, global_on, global_off, provider, model):
    """Remove one (provider, model) pair from all four priority lists."""
    fb = dict(fallbacks or {})
    off = dict(disabled_fallbacks or {})
    if provider in fb:
        fb[provider] = [m for m in fb[provider] if m != model]
    if provider in off:
        off[provider] = [m for m in off[provider] if m != model]
    on_list = [list(p) for p in (global_on or []) if tuple(p) != (provider, model)]
    off_list = [list(p) for p in (global_off or []) if tuple(p) != (provider, model)]
    return fb, off, on_list, off_list


def provider_enabled_pairs(main_dialog):
    """Return provider/model pairs enabled in the per-provider fallback data."""
    result = []
    config = getattr(main_dialog, "config", {}) or {}
    models = config.get("models", {}) or {}
    fallbacks = getattr(main_dialog, "model_fallbacks_data", {}) or {}
    disabled = getattr(main_dialog, "disabled_fallback_models_data", {}) or {}
    disabled_providers = set(config.get("disabled_providers", []) or [])
    providers = set(fallbacks) | set(models)
    custom = getattr(main_dialog, "custom_providers_data", {}) or {}
    if isinstance(custom, dict):
        providers.update(custom)
        for provider, data in custom.items():
            if isinstance(data, dict) and data.get("model"):
                models = dict(models)
                models.setdefault(provider, data["model"])
    for provider in sorted(providers):
        if provider in disabled_providers:
            continue
        blocked = set(disabled.get(provider, []) or [])
        candidates = list(fallbacks.get(provider, []) or [])
        active = models.get(provider, "") if isinstance(models, dict) else ""
        if active:
            candidates.insert(0, active)
        for model in candidates:
            pair = (provider, model)
            if model and model not in blocked and pair not in result:
                result.append(pair)
    return result


class _FallbackTable(QTableWidget):
    MIME_TYPE = "application/x-ai-hints-fallback-rows"

    def __init__(self, drop_handler, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._drop_handler = drop_handler
        self._drop_pos = None
        self._scroll_direction = 0
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(45)
        self._scroll_timer.timeout.connect(self._scroll_drag_position)

    def _scroll_drag_position(self):
        if not self._scroll_direction:
            return
        scrollbar = self.verticalScrollBar()
        value = scrollbar.value()
        next_value = value + self._scroll_direction
        if next_value == value:
            self._stop_drag_scroll()
            return
        scrollbar.setValue(next_value)
        self.update()

    def _stop_drag_scroll(self):
        self._scroll_direction = 0
        self._scroll_timer.stop()

    def startDrag(self, supported_actions):
        if not self.selectionModel().selectedRows():
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(self.MIME_TYPE, QByteArray(b"ai-hints-fallback-rows"))
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(self.MIME_TYPE):
            super().dragEnterEvent(event)
            self._drop_pos = event.position().toPoint()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(self.MIME_TYPE):
            # Let QTableWidget update its insertion-line painting state. The
            # drop event remains custom so Qt never moves or deletes cells.
            super().dragMoveEvent(event)
            margin = 48
            y = event.position().toPoint().y()
            height = self.viewport().height()
            if y < margin:
                self._scroll_direction = -1
            elif y > height - margin:
                self._scroll_direction = 1
            else:
                self._scroll_direction = 0
                self._scroll_timer.stop()
            if self._scroll_direction and not self._scroll_timer.isActive():
                self._scroll_timer.start()
            self._drop_pos = event.position().toPoint()
            self.update()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        self._stop_drag_scroll()
        self._drop_pos = None
        self.update()
        if not event.mimeData().hasFormat(self.MIME_TYPE):
            event.ignore()
            return
        self._drop_handler(self, event)

    def dragLeaveEvent(self, event):
        self._stop_drag_scroll()
        self._drop_pos = None
        self.update()
        super().dragLeaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._drop_pos is None:
            return
        index = self.indexAt(self._drop_pos)
        if index.isValid():
            rect = self.visualRect(index)
            y = rect.top() if self._drop_pos.y() < rect.center().y() else rect.bottom() + 1
        else:
            y = self.viewport().height()
            if self.rowCount():
                last = self.visualRect(self.model().index(self.rowCount() - 1, 0))
                y = last.bottom() + 1 if last.isValid() else y
        painter = QPainter(self.viewport())
        painter.setPen(QPen(QColor("#35bfff"), 3))
        painter.drawLine(0, y, self.viewport().width(), y)
        painter.setPen(QPen(QColor("#b9efff"), 1))
        painter.drawLine(0, y - 2, self.viewport().width(), y - 2)
        painter.drawLine(0, y + 2, self.viewport().width(), y + 2)
        painter.end()


class FallbackPriorityDialog(QDialog):
    def _init_column_order(self, attr_name):
        """Restore drag-reordered columns and persist future moves."""
        saved = getattr(self.main_dialog, attr_name, None)
        order = list(saved) if isinstance(saved, list) else []
        self._column_order_attr = attr_name
        self._column_order = order
        self._applying_column_order = True
        try:
            for table in self._tables():
                header = table.horizontalHeader()
                if (len(order) == table.columnCount()
                        and set(order) == set(range(table.columnCount()))):
                    for visual, logical in enumerate(order):
                        if header.logicalIndex(visual) != logical:
                            header.moveSection(header.visualIndex(logical), visual)
                header.sectionMoved.connect(self._on_column_moved)
        finally:
            self._applying_column_order = False

    def _on_column_moved(self, logical, old_visual, new_visual):
        if getattr(self, "_applying_column_order", False):
            return
        tables = self._tables()
        if not tables:
            return
        # Capture the order from the header the user actually dragged; the
        # other list is then mirrored to it below.
        sender = self.sender()
        header = next(
            (t.horizontalHeader() for t in tables if t.horizontalHeader() is sender),
            tables[0].horizontalHeader(),
        )
        order = [header.logicalIndex(v) for v in range(header.count())]
        self._column_order = order
        setattr(self.main_dialog, self._column_order_attr, order)
        # Mirror the order onto the other list in this dialog.
        self._applying_column_order = True
        try:
            for table in tables:
                if table.horizontalHeader() is header:
                    continue
                other = table.horizontalHeader()
                for visual, logical_idx in enumerate(order):
                    if other.logicalIndex(visual) != logical_idx:
                        other.moveSection(other.visualIndex(logical_idx), visual)
        finally:
            self._applying_column_order = False

    def _bulk_thinking_row(self):
        """Row with a thinking-mode dropdown + Apply button (bulk-set the
        per-model variant for every row in both lists)."""
        from ..ai_client import _VARIANT_THINKING_MAP  # noqa: F401  (validated below)
        row = QHBoxLayout()
        row.addWidget(QLabel("Thinking for all:"))
        combo = NoWheelComboBox()
        combo.addItems(["Low", "Medium", "High", "Off", "Auto (clear)"])
        combo.setToolTip(
            "Thinking/reasoning level to apply to every model in both lists. "
            "'Auto (clear)' removes per-model thinking overrides so the "
            "provider defaults apply."
        )
        row.addWidget(combo)
        btn = QPushButton("Apply to All Models")
        btn.setToolTip("Apply the selected thinking level to the selected models (or every model in both lists when nothing is selected). Cells stay individually editable afterwards.")
        btn.clicked.connect(lambda _c=False, _combo=combo: self._apply_bulk_thinking(_combo.currentText()))
        row.addWidget(btn)
        row.addStretch()
        return row

    def _apply_bulk_thinking(self, mode_text):
        from ..ai_client import _VARIANT_THINKING_MAP
        mode = str(mode_text or "").strip().lower().split()[0] if str(mode_text or "").strip() else "auto"
        if mode != "auto" and mode not in _VARIANT_THINKING_MAP:
            return
        if not hasattr(self, "_variant_overrides"):
            return
        # Harvest first so manual cell edits made since the last harvest
        # are not clobbered by the bulk write.
        harvest = getattr(self, "_harvest_widgets", None)
        if callable(harvest):
            harvest()
        # Scope: if any rows are selected (in either list), apply only to
        # those; with no selection, apply to every model.
        selected_by_table = {}
        for table in self._tables():
            sel = {idx.row() for idx in table.selectionModel().selectedRows()}
            if sel:
                selected_by_table[id(table)] = sel
        applied = 0
        has_selection = bool(selected_by_table)
        for table in self._tables():
            sel_rows = selected_by_table.get(id(table), set())
            for r in range(table.rowCount()):
                if has_selection and r not in sel_rows:
                    continue
                key = self._variant_key(table, r)
                if not key:
                    continue
                entry = dict(self._variant_overrides.get(key) or {})
                if mode == "auto":
                    entry.pop("reasoning_effort", None)
                    entry.pop("thinking_budget", None)
                else:
                    effort, budget = _VARIANT_THINKING_MAP[mode]
                    entry["reasoning_effort"] = effort
                    entry["thinking_budget"] = budget
                if entry:
                    self._variant_overrides[key] = entry
                else:
                    self._variant_overrides.pop(key, None)
                set_variant_cells(table, r, self._variant_start_col(), entry or None)
                applied += 1
        scope = "selected " if selected_by_table else ""
        tooltip(f"AI-Hints: Thinking mode '{mode_text}' applied to {applied} {scope}model(s).")

    def _init_variant_columns(self):
        """Install combo delegates for the parameter columns on both lists."""
        parent = self.main_dialog
        overrides = getattr(parent, "model_variants_data", None)
        if not isinstance(overrides, dict):
            overrides = (getattr(parent, "config", {}) or {}).get("model_variants") or {}
        # Work on a copy so Cancel never mutates the parent's config data.
        self._variant_overrides = dict(overrides)
        for table in self._tables():
            install_variant_columns(table, self._variant_start_col())
            # Re-apply saved values to rows populated before the delegates
            # were installed (dialogs populate their tables in __init__).
            for row in range(table.rowCount()):
                key = self._variant_key(table, row)
                if key:
                    set_variant_cells(
                        table, row, self._variant_start_col(),
                        self._variant_overrides.get(key),
                    )

    def _variant_start_col(self):
        """Column index where the six parameter columns start."""
        return 4 if hasattr(self, "_g_timeouts") else 2

    def _variant_key(self, table, row):
        if hasattr(self, "_g_timeouts"):
            pair = self._row_pair_opt(table, row)
            return f"{pair[0]}|{pair[1]}" if pair else None
        item = table.item(row, 0)
        name = item.data(Qt.ItemDataRole.UserRole) if item else None
        return f"{self.provider}|{name}" if name else None

    def get_variant_overrides(self):
        self._harvest_widgets()
        return dict(self._variant_overrides)

    def _drop_variant_override(self, provider, model):
        self._variant_overrides.pop(f"{provider}|{model}", None)

    def remove_pair_rows(self, provider, model):
        """Drop a pair from this dialog's tables after a cross-window removal."""
        for table in self._tables():
            for row in range(table.rowCount() - 1, -1, -1):
                if hasattr(self, "_row_pair_opt"):
                    match = self._row_pair_opt(table, row) == (provider, model)
                else:
                    item = table.item(row, 0)
                    match = bool(item and item.data(Qt.ItemDataRole.UserRole) == model)
                if match:
                    table.removeRow(row)
        self._drop_variant_override(provider, model)
        self._update_counts()
        self.update_item_labels()

    def rename_provider(self, old_name, new_name):
        if not old_name or not new_name or old_name == new_name:
            return
        self._harvest_widgets()
        for table in self._tables():
            for row in range(table.rowCount()):
                provider, model = self._row_pair(table, row)
                if provider != old_name:
                    continue
                for col in (0, 1, 3):
                    table.item(row, col).setData(Qt.ItemDataRole.UserRole, (new_name, model))
                self._render_row(table, row, new_name, model)
        if old_name in self._g_timeouts:
            self._g_timeouts.setdefault(new_name, {}).update(self._g_timeouts.pop(old_name))

    def _make_fallback_table(self, headers, init_widths=None):
        table = _FallbackTable(self._handle_table_drop)
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        # Columns can be reordered by dragging their headers; cell data is
        # addressed by logical index, so moving a section never scrambles
        # values, delegates, or the timeout spin boxes.
        table.horizontalHeader().setSectionsMovable(True)
        table.horizontalHeader().setToolTip("Drag column headers to reorder columns.")
        for c in range(len(headers)):
            table.horizontalHeader().setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
            if init_widths and c in init_widths:
                table.setColumnWidth(c, init_widths[c])
        table.horizontalHeader().setStretchLastSection(True)
        table.verticalHeader().setVisible(False)
        table.setSortingEnabled(False)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        table.setDragEnabled(True)
        table.setAcceptDrops(True)
        table.setDropIndicatorShown(True)
        table.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        table.setDefaultDropAction(Qt.DropAction.MoveAction)
        table.setStyleSheet("""
            QTableWidget::item { padding: 4px; }
            QTableWidget::item:selected { background-color: rgba(0, 140, 186, 0.1); color: black; }
            QTableWidget::drop-indicator { background-color: #1687c7; height: 3px; }
        """)
        if not hasattr(self, "_sort_states"):
            self._sort_states = {}
        return table

    def _handle_table_drop(self, table, event):
        source = event.source()
        if source not in self._split_tables():
            event.ignore()
            return
        rows = self._selected_rows(source)
        if not rows:
            event.ignore()
            return
        pos = event.position().toPoint()
        index = table.indexAt(pos)
        boundary = table.rowCount() if not index.isValid() else index.row()
        if index.isValid() and pos.y() >= table.visualRect(index).center().y():
            boundary += 1
        if source is not table:
            self._move_rows_to_table(source, table, rows, boundary)
            event.setDropAction(Qt.DropAction.MoveAction)
            event.accept()
            return
        selected = set(rows)
        keys = []
        for row in range(table.rowCount()):
            try:
                key = self._row_key(table, row)
            except (TypeError, IndexError):
                event.ignore()
                return
            if not key or (isinstance(key, (tuple, list)) and len(key) != 2):
                event.ignore()
                return
            keys.append(key)
        moving = [keys[row] for row in rows]
        rest = [key for row, key in enumerate(keys) if row not in selected]
        insert_at = sum(1 for row in range(boundary) if row not in selected)
        wanted = rest[:insert_at] + moving + rest[insert_at:]
        self._reorder_dragged_rows(table, wanted, moving)
        event.setDropAction(Qt.DropAction.MoveAction)
        event.accept()

    def _move_rows_to_table(self, source, target, rows, boundary):
        """Drop rows from the sibling list: remove from source, insert at the
        drop position with the target list's checked state. Lazy by design —
        one harvest, no full rebuild, only row 0 labels can change."""
        keys = [self._row_key(source, r) for r in rows]
        keys = [k for k in keys if k and not (isinstance(k, (tuple, list)) and len(k) != 2)]
        if not keys:
            return
        target_scroll = target.verticalScrollBar().value()
        checked = target is self.enabled_table
        self._moving_rows = True
        for t in (source, target):
            t.blockSignals(True)
            t.setUpdatesEnabled(False)
        try:
            self._harvest_widgets()
            for r in sorted(rows, reverse=True):
                source.removeRow(r)
            insert_at = min(boundary, target.rowCount())
            for i, key in enumerate(keys):
                target.insertRow(insert_at + i)
                self._insert_moved_row(target, key, checked, insert_at + i)
            self._clear_sort_indicator(source)
            self._clear_sort_indicator(target)
            self._update_counts()
            self.update_item_labels(tables=(source, target), rows=(0,))
        finally:
            for t in (source, target):
                t.blockSignals(False)
                t.setUpdatesEnabled(True)
            self._moving_rows = False
        target.setCurrentCell(insert_at, 0)
        selection_model = target.selectionModel()
        for i in range(insert_at, insert_at + len(keys)):
            selection_model.select(
                target.model().index(i, 0),
                QItemSelectionModel.SelectionFlag.Select
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        # setCurrentCell above scrolls the dropped row to the viewport
        # edge; restore the target's pre-drop scroll position instead.
        target.verticalScrollBar().setValue(target_scroll)
        self._update_active_highlight()

    def _insert_moved_row(self, target, key, checked, pos):
        if isinstance(key, (tuple, list)) and len(key) == 2:
            self._add_table_row(target, key[0], key[1], checked=checked, row=pos)
        else:
            self._add_model_row(target, key, checked, row=pos)

    def _reorder_dragged_rows(self, table, wanted, selected_keys):
        # Preserve the viewport across the rebuild + reselection below:
        # setCurrentCell scrolls the dragged row to the viewport edge
        # (EnsureVisible), which reads as the view jumping after every drop.
        scroll = table.verticalScrollBar().value()
        self._reorder_to_keys(table, wanted)
        table.clearSelection()
        selection_model = table.selectionModel()
        selected_rows = [
            row for row in range(table.rowCount())
            if self._row_key(table, row) in set(selected_keys)
        ]
        if selected_rows:
            table.setCurrentCell(selected_rows[0], 0)
        for row in selected_rows:
            selection_model.select(
                table.model().index(row, 0),
                QItemSelectionModel.SelectionFlag.Select
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        table.verticalScrollBar().setValue(scroll)
        self._clear_sort_indicator(table)

    def _init_fallback_table(self, headers, init_widths=None):
        self.table = self._make_fallback_table(headers, init_widths)
        self.table.horizontalHeader().sectionClicked.connect(self._on_header_clicked)

    def _tbl(self, table):
        return table if table is not None else self.table

    def _row_key(self, table, row):
        raise NotImplementedError

    def _row_checked(self, table, row):
        item = table.item(row, 0)
        return bool(item and item.checkState() == Qt.CheckState.Checked)

    def _row_search_text(self, table, row):
        raise NotImplementedError

    def _sort_entry_key(self, table, col):
        return None

    def _reorder_to_keys(self, table, wanted):
        raise NotImplementedError

    def _after_filter(self):
        pass

    def _ensure_visible_widgets(self, table=None):
        pass

    def eventFilter(self, obj, event):
        tables = [t for t in (getattr(self, "table", None), getattr(self, "enabled_table", None), getattr(self, "disabled_table", None)) if t is not None]
        if obj in [t.viewport() for t in tables] and event.type() in (
            QEvent.Type.Show,
            QEvent.Type.Resize,
        ):
            self._ensure_visible_widgets()
        elif event.type() == QEvent.Type.MouseButtonPress:
            for t in tables:
                if obj is t.viewport():
                    try:
                        empty = not t.indexAt(event.position().toPoint()).isValid()
                    except Exception:
                        empty = False
                    if empty:
                        self._force_active_table(t)
                    break
        return super().eventFilter(obj, event)

    def _force_active_table(self, table):
        """Activate a list via empty-space click — works even with zero rows."""
        for t in self._split_tables():
            if t.selectedItems():
                t.clearSelection()
        self._forced_active = table
        try:
            table.setFocus()
        except Exception:
            pass
        self._update_active_highlight()

    def _selected_rows(self, table=None):
        t = self._tbl(table)
        selected = {index.row() for index in t.selectionModel().selectedRows()}
        if not selected and t.currentRow() != -1:
            selected = {t.currentRow()}
        return sorted(selected)

    def _split_tables(self):
        return tuple(t for t in (getattr(self, "enabled_table", None), getattr(self, "disabled_table", None)) if t is not None)

    def _tables(self):
        return self._split_tables()

    def _focused_table(self):
        for table in self._split_tables() or (self._tbl(None),):
            if table.selectedItems():
                return table
        highlighted = getattr(self, "_highlighted_table", None)
        if highlighted in (self._split_tables() or ()):
            return highlighted
        forced = getattr(self, "_forced_active", None)
        if forced in (self._split_tables() or ()):
            return forced
        for table in self._split_tables() or (self._tbl(None),):
            if table.hasFocus() and table.currentRow() >= 0:
                return table
        for table in self._split_tables() or (self._tbl(None),):
            if table.currentRow() >= 0:
                return table
        return self._split_tables()[0] if self._split_tables() else self._tbl(None)

    def _sort_state(self, table):
        key = id(table)
        if key not in self._sort_states:
            self._sort_states[key] = [-1, False]
        return self._sort_states[key]

    def update_item_labels(self, *args, tables=None, rows=None):
        """Base no-op; FallbackOrderDialog overrides with its label refresh.
        The global dialog has no per-row labels to refresh after moves, but
        the shared cross-list move path calls this unconditionally."""
        pass

    def _clear_sort_indicator(self, table=None):
        t = self._tbl(table)
        st = self._sort_state(t)
        st[0], st[1] = -1, False
        t.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)

    def _on_header_clicked(self, col, table=None):
        t = self._tbl(table)
        if t.rowCount() == 0:
            return
        st = self._sort_state(t)
        if col == st[0]:
            st[1] = not st[1]
        else:
            st[0], st[1] = col, False
        keyfn = self._sort_entry_key(t, col)
        if keyfn is None:
            self._clear_sort_indicator(t)
            return
        order = Qt.SortOrder.DescendingOrder if st[1] else Qt.SortOrder.AscendingOrder
        t.horizontalHeader().setSortIndicator(col, order)
        keys = [self._row_key(t, r) for r in range(t.rowCount())]
        self._reorder_to_keys(t, [k for _, k in sorted(enumerate(keys), key=lambda e: keyfn(e[1], e[0]), reverse=st[1])])

    def move_item_to_edge(self, table, to_bottom=False):
        rows = self._selected_rows(table)
        if not rows:
            return
        keys = [self._row_key(table, row) for row in range(table.rowCount())]
        selected = set(rows)
        moving = [keys[row] for row in rows]
        rest = [key for row, key in enumerate(keys) if row not in selected]
        wanted = rest + moving if to_bottom else moving + rest
        self._reorder_to_keys(table, wanted)
        selected_keys = set(moving)
        table.clearSelection()
        selection_model = table.selectionModel()
        selected_rows = [
            row for row in range(table.rowCount())
            if self._row_key(table, row) in selected_keys
        ]
        if selected_rows:
            table.setCurrentCell(selected_rows[0], 0)
        for row in selected_rows:
            selection_model.select(
                table.model().index(row, 0),
                QItemSelectionModel.SelectionFlag.Select
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        self._clear_sort_indicator(table)

    def filter_models(self, text, table=None):
        t = table if table is not None else self._focused_table()
        query = text.strip().casefold()
        for r in range(t.rowCount()):
            t.setRowHidden(r, bool(query and query not in self._row_search_text(t, r).casefold()))
        self._after_filter()

    # Shared Enabled/Disabled panels + single control set, used by both the
    # per-provider and the global fallback dialogs. Every mutating control
    # below acts on the highlighted (active) list only — no button ever
    # touches both lists at once.
    _ACTIVE_PANEL_STYLE = "#aiHintsListPanel { border: 2px solid #1687c7; border-radius: 6px; }"
    _INACTIVE_PANEL_STYLE = "#aiHintsListPanel { border: 2px solid transparent; border-radius: 6px; }"

    def _update_active_highlight(self):
        try:
            active = self._focused_table()
        except Exception:
            return
        if active is getattr(self, "_highlighted_table", None):
            return  # same side: restyling 1000+ rows each time is what lagged
        self._highlighted_table = active
        for table, wrap in ((getattr(self, "enabled_table", None),
                             getattr(self, "enabled_wrap", None)),
                            (getattr(self, "disabled_table", None),
                             getattr(self, "disabled_wrap", None))):
            if wrap is not None:
                wrap.setStyleSheet(self._ACTIVE_PANEL_STYLE if table is not None and table is active
                                   else self._INACTIVE_PANEL_STYLE)

    def _track_active_table(self, table):
        # Selections are per-view in Qt: clicking rows in one list does NOT
        # clear the other list's selection, so without this the "first table
        # with a selection" lookup would stick to Enabled forever. Keep the
        # invariant that at most one list holds a selection.
        self._forced_active = None
        if getattr(self, "_tracking_active", False):
            return
        if table.selectedItems():
            self._tracking_active = True
            try:
                other = self.disabled_table if table is self.enabled_table else self.enabled_table
                if other.selectedItems():
                    other.clearSelection()
            finally:
                self._tracking_active = False
        self._update_active_highlight()

    def _build_split_lists(self, layout, headers, widths, enabled_title,
                           disabled_title, search_placeholder):
        """Search box + Enabled/Disabled splitter + one move row. Row content
        population and dialog-specific action rows stay with the caller."""
        search_edit = QLineEdit()
        search_edit.setPlaceholderText(search_placeholder)
        search_edit.textChanged.connect(self.filter_models)
        layout.addWidget(search_edit)

        self.enabled_table = self._make_fallback_table(headers, widths)
        self.disabled_table = self._make_fallback_table(headers, widths)
        self.table = self.enabled_table
        for table in (self.enabled_table, self.disabled_table):
            table.horizontalHeader().sectionClicked.connect(lambda col, t=table: self._on_header_clicked(col, t))
            table.itemChanged.connect(self._on_item_changed)
            table.verticalScrollBar().valueChanged.connect(self._ensure_visible_widgets)
            table.viewport().installEventFilter(self)
            table.itemSelectionChanged.connect(lambda _t=table: self._track_active_table(_t))
            table.currentCellChanged.connect(lambda *_a: self._update_active_highlight())
        self._moving_rows = False

        self.enabled_label = QLabel(enabled_title)
        self.enabled_label.setStyleSheet("font-weight: bold; margin-top: 4px;")
        self.disabled_label = QLabel(disabled_title)
        self.disabled_label.setStyleSheet("font-weight: bold; margin-top: 4px;")

        self.move_up_btn = QPushButton("▲ Up")
        self.move_up_btn.clicked.connect(lambda: self.move_item_in(self._focused_table(), -1))
        self.move_down_btn = QPushButton("▼ Down")
        self.move_down_btn.clicked.connect(lambda: self.move_item_in(self._focused_table(), 1))
        self.move_top_btn = QPushButton("⇈ Top")
        self.move_top_btn.clicked.connect(lambda: self.move_item_to_edge(self._focused_table()))
        self.move_bottom_btn = QPushButton("⇊ Bottom")
        self.move_bottom_btn.clicked.connect(lambda: self.move_item_to_edge(self._focused_table(), True))

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        self.enabled_wrap = QWidget()
        self.enabled_wrap.setObjectName("aiHintsListPanel")
        enabled_panel = QVBoxLayout(self.enabled_wrap)
        enabled_panel.setContentsMargins(0, 0, 0, 0)
        enabled_panel.addWidget(self.enabled_label)
        enabled_panel.addWidget(self.enabled_table, 1)
        splitter.addWidget(self.enabled_wrap)
        self.disabled_wrap = QWidget()
        self.disabled_wrap.setObjectName("aiHintsListPanel")
        disabled_panel = QVBoxLayout(self.disabled_wrap)
        disabled_panel.setContentsMargins(0, 0, 0, 0)
        disabled_panel.addWidget(self.disabled_label)
        disabled_panel.addWidget(self.disabled_table, 1)
        splitter.addWidget(self.disabled_wrap)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        move_row = QHBoxLayout()
        move_row.addWidget(self.move_up_btn)
        move_row.addWidget(self.move_down_btn)
        move_row.addWidget(self.move_top_btn)
        move_row.addWidget(self.move_bottom_btn)
        move_row.addStretch()
        layout.addLayout(move_row)
        self._update_active_highlight()

class ToolTipDelegate(QStyledItemDelegate):
    def helpEvent(self, event, view, option, index):
        if event.type() == QEvent.Type.ToolTip:
            if not index.isValid():
                return False
            tooltip = index.data(Qt.ItemDataRole.ToolTipRole)
            if not tooltip:
                return False
            
            # Show tooltip to the right of the current mouse pointer position
            # We add a small offset (15px) to ensure it doesn't overlap the cursor
            pos = event.globalPos()
            pos.setX(pos.x() + 15)
            
            QToolTip.showText(pos, tooltip, view)
            return True
        return super().helpEvent(event, view, option, index)


class FallbackOrderDialog(FallbackPriorityDialog):
    def __init__(self, parent, provider, active_model, current_list, suggestions):
        super().__init__(parent)
        self.main_dialog = parent
        self.provider = provider
        self.active_model = active_model
        
        self.setWindowTitle(f"Fallback Priority: {provider.capitalize()}")
        self.setMinimumWidth(900)
        self.setMinimumHeight(500)
        
        layout = QVBoxLayout(self)
        
        info_label = QLabel(
            "Configure the list of models to try if the primary model fails.<br/>"
            "The first model in <b>Enabled</b> is the Active Model. Uncheck a row to move it to "
            "<b>Disabled</b> (or check one there to enable it) — each list keeps its own order.<br/>"
            "Click a column header to sort that list. The highlighted list is the active one: "
            "every button below acts on it only."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; margin-bottom: 5px;")
        layout.addWidget(info_label)

        # Columns: [Model Name] [Timeout] — request parameters (including
        # thinking settings) are edited in the Model Parameters panel below.
        headers = ["Model Name", "Timeout (s)"] + VARIANT_HEADERS
        widths = {0: 320, 1: 90}
        widths.update({i + 2: w for i, w in enumerate(VARIANT_WIDTHS)})
        self._build_split_lists(layout, headers, widths,
                                "Enabled priority (first row is Active):",
                                "Disabled / available:",
                                "Search models...")

        disabled_models = getattr(parent, "disabled_fallback_models_data", {}).get(provider, [])
        fallback_statuses = PERSISTENT_TEST_STATUSES.get(f"{provider}_fallback_statuses", {})
        model_timeouts = getattr(parent, "model_timeouts_data", {}).get(provider, {})

        # Authoritative per-model values. The combo/spin cell widgets are
        # created lazily for visible rows only (providers like OpenRouter ship
        # 400+ models), so these dicts — not the widgets — are the source of
        # truth and are harvested back before every structural/read operation.
        self._model_timeouts = dict(model_timeouts or {})

        # Build the initial lists: active model first in Enabled, then the
        # remaining checked fallbacks; unchecked models go to Disabled.
        enabled_list = []
        disabled_list = []
        if active_model:
            enabled_list.append(active_model)
        for m in current_list:
            if m != active_model:
                (disabled_list if m in disabled_models else enabled_list).append(m)

        # Batch-populate large lists (e.g. 400+ OpenRouter models): plain items
        # are cheap; per-row widgets are materialized on demand.
        for table in (self.enabled_table, self.disabled_table):
            table.setUpdatesEnabled(False)
            table.blockSignals(True)
        try:
            self.enabled_table.setRowCount(len(enabled_list))
            for i, m in enumerate(enabled_list):
                self._add_model_row(self.enabled_table, m, True, row=i)
            self.disabled_table.setRowCount(len(disabled_list))
            for i, m in enumerate(disabled_list):
                self._add_model_row(self.disabled_table, m, False, row=i)
        finally:
            for table in (self.enabled_table, self.disabled_table):
                table.blockSignals(False)
                table.setUpdatesEnabled(True)

        # Materialize the first screenful immediately so the dialog never opens
        # with empty cells; further rows load as the user scrolls.
        self._ensure_visible_widgets()
        self._update_counts()

        # Action buttons (stacked in 2 rows to prevent overflow)
        btn_layout = QVBoxLayout()

        row1_layout = QHBoxLayout()
        self.set_active_btn = QPushButton("Set Active")
        self.set_active_btn.setToolTip("Set the selected model as the primary active model (moves it to the top).")
        self.set_active_btn.clicked.connect(self.set_selected_as_active)
        self.add_btn = QPushButton("Add Model...")
        self.add_btn.setToolTip("Add a custom model name to this provider's fallback list.")
        self.add_btn.clicked.connect(self._add_custom_model)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setToolTip("Remove models from the list. Choose which type to remove from the dropdown.")
        self.remove_btn.setMenu(_build_remove_menu(self.remove_models))

        row1_layout.addWidget(self.set_active_btn)
        row1_layout.addWidget(self.add_btn)
        row1_layout.addWidget(self.remove_btn)
        
        row2_layout = QHBoxLayout()
        self.list_test_btn = QPushButton("Test")
        self.list_test_btn.setToolTip("Test models from the list. Choose which mode from the dropdown.")
        self.list_test_btn.setMenu(_build_test_menu(self.on_test_from_list))
        self.match_global_btn = QPushButton("Match Global Enabled")
        self.match_global_btn.setToolTip("Enable the models currently enabled in Advanced Global Fallback Priority. This keeps the current per-provider order and does not change the global order.")
        self.match_global_btn.clicked.connect(self.match_global_enabled)

        self.list_fetch_btn = QPushButton("Fetch All")
        self.list_fetch_btn.setToolTip("Fetch available models from this provider's API.")
        self.list_fetch_btn.clicked.connect(self.on_fetch_from_list)
        
        self.restore_btn = QPushButton("Restore Defaults")
        self.restore_btn.setToolTip("Reset the list back to code defaults.")
        self.restore_btn.clicked.connect(self.restore_defaults)
        
        row2_layout.addWidget(self.list_test_btn)
        row2_layout.addWidget(self.match_global_btn)
        row2_layout.addWidget(self.list_fetch_btn)
        row2_layout.addWidget(self.restore_btn)
        
        btn_layout.addLayout(row1_layout)
        btn_layout.addLayout(row2_layout)
        btn_layout.addLayout(self._bulk_thinking_row())
        layout.addLayout(btn_layout)

        # Per-model parameters are editable columns in both lists.
        self._init_variant_columns()
        self._init_column_order("fallback_column_order")

        # OK / Cancel
        dlg_btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        dlg_btns.accepted.connect(self.accept)
        dlg_btns.rejected.connect(self.reject)
        layout.addWidget(dlg_btns)
        
        self.update_item_labels()

    def apply_global_state(self, pair_states):
        """Acting global window wins: align this provider's rows to global state."""
        relevant = {m: on for (p, m), on in pair_states.items() if p == self.provider}
        self._syncing_from_other_window = True
        try:
            return self._apply_global_state_inner(relevant)
        finally:
            self._syncing_from_other_window = False

    def _apply_global_state_inner(self, relevant):
        for table in self._tables():
            for row in range(table.rowCount() - 1, -1, -1):
                data = self._row_data(table, row)
                model = data.get("name")
                if model not in relevant:
                    continue
                if (table is self.enabled_table) != relevant[model]:
                    self._move_row_to_other_table(table, row, relevant[model])
        existing = {
            self._row_data(t, r).get("name")
            for t in self._tables() for r in range(t.rowCount())
        }
        for model, on in relevant.items():
            if model in existing:
                continue
            self._add_model_row(
                self.enabled_table if on else self.disabled_table, model, on
            )
        self._update_counts()
        self.update_item_labels()
        self._ensure_visible_widgets()

    def _model_flags(self, model_name):
        """Return (is_newly_added, is_deprecated, is_missing_after_fetch) for a model."""
        is_new = model_name in NEWLY_ADDED_MODELS.get(self.provider, ())
        is_dep = is_model_deprecated(self.provider, model_name)
        is_missing = model_name in MISSING_FROM_FETCH.get(self.provider, ())
        return is_new, is_dep, is_missing

    def _cancel_own_test(self):
        """Stop this dialog's model-test loop if it is still running in the
        background. Called when the dialog is closed so a test never keeps
        running (and logging) after its window disappears."""
        test_key = f"{self.provider}_test"
        if test_key in TEST_CANCELLATIONS:
            TEST_CANCELLATIONS[test_key] = True

    def closeEvent(self, event):
        self._cancel_own_test()
        super().closeEvent(event)

    def _apply_model_highlight(self, item, model_name):
        """Colour a fallback table row based on new/missing/deprecated status."""
        # Rows are swapped in place, so clear the previous model's brushes
        # before applying the current model's status.
        item.setBackground(QBrush())
        item.setForeground(QBrush())
        is_new, is_dep, is_missing = self._model_flags(model_name)
        if is_dep:
            item.setBackground(QBrush(QColor(COL_DEP_BG)))
            item.setForeground(QBrush(QColor(COL_DEP_FG)))
        elif is_missing:
            item.setBackground(QBrush(QColor(COL_MISSING_BG)))
            item.setForeground(QBrush(QColor(COL_MISSING_FG)))
        elif is_new:
            item.setBackground(QBrush(QColor(COL_NEW_BG)))
            item.setForeground(QBrush(QColor(COL_NEW_FG)))

    def _add_model_row(self, table, model_name, checked, row=None):
        if row is None:
            row = table.rowCount()
            table.insertRow(row)
        # Seed authoritative values; cell widgets are created lazily.
        self._model_timeouts.setdefault(model_name, 0)

        # Column 0: Model name with checkbox
        item = QTableWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, model_name)
        item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        is_new, is_dep, is_missing = self._model_flags(model_name)
        new_mark = "🆕 " if is_new else ""
        dep_mark = " | ⚠️ Deprecated" if is_dep else ""
        missing_mark = " | ⚠️ No Longer Returned" if (is_missing and not is_dep) else ""
        item.setText(f"{new_mark}{model_name}{dep_mark}{missing_mark}")
        self._apply_model_highlight(item, model_name)
        if is_dep:
            item.setToolTip("⚠️ This model appears to be deprecated/retired. Consider removing it from the fallback list.")
        elif is_missing:
            item.setToolTip("⚠️ The provider no longer returned this model in the latest fetch. It may be retired — consider removing it from the fallback list.")
        table.setItem(row, 0, item)
        # Parameter columns (plain items with shared combo delegates)
        set_variant_cells(
            table, row, 2,
            self._variant_overrides.get(f"{self.provider}|{model_name}") if hasattr(self, "_variant_overrides") else None,
        )

    # ---- Lazy cell-widget materialization ----------------------------------
    # Creating a QComboBox + QSpinBox for every row made dialogs with hundreds
    # of models (OpenRouter) take seconds to open. Widgets are now created only
    # for rows near the visible viewport; the name-keyed dicts hold the
    # authoritative values and are harvested back before any structural or
    # read operation.

    def _materialize_row_widgets(self, table, row):
        if table.cellWidget(row, 1) is not None:
            return
        item = table.item(row, 0)
        if not item:
            return
        name = item.data(Qt.ItemDataRole.UserRole)

        spin = QSpinBox()
        spin.setRange(0, 300)
        spin.setSuffix(" s")
        spin.setToolTip("Request timeout in seconds. 0 = use provider/global timeout.")
        spin.setValue(self._model_timeouts.get(name, 0))
        table.setCellWidget(row, 1, spin)

    def _visible_row_range(self, table):
        count = table.rowCount()
        if count == 0:
            return 0, -1
        first = table.rowAt(0)
        if first < 0:
            first = 0
        viewport_h = max(1, table.viewport().height())
        last = table.rowAt(viewport_h - 2)
        if last < first:
            row_h = max(1, table.rowHeight(first))
            last = min(count - 1, first + (viewport_h // row_h))
        return first, min(count - 1, last)

    def _ensure_table_widgets(self, table):
        first, last = self._visible_row_range(table)
        if last < first:
            return
        margin = 15  # pre-build a few screens' worth while scrolling
        lo = max(0, first - margin)
        hi = min(table.rowCount() - 1, last + margin)
        updates = table.updatesEnabled()
        if updates:
            table.setUpdatesEnabled(False)
        try:
            for i in range(lo, hi + 1):
                if not table.isRowHidden(i):
                    self._materialize_row_widgets(table, i)
        finally:
            if updates:
                table.setUpdatesEnabled(True)

    def _ensure_visible_widgets(self):
        for table in (self.enabled_table, self.disabled_table):
            self._ensure_table_widgets(table)

    def _harvest_widgets(self):
        """Copy current combo/spin values back into the authoritative dicts."""
        for table in (self.enabled_table, self.disabled_table):
            for i in range(table.rowCount()):
                item = table.item(i, 0)
                if not item:
                    continue
                name = item.data(Qt.ItemDataRole.UserRole)
                if not name:
                    continue
                spin = table.cellWidget(i, 1)
                if spin is not None:
                    self._model_timeouts[name] = spin.value()
        if hasattr(self, "_variant_overrides"):
            for table in (self.enabled_table, self.disabled_table):
                harvest_variant_cells(table, 2, self._variant_key, self._variant_overrides)

    def _refresh_row_widgets(self, table, row):
        """Re-sync an existing row's widgets with its (possibly swapped) model."""
        item = table.item(row, 0)
        if not item:
            return
        name = item.data(Qt.ItemDataRole.UserRole)
        spin = table.cellWidget(row, 1)
        if spin is not None:
            spin.setValue(self._model_timeouts.get(name, 0))

    def _refresh_visible_widgets(self):
        for table in (self.enabled_table, self.disabled_table):
            for r in range(table.rowCount()):
                if table.cellWidget(r, 1) is not None:
                    self._refresh_row_widgets(table, r)

    def on_fetch_from_list(self):
        fetch_key = f"{self.provider}_fallback"
        if fetch_key in FETCH_CANCELLATIONS:
            # User clicked again to Stop/Cancel
            FETCH_CANCELLATIONS[fetch_key] = True
            self.list_fetch_btn.setText("Fetch All")
            return

        FETCH_CANCELLATIONS[fetch_key] = False
        self.list_fetch_btn.setText("Stop Fetch All")
        self.list_test_btn.setEnabled(False)
        self.restore_btn.setEnabled(False)
        
        api_key = self.main_dialog.api_key_edits[self.provider].text().strip() if self.provider in self.main_dialog.api_key_edits else ""
        local_providers = self.main_dialog.local_providers_data or {}
        if not api_key and self.provider not in ["local"] and self.provider not in self.main_dialog.custom_providers_data and self.provider not in local_providers:
            info(f"Please enter an API key for {self.provider.capitalize()} first.")
            self.list_fetch_btn.setText("Fetch All")
            self.list_test_btn.setEnabled(True)
            self.restore_btn.setEnabled(True)
            del FETCH_CANCELLATIONS[fetch_key]
            return
            
        temp_config = self.main_dialog.config.copy()
        # Only override the key when the edit field actually has a value; otherwise
        # keep the saved (correct) key from the config copy.
        if api_key:
            if "api_keys" not in temp_config: temp_config["api_keys"] = {}
            temp_config["api_keys"][self.provider] = api_key
        # Include in-memory (unsaved) local & custom providers so a freshly added
        # provider's fallback models can be fetched before the user clicks Save.
        if hasattr(self.main_dialog, "local_providers_data"):
            temp_config["local_providers"] = self.main_dialog.local_providers_data
        if hasattr(self.main_dialog, "custom_providers_data"):
            temp_config["custom_providers"] = self.main_dialog.custom_providers_data
            
        import threading
        from ..ai_client import AIClient
        
        tooltip(f"Fetching models for {self.provider.capitalize()}...")
        
        def _runner():
            try:
                if FETCH_CANCELLATIONS.get(fetch_key):
                    return
                client = AIClient(temp_config)
                models = client.fetch_models(self.provider)
                if FETCH_CANCELLATIONS.get(fetch_key):
                    return
                    
                def _update_ui():
                    try:
                        from aqt.qt import sip as _sip
                        if _sip.isdeleted(self):
                            return  # dialog closed mid-fetch
                    except Exception:
                        pass
                    if models:
                        models_clean = sorted(list(set(models)))
                        existing = [t.item(j, 0).data(Qt.ItemDataRole.UserRole)
                                    for t in (self.enabled_table, self.disabled_table)
                                    for j in range(t.rowCount()) if t.item(j, 0)]
                        existing_set = set(existing)

                        fetched_set = set(models_clean)
                        missing_set = {m for m in existing_set if m and m not in fetched_set}
                        if missing_set:
                            MISSING_FROM_FETCH[self.provider] = missing_set

                        added_count = 0
                        newly = NEWLY_ADDED_MODELS.setdefault(self.provider, set())
                        for m in models_clean:
                            if m and m not in existing_set:
                                newly.add(m)
                                self._add_model_row(self.disabled_table, m, False)
                                added_count += 1

                        self.update_item_labels()
                        self._update_counts()
                        self._ensure_visible_widgets()
                        tooltip(f"Fetched {len(models_clean)} models ({added_count} new, {len(missing_set)} missing).")
                        # Keep the Advanced Global window in sync without
                        # pressing "Match Global Enabled" (acting window wins).
                        self._harvest_widgets()
                        enabled_models = [
                            self._row_data(self.enabled_table, r).get("name", "")
                            for r in range(self.enabled_table.rowCount())
                        ]
                        all_models = enabled_models + [
                            self._row_data(self.disabled_table, r).get("name", "")
                            for r in range(self.disabled_table.rowCount())
                        ]
                        self.main_dialog.sync_from_provider(self.provider, enabled_models, all_models)
                    else:
                        from ..ai_client import LAST_FETCH_ERROR
                        reason = LAST_FETCH_ERROR.get(self.provider) or "check connection"
                        info(f"Could not fetch models for {self.provider.capitalize()}: {reason}.")
                mw.taskman.run_on_main(_update_ui)
            except Exception as e:
                err_msg = str(e)
                def _fail_err():
                    info(f"Error fetching models: {err_msg}")
                mw.taskman.run_on_main(_fail_err)
            finally:
                if fetch_key in FETCH_CANCELLATIONS:
                    del FETCH_CANCELLATIONS[fetch_key]
                def _enable():
                    try:
                        from aqt.qt import sip as _sip
                        if _sip.isdeleted(self):
                            return  # dialog closed mid-fetch
                    except Exception:
                        pass
                    self.list_fetch_btn.setText("Fetch All")
                    self.list_test_btn.setEnabled(True)
                    self.restore_btn.setEnabled(True)
                mw.taskman.run_on_main(_enable)
                
        threading.Thread(target=_runner, daemon=True).start()

    def _row_key(self, table, row):
        item = table.item(row, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else ""

    def _row_search_text(self, table, row):
        return self._row_key(table, row) or ""

    def _after_filter(self):
        self._ensure_visible_widgets()

    def _sort_entry_key(self, table, col):
        if col == 1:
            return lambda name, row: self._model_timeouts.get(name, 0)
        return lambda name, row: (normalized_model_key(name), (name or "").casefold())

    def _reorder_to_keys(self, table, wanted):
        self._harvest_widgets()
        by_name = {}
        for i in range(table.rowCount()):
            d = self._row_data(table, i)
            item = table.item(i, 0)
            d["hidden"] = table.isRowHidden(i)
            d["selected"] = bool(item and item.isSelected())
            by_name.setdefault(d["name"], []).append(d)
        ordered = []
        for name in wanted:
            if by_name.get(name):
                ordered.append(by_name[name].pop(0))
        self._rebuild_rows(ordered, table)
        for i, d in enumerate(ordered):
            table.setRowHidden(i, d["hidden"])
            if d["selected"]:
                it = table.item(i, 0)
                if it:
                    it.setSelected(True)

    def _rebuild_rows(self, model_data, table=None):
        """Replace the whole table contents from a list of _row_data dicts."""
        table = table if table is not None else self.table
        self._harvest_widgets()
        table.setUpdatesEnabled(False)
        table.blockSignals(True)
        try:
            table.setRowCount(0)
            table.setRowCount(len(model_data))
            for i, d in enumerate(model_data):
                self._add_model_row(table, d["name"], d["checked"], row=i)
        finally:
            table.blockSignals(False)
            table.setUpdatesEnabled(True)
        self.update_item_labels(tables=(table,), rows=(0,))
        self._ensure_visible_widgets()

    def on_test_from_list(self, mode="all", table=None):
        test_key = f"{self.provider}_test"
        if test_key in TEST_CANCELLATIONS:
            TEST_CANCELLATIONS[test_key] = True
            self.list_test_btn.setText("Test")
            tooltip("Testing cancelled.")
            return

        cancel_other_model_tests(test_key)
        TEST_CANCELLATIONS[test_key] = False
        self.list_test_btn.setText("Stop Test")
        self.restore_btn.setEnabled(False)
        self.move_up_btn.setEnabled(False)
        self.move_down_btn.setEnabled(False)
        self.move_top_btn.setEnabled(False)
        self.move_bottom_btn.setEnabled(False)
        self.remove_btn.setEnabled(False)

        # Collect models based on mode, from the active list by default
        active = table if table is not None else self._focused_table()
        if mode == "new":
            # Newly fetched models can land in either list, so search both.
            tables = [self.enabled_table, self.disabled_table]
        elif mode == "checked":
            tables = [self.enabled_table]
        else:
            tables = [active]
        models = []
        model_tables = []
        seen_models = set()
        for table in tables:
            for i in range(table.rowCount()):
                item = table.item(i, 0)
                if not item:
                    continue
                model_name = item.data(Qt.ItemDataRole.UserRole)
                if model_name in seen_models:
                    continue
                if mode == "all":
                    models.append(model_name)
                    model_tables.append(table)
                    seen_models.add(model_name)
                elif mode == "new" and model_name in NEWLY_ADDED_MODELS.get(self.provider, ()):
                    models.append(model_name)
                    model_tables.append(table)
                    seen_models.add(model_name)
                elif mode == "checked" and item.checkState() == Qt.CheckState.Checked:
                    models.append(model_name)
                    model_tables.append(table)
                    seen_models.add(model_name)
                elif mode == "row" and table.item(i, 0) and table.item(i, 0).isSelected():
                    models.append(model_name)
                    model_tables.append(table)
                    seen_models.add(model_name)

        if not models:
            tooltip("No models match the selected test mode.")
            self._test_done(test_key)
            return
        
        import threading
        from ..ai_client import AIClient

        # Snapshot Qt widget values on the main thread before spawning worker.
        base_config = dict(self.main_dialog.config or {})
        snapped_api_key = (
            self.main_dialog.api_key_edits[self.provider].text().strip()
            if self.provider in getattr(self.main_dialog, "api_key_edits", {})
            else ""
        )
        snapped_local_providers = (
            dict(self.main_dialog.local_providers_data)
            if hasattr(self.main_dialog, "local_providers_data") and isinstance(self.main_dialog.local_providers_data, dict)
            else None
        )
        snapped_custom_providers = (
            dict(self.main_dialog.custom_providers_data)
            if hasattr(self.main_dialog, "custom_providers_data") and isinstance(self.main_dialog.custom_providers_data, dict)
            else None
        )
        snapped_test_front = self.main_dialog.test_question_edit.text().strip() or DEFAULT_TEST_QUESTION
        snapped_test_back = self.main_dialog.test_answer_edit.text().strip() or DEFAULT_TEST_ANSWER
        
        def _runner():
            from ..logger import log_context
            log_context.source = "model_test"
            for idx, (model, table) in enumerate(zip(models, model_tables)):
                if TEST_CANCELLATIONS.get(test_key):
                    break
                # Update item state to Testing
                def _update_testing(t=table, name=model):
                    try:
                        from aqt.qt import sip as _sip
                        if _sip.isdeleted(self):
                            return  # dialog closed mid-test
                    except Exception:
                        pass
                    row = self._find_row_in(t, name)
                    item = t.item(row, 0) if row >= 0 else None
                    if item:
                        item.setText(f"{name} (⏳ Testing...)")
                mw.taskman.run_on_main(_update_testing)
                
                status = "✅ Working"
                test_front = DEFAULT_TEST_QUESTION
                test_back = DEFAULT_TEST_ANSWER
                try:
                    # Prepare temporary config for this model using main-thread snapshot
                    temp_config = dict(base_config)
                    if snapped_api_key:
                        temp_config["api_keys"] = dict(temp_config.get("api_keys") or {})
                        temp_config["api_keys"][self.provider] = snapped_api_key
                    if snapped_local_providers is not None:
                        temp_config["local_providers"] = snapped_local_providers
                    if snapped_custom_providers is not None:
                        temp_config["custom_providers"] = snapped_custom_providers
                    temp_config["models"] = dict(temp_config.get("models") or {})
                    temp_config["models"][self.provider] = model
                    
                    if self.provider == "local":
                        temp_config["local_endpoint"] = self.main_dialog._local_endpoint_for(model)
                    client = AIClient(temp_config)
                    test_front = snapped_test_front
                    test_back = snapped_test_back
                    if TEST_CANCELLATIONS.get(test_key):
                        break
                    res = client.generate_options(test_front, test_back, override_provider=self.provider, only_this_provider=True, override_model=model)
                    if TEST_CANCELLATIONS.get(test_key):
                        break
                    error_msg = None
                    if not (res and (res.get("hints") or res.get("options"))):
                        status = "❌ Empty"
                        error_msg = "Empty response"
                        tooltip_text = (
                            f"<div style='width: 350px;'>"
                            f"<b>Question:</b> {test_front}<br/>"
                            f"<b>Answer:</b> {test_back}<br/><br/>"
                            f"<b>Status:</b> Provider returned empty response or no usable hints/options.<br/>"
                            f"<i>Tip: Check model name, API key, quota, or response format.</i>"
                            f"</div>"
                        )
                    else:
                        formatted_res = json.dumps(res, indent=2, ensure_ascii=False)
                        tooltip_text = (
                            f"<div style='width: 450px;'>"
                            f"<b>Question:</b> {test_front}<br/>"
                            f"<b>Answer:</b> {test_back}<br/><br/>"
                            f"<b>Model Response:</b><br/>"
                            f"<pre style='font-family: monospace; font-size: 11px; white-space: pre-wrap; word-wrap: break-word;'>{formatted_res}</pre>"
                            f"</div>"
                        )
                except Exception as e:
                    error_msg = str(e)
                    if "timed out" in error_msg.lower() or "timeout" in error_msg.lower():
                        status = "⏳ Timeout"
                    else:
                        status = "❌ Error"
                    tooltip_text = (
                        f"<div style='width: 350px;'>"
                        f"<b>Question:</b> {test_front}<br/>"
                        f"<b>Answer:</b> {test_back}<br/><br/>"
                        f"<b>Error:</b> {error_msg}<br/>"
                        f"{'<i>Tip: Endpoint took longer to respond than the request timeout limit.</i>' if 'Timeout' in status else ''}"
                        f"</div>"
                    )
                
                if TEST_CANCELLATIONS.get(test_key):
                    break

                # Update item state to result
                def _update_result(t=table, name=model, st=status, tt=tooltip_text):
                    fallback_statuses = PERSISTENT_TEST_STATUSES.setdefault(f"{self.provider}_fallback_statuses", {})
                    fallback_statuses[name] = st
                    fallback_tooltips = PERSISTENT_TEST_STATUSES.setdefault(f"{self.provider}_fallback_tooltips", {})
                    fallback_tooltips[name] = tt
                    try:
                        row = self._find_row_in(t, name)
                        item = t.item(row, 0) if row >= 0 else None
                        if item:
                            item.setText(f"{name} ({st})")
                            item.setToolTip(tt)
                    except RuntimeError:
                        pass  # dialog/table deleted mid-test
                mw.taskman.run_on_main(_update_result)
                
            self._test_done(test_key)
            
        threading.Thread(target=_runner, daemon=True).start()

    def _test_done(self, test_key):
        def _done():
            try:
                from aqt.qt import sip as _sip
                deleted = _sip.isdeleted(self)
            except Exception:
                deleted = False
            if not deleted:
                try:
                    self.list_test_btn.setText("Test")
                    self.restore_btn.setEnabled(True)
                    self.move_up_btn.setEnabled(True)
                    self.move_down_btn.setEnabled(True)
                    self.move_top_btn.setEnabled(True)
                    self.move_bottom_btn.setEnabled(True)
                    self.remove_btn.setEnabled(True)
                    self.update_item_labels()
                except RuntimeError:
                    pass  # dialog deleted mid-test
            # Cancellation cleanup must run even when the dialog is gone,
            # or the next Test click would be mistaken for a stop click.
            if test_key in TEST_CANCELLATIONS:
                del TEST_CANCELLATIONS[test_key]
        mw.taskman.run_on_main(_done)

    def _find_row_in(self, table, name):
        for r in range(table.rowCount()):
            item = table.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == name:
                return r
        return -1

    def _update_counts(self):
        self.enabled_label.setText(f"Enabled priority (first row is Active, {self.enabled_table.rowCount()}):")
        self.disabled_label.setText(f"Disabled / available ({self.disabled_table.rowCount()}):")

    def match_global_enabled(self):
        """Make per-provider membership match the global enabled set."""
        wanted = {
            model for provider, model in (
                getattr(self.main_dialog, "global_model_priority_data", []) or []
            ) if provider == self.provider
        }
        self._harvest_widgets()
        rows = []
        for table in self._split_tables():
            for row in range(table.rowCount()):
                data = self._row_data(table, row)
                data["checked"] = data["name"] in wanted
                rows.append(data)
        present = {data["name"] for data in rows}
        for model in wanted - present:
            rows.append({"name": model, "checked": True,
                         "think": "off", "timeout": 0})
        self._moving_rows = True
        try:
            enabled = [data for data in rows if data["checked"]]
            disabled = [data for data in rows if not data["checked"]]
            self._rebuild_rows(enabled, self.enabled_table)
            self._rebuild_rows(disabled, self.disabled_table)
        finally:
            self._moving_rows = False
        self._update_counts()
        self.update_item_labels()

    def _on_item_changed(self, item):
        if self._moving_rows:
            return
        table = item.tableWidget()
        if table not in (self.enabled_table, self.disabled_table) or item.column() != 0:
            return
        row = table.row(item)
        if row < 0 or row >= table.rowCount():
            return
        checked = item.checkState() == Qt.CheckState.Checked
        if (table is self.enabled_table) == checked:
            return
        self._move_row_to_other_table(table, row, checked)

    def _swap_rows_in(self, table, a, b):
        """Swap two rows in the given table; widgets follow their new model."""
        self._harvest_widgets()
        for column in range(table.columnCount()):
            if table.cellWidget(a, column) is not None or table.cellWidget(b, column) is not None:
                continue
            item_a = table.takeItem(a, column)
            item_b = table.takeItem(b, column)
            table.setItem(a, column, item_b)
            table.setItem(b, column, item_a)
        self._refresh_row_widgets(table, a)
        self._refresh_row_widgets(table, b)

    def _swap_rows(self, a, b):
        self._swap_rows_in(self.enabled_table, a, b)

    def _row_data(self, table, row):
        item = table.item(row, 0)
        name = item.data(Qt.ItemDataRole.UserRole) if item else ""
        return {
            "name": name,
            "checked": item.checkState() == Qt.CheckState.Checked if item else True,
            "timeout": self._model_timeouts.get(name, 0),
        }

    def update_item_labels(self, *args, tables=None, rows=None):
        """Refresh row texts/tooltips. Texts are per-model (order-free), so
        structural ops pass a narrow scope (usually just row 0, whose Active
        star can change) instead of rescanning 1000+ rows."""
        targets = ((self.enabled_table, self.disabled_table) if tables is None
                   else tuple(tables) if isinstance(tables, (list, tuple))
                   else (tables,))
        for table in targets:
            table.blockSignals(True)
            table.setUpdatesEnabled(False)
        try:
            fallback_statuses = PERSISTENT_TEST_STATUSES.get(f"{self.provider}_fallback_statuses", {})
            fallback_tooltips = PERSISTENT_TEST_STATUSES.get(f"{self.provider}_fallback_tooltips", {})
            for table in targets:
                active_table = table is self.enabled_table
                idxs = rows if rows is not None else range(table.rowCount())
                for i in idxs:
                    if i < 0 or i >= table.rowCount():
                        continue
                    item = table.item(i, 0)
                    if not item: continue
                    m = item.data(Qt.ItemDataRole.UserRole)
                    status = fallback_statuses.get(m)
                    bl = is_model_blacklisted(self.provider, m, getattr(self.main_dialog, "config", None))
                    bl_text = ""
                    remaining = None
                    if bl:
                        bl_text = " | 🚫 Blacklisted"
                        remaining = _get_blacklist_remaining(self.provider, m, getattr(self.main_dialog, "config", None))
                        if remaining:
                            bl_text += f" ({remaining})"
                    status_suffix = f" ({status}{bl_text})" if status else (f" ({bl_text.strip()})" if bl_text else "")

                    tt = fallback_tooltips.get(m) if fallback_tooltips else None
                    is_new, is_dep, is_missing = self._model_flags(m)
                    dep_note = "⚠️ This model appears to be deprecated/retired. Consider removing it from the fallback list." if is_dep else ""
                    missing_note = "⚠️ The provider no longer returned this model in the latest fetch. It may be retired — consider removing it from the fallback list." if (is_missing and not is_dep) else ""
                    if tt:
                        item.setToolTip(tt)
                    elif dep_note:
                        item.setToolTip(dep_note)
                    elif missing_note:
                        item.setToolTip(missing_note)
                    elif bl:
                        bl_tooltip = "This model is currently on cooldown due to recent failures."
                        if remaining:
                            bl_tooltip += f"<br/><i>{remaining} left</i>"
                        item.setToolTip(bl_tooltip)
                    else:
                        item.setToolTip("")

                    new_mark = "🆕 " if is_new else ""
                    dep_mark = " | ⚠️ Deprecated" if is_dep else ""
                    missing_mark = " | ⚠️ No Longer Returned" if (is_missing and not is_dep) else ""
                    if active_table and i == 0:
                        item.setCheckState(Qt.CheckState.Checked)
                        item.setText(f"⭐ {new_mark}{m} (Active){status_suffix}{dep_mark}{missing_mark}")
                    else:
                        if not active_table:
                            item.setCheckState(Qt.CheckState.Unchecked)
                        item.setText(f"{new_mark}{m}{status_suffix}{dep_mark}{missing_mark}")
                    self._apply_model_highlight(item, m)
        finally:
            for table in targets:
                table.setUpdatesEnabled(True)
                table.blockSignals(False)

    def set_selected_as_active(self):
        table = self._focused_table()
        row = table.currentRow()
        if table is self.disabled_table:
            if row < 0:
                tooltip("Select a model first.")
                return
            name = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            self._move_row_to_other_table(table, row, True)
            row = self._find_row_in(self.enabled_table, name)
            table = self.enabled_table
        if row < 0:
            tooltip("Select a model first.")
            return
        if row > 0:
            self._swap_rows_in(table, row, 0)
            table.setCurrentCell(0, 0)
            self.update_item_labels()
            self._clear_sort_indicator(table)

    def _add_custom_model(self):
        existing = {
            table.item(i, 0).data(Qt.ItemDataRole.UserRole)
            for table in (self.enabled_table, self.disabled_table)
            for i in range(table.rowCount())
            if table.item(i, 0)
        }
        name, ok = QInputDialog.getText(
            self, "Add Custom Model",
            f"Model name for {self.provider.capitalize()}:",
        )
        if not ok:
            return
        name = name.strip()
        if not name:
            tooltip("Model name cannot be empty.")
            return
        if name in existing:
            tooltip(f"Model '{name}' is already in the list.")
            return
        self.enabled_table.blockSignals(True)
        try:
            self._add_model_row(self.enabled_table, name, checked=True)
        finally:
            self.enabled_table.blockSignals(False)
        self.update_item_labels()
        self._update_counts()
        tooltip(f"Added '{name}' to the list.")

    def _move_row_to_other_table(self, table, row, checked):
        item = table.item(row, 0)
        name = item.data(Qt.ItemDataRole.UserRole) if item else ""
        if not name:
            return
        self._moving_rows = True
        try:
            self._harvest_widgets()
            table.removeRow(row)
            target = self.enabled_table if checked else self.disabled_table
            self._add_model_row(target, name, checked)
            target.setCurrentCell(target.rowCount() - 1, 0)
            self._clear_sort_indicator(table)
            self._clear_sort_indicator(target)
            self.update_item_labels()
            self._update_counts()
        finally:
            self._moving_rows = False
        # Mirror this enable/disable change into the Advanced window live.
        if not getattr(self, "_syncing_from_other_window", False):
            enabled_models, all_models = self.get_live_state()
            if hasattr(self.main_dialog, "sync_from_provider"):
                self.main_dialog.sync_from_provider(self.provider, enabled_models, all_models)

    def get_live_state(self):
        """(enabled model names, all model names) from the current tables."""
        self._harvest_widgets()
        enabled = [
            self._row_data(self.enabled_table, r).get("name", "")
            for r in range(self.enabled_table.rowCount())
        ]
        all_models = enabled + [
            self._row_data(self.disabled_table, r).get("name", "")
            for r in range(self.disabled_table.rowCount())
        ]
        return [m for m in enabled if m], [m for m in all_models if m]

    def move_item(self, delta):
        self.move_item_in(self._focused_table(), delta)

    def move_item_in(self, table, delta):
        rows = self._selected_rows(table)
        if not rows:
            return
        selected = set(rows)
        selected_keys = {
            table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            for row in rows
            if table.item(row, 0) is not None
        }

        # Swap with the adjacent row instead of removing/recreating selected
        # rows. This handles non-contiguous selections and keeps every row's
        # lazily-created controls attached to its model.
        if delta < 0:
            candidates = rows
        else:
            candidates = reversed(rows)
        for row in candidates:
            neighbor = row + delta
            if neighbor < 0 or neighbor >= table.rowCount() or neighbor in selected:
                continue
            self._swap_rows_in(table, row, neighbor)
            selected.remove(row)
            selected.add(neighbor)

        table.clearSelection()
        selection_model = table.selectionModel()
        new_rows = []
        for row in range(table.rowCount()):
            item = table.item(row, 0)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) in selected_keys:
                new_rows.append(row)
        if new_rows:
            table.setCurrentCell(new_rows[0], 0)
        for row in new_rows:
            index = table.model().index(row, 0)
            selection_model.select(
                index,
                QItemSelectionModel.SelectionFlag.Select
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        self.update_item_labels()
        self._clear_sort_indicator(table)

    def filter_models(self, text, table=None):
        # Filter BOTH lists (Enabled + Disabled), mirroring the global
        # fallback dialog. Filtering only enabled_table left the Disabled
        # list unfiltered, so searches appeared to do nothing.
        tables = (table,) if table is not None else self._tables()
        query = text.strip().casefold()
        for t in tables:
            for r in range(t.rowCount()):
                t.setRowHidden(r, bool(query and query not in self._row_search_text(t, r).casefold()))
        self._after_filter()

    def _rows_matching(self, table, pred):
        rows = []
        for i in range(table.rowCount()):
            item = table.item(i, 0)
            if item and pred(item.data(Qt.ItemDataRole.UserRole)):
                rows.append(i)
        return rows

    def remove_models(self, kind, table=None):
        """Remove rows based on the requested removal type.

        kind in {"selected", "deprecated", "missing", "flagged"}.
        Always scans BOTH Enabled and Disabled lists so a matching model is
        removed from whichever list it currently sits in.
        """
        tables = self._tables()
        if kind == "selected":
            targets = []
            for t in tables:
                rows = {idx.row() for idx in t.selectionModel().selectedRows()}
                rows |= {idx.row() for idx in t.selectedIndexes()}
                targets.extend((t, i) for i in sorted(rows))
            if not targets:
                active = self._focused_table()
                if active is not None and active.currentRow() >= 0:
                    targets = [(active, active.currentRow())]
            label = "selected"
        elif kind == "deprecated":
            targets = [(t, i) for t in tables for i in self._rows_matching(t, lambda m: is_model_deprecated(self.provider, m))]
            label = "deprecated"
        elif kind == "missing":
            missing = MISSING_FROM_FETCH.get(self.provider, set())
            targets = [(t, i) for t in tables for i in self._rows_matching(t, lambda m: m in missing)]
            label = "no-longer-returned"
        else:
            missing = MISSING_FROM_FETCH.get(self.provider, set())
            targets = [(t, i) for t in tables for i in self._rows_matching(
                t, lambda m: is_model_deprecated(self.provider, m) or m in missing)]
            label = "deprecated/no-longer-returned"

        if not targets:
            tooltip(f"No {label} models found in the list.")
            return
        total = self.enabled_table.rowCount() + self.disabled_table.rowCount()
        if len(targets) >= total:
            tooltip("Cannot remove all models; at least one must remain in the list.")
            return
        enabled_victims = {i for t, i in targets if t is self.enabled_table}
        if len(enabled_victims) >= self.enabled_table.rowCount():
            tooltip("Cannot remove every enabled model; at least one must stay enabled.")
            return
        self._harvest_widgets()
        by_table = {}
        for table, i in targets:
            by_table.setdefault(table, []).append(i)
        removed = 0
        removed_models = []
        for table, rows in by_table.items():
            for i in sorted(set(rows), reverse=True):
                name = table.item(i, 0).data(Qt.ItemDataRole.UserRole)
                self._model_timeouts.pop(name, None)
                removed_models.append(name)
                self._drop_variant_override(self.provider, name)
                table.removeRow(i)
                removed += 1
        self.update_item_labels()
        self._update_counts()
        tooltip(f"Removed {removed} model(s).")
        # A removal is global: drop the pair from the Advanced window and all
        # parent priority lists too.
        for name in removed_models:
            if name and hasattr(self.main_dialog, "remove_pair_everywhere"):
                self.main_dialog.remove_pair_everywhere(self.provider, name)

    def restore_defaults(self):
        self._model_timeouts = {}
        defaults = MODEL_FALLBACKS.get(self.provider, [])
        full_list = []
        if self.active_model:
            full_list.append(self.active_model)
        for m in defaults:
            if m != self.active_model:
                full_list.append(m)
        for table in (self.enabled_table, self.disabled_table):
            table.setUpdatesEnabled(False)
            table.blockSignals(True)
        try:
            self.enabled_table.setRowCount(0)
            self.enabled_table.setRowCount(len(full_list))
            for i, m in enumerate(full_list):
                self._add_model_row(self.enabled_table, m, True, row=i)
            self.disabled_table.setRowCount(0)
        finally:
            for table in (self.enabled_table, self.disabled_table):
                table.blockSignals(False)
                table.setUpdatesEnabled(True)
        self.update_item_labels()
        self._update_counts()
        self._ensure_visible_widgets()

    def get_active_model(self):
        if self.enabled_table.rowCount() > 0:
            item = self.enabled_table.item(0, 0)
            if item:
                return item.data(Qt.ItemDataRole.UserRole)
        return ""

    def get_ordered_list(self):
        result = []
        for i in range(1, self.enabled_table.rowCount()):
            item = self.enabled_table.item(i, 0)
            if item:
                result.append(item.data(Qt.ItemDataRole.UserRole))
        return result

    def get_disabled_list(self):
        return [self.disabled_table.item(i, 0).data(Qt.ItemDataRole.UserRole)
                for i in range(self.disabled_table.rowCount())
                if self.disabled_table.item(i, 0)]

    def _current_model_names(self):
        return {
            table.item(i, 0).data(Qt.ItemDataRole.UserRole)
            for table in (self.enabled_table, self.disabled_table)
            for i in range(table.rowCount())
            if table.item(i, 0)
        }

    def get_model_timeouts(self):
        self._harvest_widgets()
        names = self._current_model_names()
        return {k: v for k, v in self._model_timeouts.items() if k in names}


class AddModelDialog(QDialog):
    def __init__(self, parent, providers, default_models, suggestions, fallbacks):
        super().__init__(parent)
        self.main_dialog = parent.main_dialog
        self.setWindowTitle("Add Model to Global Priority")
        layout = QFormLayout(self)
        
        self.provider_cb = NoWheelComboBox()
        self.provider_cb.addItems(providers)
        
        self.model_cb = NoWheelComboBox()
        self.model_cb.setEditable(True)
        
        self.providers_data = {}
        for p in providers:
            models_set = set()
            if default_models.get(p):
                models_set.add(default_models[p])
            for m in suggestions.get(p, []):
                models_set.add(m)
            for m in fallbacks.get(p, []):
                models_set.add(m)

            # For custom providers, read model + model_fallbacks from custom_providers_data
            # (same priority chain as _models_for_provider uses)
            if hasattr(self.main_dialog, "custom_providers_data") and p in self.main_dialog.custom_providers_data:
                cp_cfg = self.main_dialog.custom_providers_data.get(p) or {}
                if isinstance(cp_cfg, dict):
                    primary = str(cp_cfg.get("model", "") or "").strip()
                    if primary:
                        models_set.add(primary)
                    fb = cp_cfg.get("model_fallbacks", []) or []
                    if isinstance(fb, str):
                        fb = [fb]
                    for m in fb:
                        if m and str(m).strip():
                            models_set.add(str(m).strip())

            # Read from main dialog's comboboxes if they exist
            if p == "local" and hasattr(self.main_dialog, "local_model_edit"):
                cb = self.main_dialog.local_model_edit
                for i in range(cb.count()):
                    models_set.add(cb.itemText(i))
            elif hasattr(self.main_dialog, "model_edits") and p in self.main_dialog.model_edits:
                cb = self.main_dialog.model_edits[p]
                for i in range(cb.count()):
                    models_set.add(cb.itemText(i))

            self.providers_data[p] = sorted(list(models_set))
        
        def update_models():
            p = self.provider_cb.currentText()
            self.model_cb.clear()
            self.model_cb.addItems([m for m in self.providers_data.get(p, []) if m])
            
        self.provider_cb.currentTextChanged.connect(update_models)
        update_models()
        
        layout.addRow("Provider:", self.provider_cb)
        layout.addRow("Model Name:", self.model_cb)
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow("", buttons)
        
    def get_selection(self):
        return self.provider_cb.currentText(), self.model_cb.currentText().strip()


class GlobalFallbackOrderDialog(FallbackPriorityDialog):
    def __init__(self, parent, current_global_list):
        super().__init__(parent)
        self.main_dialog = parent
        
        self.setWindowTitle("Advanced Global Fallback Priority")
        self.setMinimumWidth(1050)
        self.setMinimumHeight(600)

        layout = QVBoxLayout(self)

        info_label = QLabel(
            "Configure a global fallback sequence across all models and providers.<br/>"
            "Only the <b>Enabled</b> list is tried, top to bottom. Uncheck a row to move it to "
            "<b>Disabled</b> (or check one there to enable it) — each list keeps its own order.<br/>"
            "Click a column header to sort that list by the column (click again to reverse). "
            "The highlighted list is the active one: every button below acts on it only."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("color: #666; margin-bottom: 5px;")
        layout.addWidget(info_label)

        self._g_timeouts = {p: dict(m) for p, m in (getattr(parent, "global_model_timeouts_data", {}) or {}).items() if isinstance(m, dict)}
        self._per_timeouts = getattr(parent, "model_timeouts_data", {}) or {}

        headers = ["Provider", "Model", "Timeout (s)", "Status"] + VARIANT_HEADERS
        widths = {0: 150, 1: 280, 2: 90, 3: 160}
        widths.update({i + 4: w for i, w in enumerate(VARIANT_WIDTHS)})
        self._build_split_lists(layout, headers, widths,
                                "Enabled priority order:",
                                "Disabled / available:",
                                "Search providers/models...")

        # Populate current list
        self.populate_list(current_global_list)
        self._ensure_visible_widgets()

        # Action buttons (stacked in 2 rows to prevent overflow)
        btn_layout = QVBoxLayout()

        row1_layout = QHBoxLayout()
        self.add_btn = QPushButton("Add Model...")
        self.add_btn.clicked.connect(self.add_model_prompt)
        self.remove_btn = QPushButton("Remove")
        self.remove_btn.setToolTip("Remove models from the list. Choose which type to remove from the dropdown.")
        self.remove_btn.setMenu(_build_remove_menu(self.remove_models))

        row1_layout.addWidget(self.add_btn)
        row1_layout.addWidget(self.remove_btn)
        
        row2_layout = QHBoxLayout()
        self.list_test_btn = QPushButton("Test")
        self.list_test_btn.setToolTip("Test models from the list. Choose which mode from the dropdown.")
        self.list_test_btn.setMenu(_build_test_menu(self.on_test_all))
        self.group_same_btn = QPushButton("Group Same Models")
        self.group_same_btn.setToolTip("Cluster rows for the same model together across providers within each list so you can order each model once, then pick which provider entry has priority. Ignores vendor prefixes (openai/gpt-4o matches gpt-4o), :free suffixes, case, and punctuation (claude-haiku-4.5 matches claude-haiku-4-5); fallback still tries enabled rows top to bottom.")
        self.group_same_btn.clicked.connect(self.group_same_models)
        self.match_provider_btn = QPushButton("Match Per-Provider Enabled")
        self.match_provider_btn.setToolTip("Match Enabled/Disabled membership to the built-in and custom provider fallback lists. The global row order is preserved.")
        self.match_provider_btn.clicked.connect(self.match_provider_enabled)

        self.list_fetch_btn = QPushButton("Fetch All")
        self.list_fetch_btn.setToolTip("Fetch available models for all providers.")
        self.list_fetch_btn.clicked.connect(self.on_fetch_all)
        
        self.edit_provider_btn = QPushButton("✏️")
        self.edit_provider_btn.setToolTip("Edit the selected provider's endpoint, key, model, headers, and body params.")
        self.edit_provider_btn.clicked.connect(self.on_edit_selected_provider)
        
        self.remove_provider_btn = QPushButton("🗑️")
        self.remove_provider_btn.setToolTip("Remove all models belonging to the selected provider from this list.")
        self.remove_provider_btn.clicked.connect(self.on_remove_selected_provider)
        
        self.add_custom_provider_btn = QPushButton("+ Custom Provider")
        self.add_custom_provider_btn.setToolTip("Add a new custom provider by opening the Custom Provider dialog.")
        self.add_custom_provider_btn.clicked.connect(self.on_add_custom_provider)
        
        self.restore_btn = QPushButton("Restore Defaults")
        self.restore_btn.setToolTip("Reset global fallback priority to default provider-based models.")
        self.restore_btn.clicked.connect(self.restore_defaults)
        
        row2_layout.addWidget(self.list_test_btn)
        row2_layout.addWidget(self.group_same_btn)
        row2_layout.addWidget(self.match_provider_btn)
        row2_layout.addWidget(self.list_fetch_btn)
        row2_layout.addWidget(self.edit_provider_btn)
        row2_layout.addWidget(self.remove_provider_btn)
        row2_layout.addWidget(self.add_custom_provider_btn)
        row2_layout.addWidget(self.restore_btn)
        
        btn_layout.addLayout(row1_layout)
        btn_layout.addLayout(row2_layout)
        btn_layout.addLayout(self._bulk_thinking_row())
        layout.addLayout(btn_layout)

        # Per-model parameters are editable columns in both lists.
        self._init_variant_columns()
        self._init_column_order("global_fallback_column_order")

        # OK / Cancel
        dlg_btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        dlg_btns.accepted.connect(self.accept)
        dlg_btns.rejected.connect(self.reject)
        layout.addWidget(dlg_btns)

    def apply_provider_state(self, provider, enabled_models, all_models):
        """Acting per-provider window wins: align this provider's global rows.

        Rows moved between Enabled/Disabled keep their original position
        instead of being appended — so sync never reshuffles manual ordering.
        """
        enabled = set(enabled_models)
        for table in self._tables():
            for row in range(table.rowCount() - 1, -1, -1):
                pair = self._row_pair_opt(table, row)
                if not pair or pair[0] != provider:
                    continue
                want_enabled = pair[1] in enabled
                if (table is self.enabled_table) == want_enabled:
                    continue
                target = self.enabled_table if want_enabled else self.disabled_table
                insert_at = min(row, target.rowCount())
                self._moving_rows = True
                try:
                    self._harvest_widgets()
                    table.removeRow(row)
                    self._add_table_row(target, pair[0], pair[1],
                                        checked=want_enabled, row=insert_at)
                finally:
                    self._moving_rows = False
        existing = {
            self._row_pair_opt(t, r) for t in self._tables() for r in range(t.rowCount())
        }
        for model in all_models:
            if (provider, model) in existing:
                continue
            target = self.enabled_table if model in enabled else self.disabled_table
            self._add_table_row(target, provider, model, checked=model in enabled)
        self._update_counts()
        self.refresh_statuses()

    def _cancel_own_test(self):
        """Stop this dialog's model-test loop if it is still running in the
        background. Called when the dialog is closed so a test never keeps
        running (and logging) after its window disappears."""
        test_key = "global_fallback_test"
        if test_key in TEST_CANCELLATIONS:
            TEST_CANCELLATIONS[test_key] = True

    def closeEvent(self, event):
        self._cancel_own_test()
        super().closeEvent(event)

    def _provider_display(self, provider):
        if hasattr(self.main_dialog, "custom_providers_data") and provider in self.main_dialog.custom_providers_data:
            return provider
        return provider.capitalize()

    def _tables(self):
        return (self.enabled_table, self.disabled_table)

    def _row_pair(self, table, row):
        item = table.item(row, 0)
        pair = item.data(Qt.ItemDataRole.UserRole) if item else None
        return (pair[0], pair[1])

    def _row_pair_opt(self, table, row):
        """Return ``(provider, model)`` for a row, or ``None`` when the row is
        not populated yet.

        ``setRowCount()`` creates empty rows before the items (and their
        UserRole pair) are attached. Qt can deliver a synchronous Show/Resize
        to the viewport during that window, which reaches
        ``_ensure_visible_widgets`` via the event filter. Callers on that path
        must tolerate unpopulated rows instead of unpacking ``None``.
        """
        if row < 0 or row >= table.rowCount():
            return None
        item = table.item(row, 0)
        pair = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(pair, (tuple, list)) or len(pair) < 2:
            return None
        return (pair[0], pair[1])

    def _row_key(self, table, row):
        return self._row_pair(table, row)

    def _row_search_text(self, table, row):
        pair = self._row_pair_opt(table, row)
        if pair is None:
            return ""
        provider, model = pair
        return f"{provider} {model}"

    def _sort_entry_key(self, table, col):
        if col == 0:
            return lambda pair, row: pair[0].casefold()
        if col == 1:
            return lambda pair, row: (normalized_model_key(pair[1]), pair[1].casefold())
        if col == 2:
            return lambda pair, row: int(self._g_timeouts.get(pair[0], {}).get(pair[1], 0) or 0)
        return lambda pair, row: table.item(row, 3).text().casefold()

    def _capture_rows(self, table):
        data = []
        for r in range(table.rowCount()):
            pair = self._row_pair_opt(table, r)
            if pair is None:
                continue
            item = table.item(r, 0)
            data.append({
                "pair": pair,
                "checked": item.checkState() == Qt.CheckState.Checked,
                "hidden": table.isRowHidden(r),
                "selected": item.isSelected(),
                "texts": {c: table.item(r, c).text() for c in (0, 1, 3)},
                "tips": {c: table.item(r, c).toolTip() for c in (0, 1, 3)},
                "bg": {c: table.item(r, c).background() for c in (0, 1, 3)},
                "fg": {c: table.item(r, c).foreground() for c in (0, 1, 3)},
            })
        return data

    def _restore_captured_row(self, table, d):
        p, m = d["pair"]
        row = table.rowCount()
        table.insertRow(row)
        for col in (0, 1, 3):
            item = QTableWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, (p, m))
            if col == 0:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            table.setItem(row, col, item)
        table.item(row, 0).setCheckState(Qt.CheckState.Checked if d["checked"] else Qt.CheckState.Unchecked)
        for col in (0, 1, 3):
            item = table.item(row, col)
            item.setText(d["texts"][col])
            item.setToolTip(d["tips"][col])
            item.setBackground(d["bg"][col])
            item.setForeground(d["fg"][col])
        table.setRowHidden(row, d["hidden"])
        table.item(row, 0).setSelected(d["selected"])
        # Recreate the variant parameter cells (Temp..Cache): without items
        # they are uneditable, and the next harvest would drop their saved
        # overrides entirely. Values come from the authoritative overrides
        # dict (harvested before the reorder).
        if hasattr(self, "_variant_overrides"):
            set_variant_cells(
                table, row, 4,
                self._variant_overrides.get(f"{p}|{m}"),
            )
        return row

    def _reorder_to_keys(self, table, wanted, label=None):
        self._harvest_widgets()
        data = self._capture_rows(table)
        buckets = {}
        for d in data:
            buckets.setdefault(d["pair"], []).append(d)
        order_index = {pair: 0 for pair in buckets}
        ordered = []
        for pair in wanted:
            queue = buckets[pair]
            i = order_index[pair]
            order_index[pair] = i + 1
            ordered.append(queue[i])
        for d in ordered:
            d["added"] = False
        show_progress = label is not None and len(ordered) > self._reorder_progress_after
        self._moving_rows = True
        table.blockSignals(True)
        table.setUpdatesEnabled(False)
        table.setVisible(False)
        table.setRowCount(0)

        def _finish_restore(cancelled):
            if cancelled:
                for d in data:
                    if not d["added"]:
                        self._restore_captured_row(table, d)
                        d["added"] = True
            try:
                table.setVisible(True)
                table.setUpdatesEnabled(True)
                table.blockSignals(False)
                self._moving_rows = False
                self._ensure_table_widgets(table)
                self._update_counts()
            finally:
                if show_progress:
                    try:
                        self.setEnabled(True)
                    except Exception:
                        pass

        if not show_progress:
            try:
                for d in ordered:
                    self._restore_captured_row(table, d)
                    d["added"] = True
            except Exception:
                _finish_restore(cancelled=False)
                raise
            _finish_restore(cancelled=False)
            return

        # Large restore: chunk it behind a modeless progress dialog so
        # Anki stays usable. The fallback dialog itself is disabled
        # while restoring (its table is mid-rebuild; harvesting it via
        # OK mid-restore would capture a half-built table).
        from PyQt6.QtWidgets import QProgressDialog
        from aqt.qt import QTimer
        import time as _time

        prog = QProgressDialog(label, "Cancel", 0, len(ordered), mw)
        prog.setWindowModality(Qt.WindowModality.NonModal)
        prog.setMinimumDuration(400)
        prog.setAutoClose(False)
        prog.setAutoReset(False)
        prog.setValue(0)
        prog.show()
        try:
            self.setEnabled(False)
        except Exception:
            pass
        restore_state = {"n": 0}

        def _restore_chunk():
            try:
                if prog.wasCanceled():
                    prog.close()
                    _finish_restore(cancelled=True)
                    return
                deadline = _time.monotonic() + 0.008
                n = restore_state["n"]
                while n < len(ordered) and _time.monotonic() < deadline:
                    d = ordered[n]
                    n += 1
                    self._restore_captured_row(table, d)
                    d["added"] = True
                restore_state["n"] = n
                prog.setValue(n)
                if n < len(ordered):
                    if prog.wasCanceled():
                        prog.close()
                        _finish_restore(cancelled=True)
                        return
                    QTimer.singleShot(0, _restore_chunk)
                else:
                    prog.close()
                    _finish_restore(cancelled=False)
            except RuntimeError:
                # Dialog/table destroyed mid-restore (e.g. Anki closing);
                # nothing sensible left to restore into.
                pass
            except Exception as e:
                try:
                    from ..logger import logger as _logger
                    _logger.error(f"AI-Hints: row restore failed ({e}); finishing restore as cancelled.")
                except Exception:
                    pass
                try:
                    prog.close()
                except Exception:
                    pass
                try:
                    _finish_restore(cancelled=True)
                except Exception:
                    pass

        QTimer.singleShot(0, _restore_chunk)

    def _find_row(self, provider, model):
        for table in self._tables():
            for r in range(table.rowCount()):
                if self._row_pair_opt(table, r) == (provider, model):
                    return table, r
        return None, -1

    def _update_counts(self):
        self.enabled_label.setText(f"Enabled priority order ({self.enabled_table.rowCount()}):")
        self.disabled_label.setText(f"Disabled / available ({self.disabled_table.rowCount()}):")

    def _on_item_changed(self, item):
        if self._moving_rows:
            return
        table = item.tableWidget()
        if table not in self._tables() or item.column() != 0:
            return
        row = table.row(item)
        if row < 0 or row >= table.rowCount():
            return
        pair = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            return
        provider, model = pair
        checked = item.checkState() == Qt.CheckState.Checked
        if (table is self.enabled_table) == checked:
            return
        self._move_row_to_other_table(table, row, checked)

    def _move_row_to_other_table(self, table, row, checked):
        pair = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            return
        provider, model = pair
        self._moving_rows = True
        try:
            self._harvest_widgets()
            table.removeRow(row)
            target = self.disabled_table if checked is False else self.enabled_table
            new_row = self._add_table_row(target, provider, model, checked=checked)
            target.setCurrentCell(new_row, 0)
            self._clear_sort_indicator(table)
            self._clear_sort_indicator(target)
            self._update_counts()
        finally:
            self._moving_rows = False

    def _seed_row_values(self, provider, model):
        timeouts = self._g_timeouts.setdefault(provider, {})
        if model not in timeouts:
            per = self._per_timeouts.get(provider, {}) or {}
            timeouts[model] = per.get(model, 0) if isinstance(per, dict) else 0

    def _render_row(self, table, row, provider, model):
        global_statuses = PERSISTENT_TEST_STATUSES.get("global_fallback_statuses", {})
        global_tooltips = PERSISTENT_TEST_STATUSES.get("global_fallback_tooltips", {})
        status = global_statuses.get((provider, model))
        bl = is_model_blacklisted(provider, model, getattr(self.main_dialog, "config", None))
        remaining = _get_blacklist_remaining(provider, model, getattr(self.main_dialog, "config", None))
        bl_text = " | 🚫 Blacklisted"
        if remaining:
            bl_text += f" ({remaining})"
        core = status or ""
        if bl:
            core = f"{core}{bl_text}" if core else bl_text.strip()
        new_mark, dep_mark, missing_mark, is_new, is_dep, is_missing = self._global_marks(provider, model)
        texts = {
            0: self._provider_display(provider),
            1: f"{new_mark}{model}",
            3: f"({core}){dep_mark}{missing_mark}" if (core or dep_mark or missing_mark) else "",
        }
        if bl:
            tt = "This model is currently on cooldown due to recent failures."
            if remaining:
                tt += f"<br/><i>{remaining} left</i>"
        elif is_dep:
            tt = "⚠️ This model appears to be deprecated/retired. Consider removing it from the global list."
        elif is_missing:
            tt = "⚠️ The provider no longer returned this model in the latest fetch. It may be retired — consider removing it from the global list."
        else:
            tt = global_tooltips.get((provider, model), "")
        for col, text in texts.items():
            item = table.item(row, col)
            item.setText(text)
            item.setToolTip(tt)
            self._apply_global_highlight(item, provider, model)
        self._refresh_row_widgets(table, row)

    def _add_table_row(self, table, provider, model, checked=True, row=None):
        self._seed_row_values(provider, model)
        table.blockSignals(True)
        try:
            row = table.rowCount() if row is None else row
            table.insertRow(row)
            for col in (0, 1, 3):
                item = QTableWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, (provider, model))
                if col == 0:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                table.setItem(row, col, item)
            table.item(row, 0).setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        finally:
            table.blockSignals(False)
        if hasattr(self, "_variant_overrides"):
            set_variant_cells(
                table, row, 4,
                self._variant_overrides.get(f"{provider}|{model}"),
            )
        self._render_row(table, row, provider, model)
        return row

    def _materialize_row_widgets(self, table, row):
        if table.cellWidget(row, 2) is not None:
            return
        pair = self._row_pair_opt(table, row)
        if pair is None:
            # Row was created by setRowCount() but its items are not attached
            # yet; a later show/resize will materialize it.
            return
        provider, model = pair
        spin = QSpinBox()
        spin.setRange(0, 300)
        spin.setSuffix(" s")
        spin.setToolTip("Request timeout in seconds. 0 = inherit the per-provider / global timeout.")
        try:
            spin.setValue(int(self._g_timeouts.get(provider, {}).get(model, 0) or 0))
        except (TypeError, ValueError):
            spin.setValue(0)
        table.setCellWidget(row, 2, spin)

    def _ensure_table_widgets(self, table):
        count = table.rowCount()
        if count == 0:
            return
        first = table.rowAt(0)
        if first < 0:
            first = 0
        viewport_h = max(1, table.viewport().height())
        last = table.rowAt(viewport_h - 2)
        if last < first:
            row_h = max(1, table.rowHeight(first))
            last = min(count - 1, first + (viewport_h // row_h))
        lo = max(0, first - 15)
        hi = min(count - 1, last + 15)
        updates = table.updatesEnabled()
        if updates:
            table.setUpdatesEnabled(False)
        try:
            for i in range(lo, hi + 1):
                if not table.isRowHidden(i):
                    self._materialize_row_widgets(table, i)
        finally:
            if updates:
                table.setUpdatesEnabled(True)

    def _ensure_visible_widgets(self):
        for table in self._tables():
            self._ensure_table_widgets(table)

    def _harvest_widgets(self):
        for table in self._tables():
            for r in range(table.rowCount()):
                spin = table.cellWidget(r, 2)
                if spin is None:
                    continue
                pair = self._row_pair_opt(table, r)
                if pair is None:
                    continue
                provider, model = pair
                self._g_timeouts.setdefault(provider, {})[model] = spin.value()
        if hasattr(self, "_variant_overrides"):
            for table in self._tables():
                harvest_variant_cells(table, 4, self._variant_key, self._variant_overrides)

    def _refresh_row_widgets(self, table, row):
        pair = self._row_pair_opt(table, row)
        if pair is None:
            return
        provider, model = pair
        spin = table.cellWidget(row, 2)
        if spin is not None:
            try:
                spin.setValue(int(self._g_timeouts.get(provider, {}).get(model, 0) or 0))
            except (TypeError, ValueError):
                spin.setValue(0)

    def _refresh_visible_widgets(self):
        for table in self._tables():
            for r in range(table.rowCount()):
                if table.cellWidget(r, 2) is not None:
                    self._refresh_row_widgets(table, r)

    def _all_pairs(self):
        pairs = set()
        for table in self._tables():
            for r in range(table.rowCount()):
                pair = self._row_pair_opt(table, r)
                if pair is not None:
                    pairs.add(pair)
        return pairs

    def get_global_model_timeouts(self):
        self._harvest_widgets()
        pairs = self._all_pairs()
        return {p: {m: v for m, v in models.items() if (p, m) in pairs}
                for p, models in self._g_timeouts.items() if isinstance(models, dict)}

    def match_provider_enabled(self):
        """Align global enabled/disabled with each provider's LIVE window.

        Models enabled in the per-provider fallback window move to the Enabled
        side here; disabled ones move to Disabled; newly fetched models are
        added to the correct side. Existing global order is preserved.
        """
        for provider in self._all_provider_names():
            if not hasattr(self.main_dialog, "provider_live_state"):
                # Legacy/fake parent: fall back to saved parent data.
                enabled_pairs = set(provider_enabled_pairs(self.main_dialog))
                self._moving_rows = True
                try:
                    ordered = [self._row_key(t, r) for t in self._tables() for r in range(t.rowCount())]
                    enabled = [p for p in ordered if p in enabled_pairs]
                    disabled = [p for p in ordered if p not in enabled_pairs]
                    self._rebuild_global_membership(enabled, self.enabled_table)
                    self._rebuild_global_membership(disabled, self.disabled_table)
                finally:
                    self._moving_rows = False
                continue
            enabled_models, all_models = self.main_dialog.provider_live_state(provider)
            if all_models:
                self.apply_provider_state(provider, enabled_models, all_models)
        self._update_counts()

    def _all_provider_names(self):
        names = set()
        for table in self._tables():
            for r in range(table.rowCount()):
                pair = self._row_pair_opt(table, r)
                if pair:
                    names.add(pair[0])
        return names

    def _rebuild_global_membership(self, pairs, table):
        table.blockSignals(True)
        table.setUpdatesEnabled(False)
        try:
            table.setRowCount(0)
            for provider, model in pairs:
                self._add_table_row(table, provider, model, checked=(table is self.enabled_table))
        finally:
            table.setUpdatesEnabled(True)
            table.blockSignals(False)
        self._ensure_table_widgets(table)

    def populate_list(self, model_pairs):
        for table in self._tables():
            table.blockSignals(True)
            table.setRowCount(0)
            self._clear_sort_indicator(table)

        # Global checkbox state is independent from per-provider fallback state.
        disabled_map = getattr(self.main_dialog, "disabled_global_model_priority_data", [])
        disabled_map = set(tuple(item) for item in disabled_map if isinstance(item, (list, tuple)) and len(item) == 2)

        for table in self._tables():
            table.setUpdatesEnabled(False)
        try:
            for provider, model in model_pairs:
                if (provider, model) in disabled_map:
                    self._add_table_row(self.disabled_table, provider, model, checked=False)
                else:
                    self._add_table_row(self.enabled_table, provider, model, checked=True)
        finally:
            for table in self._tables():
                table.setUpdatesEnabled(True)
                table.blockSignals(False)
        self._update_counts()

    def _global_marks(self, provider, model):
        """Returns (new_mark, dep_mark, missing_mark, is_new, is_deprecated, is_missing)."""
        is_new = model in GLOBAL_NEWLY_ADDED_MODELS.get(provider, ())
        is_dep = is_model_deprecated(provider, model)
        is_missing = model in GLOBAL_MISSING_FROM_FETCH.get(provider, ())
        return ("🆕 " if is_new else "",
                " | ⚠️ Deprecated" if is_dep else "",
                " | ⚠️ No Longer Returned" if (is_missing and not is_dep) else "",
                is_new, is_dep, is_missing)

    def _apply_global_highlight(self, item, provider, model):
        _n, _d, _m, is_new, is_dep, is_missing = self._global_marks(provider, model)
        item.setBackground(QBrush())
        item.setForeground(QBrush())
        if is_dep:
            item.setBackground(QBrush(QColor(COL_DEP_BG)))
            item.setForeground(QBrush(QColor(COL_DEP_FG)))
        elif is_missing:
            item.setBackground(QBrush(QColor(COL_MISSING_BG)))
            item.setForeground(QBrush(QColor(COL_MISSING_FG)))
        elif is_new:
            item.setBackground(QBrush(QColor(COL_NEW_BG)))
            item.setForeground(QBrush(QColor(COL_NEW_FG)))

    _reorder_progress_after = 800

    def _apply_pair_order(self, table, wanted, label=None):
        self._reorder_to_keys(table, wanted, label)
        self._clear_sort_indicator(table)

    def group_same_models(self):
        for table in self._tables():
            pairs = [self._row_key(table, r) for r in range(table.rowCount())]
            self._apply_pair_order(table, cluster_pairs_by_model(pairs), "Grouping same models...")

    def filter_models(self, text):
        for table in self._tables():
            query = text.strip().casefold()
            for r in range(table.rowCount()):
                table.setRowHidden(r, bool(query and query not in self._row_search_text(table, r).casefold()))

    def refresh_statuses(self):
        for table in self._tables():
            for r in range(table.rowCount()):
                self._render_row(table, r, *self._row_key(table, r))

    def add_model_prompt(self):
        providers = list(PROVIDER_ORDER) + list(self.main_dialog.custom_providers_data.keys())
        dlg = AddModelDialog(self, providers, DEFAULT_MODELS, MODEL_SUGGESTIONS, MODEL_FALLBACKS)
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                provider, model = dlg.get_selection()
                if provider and model:
                    self._add_table_row(self.enabled_table, provider, model, checked=True)
                    self._update_counts()
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()

    def move_item(self, delta):
        self.move_item_in(self._focused_table(), delta)

    def move_item_in(self, table, delta):
        rows = self._selected_rows(table)
        if not rows:
            return
        selected_pairs = {self._row_key(table, row) for row in rows}
        pairs = [self._row_key(table, r) for r in range(table.rowCount())]
        selected = set(rows)
        candidates = rows if delta < 0 else reversed(rows)
        for row in candidates:
            neighbor = row + delta
            if neighbor < 0 or neighbor >= len(pairs) or neighbor in selected:
                continue
            pairs[row], pairs[neighbor] = pairs[neighbor], pairs[row]
            selected.remove(row)
            selected.add(neighbor)
        wanted = pairs
        self._reorder_to_keys(table, wanted, "Moving rows...")
        table.clearSelection()
        selection_model = table.selectionModel()
        selected_rows = []
        for row in range(table.rowCount()):
            if self._row_key(table, row) in selected_pairs:
                selected_rows.append(row)
        if selected_rows:
            table.setCurrentCell(selected_rows[0], 0)
        for row in selected_rows:
            selection_model.select(
                table.model().index(row, 0),
                QItemSelectionModel.SelectionFlag.Select
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        self._clear_sort_indicator(table)

    def on_edit_selected_provider(self):
        table = self._focused_table()
        row = table.currentRow()
        if row < 0:
            tooltip("Select a provider/model row first.")
            return
        provider, model = self._row_pair(table, row)
        custom_providers = getattr(self.main_dialog, "custom_providers_data", {}) or {}
        cp_data = custom_providers.get(provider)
        if not cp_data:
            cp_data = {
                "url": "",
                "models_url": "",
                "api_key": self.main_dialog.config.get("api_keys", {}).get(provider, ""),
                "model": model,
                "headers": {},
                "body_params": {},
            }
        dlg = CustomProviderDialog(self, name=provider, data=cp_data, config=self.main_dialog.config,
                                   **transient_skip_kwargs(self.main_dialog, provider))
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                new_data = dlg.get_data()
                new_name = dlg.name_edit.text().strip()
                if not new_name:
                    return
                if new_name != provider:
                    self.rename_provider(provider, new_name)
                    cp_data = custom_providers.get(provider, {})
                    if cp_data and provider in custom_providers:
                        del custom_providers[provider]
                    custom_providers[new_name] = new_data
                    if not hasattr(self.main_dialog, "custom_providers_data"):
                        self.main_dialog.custom_providers_data = {}
                    self.main_dialog.custom_providers_data.update(custom_providers)
                    if hasattr(self.main_dialog, "_rename_provider"):
                        self.main_dialog._rename_provider(provider, new_name)
                else:
                    custom_providers[provider] = new_data
                    if not hasattr(self.main_dialog, "custom_providers_data"):
                        self.main_dialog.custom_providers_data = {}
                    self.main_dialog.custom_providers_data[provider] = new_data
                if new_data.get("api_key") and "api_keys" in self.main_dialog.config:
                    self.main_dialog.config["api_keys"][new_name] = new_data["api_key"]
                tooltip(f"Updated provider: {new_name}")
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()

    def on_remove_selected_provider(self):
        table = self._focused_table()
        row = table.currentRow()
        if row < 0:
            tooltip("Select a provider/model row first.")
            return
        provider, _ = self._row_pair(table, row)
        self._harvest_widgets()
        removed = 0
        for t in self._tables():
            for i in reversed([j for j in range(t.rowCount()) if self._row_pair(t, j)[0] == provider]):
                t.removeRow(i)
                removed += 1
        self._g_timeouts.pop(provider, None)
        self._update_counts()
        tooltip(f"Removed {removed} model(s) for {provider}.")

    def on_add_custom_provider(self):
        dlg = CustomProviderDialog(self, config=self.main_dialog.config)
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                data = dlg.get_data()
                name = dlg.name_edit.text().strip()
                if not name:
                    return
                from ..ai_client import BUILTIN_PROVIDER_NAMES
                if name in BUILTIN_PROVIDER_NAMES:
                    info("That name is a built-in provider. Use its pencil button to edit it instead of adding a duplicate.")
                    return
                if not hasattr(self.main_dialog, "custom_providers_data"):
                    self.main_dialog.custom_providers_data = {}
                self.main_dialog.custom_providers_data[name] = data
                if data.get("api_key"):
                    if "api_keys" not in self.main_dialog.config:
                        self.main_dialog.config["api_keys"] = {}
                    self.main_dialog.config["api_keys"][name] = data["api_key"]
                models = []
                try:
                    temp_config = self.main_dialog.config.copy()
                    temp_config["custom_providers"] = self.main_dialog.custom_providers_data
                    client = AIClient(temp_config)
                    models = client.fetch_models(name)
                except Exception:
                    pass
                if not models and data.get("model"):
                    models = [data["model"]]
                for m in models:
                    self._add_table_row(self.enabled_table, name, m, checked=True)
                self._update_counts()
                tooltip(f"Added custom provider: {name}")
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()

    def _rows_matching(self, table, pred):
        rows = []
        for i in range(table.rowCount()):
            if pred(*self._row_pair(table, i)):
                rows.append(i)
        return rows

    def remove_models(self, kind, table=None):
        """Remove rows based on the requested removal type.

        kind in {"selected", "deprecated", "missing", "flagged"}.
        Always scans BOTH Enabled and Disabled lists so a matching model is
        removed from whichever list it currently sits in.
        """
        tables = self._tables()
        targets = []
        if kind == "selected":
            for t in tables:
                rows = {idx.row() for idx in t.selectionModel().selectedRows()}
                rows |= {idx.row() for idx in t.selectedIndexes()}
                targets.extend((t, i) for i in sorted(rows))
            if not targets:
                active = self._focused_table()
                if active is not None and active.currentRow() >= 0:
                    targets = [(active, active.currentRow())]
            label = "selected"
        elif kind == "deprecated":
            for table in tables:
                targets.extend((table, i) for i in self._rows_matching(table, lambda p, m: is_model_deprecated(p, m)))
            label = "deprecated"
        elif kind == "missing":
            for table in tables:
                targets.extend((table, i) for i in self._rows_matching(
                    table, lambda p, m: m in GLOBAL_MISSING_FROM_FETCH.get(p, set())))
            label = "no-longer-returned"
        else:
            for table in tables:
                targets.extend((table, i) for i in self._rows_matching(
                    table, lambda p, m: is_model_deprecated(p, m) or m in GLOBAL_MISSING_FROM_FETCH.get(p, set())))
            label = "deprecated/no-longer-returned"

        if not targets:
            tooltip(f"No {label} models found in the list.")
            return
        self._harvest_widgets()
        by_table = {}
        for table, i in targets:
            by_table.setdefault(table, []).append(i)
        removed = 0
        removed_pairs = []
        for table, rows in by_table.items():
            for i in sorted(set(rows), reverse=True):
                provider, model = self._row_pair(table, i)
                removed_pairs.append((provider, model))
                self._drop_variant_override(provider, model)
                table.removeRow(i)
                if provider in self._g_timeouts and model in self._g_timeouts[provider]:
                    del self._g_timeouts[provider][model]
                removed += 1
        self._update_counts()
        tooltip(f"Removed {removed} model(s).")
        # A removal is global: drop the pair from every per-provider window
        # and all parent priority lists too.
        for provider, model in removed_pairs:
            if hasattr(self.main_dialog, "remove_pair_everywhere"):
                self.main_dialog.remove_pair_everywhere(provider, model)
            
    def restore_defaults(self):
        defaults = []
        priority = self.main_dialog.config.get("provider_priority", PROVIDER_ORDER)
        for p in priority:
            active_m = self.main_dialog.config.get("models", {}).get(p, DEFAULT_MODELS.get(p, ""))
            if active_m:
                defaults.append((p, active_m))
            fallbacks = self.main_dialog.config.get("model_fallbacks", {}).get(p, MODEL_FALLBACKS.get(p, []))
            for f in fallbacks:
                if f != active_m:
                    defaults.append((p, f))
        self._g_timeouts = {}
        self.populate_list(defaults)
        self._ensure_visible_widgets()
        
    def get_ordered_list(self):
        return [p for p in (self._row_pair_opt(self.enabled_table, r)
                            for r in range(self.enabled_table.rowCount())) if p is not None]

    def get_disabled_list(self):
        return [p for p in (self._row_pair_opt(self.disabled_table, r)
                            for r in range(self.disabled_table.rowCount())) if p is not None]
        
    def on_fetch_all(self):
        fetch_key = "global_fallback_fetch"
        if fetch_key in FETCH_CANCELLATIONS:
            FETCH_CANCELLATIONS[fetch_key] = True
            self.list_fetch_btn.setText("Fetch All")
            return
            
        FETCH_CANCELLATIONS[fetch_key] = False
        self.list_fetch_btn.setText("Stop Fetch All")
        self.list_test_btn.setEnabled(False)
        self.restore_btn.setEnabled(False)
        
        # Determine which providers we will fetch for
        providers_to_fetch = []
        for provider, combobox in self.main_dialog.model_edits.items():
            api_key = self.main_dialog.api_key_edits[provider].text().strip() if provider in self.main_dialog.api_key_edits else ""
            if api_key or provider == "local":
                providers_to_fetch.append(provider)
        
        if "local" not in providers_to_fetch and hasattr(self.main_dialog, 'local_model_edit'):
            providers_to_fetch.append("local")

        # Also fetch for custom named local providers
        if hasattr(self.main_dialog, "local_providers_data"):
            for lp, lp_data in (self.main_dialog.local_providers_data or {}).items():
                if lp_data and lp_data.get("enabled", True):
                    if lp not in providers_to_fetch:
                        providers_to_fetch.append(lp)

        # Also fetch for custom API providers (OpenAI-compatible custom providers)
        if hasattr(self.main_dialog, "custom_providers_data"):
            for cp, cp_data in (self.main_dialog.custom_providers_data or {}).items():
                if cp_data and isinstance(cp_data, dict) and str(cp_data.get("url", "") or "").strip():
                    if cp not in providers_to_fetch:
                        providers_to_fetch.append(cp)

        # Skip disabled providers: they are never used for generation, so
        # refreshing their model lists is pointless API traffic.
        disabled_raw = self.main_dialog.config.get("disabled_providers") or []
        disabled = set(disabled_raw) if isinstance(disabled_raw, list) else set()
        providers_to_fetch = [p for p in providers_to_fetch if p not in disabled]

        if not providers_to_fetch:
            FETCH_CANCELLATIONS.pop(fetch_key, None)
            tooltip("No providers configured to fetch.")
            self.list_fetch_btn.setText("Fetch All")
            self.list_test_btn.setEnabled(True)
            self.restore_btn.setEnabled(True)
            return
            
        import threading
        from ..ai_client import AIClient

        # Snapshot Qt widget values on the main thread before spawning worker.
        snapped_config = dict(self.main_dialog.config or {})
        snapped_api_keys = {
            p: self.main_dialog.api_key_edits[p].text().strip()
            for p in providers_to_fetch
            if p in getattr(self.main_dialog, "api_key_edits", {})
        }
        snapped_local_providers = (
            dict(self.main_dialog.local_providers_data)
            if isinstance(getattr(self.main_dialog, "local_providers_data", None), dict)
            else {}
        )
        snapped_custom_providers = (
            dict(self.main_dialog.custom_providers_data)
            if isinstance(getattr(self.main_dialog, "custom_providers_data", None), dict)
            else None
        )
        
        tooltip("Fetching models from all configured providers...")
        
        def _runner():
            try:
                for provider in providers_to_fetch:
                    if FETCH_CANCELLATIONS.get(fetch_key):
                        break
                    
                    try:
                        api_key = snapped_api_keys.get(provider, "")
                        temp_config = dict(snapped_config)
                        temp_config["local_providers"] = snapped_local_providers
                        # Always include current custom_providers so fetch_models has URLs/keys
                        if snapped_custom_providers is not None:
                            temp_config["custom_providers"] = snapped_custom_providers
                        temp_config["api_keys"] = dict(temp_config.get("api_keys") or {})
                        temp_config["api_keys"][provider] = api_key
                        if provider == "local":
                            temp_config["local_endpoint"] = self.main_dialog._local_endpoint_for()
                        
                        client = AIClient(temp_config)
                        models = client.fetch_models(provider)
                    except Exception as e:
                        logger.debug(f"AI-Hints: global fetch failed for {provider}: {e}")
                        continue
                    
                    if FETCH_CANCELLATIONS.get(fetch_key):
                        break
                        
                    if models:
                        def _update_ui(p=provider, ms=models):
                            try:
                                from aqt.qt import sip as _sip
                                if _sip.isdeleted(self):
                                    return  # dialog closed mid-fetch
                            except Exception:
                                pass
                            existing = [self._row_pair(t, j) for t in self._tables() for j in range(t.rowCount())]
                            existing_set = set(existing)

                            added_count = 0
                            newly = GLOBAL_NEWLY_ADDED_MODELS.setdefault(p, set())
                            for m in sorted(list(set(ms))):
                                if m and (p, m) not in existing_set:
                                    newly.add(m)
                                    self._add_table_row(self.disabled_table, p, m, checked=False)
                                    added_count += 1
                            self._update_counts()
                            
                            fetched_set = set(ms)
                            missed = {m for (pr, m) in existing if pr == p and m not in fetched_set}
                            if missed:
                                GLOBAL_MISSING_FROM_FETCH[p] = missed
                            
                            self.refresh_statuses()
                            if not ms:
                                from ..ai_client import LAST_FETCH_ERROR
                                reason = LAST_FETCH_ERROR.get(p) or "check connection and models URL"
                                info(f"Could not fetch models for {self._provider_display(p)}: {reason}")
                            elif added_count > 0:
                                tooltip(f"Added {added_count} new models for {self._provider_display(p)}.")
                            # Keep the per-provider windows in sync without
                            # pressing "Match Per-Provider Enabled" (this
                            # window is authoritative after a fetch).
                            self._harvest_widgets()
                            pair_states = {}
                            for table in self._tables():
                                for r in range(table.rowCount()):
                                    pair = self._row_pair_opt(table, r)
                                    if pair:
                                        pair_states[pair] = table is self.enabled_table
                            self.main_dialog.sync_from_global(pair_states)
                        mw.taskman.run_on_main(_update_ui)
            except Exception as e:
                err_msg = str(e)
                def _fail():
                    info(f"Error during global fetch: {err_msg}")
                mw.taskman.run_on_main(_fail)
            finally:
                if fetch_key in FETCH_CANCELLATIONS:
                    del FETCH_CANCELLATIONS[fetch_key]
                def _enable():
                    try:
                        from aqt.qt import sip as _sip
                        if _sip.isdeleted(self):
                            return  # dialog closed mid-fetch
                    except Exception:
                        pass
                    self.list_fetch_btn.setText("Fetch All")
                    self.list_test_btn.setEnabled(True)
                    self.restore_btn.setEnabled(True)
                mw.taskman.run_on_main(_enable)
                
        threading.Thread(target=_runner, daemon=True).start()
        
    def on_test_all(self, mode="checked", table=None):
        test_key = "global_fallback_test"
        if test_key in TEST_CANCELLATIONS:
            TEST_CANCELLATIONS[test_key] = True
            self.list_test_btn.setText("Test")
            tooltip("Testing cancelled.")
            return

        cancel_other_model_tests(test_key)
        TEST_CANCELLATIONS[test_key] = False
        self.list_test_btn.setText("Stop Test")
        self.restore_btn.setEnabled(False)
        self.move_up_btn.setEnabled(False)
        self.move_down_btn.setEnabled(False)
        self.move_top_btn.setEnabled(False)
        self.move_bottom_btn.setEnabled(False)
        self.remove_btn.setEnabled(False)
        self.add_btn.setEnabled(False)

        active = table if table is not None else self._focused_table()
        if mode == "new":
            # Newly fetched models can land in either list, so search both.
            tables = [self.enabled_table, self.disabled_table]
        elif mode == "checked":
            tables = [self.enabled_table]
        else:
            tables = [active]

        def _test_includes(table, i):
            item = table.item(i, 0)
            if mode == "row":
                return item.isSelected()
            if mode == "checked":
                return item.checkState() == Qt.CheckState.Checked
            if mode == "new":
                pair = self._row_pair_opt(table, i)
                return bool(pair and pair[1] in GLOBAL_NEWLY_ADDED_MODELS.get(pair[0], ()))
            return True

        items_data = []
        seen_items = set()
        for table in tables:
            for i in range(table.rowCount()):
                if not _test_includes(table, i):
                    continue
                data = self._row_pair(table, i)
                if data in seen_items:
                    continue
                seen_items.add(data)
                items_data.append(data)

        import threading
        from ..ai_client import AIClient

        # Snapshot Qt widget values on the main thread before spawning worker.
        snapped_config = dict(self.main_dialog.config or {})
        snapped_api_keys = {
            p: edit.text().strip()
            for p, edit in (getattr(self.main_dialog, "api_key_edits", {}) or {}).items()
        }
        snapped_local_providers = (
            dict(self.main_dialog.local_providers_data)
            if isinstance(getattr(self.main_dialog, "local_providers_data", None), dict)
            else {}
        )
        snapped_custom_providers = (
            dict(self.main_dialog.custom_providers_data)
            if isinstance(getattr(self.main_dialog, "custom_providers_data", None), dict)
            else None
        )
        snapped_test_front = self.main_dialog.test_question_edit.text().strip() or DEFAULT_TEST_QUESTION
        snapped_test_back = self.main_dialog.test_answer_edit.text().strip() or DEFAULT_TEST_ANSWER
        
        def _runner():
            from ..logger import log_context
            log_context.source = "model_test"
            
            for i, (provider, model) in enumerate(items_data):
                if TEST_CANCELLATIONS.get(test_key):
                    break
                def _update_testing(prov=provider, name=model):
                    try:
                        from aqt.qt import sip as _sip
                        if _sip.isdeleted(self):
                            return  # dialog closed mid-test
                    except Exception:
                        pass
                    table, row = self._find_row(prov, name)
                    if row >= 0:
                        table.item(row, 3).setText(f"(⏳ Testing...)")
                mw.taskman.run_on_main(_update_testing)
                
                status = "✅ Working"
                tooltip_text = ""
                test_front = snapped_test_front
                test_back = snapped_test_back
                try:
                    temp_config = dict(snapped_config)
                    temp_config["local_providers"] = snapped_local_providers
                    api_key = snapped_api_keys.get(provider, "")
                    # Only override the key when the edit field actually has a value;
                    # otherwise keep the saved (correct) key from the config copy.
                    if api_key:
                        temp_config["api_keys"] = dict(temp_config.get("api_keys") or {})
                        temp_config["api_keys"][provider] = api_key
                    # Include in-memory (unsaved) custom providers so a freshly added
                    # provider tests with the current URL/key before Save.
                    if snapped_custom_providers is not None:
                        temp_config["custom_providers"] = snapped_custom_providers
                    temp_config["models"] = dict(temp_config.get("models") or {})
                    temp_config["models"][provider] = model
                    
                    if provider == "local":
                        temp_config["local_endpoint"] = self.main_dialog._local_endpoint_for(model)
                    client = AIClient(temp_config)
                    if TEST_CANCELLATIONS.get(test_key):
                        break
                    res = client.generate_options(test_front, test_back, override_provider=provider, only_this_provider=True, override_model=model)
                    if TEST_CANCELLATIONS.get(test_key):
                        break
                    if not (res and (res.get("hints") or res.get("options"))):
                        status = "❌ Empty"
                        tooltip_text = (
                            f"<div style='width: 350px;'>"
                            f"<b>Question:</b> {test_front}<br/>"
                            f"<b>Answer:</b> {test_back}<br/><br/>"
                            f"<b>Status:</b> Provider returned empty response or no usable hints/options.<br/>"
                            f"<i>Tip: Check model name, API key, quota, or response format.</i>"
                            f"</div>"
                        )
                    else:
                        formatted_res = json.dumps(res, indent=2, ensure_ascii=False)
                        # Use pre-wrap and fixed width to ensure tooltip stays compact and to the right
                        tooltip_text = (
                            f"<div style='width: 450px;'>"
                            f"<b>Question:</b> {test_front}<br/>"
                            f"<b>Answer:</b> {test_back}<br/><br/>"
                            f"<b>Model Response:</b><br/>"
                            f"<pre style='font-family: monospace; font-size: 11px; white-space: pre-wrap; word-wrap: break-word;'>{formatted_res}</pre>"
                            f"</div>"
                        )
                except Exception as e:
                    err_str = str(e)
                    if "timed out" in err_str.lower() or "timeout" in err_str.lower():
                        status = "⏳ Timeout"
                    else:
                        status = "❌ Error"
                    tooltip_text = (
                        f"<div style='width: 350px;'>"
                        f"<b>Question:</b> {test_front}<br/>"
                        f"<b>Answer:</b> {test_back}<br/><br/>"
                        f"<b>Error:</b> {err_str}<br/>"
                        f"{'<i>Tip: Endpoint took longer to respond than the request timeout limit. Increase timeout in Advanced tab.</i>' if 'Timeout' in status else ''}"
                        f"</div>"
                    )
                    
                if TEST_CANCELLATIONS.get(test_key):
                    break

                def _update_result(prov=provider, name=model, st=status, tt=tooltip_text):
                    global_statuses = PERSISTENT_TEST_STATUSES.setdefault("global_fallback_statuses", {})
                    global_statuses[(prov, name)] = st
                    global_tooltips = PERSISTENT_TEST_STATUSES.setdefault("global_fallback_tooltips", {})
                    global_tooltips[(prov, name)] = tt
                    try:
                        table, row = self._find_row(prov, name)
                        if row >= 0:
                            self._render_row(table, row, prov, name)
                    except RuntimeError:
                        pass  # dialog/table deleted mid-test
                mw.taskman.run_on_main(_update_result)
                
            def _done():
                try:
                    from aqt.qt import sip as _sip
                    deleted = _sip.isdeleted(self)
                except Exception:
                    deleted = False
                if not deleted:
                    try:
                        self.list_test_btn.setText("Test")
                        self.restore_btn.setEnabled(True)
                        self.move_up_btn.setEnabled(True)
                        self.move_down_btn.setEnabled(True)
                        self.move_top_btn.setEnabled(True)
                        self.move_bottom_btn.setEnabled(True)
                        self.remove_btn.setEnabled(True)
                        self.add_btn.setEnabled(True)
                    except RuntimeError:
                        pass  # dialog deleted mid-test
                # Cancellation cleanup must run even when the dialog is gone.
                if test_key in TEST_CANCELLATIONS:
                    del TEST_CANCELLATIONS[test_key]
            mw.taskman.run_on_main(_done)
            
        threading.Thread(target=_runner, daemon=True).start()


class ProvidersTabMixin:
    def on_bulk_provider_thinking(self):
        """Set every provider row's default thinking mode at once."""
        combo = getattr(self, "bulk_provider_thinking_combo", None)
        if combo is None:
            return
        target = combo.currentText().strip().capitalize()
        count = 0
        for widget in (getattr(self, "provider_widgets", {}) or {}).values():
            tc = getattr(widget, "thinking_combo", None)
            if tc is None:
                continue
            idx = tc.findText(target)
            if idx >= 0:
                tc.setCurrentIndex(idx)
                count += 1
        tooltip(f"AI-Hints: Thinking mode '{target}' set for {count} provider(s).")
    # -- Cross-window list sync -------------------------------------------
    def provider_live_state(self, provider):
        """Read a provider's live fallback dialog if open, else saved config."""
        for widget in (getattr(self, "provider_widgets", {}) or {}).values():
            if getattr(widget, "provider", None) != provider:
                continue
            dlg = getattr(widget, "fallback_dialog", None)
            if dlg is not None and hasattr(dlg, "get_live_state"):
                try:
                    enabled, all_models = dlg.get_live_state()
                    if all_models:
                        return enabled, all_models
                except (RuntimeError, AttributeError):
                    pass
        fallbacks = (getattr(self, "model_fallbacks_data", {}) or {}).get(provider) or []
        disabled = set((getattr(self, "disabled_fallback_models_data", {}) or {}).get(provider) or [])
        enabled = [m for m in fallbacks if m not in disabled]
        return enabled, list(fallbacks)

    def sync_from_provider(self, provider, enabled_models, all_models):
        """Per-provider window acted: mirror its membership into the global list."""
        self.model_fallbacks_data[provider] = list(all_models)
        self.disabled_fallback_models_data[provider] = [
            m for m in all_models if m not in set(enabled_models)
        ]
        self.global_model_priority_data, self.disabled_global_model_priority_data = \
            merge_provider_into_global(
                self.global_model_priority_data,
                self.disabled_global_model_priority_data,
                provider, enabled_models, all_models,
            )
        dlg = getattr(self, "global_fallback_dlg", None)
        if dlg is not None and hasattr(dlg, "apply_provider_state"):
            try:
                dlg.apply_provider_state(provider, enabled_models, all_models)
            except (RuntimeError, AttributeError):
                pass

    def sync_from_global(self, pair_states):
        """Global window acted: mirror its membership into per-provider lists."""
        self.model_fallbacks_data, self.disabled_fallback_models_data = \
            merge_global_into_provider(
                self.model_fallbacks_data, self.disabled_fallback_models_data, pair_states
            )
        self.global_model_priority_data = [list(p) for p, on in pair_states.items() if on]
        self.disabled_global_model_priority_data = [list(p) for p, on in pair_states.items() if not on]
        for widget in (getattr(self, "provider_widgets", {}) or {}).values():
            dlg = getattr(widget, "fallback_dialog", None)
            if dlg is not None and hasattr(dlg, "apply_global_state"):
                try:
                    dlg.apply_global_state(pair_states)
                except (RuntimeError, AttributeError):
                    pass

    def remove_pair_everywhere(self, provider, model):
        """Remove a pair from both windows' lists and all parent data dicts."""
        (self.model_fallbacks_data, self.disabled_fallback_models_data,
         self.global_model_priority_data, self.disabled_global_model_priority_data) = \
            remove_pair_from_lists(
                self.model_fallbacks_data, self.disabled_fallback_models_data,
                self.global_model_priority_data, self.disabled_global_model_priority_data,
                provider, model,
            )
        for data in (getattr(self, "model_timeouts_data", {}),
                     getattr(self, "global_model_timeouts_data", {})):
            if provider in data and isinstance(data[provider], dict):
                data[provider].pop(model, None)
        dlg = getattr(self, "global_fallback_dlg", None)
        if dlg is not None and hasattr(dlg, "remove_pair_rows"):
            try:
                dlg.remove_pair_rows(provider, model)
            except (RuntimeError, AttributeError):
                pass
        for widget in (getattr(self, "provider_widgets", {}) or {}).values():
            dlg = getattr(widget, "fallback_dialog", None)
            if dlg is not None and hasattr(dlg, "remove_pair_rows"):
                try:
                    dlg.remove_pair_rows(provider, model)
                except (RuntimeError, AttributeError):
                    pass

    def _local_endpoint_for(self, model=""):
        """Build a local_endpoint dict from in-memory local_providers_data."""
        endpoint = dict(self.config.get("local_endpoint", {}) or {})
        providers = getattr(self, "local_providers_data", {}) or {}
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
        if model:
            endpoint["model"] = model
        return endpoint

    def update_fallback_ui_states(self):
        if not hasattr(self, "advanced_fallback_cb"):
            return
        use_global = self.advanced_fallback_cb.isChecked()
        self.advanced_fallback_btn.setEnabled(use_global)

        # Visually dim the per-provider rows while the advanced global fallback
        # list is active, so it's obvious the global list governs fallback order —
        # but keep the controls fully interactive (grayed out, not disabled).
        # Per-provider settings (keys, active model, enable toggle, per-provider
        # fallbacks/timeouts) are still read at runtime, so the user can reach
        # them without unchecking the global list. When unchecked, restore full
        # opacity.
        if hasattr(self, 'models_layout') and self.models_layout is not None:
            from .widgets import ProviderRowWidget
            for i in range(self.models_layout.count()):
                item = self.models_layout.itemAt(i)
                if not item: continue
                w = item.widget()
                if isinstance(w, ProviderRowWidget):
                    if use_global:
                        effect = QGraphicsOpacityEffect(w)
                        effect.setOpacity(0.45)
                        w.setGraphicsEffect(effect)
                    else:
                        w.setGraphicsEffect(None)

        # Update the visible mode indicator (text + colour) and highlight the
        # Advanced Fallback button whenever the global list is active, so the user
        # always knows which fallback mode is in play.
        if hasattr(self, "fallback_mode_label"):
            if use_global:
                self.fallback_mode_label.setText(
                    "🖥️ <b>Mode: Advanced Global Fallback active</b> — the global "
                    "priority list controls cross-provider fallback order. Provider "
                    "rows are dimmed for clarity but stay fully interactive (keys, "
                    "models, toggles, and per-provider fallbacks are still read at "
                    "runtime)."
                )
                self.fallback_mode_label.setStyleSheet(
                    "color: #1e7e34; font-weight: normal; padding: 5px; "
                    "background-color: rgba(30,126,52,0.12); border-radius: 4px;"
                )
            else:
                self.fallback_mode_label.setText(
                    "⚙️ <b>Mode: Standard per-provider fallbacks</b> — each provider "
                    "uses its own nested fallback list in priority order. The "
                    "advanced global list is not applied."
                )
                self.fallback_mode_label.setStyleSheet(
                    "color: #5a6268; font-weight: normal; padding: 5px;"
                )

        if hasattr(self, "advanced_fallback_btn"):
            if use_global:
                self.advanced_fallback_btn.setStyleSheet(
                    "QPushButton { background-color: #1e7e34; color: white; "
                    "font-weight: bold; border-radius: 4px; padding: 3px 8px; }"
                )
            else:
                self.advanced_fallback_btn.setStyleSheet("")
                    
    def rank_checked_providers_first(self):
        """Reorder provider rows so all checked/enabled providers float to the top,
        preserving their relative order."""
        if not hasattr(self, "models_layout") or self.models_layout is None:
            return
        from .widgets import ProviderRowWidget
        checked = []
        unchecked = []
        for i in range(self.models_layout.count()):
            item = self.models_layout.itemAt(i)
            if not item:
                continue
            w = item.widget()
            if isinstance(w, ProviderRowWidget):
                (checked if w.enabled_cb.isChecked() else unchecked).append(w)
        for w in unchecked:
            self.models_layout.removeWidget(w)
        for w in checked:
            self.models_layout.removeWidget(w)
        for w in checked:
            self.models_layout.addWidget(w)
        for w in unchecked:
            self.models_layout.addWidget(w)
        tooltip("Ranked checked providers first.")
    
    def on_add_custom_provider(self):
        from .widgets import CustomProviderDialog
        dlg = CustomProviderDialog(self, config=self.config)
        dlg.setModal(False)

        def _apply_dialog_result(_result, dlg=dlg):
            if _result == QDialog.DialogCode.Accepted:
                data = dlg.get_data()
                name = dlg.name_edit.text().strip()
                if not name:
                    return
                from ..ai_client import BUILTIN_PROVIDER_NAMES
                if name in BUILTIN_PROVIDER_NAMES:
                    info("That name is a built-in provider. Use its pencil button to edit it instead of adding a duplicate.")
                    return
                if not hasattr(self, "custom_providers_data"):
                    self.custom_providers_data = {}
                self.custom_providers_data[name] = data
                if data.get("api_key"):
                    if "api_keys" not in self.config:
                        self.config["api_keys"] = {}
                    self.config["api_keys"][name] = data["api_key"]
                self.refresh_custom_list()
                tooltip(f"Added custom provider: {name}")
        dlg.finished.connect(_apply_dialog_result)
        dlg.show()
                    
    def update_special_blacklist_status(self, provider, combobox, status_label):
        model = combobox.currentText().strip()
        status_info = PERSISTENT_TEST_STATUSES.get(provider)
        if status_info:
            status_text, tooltip_text, style_color, tested_model = status_info
            if tested_model == model:
                status_label.setText(status_text)
                status_label.setToolTip(tooltip_text)
                status_label.setStyleSheet(f"font-weight: bold; color: {style_color}; margin-left: 5px;")
                return
            else:
                PERSISTENT_TEST_STATUSES.pop(provider, None)
                
        from ..ai_client import is_model_blacklisted
        if model and is_model_blacklisted(provider, model, getattr(self, "config", None)):
            status_label.setText("🚫 Blacklisted")
            status_label.setToolTip("This model is currently blacklisted on cooldown due to recent failures.")
            status_label.setStyleSheet("font-weight: bold; color: red; margin-left: 5px;")
        else:
            status_label.setText("")
            status_label.setToolTip("")

    def on_reset_test_prompt(self):
        self.test_question_edit.setText(DEFAULT_TEST_QUESTION)
        self.test_answer_edit.setText(DEFAULT_TEST_ANSWER)
        tooltip("Reset test prompt to default.")

    def _known_global_providers(self):
        known = set(PROVIDER_ORDER)
        known.update((self.config.get("provider_priority", None) or []))
        for attr in ("custom_providers_data", "local_providers_data"):
            data = getattr(self, attr, {}) or {}
            if isinstance(data, dict):
                known.update(data.keys())
        known.add("local")
        return known

    def on_advanced_fallback_clicked(self):
        if not hasattr(self, "global_model_priority_data"):
            self.global_model_priority_data = self.config.get("global_model_priority", [])

        # Only show providers that are currently ENABLED in the AI Providers
        # tab. Disabled, removed or stale providers (e.g. "antigravity proxy")
        # must not pollute the Advanced Fallback Priority window.
        known = set()
        if getattr(self, "models_layout", None) is not None:
            from .widgets import ProviderRowWidget
            for i in range(self.models_layout.count()):
                w = self.models_layout.itemAt(i).widget()
                if isinstance(w, ProviderRowWidget) and w.enabled_cb.isChecked():
                    known.add(w.provider)
        else:
            # Headless / pre-build fallback: all built-ins + configured extras.
            known = set(PROVIDER_ORDER)
            known.update((getattr(self, "custom_providers_data", {}) or {}).keys())
            known.update((getattr(self, "local_providers_data", {}) or {}).keys())
            known.add("local")
        # On disk `global_model_priority` contains enabled rows while disabled
        # rows are stored separately. `populate_list()` splits the combined
        # list into Enabled/Disabled, so pass BOTH saved lists; passing only
        # `global_model_priority_data` makes the Disabled tab start empty.
        disabled_data = list(getattr(self, "disabled_global_model_priority_data", []) or [])
        combined = list(self.global_model_priority_data or []) + disabled_data
        seen_pairs = set()
        current_list = []
        for p in combined:
            if not isinstance(p, (list, tuple)) or len(p) != 2 or p[0] not in known:
                continue
            pair = (p[0], p[1])
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            current_list.append(pair)

        dlg = GlobalFallbackOrderDialog(self, current_list)
        dlg.setWindowModality(Qt.WindowModality.NonModal)
        self.global_fallback_dlg = dlg
        def save_global_fallback():
            # The dialog's current table order IS the saved order — including
            # any manual drag/sort/move the user just performed.
            enabled = [list(p) for p in dlg.get_ordered_list()]
            disabled = [list(p) for p in dlg.get_disabled_list()]
            # global_model_priority_data is the FULL list (enabled + disabled);
            # disabled_global_model_priority_data marks which entries are off.
            self.global_model_priority_data = enabled + disabled
            self.disabled_global_model_priority_data = disabled

            # This row's own timeout value lives in the global scope and
            # overrides the per-provider one at runtime.
            self.global_model_timeouts_data = dlg.get_global_model_timeouts()

            # Parameters edited in the dialog's Model Parameters panel.
            if hasattr(dlg, "get_variant_overrides"):
                self.model_variants_data = dlg.get_variant_overrides()
            tooltip("Advanced fallback priority and disabled states updated. Click Save to apply.")

        def clear_global_fallback(*args):
            self.global_fallback_dlg = None

        dlg.accepted.connect(save_global_fallback)
        dlg.finished.connect(clear_global_fallback)
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()

    def _create_providers_tab(self):
        """Constructs the Tab 2: AI Providers UI"""
        self.providers_tab = QWidget()
        prov_main_layout = QVBoxLayout()
        
        prov_scroll = QScrollArea()
        prov_scroll.setWidgetResizable(True)
        prov_content = QWidget()
        self.prov_layout = QFormLayout(prov_content)
        
        self.api_key_edits = {}
        self.model_edits = {}

        model_group = QGroupBox("Model Names & Fallback Priority")
        model_main_layout = QVBoxLayout()
        
        # Add Fetch All, Test All, and Restore Default buttons
        model_btns_layout = QHBoxLayout()
        
        self.fetch_all_btn = QPushButton("Fetch All")
        self.fetch_all_btn.setToolTip("Attempts to fetch latest models for all providers that have API keys.")
        self.fetch_all_btn.clicked.connect(self.on_fetch_all_models)
        model_btns_layout.addWidget(self.fetch_all_btn)
        
        test_all_btn = QPushButton("Test All")
        test_all_btn.setToolTip("Runs sequential test checks for all configured/enabled providers.")
        test_all_btn.clicked.connect(self.on_test_all_models)
        model_btns_layout.addWidget(test_all_btn)


        restore_models_btn = QPushButton("Restore Defaults")
        restore_models_btn.setToolTip("Restores model names to factory defaults.")
        restore_models_btn.clicked.connect(self.on_restore_models_only)
        model_btns_layout.addWidget(restore_models_btn)
        
        self.advanced_fallback_cb = QCheckBox("Enable Advanced Fallback Priority (Global List)")
        self.advanced_fallback_cb.setToolTip("If checked, the system uses the global priority list rather than the standard nested model fallback rules.")
        self.advanced_fallback_cb.stateChanged.connect(self.update_fallback_ui_states)
        model_main_layout.addWidget(self.advanced_fallback_cb)

        # Visible mode indicator so it's always clear which fallback mode is active
        # (advanced global list vs standard per-provider nested fallbacks). Text,
        # color, and highlight all update in update_fallback_ui_states().
        self.fallback_mode_label = QLabel()
        self.fallback_mode_label.setWordWrap(True)
        self.fallback_mode_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        model_main_layout.addWidget(self.fallback_mode_label)

        self.advanced_fallback_btn = QPushButton("Advanced Fallback Priority...")
        self.advanced_fallback_btn.setToolTip("Configure a global priority list to mix-and-match model fallbacks across different providers.")
        self.advanced_fallback_btn.clicked.connect(self.on_advanced_fallback_clicked)
        model_btns_layout.addWidget(self.advanced_fallback_btn)
        
        self.rank_checked_first_btn = QPushButton("Rank Checked First")
        self.rank_checked_first_btn.setToolTip("Move all checked/enabled providers to the top of the list, preserving their relative order.")
        self.rank_checked_first_btn.clicked.connect(self.rank_checked_providers_first)
        model_btns_layout.addWidget(self.rank_checked_first_btn)
        
        model_main_layout.addLayout(model_btns_layout)

        # Bulk thinking-mode setter for every provider row's Think: combo
        # (per-model variant columns still override these).
        thinking_layout = QHBoxLayout()
        thinking_layout.addWidget(QLabel("Thinking for all providers:"))
        self.bulk_provider_thinking_combo = NoWheelComboBox()
        self.bulk_provider_thinking_combo.addItems(["Low", "Medium", "High", "Off", "Auto"])
        self.bulk_provider_thinking_combo.setToolTip("Thinking level to apply to every provider row.")
        thinking_layout.addWidget(self.bulk_provider_thinking_combo)
        bulk_thinking_btn = QPushButton("Set All Providers")
        bulk_thinking_btn.setToolTip("Set every provider's default thinking mode to the selected level. Saved when you save settings.")
        bulk_thinking_btn.clicked.connect(self.on_bulk_provider_thinking)
        thinking_layout.addWidget(bulk_thinking_btn)
        thinking_layout.addStretch()
        model_main_layout.addLayout(thinking_layout)

        self.models_layout = QVBoxLayout()
        model_main_layout.addLayout(self.models_layout)
        
        # Add Custom Provider button
        add_layout = QHBoxLayout()
        add_layout.addStretch()
        self.add_custom_provider_btn = QPushButton("+ Custom Provider")
        self.add_custom_provider_btn.setToolTip("Add a new custom provider.")
        self.add_custom_provider_btn.clicked.connect(self.on_add_custom_provider)
        add_layout.addWidget(self.add_custom_provider_btn)
        model_main_layout.addLayout(add_layout)

        model_group.setLayout(model_main_layout)
        self.prov_layout.addRow(model_group)
        
        # Model Testing Prompt Settings Group
        testing_group = QGroupBox("Model Testing Prompt Settings")
        testing_layout = QFormLayout()
        
        self.test_question_edit = QLineEdit()
        self.test_question_edit.setToolTip("Customize the question (Front) used when running tests on models.")
        
        self.test_answer_edit = QLineEdit()
        self.test_answer_edit.setToolTip("Customize the expected answer (Back) used when running tests on models.")
        
        reset_test_prompt_btn = QPushButton("Reset to Default")
        reset_test_prompt_btn.setToolTip("Reset the test question and answer to default challenging values.")
        reset_test_prompt_btn.clicked.connect(self.on_reset_test_prompt)
        
        testing_layout.addRow("Test Question (Front):", self.test_question_edit)
        testing_layout.addRow("Test Answer (Back):", self.test_answer_edit)
        testing_layout.addRow("", reset_test_prompt_btn)
        
        testing_group.setLayout(testing_layout)
        self.prov_layout.addRow(testing_group)
        
        prov_scroll.setWidget(prov_content)
        prov_main_layout.addWidget(prov_scroll)
        
        self.providers_tab.setLayout(prov_main_layout)
        return self.providers_tab
