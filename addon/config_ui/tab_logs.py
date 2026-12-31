import os
import re
from collections import deque
from aqt.qt import *
from aqt.utils import askUser
from ..logger import logger, info, tooltip
from .widgets import NoWheelComboBox
from ..batch_manager import batch_manager

# Render cap: at most this many *matching* lines are turned into HTML per
# refresh (newest ones), keeping setHtml() cheap even on multi-MB logs.
LOG_RENDER_CAP = 4000


def _linkify_line(stripped: str) -> str:
    """Escape + hyperlink URLs / 13-digit Anki IDs for one log line."""
    escaped = stripped.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    # 1. Hyperlink URLs
    escaped = re.sub(
        r'(https?://[^\s<>"]+)',
        r'<a href="\1" style="color: #0d6efd; text-decoration: underline;">\1</a>',
        escaped,
    )

    # 2. Hyperlink 13-digit Anki IDs (but not inside the a-tags we just made)
    def _link_anki_ids(m):
        return re.sub(r'\b(\d{13})\b', r'<a href="browse:cid:\1" title="Open in Browser" style="color: #0d6efd; text-decoration: underline;">\1</a>', m.group(0))

    escaped = re.sub(r'(<a[^>]*>.*?</a>)|(.*?)(?=<a|$)', lambda m: m.group(1) or _link_anki_ids(m), escaped)
    return escaped


def _line_to_html(line: str) -> str:
    stripped = line.rstrip("\r\n")
    escaped = _linkify_line(stripped)

    color = None
    font_weight = "normal"
    if " - DEBUG - " in escaped:
        color = "#8a8a8a"  # gray
    elif " - WARNING - " in escaped:
        color = "#fd7e14"  # orange
        font_weight = "bold"
    elif " - ERROR - " in escaped or " - CRITICAL - " in escaped:
        color = "#d9534f"  # red
        font_weight = "bold"
    elif " - INFO - " in escaped:
        if "success" in escaped.lower():
            color = "#198754"  # green
            font_weight = "bold"
        elif "abort" in escaped.lower() or "stop" in escaped.lower() or "aborted" in escaped.lower():
            color = "#f0ad4e"  # orange-yellow
            font_weight = "bold"

    style = ""
    if color:
        style += f"color: {color};"
    if font_weight != "normal":
        style += f"font-weight: {font_weight};"

    if style:
        return f"<span style='{style}'>{escaped}</span>"
    return escaped


# Thresholds: selecting WARNING must still show ERROR/CRITICAL lines.
LEVEL_ORDER = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40, "CRITICAL": 50}
HEADER_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3} - "
    r"(DEBUG|INFO|WARNING|ERROR|CRITICAL) - "
)


def _line_matches(line: str, level_filter: str, source_filter: str, search_lower: str,
                  record_level: str = None) -> bool:
    low = line.lower()
    # Level is "and above"; parse the record's level field instead of matching
    # message text (which may legitimately contain " - ERROR - ").
    if level_filter != "ALL":
        wanted = LEVEL_ORDER.get(level_filter, 20)
        actual = LEVEL_ORDER.get(record_level or "", 0)
        # A line without a parsed header (continuation) inherits the record level.
        if not record_level:
            m = HEADER_RE.match(line)
            actual = LEVEL_ORDER.get(m.group(1) if m else "", 20)
        if actual < wanted:
            return False
    if source_filter == "Batch Processing":
        if not any(term in low for term in ("batch", "queue", "job_")):
            return False
    elif source_filter == "Pre-generation":
        if not re.search(r"pre[-_ ]?gen(eration)?", low):
            return False
    elif source_filter == "Model Testing":
        if "[model_test]" not in low:
            return False
    elif source_filter == "Lingering":
        if "ai-hints linger" not in low:
            return False
    elif source_filter == "Standard Addon":
        if "[model_test]" in low:
            return False
    if search_lower and search_lower not in low:
        return False
    return True


def process_log_file(path: str, level_filter: str, source_filter: str, search_filter: str,
                     max_lines: int = LOG_RENDER_CAP) -> dict:
    """Streams the log file and builds the render payload. Runs OFF the GUI thread.

    Only the newest `max_lines` matching lines are HTML-rendered (older matches
    collapse into a truncation notice), so huge rotating logs stay responsive.
    """
    search_lower = (search_filter or "").strip().lower()
    total = 0
    matched_total = 0
    kept = deque(maxlen=max(1, int(max_lines)))

    # Group physical lines into log records: a timestamped header starts a new
    # record, continuation lines (multi-line JSON / prompts / error bodies)
    # belong to it so filters and search see the whole entry.
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        current_level = None
        current_lines = []

        def _flush():
            nonlocal current_level, current_lines
            if not current_lines:
                return
            record = "\n".join(current_lines)
            if _line_matches(record, level_filter, source_filter, search_lower, current_level):
                nonlocal matched_total
                matched_total += 1
                kept.append(record + "\n")
            current_level = None
            current_lines = []

        for line in f:
            total += 1
            stripped = line.rstrip("\r\n")
            m = HEADER_RE.match(stripped)
            if m:
                _flush()
                current_level = m.group(1)
            elif not current_lines:
                current_level = ""  # stray/unstructured line: no level
            current_lines.append(stripped)
        _flush()

    truncated = matched_total > len(kept)
    lines = list(kept)

    if not lines:
        content_html = "<i>No entries matching the selected filters.</i>"
        content_plain = "No entries matching the selected filters."
    else:
        html_lines = [_line_to_html(l) for l in lines]
        if truncated:
            skipped = matched_total - len(lines)
            html_lines.insert(0, (
                f"<span style='color:#6c757d;'>&#9888; {skipped:,} older matching lines hidden "
                f"(render cap {max_lines:,}). Narrow with Level/Source/Search or raise "
                f"AI-Hints' log render cap.</span>"
            ))
        content_html = "<pre style='margin:0; font-family:monospace; white-space:pre;'>" + "<br/>".join(html_lines) + "</pre>"
        content_plain = "".join(lines)

    return {
        "total": total,
        "matched_total": matched_total,
        "truncated": truncated,
        "content_html": content_html,
        "content_plain": content_plain,
    }


class LogTabMixin:
    def _current_log_path(self):
        try:
            from ..logger import _log_path
            return _log_path()
        except Exception:
            return os.path.join(self.addon_dir, "ai_hints.log")

    def _create_log_tab(self):
        """Constructs the Tab 7: Logs UI"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # Level filter
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("Level:"))
        self.log_level_cb = NoWheelComboBox()
        self.log_level_cb.addItems(["ALL", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"])
        self.log_level_cb.setCurrentText("INFO")
        self.log_level_cb.currentIndexChanged.connect(self.load_log)
        filter_layout.addWidget(self.log_level_cb)
        
        filter_layout.addWidget(QLabel(" Source:"))
        self.log_source_cb = NoWheelComboBox()
        self.log_source_cb.addItems(["ALL", "Batch Processing", "Pre-generation", "Model Testing", "Lingering", "Standard Addon"])
        self.log_source_cb.currentIndexChanged.connect(self.load_log)
        filter_layout.addWidget(self.log_source_cb)
        
        filter_layout.addWidget(QLabel(" Search:"))
        self.log_search_edit = QLineEdit()
        self.log_search_edit.setPlaceholderText("Filter text...")
        self.log_search_edit.setClearButtonEnabled(True)
        self.log_search_edit.setMinimumWidth(180)
        
        # Debounced search timer
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self.load_log)
        self.log_search_edit.textChanged.connect(lambda: self._search_timer.start(300))
        
        filter_layout.addWidget(self.log_search_edit)

        self.match_count_label = QLabel("")
        self.match_count_label.setStyleSheet("color: #6c757d; font-size: 11px; font-weight: bold;")
        filter_layout.addWidget(self.match_count_label)
        
        filter_layout.addStretch()
        
        self.auto_clear_cb = QCheckBox("Clear on startup")
        self.auto_clear_cb.setToolTip("Automatically clear the log file every time Anki starts.")
        filter_layout.addWidget(self.auto_clear_cb)

        self.debug_logging_cb = QCheckBox("Debug logging")
        self.debug_logging_cb.setToolTip("Enable verbose DEBUG-level log entries (off by default). Useful for diagnosing issues such as the TTS addon interaction.")
        filter_layout.addWidget(self.debug_logging_cb)

        self.live_label = QLabel("● Live")
        self.live_label.setStyleSheet("color: green; font-weight: bold;")
        self.live_label.setVisible(False)
        filter_layout.addWidget(self.live_label)
        
        layout.addLayout(filter_layout)

        path_layout = QHBoxLayout()
        path_layout.addWidget(QLabel("Log file:"))
        self.log_path_edit = QLineEdit()
        self.log_path_edit.setReadOnly(True)
        self.log_path_edit.setCursorPosition(0)
        self.log_path_edit.setToolTip("Select and copy the canonical AI-Hints log file path.")
        path_layout.addWidget(self.log_path_edit, 1)

        copy_path_btn = QPushButton("Copy Path")
        copy_path_btn.clicked.connect(self.copy_log_path)
        path_layout.addWidget(copy_path_btn)

        open_folder_btn = QPushButton("Open Log Folder")
        open_folder_btn.clicked.connect(self.open_log_folder)
        path_layout.addWidget(open_folder_btn)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setToolTip("Manually refresh the log view")
        refresh_btn.clicked.connect(self.load_log)
        path_layout.addWidget(refresh_btn)

        copy_btn = QPushButton("Copy")
        copy_btn.clicked.connect(lambda: (
            QApplication.clipboard().setText(self.log_view.toPlainText()),
            tooltip("Log copied to clipboard")
        ))
        path_layout.addWidget(copy_btn)

        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(self.clear_log)
        path_layout.addWidget(clear_btn)
        layout.addLayout(path_layout)
        
        self.log_view = QTextBrowser()
        self.log_view.setReadOnly(True)
        self.log_view.setOpenExternalLinks(False)
        self.log_view.setOpenLinks(False)
        self.log_view.anchorClicked.connect(self._on_log_anchor_clicked)
        self.log_view.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.log_view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.log_view.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | 
            Qt.TextInteractionFlag.TextSelectableByKeyboard |
            Qt.TextInteractionFlag.LinksAccessibleByMouse |
            Qt.TextInteractionFlag.LinksAccessibleByKeyboard
        )
        self.log_view.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        layout.addWidget(self.log_view)
        
        # NOTE: Do NOT call self.load_log() here. It is called by on_tab_changed()
        # when the user switches to this tab. Calling it during construction
        # blocks the main thread before the dialog is shown, freezing Anki.
        return tab

    def emergency_stop(self):
        from .main_dialog import _confirm_modeless
        def _proceed():
                batch_manager.stop_all()
                self.load_log()
        _confirm_modeless(self, "AI-Hints", "Are you sure you want to stop all active generations? This will clear the current queue.", _proceed)
    def load_log(self):
        log_file = self._current_log_path()
        self.log_path_edit.setText(os.path.abspath(log_file))
        if not os.path.exists(log_file):
            self._log_fingerprint = None
            self.log_view.setPlainText("No log file found yet. Errors will appear here after using the add-on.")
            return

        level_filter = self.log_level_cb.currentText()
        source_filter = self.log_source_cb.currentText()
        search_filter = self.log_search_edit.text().strip()

        # Cheap change-detection: the live timer fires every second, so skip
        # all work (even spawning a thread) until the file or filters change.
        fingerprint = None
        try:
            st = os.stat(log_file)
            fingerprint = (st.st_mtime_ns, st.st_size, level_filter, source_filter, search_filter.lower())
        except OSError:
            pass
        if fingerprint is not None and fingerprint == getattr(self, "_log_fingerprint", None):
            return

        self._log_gen = getattr(self, "_log_gen", 0) + 1
        gen = self._log_gen
        self._pending_log_fingerprint = fingerprint

        def _worker():
            # Heavy part (streaming read, filtering, HTML build) runs off the
            # GUI thread with bounded memory (streamed + render-capped).
            return process_log_file(log_file, level_filter, source_filter, search_filter)

        def _apply(fut_or_result):
            if gen != getattr(self, "_log_gen", 0):
                return  # stale result; filters or file changed meanwhile
            try:
                from aqt.qt import sip as _sip
                if _sip.isdeleted(self) or _sip.isdeleted(self.log_view):
                    return
            except Exception:
                pass
            try:
                # Anki's taskman hands the callback a concurrent.futures.Future;
                # older paths / headless fallback deliver the raw value.
                result = fut_or_result.result() if hasattr(fut_or_result, "result") else fut_or_result
            except Exception as e:
                try:
                    if not self.log_view.textCursor().hasSelection():
                        self.log_view.setPlainText(f"Error reading log: {e}")
                except RuntimeError:
                    pass
                return
            try:
                self._apply_log_result(result, search_filter)
            except RuntimeError:
                pass
            except Exception as e:
                try:
                    if not self.log_view.textCursor().hasSelection():
                        self.log_view.setPlainText(f"Error rendering log: {e}")
                except RuntimeError:
                    pass

        try:
            from aqt import mw
            mw.taskman.run_in_background(_worker, on_done=_apply)
        except Exception:
            # Headless/test fallback: no taskman available.
            _apply(_worker())

    def _apply_log_result(self, result, search_filter: str):
        label_parts = []
        if result["total"]:
            label_parts.append(f"{result['matched_total']:,} / {result['total']:,} lines match")
        if result["truncated"]:
            label_parts.append(f"showing newest {LOG_RENDER_CAP:,} (memory-safe cap)")
        self.match_count_label.setText("  ·  ".join(label_parts))

        content_plain = result["content_plain"]
        pattern_changed = getattr(self, "_last_highlight_pattern", None) != search_filter
        if self.log_view.toPlainText() == content_plain:
            if pattern_changed:
                self._apply_search_highlighting(search_filter)
                self._last_highlight_pattern = search_filter
            self._log_fingerprint = getattr(self, "_pending_log_fingerprint", None)
            return

        # 🚦 Selection Safety: If user is currently selecting text, DO NOT update
        # as it will clear their selection and make copying impossible.
        if self.log_view.textCursor().hasSelection():
            return

        vbar = self.log_view.verticalScrollBar()
        prev_value = vbar.value()
        had_content = bool(self.log_view.toPlainText())
        # Stick to the bottom on first render or when already at the end; only
        # preserve a user's explicit upward scroll once content exists.
        stick_to_bottom = (not had_content) or (prev_value >= vbar.maximum() - 10)

        self.log_view.setHtml(result["content_html"])

        if stick_to_bottom:
            self._scroll_log_to_end()
        else:
            self._restore_log_scroll(vbar, prev_value)

        # 🖍️ Apply Search Highlighting
        self._apply_search_highlighting(search_filter)
        self._last_highlight_pattern = search_filter
        self._log_fingerprint = getattr(self, "_pending_log_fingerprint", None)

    def _scroll_log_to_end(self):
        """Scroll to the end now and once Qt has finished re-laying-out HTML."""
        self._scroll_log_to_end_now()
        try:
            QTimer.singleShot(0, self._scroll_log_to_end_now)
        except Exception:
            pass

    def _scroll_log_to_end_now(self):
        try:
            view = self.log_view
            vbar = view.verticalScrollBar()
            move_cursor = getattr(view, "moveCursor", None)
            if callable(move_cursor):
                move_cursor(QTextCursor.MoveOperation.End)
            ensure_visible = getattr(view, "ensureCursorVisible", None)
            if callable(ensure_visible):
                ensure_visible()
            vbar.setValue(vbar.maximum())
        except Exception:
            pass

    def _restore_log_scroll(self, vbar, value):
        try:
            vbar.setValue(value)
        except Exception:
            return
        try:
            def _set(_vb=vbar, _val=value):
                try:
                    _vb.setValue(_val)
                except Exception:
                    pass  # scrollbar deleted with the dialog

            QTimer.singleShot(0, _set)
        except Exception:
            pass

    def _apply_search_highlighting(self, pattern: str):
        """Highlights all occurrences of the search pattern in the log view."""
        extra_selections = []
        
        if not pattern or len(pattern) < 2:
            self.log_view.setExtraSelections(extra_selections)
            return

        # Case-insensitive search to match the case-insensitive filter logic.
        flags = QTextDocument.FindFlag.FindCaseInsensitive
        cursor = self.log_view.document().find(pattern, 0, flags)
        
        # Color palette for highlighting (Warm Yellow)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("#fff3cd"))
        fmt.setForeground(QColor("#856404"))
        fmt.setFontWeight(QFont.Weight.Bold)

        # Loop through all matches
        count = 0
        hit_limit = False
        while not cursor.isNull():
            if count >= 2000:
                hit_limit = True
                break # Higher safety limit for log files
            count += 1
            
            selection = QTextEdit.ExtraSelection()
            selection.format = fmt
            selection.cursor = cursor
            extra_selections.append(selection)
            
            cursor = self.log_view.document().find(pattern, cursor, flags)

        self.log_view.setExtraSelections(extra_selections)
        
        # Append to the existing line-count label instead of destroying it.
        if pattern:
            limit_hit = " (limit hit)" if hit_limit else ""
            existing = self.match_count_label.text()
            suffix = f"{count} highlighted{limit_hit}"
            self.match_count_label.setText(f"{existing}  ·  {suffix}" if existing else suffix)

    def clear_log(self):
        log_file = self._current_log_path()
        try:
            open(log_file, "w", encoding="utf-8").close()
            self.log_view.setPlainText("Log cleared.")
            logger.info("Log cleared by user.")
        except Exception as e:
            info(f"Could not clear log: {e}")

    def copy_log_path(self):
        path = os.path.abspath(self._current_log_path())
        self.log_path_edit.setText(path)
        QApplication.clipboard().setText(path)
        tooltip("Log file path copied to clipboard")

    def open_log_folder(self):
        folder = os.path.dirname(os.path.abspath(self._current_log_path()))
        if not os.path.isdir(folder):
            info(f"Log folder does not exist yet: {folder}")
            tooltip("Log folder does not exist yet.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _on_log_anchor_clicked(self, qurl):
        """Intercepts clicks on anchor tags to either open Anki Browser or an external URL."""
        url = qurl.toString().strip()
        if url.startswith("browse:"):
             query = url.split(":", 1)[1] 
             from aqt import dialogs, mw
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
        else:
             QDesktopServices.openUrl(qurl)
