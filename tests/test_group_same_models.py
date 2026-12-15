"""Order-helper tests: clustering identical model names in the Advanced Global Fallback dialog."""
import os
import sys
import types
import unittest
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.dont_write_bytecode = True
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

os.environ.setdefault(
    "AIHINTS_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".aihints_data"),
)

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

aqt_mod = types.ModuleType("aqt")
aqt_mod.mw = MagicMock()
qt_mod = types.ModuleType("aqt.qt")
utils_mod = types.ModuleType("aqt.utils")
utils_mod.tooltip = lambda *args, **kwargs: None
for mod in (QtCore, QtGui, QtWidgets):
    for name in dir(mod):
        if not name.startswith("_"):
            setattr(qt_mod, name, getattr(mod, name))
saved_runtime_modules = {
    k: sys.modules.get(k)
    for k in list(sys.modules)
    if k == "aqt" or k.startswith("aqt.") or k == "addon" or k.startswith("addon.")
}
sys.modules["aqt"] = aqt_mod
sys.modules["aqt.qt"] = qt_mod
sys.modules["aqt.utils"] = utils_mod

pkg = types.ModuleType("addon")
pkg.__path__ = [os.path.join(PROJECT_ROOT, "addon")]
pkg.__package__ = "addon"
saved = {k: sys.modules.get(k) for k in list(sys.modules) if k == "addon" or k.startswith("addon.")}
for k in ("addon.config_ui.tab_providers", "addon.config_ui.widgets", "addon.config_ui"):
    sys.modules.pop(k, None)
sys.modules["addon"] = pkg

from addon.config_ui.tab_providers import (  # noqa: E402
    FallbackOrderDialog,
    GlobalFallbackOrderDialog,
    ProvidersTabMixin,
    cluster_pairs_by_model,
    normalized_model_key,
    prune_orphan_pairs,
    provider_enabled_pairs,
    sort_pairs_by,
)
from addon.config_ui.widgets import ProviderRowWidget  # noqa: E402

_TP_MOD = sys.modules.get("addon.config_ui.tab_providers")

for k in list(sys.modules):
    if k == "addon" or k.startswith("addon.") or k == "aqt" or k.startswith("aqt."):
        del sys.modules[k]
for k, v in saved_runtime_modules.items():
    if v is not None:
        sys.modules[k] = v


class ClusterPairsByModelTests(unittest.TestCase):
    def test_groups_identical_models_by_first_seen_order(self):
        pairs = [("openai", "gpt-4o"), ("gemini", "gemini-flash"), ("openrouter", "gpt-4o")]
        self.assertEqual(
            cluster_pairs_by_model(pairs),
            [("openai", "gpt-4o"), ("openrouter", "gpt-4o"), ("gemini", "gemini-flash")],
        )

    def test_within_group_provider_order_preserved(self):
        pairs = [("c", "m"), ("a", "m"), ("b", "m")]
        self.assertEqual(cluster_pairs_by_model(pairs), pairs)

    def test_no_duplicates_unchanged(self):
        pairs = [("a", "m1"), ("b", "m2"), ("c", "m3")]
        self.assertEqual(cluster_pairs_by_model(pairs), pairs)

    def test_empty(self):
        self.assertEqual(cluster_pairs_by_model([]), [])

    def test_matching_ignores_case(self):
        pairs = [("a", "DeepSeek-V3"), ("b", "deepseek-v3"), ("c", "Other")]
        self.assertEqual(
            cluster_pairs_by_model(pairs),
            [("a", "DeepSeek-V3"), ("b", "deepseek-v3"), ("c", "Other")],
        )

    def test_vendor_prefix_matches_native_name(self):
        pairs = [("openai", "gpt-4o"), ("gemini", "gemini-flash"), ("openrouter", "openai/gpt-4o")]
        self.assertEqual(
            cluster_pairs_by_model(pairs),
            [("openai", "gpt-4o"), ("openrouter", "openai/gpt-4o"), ("gemini", "gemini-flash")],
        )

    def test_free_suffix_matches_base_model(self):
        pairs = [
            ("openrouter", "meta-llama/llama-3.1-8b-instruct:free"),
            ("groq", "other"),
            ("openrouter", "meta-llama/llama-3.1-8b-instruct"),
        ]
        self.assertEqual(
            cluster_pairs_by_model(pairs),
            [
                ("openrouter", "meta-llama/llama-3.1-8b-instruct:free"),
                ("openrouter", "meta-llama/llama-3.1-8b-instruct"),
                ("groq", "other"),
            ],
        )

    def test_similar_but_different_models_stay_separate(self):
        pairs = [("a", "gpt-4o"), ("b", "gpt-4o-mini"), ("c", "openai/gpt-4o")]
        self.assertEqual(cluster_pairs_by_model(pairs), [("a", "gpt-4o"), ("c", "openai/gpt-4o"), ("b", "gpt-4o-mini")])

    def test_ollama_style_tags_preserved(self):
        pairs = [("ollama", "llama3.1:8b"), ("other", "llama3.1:70b")]
        self.assertEqual(cluster_pairs_by_model(pairs), pairs)

    def test_duplicate_pairs_stay_stable(self):
        pairs = [("a", "m"), ("b", "n"), ("a", "m")]
        self.assertEqual(cluster_pairs_by_model(pairs), [("a", "m"), ("a", "m"), ("b", "n")])

    def test_normalized_model_key(self):
        self.assertEqual(normalized_model_key("openai/gpt-4o"), "gpt4o")
        self.assertEqual(normalized_model_key("meta-llama/llama-3.1-8b-instruct:free"), "llama318binstruct")
        self.assertEqual(normalized_model_key("  DeepSeek-V3 "), "deepseekv3")
        self.assertEqual(normalized_model_key("llama3.1:8b"), "llama318b")

    def test_separator_variants_cluster(self):
        pairs = [("a", "claude-haiku-4.5"), ("b", "zzz"), ("c", "claude-haiku-4-5")]
        self.assertEqual(
            cluster_pairs_by_model(pairs),
            [("a", "claude-haiku-4.5"), ("c", "claude-haiku-4-5"), ("b", "zzz")],
        )

    def test_missing_dash_clusters(self):
        pairs = [("a", "qwen3-32b"), ("b", "qwen-3-32b")]
        self.assertEqual(cluster_pairs_by_model(pairs), pairs)

    def test_at_separator_clusters(self):
        pairs = [("a", "claude-3-haiku@20240307"), ("b", "claude-3-haiku-20240307")]
        self.assertEqual(cluster_pairs_by_model(pairs), pairs)


class SortPairsByTests(unittest.TestCase):
    def test_sort_by_provider(self):
        pairs = [("openrouter", "z"), ("gemini", "b"), ("anthropic", "a")]
        self.assertEqual(
            sort_pairs_by(pairs, "provider"),
            [("anthropic", "a"), ("gemini", "b"), ("openrouter", "z")],
        )

    def test_sort_by_model(self):
        pairs = [("openai", "gpt-4o"), ("gemini", "abc"), ("openrouter", "gpt-4o")]
        self.assertEqual(
            sort_pairs_by(pairs, "model"),
            [("gemini", "abc"), ("openai", "gpt-4o"), ("openrouter", "gpt-4o")],
        )

    def test_sort_by_model_uses_normalized_key(self):
        pairs = [("openrouter", "openai/gpt-4o"), ("gemini", "aaa"), ("openai", "gpt-4o")]
        self.assertEqual(
            sort_pairs_by(pairs, "model"),
            [("gemini", "aaa"), ("openai", "gpt-4o"), ("openrouter", "openai/gpt-4o")],
        )

    def test_sort_is_case_insensitive(self):
        pairs = [("b", "Zebra"), ("a", "apple")]
        self.assertEqual(sort_pairs_by(pairs, "model"), [("a", "apple"), ("b", "Zebra")])

    def test_sort_empty(self):
        self.assertEqual(sort_pairs_by([], "provider"), [])


class PruneOrphanPairsTests(unittest.TestCase):
    def test_keeps_known_providers(self):
        pairs = [["openai", "gpt-4o"], ["aihubmix", "x"], ["bad"], ["solo"]]
        current, orphaned = prune_orphan_pairs(pairs, {"openai", "gemini"})
        self.assertEqual(current, [("openai", "gpt-4o")])
        self.assertEqual(orphaned, 1)

    def test_empty_and_none(self):
        self.assertEqual(prune_orphan_pairs([], {"a"}), ([], 0))
        self.assertEqual(prune_orphan_pairs(None, {"a"}), ([], 0))

    def test_provider_enabled_pairs_includes_active_and_fallback_models(self):
        owner = QtWidgets.QWidget()
        owner.config = {"models": {"openai": "gpt-4o", "custom": "custom-primary"}}
        owner.model_fallbacks_data = {
            "openai": ["gpt-4o", "gpt-4o-mini"],
            "custom": ["custom-primary", "custom-secondary"],
        }
        owner.disabled_fallback_models_data = {
            "openai": ["gpt-4o-mini"],
            "custom": ["custom-secondary"],
        }
        owner.custom_providers_data = {}
        self.assertEqual(
            set(provider_enabled_pairs(owner)),
            {("openai", "gpt-4o"), ("custom", "custom-primary")},
        )


class GlobalDialogTableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        # Module import strips the aqt/addon fakes from sys.modules
        # (combined-run hygiene, see the teardown at the end of the module
        # header). Dialog actions that reach logger.tooltip() need the aqt
        # fakes back, since that does `from aqt.utils import tooltip` at call
        # time — and lazy `from ..ai_client import ...` needs a fake parent
        # `addon` package, otherwise the real addon/__init__.py executes and
        # takes the production init path (its `from aqt import mw` sees the
        # truthy MagicMock and imports the whole reviewer stack).
        cls._saved_mods = {
            k: sys.modules.get(k)
            for k in list(sys.modules)
            if k == "addon" or k.startswith("addon.") or k == "aqt" or k.startswith("aqt.")
        }
        addon_pkg = types.ModuleType("addon")
        addon_pkg.__path__ = [os.path.join(PROJECT_ROOT, "addon")]
        addon_pkg.__package__ = "addon"
        sys.modules["addon"] = addon_pkg
        sys.modules["aqt"] = aqt_mod
        sys.modules["aqt.qt"] = qt_mod
        sys.modules["aqt.utils"] = utils_mod

    @classmethod
    def tearDownClass(cls):
        for k in list(sys.modules):
            if k == "addon" or k.startswith("addon.") or k == "aqt" or k.startswith("aqt."):
                del sys.modules[k]
        for k, v in cls._saved_mods.items():
            if v is not None:
                sys.modules[k] = v

    def _make_dialog(self, rows, disabled=()):
        parent = QtWidgets.QWidget()
        parent.config = {}
        parent.custom_providers_data = {}
        parent.disabled_global_model_priority_data = [list(d) for d in disabled]
        return GlobalFallbackOrderDialog(parent, rows)

    def _pump_until(self, cond, timeout=20.0):
        # Large restores run in QTimer.singleShot chunks behind a progress
        # dialog; drain the event loop until the condition holds.
        import time as _time
        app = QtWidgets.QApplication.instance()
        deadline = _time.monotonic() + timeout
        while _time.monotonic() < deadline and not cond():
            app.processEvents()
            _time.sleep(0.002)
        return cond()

    def _order(self, dlg):
        return [dlg._row_pair(dlg.enabled_table, r) for r in range(dlg.enabled_table.rowCount())]

    def _disabled_order(self, dlg):
        return [dlg._row_pair(dlg.disabled_table, r) for r in range(dlg.disabled_table.rowCount())]

    def test_table_columns_and_rows(self):
        from PyQt6 import QtWidgets as _qw

        dlg = self._make_dialog([("openai", "gpt-4o"), ("gemini", "alpha")])
        splitters = dlg.findChildren(_qw.QSplitter)
        self.assertTrue(splitters, "lists must sit in a resizable splitter")
        for table in (dlg.enabled_table, dlg.disabled_table):
            for c in range(table.columnCount()):
                self.assertEqual(
                    table.horizontalHeader().sectionResizeMode(c),
                    _qw.QHeaderView.ResizeMode.Interactive,
                )
        self.assertEqual(dlg.enabled_table.columnCount(), 10)
        self.assertEqual(dlg.enabled_table.rowCount(), 2)
        self.assertEqual(dlg.disabled_table.rowCount(), 0)
        self.assertEqual(dlg.enabled_table.item(0, 0).text(), "Openai")
        self.assertEqual(dlg.enabled_table.item(0, 1).text(), "gpt-4o")
        self.assertEqual(dlg.get_ordered_list(), [("openai", "gpt-4o"), ("gemini", "alpha")])
        self.assertEqual(dlg.get_disabled_list(), [])

    def test_populate_splits_disabled(self):
        dlg = self._make_dialog([("a", "m1"), ("b", "m2"), ("c", "m3")], disabled=[("b", "m2")])
        self.assertEqual(self._order(dlg), [("a", "m1"), ("c", "m3")])
        self.assertEqual(self._disabled_order(dlg), [("b", "m2")])
        self.assertEqual(dlg.get_disabled_list(), [("b", "m2")])

    def test_active_list_follows_selection(self):
        dlg = self._make_dialog([("a", "m1"), ("b", "m2"), ("c", "m3")], disabled=[("c", "m3")])
        self.assertIs(dlg._focused_table(), dlg.enabled_table)
        dlg.disabled_table.setCurrentCell(0, 0)
        self.assertIs(dlg._focused_table(), dlg.disabled_table)
        self.assertIn("#1687c7", dlg.disabled_wrap.styleSheet())
        self.assertNotIn("#1687c7", dlg.enabled_wrap.styleSheet())
        dlg.enabled_table.item(0, 0).setSelected(True)
        self.assertIs(dlg._focused_table(), dlg.enabled_table)
        self.assertFalse(dlg.disabled_table.selectedItems())

    def test_uncheck_moves_to_disabled(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_dialog([("a", "m1"), ("b", "m2")])
        dlg.enabled_table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(self._order(dlg), [("b", "m2")])
        self.assertEqual(self._disabled_order(dlg), [("a", "m1")])
        self.assertEqual(dlg.get_disabled_list(), [("a", "m1")])

    def test_unpopulated_rows_are_tolerated(self):
        """Rows created by setRowCount() have no items yet.

        Qt can deliver a synchronous Show/Resize to the viewport in that
        window, which runs ``_ensure_visible_widgets`` through the event
        filter. On Anki 26.08 / Qt 6.11 this crashed with
        ``TypeError: 'NoneType' object is not subscriptable`` in ``_row_pair``.
        """
        dlg = self._make_dialog([("openai", "gpt-4o")])
        for table in (dlg.enabled_table, dlg.disabled_table):
            table.setRowCount(table.rowCount() + 3)  # empty rows, no items

        # Event-filter path and the harvest/read helpers must all no-op.
        dlg._ensure_visible_widgets()
        dlg._harvest_widgets()
        self.assertEqual(dlg._all_pairs(), {("openai", "gpt-4o")})
        self.assertEqual(dlg.get_ordered_list(), [("openai", "gpt-4o")])
        self.assertEqual(dlg.get_disabled_list(), [])
        self.assertIsNone(dlg._row_pair_opt(dlg.enabled_table, dlg.enabled_table.rowCount() - 1))

    def test_check_in_disabled_moves_to_enabled(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_dialog([("a", "m1"), ("b", "m2")], disabled=[("a", "m1")])
        dlg.disabled_table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(self._disabled_order(dlg), [])
        self.assertEqual(self._order(dlg), [("b", "m2"), ("a", "m1")])
        self.assertEqual(dlg.get_ordered_list(), [("b", "m2"), ("a", "m1")])

    def _make_dialog_with_values(self, rows, timeouts=None, per_timeouts=None):
        parent = QtWidgets.QWidget()
        parent.config = {}
        parent.custom_providers_data = {}
        parent.disabled_global_model_priority_data = []
        parent.global_model_timeouts_data = timeouts or {}
        parent.model_timeouts_data = per_timeouts or {}
        return GlobalFallbackOrderDialog(parent, rows)

    def test_timeout_seeded_from_per_provider(self):
        dlg = self._make_dialog_with_values(
            [("openai", "gpt-4o")],
            per_timeouts={"openai": {"gpt-4o": 45}},
        )
        self.assertEqual(dlg.get_global_model_timeouts()["openai"]["gpt-4o"], 45)

    def test_saved_global_timeout_wins_over_per_provider(self):
        dlg = self._make_dialog_with_values(
            [("openai", "gpt-4o")],
            timeouts={"openai": {"gpt-4o": 12}},
            per_timeouts={"openai": {"gpt-4o": 45}},
        )
        self.assertEqual(dlg.get_global_model_timeouts()["openai"]["gpt-4o"], 12)

    def test_edited_widgets_saved(self):
        dlg = self._make_dialog([("openai", "gpt-4o")])
        dlg._ensure_visible_widgets()
        spin = dlg.enabled_table.cellWidget(0, 2)
        self.assertIsNotNone(spin)
        spin.setValue(90)
        self.assertEqual(dlg.get_global_model_timeouts()["openai"]["gpt-4o"], 90)

    def test_header_click_sorts_provider_asc_then_desc(self):
        rows = [("openrouter", "z"), ("gemini", "b"), ("anthropic", "a")]
        dlg = self._make_dialog(rows)
        dlg._on_header_clicked(0, dlg.enabled_table)
        self.assertEqual(self._order(dlg), [("anthropic", "a"), ("gemini", "b"), ("openrouter", "z")])
        dlg._on_header_clicked(0, dlg.enabled_table)
        self.assertEqual(self._order(dlg), [("openrouter", "z"), ("gemini", "b"), ("anthropic", "a")])
        self.assertEqual(dlg.get_ordered_list(), self._order(dlg))

    def test_header_click_sorts_model_normalized(self):
        rows = [("openrouter", "openai/gpt-4o"), ("gemini", "aaa"), ("openai", "gpt-4o")]
        dlg = self._make_dialog(rows)
        dlg._on_header_clicked(1, dlg.enabled_table)
        self.assertEqual(self._order(dlg), [("gemini", "aaa"), ("openai", "gpt-4o"), ("openrouter", "openai/gpt-4o")])

    def test_header_sort_keeps_lists_separate(self):
        dlg = self._make_dialog(
            [("openrouter", "z"), ("gemini", "b"), ("anthropic", "a")], disabled=[("anthropic", "a")]
        )
        dlg._on_header_clicked(0, dlg.enabled_table)
        self.assertEqual(self._order(dlg), [("gemini", "b"), ("openrouter", "z")])
        self.assertEqual(self._disabled_order(dlg), [("anthropic", "a")])

    def test_group_keeps_lists_separate(self):
        dlg = self._make_dialog(
            [("openai", "gpt-4o"), ("gemini", "x"), ("openrouter", "openai/gpt-4o"), ("z", "gpt-4o")],
            disabled=[("z", "gpt-4o")],
        )
        dlg.group_same_models()
        self.assertEqual(
            self._order(dlg),
            [("openai", "gpt-4o"), ("openrouter", "openai/gpt-4o"), ("gemini", "x")],
        )
        self.assertEqual(self._disabled_order(dlg), [("z", "gpt-4o")])

    def test_remove_missing_deletes_from_both_lists(self):
        missing = _TP_MOD.GLOBAL_MISSING_FROM_FETCH
        pairs = [
            ("a", "keep-enabled"), ("a", "victim-enabled"),
            ("c", "victim-disabled"), ("c", "keep-disabled"),
        ]
        dlg = self._make_dialog(
            pairs,
            disabled=[("c", "victim-disabled"), ("c", "keep-disabled")],
        )
        missing["a"] = {"victim-enabled"}
        missing["c"] = {"victim-disabled"}
        try:
            dlg.remove_models("missing")
            self.assertEqual(self._order(dlg), [("a", "keep-enabled")])
            self.assertEqual(self._disabled_order(dlg), [("c", "keep-disabled")])
        finally:
            missing.pop("a", None)
            missing.pop("c", None)

    def test_move_and_remove_rows(self):
        dlg = self._make_dialog([("a", "m1"), ("b", "m2"), ("c", "m3")])
        dlg.enabled_table.item(2, 0).setSelected(True)
        dlg.enabled_table.setCurrentCell(2, 0)
        dlg.move_item(-1)
        self.assertEqual(self._order(dlg), [("a", "m1"), ("c", "m3"), ("b", "m2")])
        dlg.remove_models("selected")
        self.assertEqual(self._order(dlg), [("a", "m1"), ("b", "m2")])

    def test_move_multiple_global_rows_keeps_all_columns_aligned(self):
        dlg = self._make_dialog([
            ("a", "m1"),
            ("b", "m2"),
            ("c", "m3"),
            ("d", "m4"),
        ])
        selection_model = dlg.enabled_table.selectionModel()
        selection_model.clearSelection()
        for row in (1, 2):
            selection_model.select(
                dlg.enabled_table.model().index(row, 0),
                QtCore.QItemSelectionModel.SelectionFlag.Select
                | QtCore.QItemSelectionModel.SelectionFlag.Rows,
            )
        dlg.move_item(-1)

        self.assertEqual(self._order(dlg), [
            ("b", "m2"),
            ("c", "m3"),
            ("a", "m1"),
            ("d", "m4"),
        ])
        for row, pair in enumerate(self._order(dlg)):
            self.assertEqual(
                tuple(dlg.enabled_table.item(row, column).data(Qt.ItemDataRole.UserRole)
                      for column in (0, 1, 3)),
                (pair, pair, pair),
            )
        self.assertEqual(
            sorted(index.row() for index in dlg.enabled_table.selectionModel().selectedRows()),
            [0, 1],
        )

    def test_move_multiple_global_rows_to_top_and_bottom(self):
        dlg = self._make_dialog([
            ("a", "m1"),
            ("b", "m2"),
            ("c", "m3"),
            ("d", "m4"),
        ])
        selection_model = dlg.enabled_table.selectionModel()
        selection_model.select(
            dlg.enabled_table.model().index(1, 0),
            QtCore.QItemSelectionModel.SelectionFlag.Select
            | QtCore.QItemSelectionModel.SelectionFlag.Rows,
        )
        selection_model.select(
            dlg.enabled_table.model().index(2, 0),
            QtCore.QItemSelectionModel.SelectionFlag.Select
            | QtCore.QItemSelectionModel.SelectionFlag.Rows,
        )

        dlg.move_item_to_edge(dlg.enabled_table)
        self.assertEqual(self._order(dlg), [
            ("b", "m2"), ("c", "m3"), ("a", "m1"), ("d", "m4"),
        ])
        self.assertEqual(
            sorted(index.row() for index in dlg.enabled_table.selectionModel().selectedRows()),
            [0, 1],
        )

        dlg.move_item_to_edge(dlg.enabled_table, to_bottom=True)
        self.assertEqual(self._order(dlg), [
            ("a", "m1"), ("d", "m4"), ("b", "m2"), ("c", "m3"),
        ])
        self.assertEqual(
            sorted(index.row() for index in dlg.enabled_table.selectionModel().selectedRows()),
            [2, 3],
        )

    def test_drag_reorder_keeps_selected_group_together(self):
        dlg = self._make_dialog([
            ("a", "m1"),
            ("b", "m2"),
            ("c", "m3"),
            ("d", "m4"),
        ])
        selection_model = dlg.enabled_table.selectionModel()
        for row in (0, 1):
            selection_model.select(
                dlg.enabled_table.model().index(row, 0),
                QtCore.QItemSelectionModel.SelectionFlag.Select
                | QtCore.QItemSelectionModel.SelectionFlag.Rows,
            )

        dlg._reorder_dragged_rows(
            dlg.enabled_table,
            [("c", "m3"), ("d", "m4"), ("a", "m1"), ("b", "m2")],
            [("a", "m1"), ("b", "m2")],
        )

        self.assertEqual(self._order(dlg), [
            ("c", "m3"), ("d", "m4"), ("a", "m1"), ("b", "m2"),
        ])
        self.assertEqual(
            sorted(index.row() for index in dlg.enabled_table.selectionModel().selectedRows()),
            [2, 3],
        )

    def test_ok_roundtrip_keeps_disabled(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_dialog([("a", "m1"), ("b", "m2")])
        dlg.enabled_table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        saved_priority = dlg.get_ordered_list() + dlg.get_disabled_list()
        saved_disabled = [list(d) for d in dlg.get_disabled_list()]
        dlg2 = self._make_dialog(saved_priority, disabled=saved_disabled)
        self.assertEqual(self._order(dlg2), [("b", "m2")])
        self.assertEqual(self._disabled_order(dlg2), [("a", "m1")])

    def test_ok_button_keeps_disabled(self):
        from PyQt6.QtCore import Qt
        from unittest.mock import patch

        owner = QtWidgets.QWidget()
        owner.config = {}
        owner.global_model_priority_data = [["openai", "m1"], ["gemini", "m2"]]
        owner.models_layout = None  # headless: built-in names used as fallback
        real_dlg = GlobalFallbackOrderDialog(owner, [("openai", "m1"), ("gemini", "m2")])
        real_dlg.enabled_table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        class Signal:
            def connect(self, callback):
                self.callback = callback

        class FakeDialog:
            def __init__(self):
                self.accepted = Signal()
                self.finished = Signal()

            def setWindowModality(self, *args):
                pass

            def show(self):
                self.accepted.callback()

            def raise_(self):
                pass

            def activateWindow(self):
                pass

            get_ordered_list = real_dlg.get_ordered_list
            get_disabled_list = real_dlg.get_disabled_list
            get_global_model_timeouts = real_dlg.get_global_model_timeouts

        fake = FakeDialog()
        with patch.object(_TP_MOD, "GlobalFallbackOrderDialog", return_value=fake), \
             patch.object(_TP_MOD, "tooltip"):
            ProvidersTabMixin.on_advanced_fallback_clicked(owner)
        self.assertIn(("openai", "m1"), [tuple(d) for d in owner.global_model_priority_data])
        self.assertIn(("openai", "m1"), [tuple(d) for d in owner.disabled_global_model_priority_data])

    def test_disabled_tab_uses_saved_disabled_global_priority(self):
        """Saved disabled rows live outside global_model_priority on disk."""
        from unittest.mock import patch
        owner = QtWidgets.QWidget()
        owner.config = {}
        owner.models_layout = None
        owner.global_model_priority_data = [["openai", "m1"]]
        owner.disabled_global_model_priority_data = [["openai", "m-disabled"]]

        with patch.object(_TP_MOD, "GlobalFallbackOrderDialog", return_value=MagicMock()) as ctor, \
             patch.object(_TP_MOD, "tooltip"):
            ProvidersTabMixin.on_advanced_fallback_clicked(owner)

        current_list = ctor.call_args[0][1]
        self.assertIn(("openai", "m1"), current_list)
        self.assertIn(("openai", "m-disabled"), current_list)

    def test_ok_button_keeps_manual_reorder(self):
        """Manual drag/sort order must survive OK (not be re-sorted by sync)."""
        owner = QtWidgets.QWidget()
        owner.config = {}
        owner.global_model_priority_data = [["openai", "m1"], ["openai", "m2"], ["gemini", "g3"]]
        owner.disabled_global_model_priority_data = []
        owner.models_layout = None  # headless: built-in names used as fallback
        real_dlg = GlobalFallbackOrderDialog(
            owner, [("openai", "m1"), ("openai", "m2"), ("gemini", "g3")]
        )
        real_dlg.enabled_table.setCurrentCell(2, 0)
        real_dlg.move_item_in(real_dlg.enabled_table, -1)
        expected = [list(p) for p in real_dlg.get_ordered_list()]

        from unittest.mock import patch
        class Signal:
            def connect(self, callback):
                self.callback = callback

        class FakeDialog:
            def __init__(self):
                self.accepted = Signal()
                self.finished = Signal()

            def setWindowModality(self, *args):
                pass

            def show(self):
                self.accepted.callback()

            def raise_(self):
                pass

            def activateWindow(self):
                pass

            get_ordered_list = real_dlg.get_ordered_list
            get_disabled_list = real_dlg.get_disabled_list
            get_global_model_timeouts = real_dlg.get_global_model_timeouts
            apply_provider_state = real_dlg.apply_provider_state

        fake = FakeDialog()
        with patch.object(_TP_MOD, "GlobalFallbackOrderDialog", return_value=fake), \
             patch.object(_TP_MOD, "tooltip"):
            ProvidersTabMixin.on_advanced_fallback_clicked(owner)
        self.assertEqual(owner.global_model_priority_data, expected)

    def test_drag_reorder_preserves_scroll_position(self):
        # setCurrentCell after a drop scrolls the dragged row to the viewport
        # edge (EnsureVisible); the reorder must restore the scroll value
        # instead of jumping so the selected row lands at the bottom.
        # (Real scrollbar geometry is meaningless in this harness — lazy
        # rows have no height until realized — so assert via a recording
        # scrollbar stub installed on the table instance.)
        rows = [(f"p{i % 5}", f"model-{i}") for i in range(40)]
        dlg = self._make_dialog(rows)
        table = dlg.enabled_table

        class _FakeBar:
            def __init__(self):
                self._value = 300
                self.set_calls = []

            def value(self):
                return self._value

            def setValue(self, v):
                self.set_calls.append(v)
                self._value = v

            def maximum(self):
                return 10 ** 6

        fake_bar = _FakeBar()
        table.verticalScrollBar = lambda: fake_bar

        keys = [dlg._row_pair(table, r) for r in range(table.rowCount())]
        moving = [keys[2]]
        rest = [k for i, k in enumerate(keys) if i != 2]
        wanted = rest[:25] + moving + rest[25:]
        dlg._reorder_dragged_rows(table, wanted, moving)

        self.assertIn(300, fake_bar.set_calls)
        self.assertEqual(dlg._row_pair(table, 25), keys[2])
        dlg.deleteLater()

    def test_bulk_thinking_applies_to_all_rows(self):
        rows = [(f"p{i % 5}", f"model-{i}") for i in range(10)]
        dlg = self._make_dialog(rows)
        table = dlg.enabled_table

        dlg._apply_bulk_thinking("Low")
        item0 = table.item(0, 6)  # Reasoning effort column
        item1 = table.item(0, 7)  # Thinking budget column
        self.assertIsNotNone(item0)
        self.assertEqual(item0.text(), "low")
        self.assertIsNotNone(item1)
        self.assertEqual(item1.text(), "1024")
        for r in range(table.rowCount()):
            pair = dlg._row_pair(table, r)
            entry = dlg._variant_overrides.get(f"{pair[0]}|{pair[1]}") or {}
            self.assertEqual(entry.get("reasoning_effort"), "low")
            self.assertEqual(entry.get("thinking_budget"), 1024)

        # Auto (clear) removes the per-model thinking overrides again.
        dlg._apply_bulk_thinking("Auto (clear)")
        for r in range(table.rowCount()):
            pair = dlg._row_pair(table, r)
            entry = dlg._variant_overrides.get(f"{pair[0]}|{pair[1]}") or {}
            self.assertNotIn("reasoning_effort", entry)
            self.assertNotIn("thinking_budget", entry)

    def test_bulk_thinking_applies_to_selected_only(self):
        # With rows selected, bulk thinking applies only to those; with no
        # selection it applies to all (covered by the sibling test).
        from PyQt6.QtCore import QItemSelectionModel
        rows = [(f"p{i % 5}", f"model-{i}") for i in range(10)]
        dlg = self._make_dialog(rows)
        table = dlg.enabled_table
        sm = table.selectionModel()
        for r in (1, 3):
            sm.select(table.model().index(r, 0),
                      QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)

        dlg._apply_bulk_thinking("High")

        for r in range(table.rowCount()):
            pair = dlg._row_pair(table, r)
            entry = dlg._variant_overrides.get(f"{pair[0]}|{pair[1]}") or {}
            if r in (1, 3):
                self.assertEqual(entry.get("reasoning_effort"), "high", r)
                self.assertEqual(entry.get("thinking_budget"), 8192, r)
            else:
                self.assertNotIn("reasoning_effort", entry, r)

        # Clearing with Auto also respects the selection scope.
        dlg._apply_bulk_thinking("Auto (clear)")
        for r in (1, 3):
            pair = dlg._row_pair(table, r)
            entry = dlg._variant_overrides.get(f"{pair[0]}|{pair[1]}") or {}
            self.assertNotIn("reasoning_effort", entry, r)

    def test_bulk_thinking_selection_in_one_list_spares_other_list(self):
        # Regression: selection in the Enabled list must not make the
        # Disabled list fall through to "apply to all rows".
        from PyQt6.QtCore import QItemSelectionModel
        rows = [(f"p{i % 5}", f"model-{i}") for i in range(10)]
        dlg = self._make_dialog(rows)
        # Move a couple of rows to the disabled list so both lists have rows.
        dlg._move_rows_to_table(dlg.enabled_table, dlg.disabled_table, [8, 9], 2)
        self.assertGreater(dlg.disabled_table.rowCount(), 0)

        dlg.disabled_table.clearSelection()
        dlg.enabled_table.clearSelection()
        sm = dlg.enabled_table.selectionModel()
        sm.select(dlg.enabled_table.model().index(1, 0),
                  QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
        dlg._apply_bulk_thinking("High")

        for table in (dlg.enabled_table, dlg.disabled_table):
            for r in range(table.rowCount()):
                pair = dlg._row_pair_opt(table, r)
                if pair is None:
                    continue
                entry = dlg._variant_overrides.get(f"{pair[0]}|{pair[1]}") or {}
                if table is dlg.enabled_table and r == 1:
                    self.assertEqual(entry.get("reasoning_effort"), "high")
                else:
                    self.assertNotIn("reasoning_effort", entry)

    def test_reorder_restores_variant_cells(self):
        # Global-dialog restore used to recreate only cols 0/1/3, leaving the
        # variant parameter cells (Temp..Cache) without items: uneditable,
        # and dropped by the next harvest. They must be recreated from the
        # authoritative overrides dict.
        from addon.config_ui.variant_columns import set_variant_cells
        rows = [(f"p{i % 5}", f"model-{i}") for i in range(10)]
        dlg = self._make_dialog(rows)
        table = dlg.enabled_table
        key = f"{rows[3][0]}|{rows[3][1]}"
        dlg._variant_overrides[key] = {"temperature": 0.5, "max_tokens": 2048}
        set_variant_cells(table, 3, 4, dlg._variant_overrides[key])
        self.assertIsNotNone(table.item(3, 4))

        keys = [dlg._row_pair(table, r) for r in range(table.rowCount())]
        moving = [keys[0]]
        wanted = keys[1:6] + moving + keys[6:]
        dlg._reorder_dragged_rows(table, wanted, moving)

        # Find the seeded row at its new position (was index 3, now index 2).
        self.assertEqual(dlg._row_pair(table, 2), rows[3])
        temp_item = table.item(2, 4)
        self.assertIsNotNone(temp_item)
        self.assertEqual(temp_item.text(), "0.5")
        self.assertTrue(temp_item.flags() & QtCore.Qt.ItemFlag.ItemIsEditable)
        # Harvest after reorder must keep the override (not drop it).
        dlg._harvest_widgets()
        self.assertEqual(dlg._variant_overrides.get(key),
                         {"temperature": 0.5, "max_tokens": 2048})

    def test_group_large_list_completes(self):
        import time as _time
        from unittest.mock import patch

        rows = [(f"p{i % 50}", f"model-{i % 200}") for i in range(1500)]
        dlg = self._make_dialog(rows)

        # Large restores go through a modeless QProgressDialog parented to
        # mw (a MagicMock in this harness, which real Qt rejects as a
        # parent). Patch the dialog class like the sibling progress tests.
        class FakeProgress:
            def __init__(self, *args):
                pass

            def setWindowModality(self, *args):
                pass

            def setMinimumDuration(self, *args):
                pass

            def setAutoClose(self, *args):
                pass

            def setAutoReset(self, *args):
                pass

            def show(self, *args):
                pass

            def setValue(self, *args):
                pass

            def wasCanceled(self):
                return False

            def close(self):
                pass

        t0 = _time.perf_counter()
        with patch("PyQt6.QtWidgets.QProgressDialog", FakeProgress):
            dlg.group_same_models()
        dt = _time.perf_counter() - t0
        self.assertTrue(
            self._pump_until(lambda: dlg.enabled_table.rowCount() == 1500),
            "chunked restore did not drain")
        self.assertLess(dt, 10, f"group_same_models took {dt:.1f}s")
        self.assertEqual(dlg.enabled_table.rowCount(), 1500)

    def test_reorder_progress_completes(self):
        from unittest.mock import patch

        rows = [(f"p{i % 5}", f"model-{i % 4}") for i in range(20)]
        dlg = self._make_dialog(rows)
        dlg._reorder_progress_after = 5
        seen = {}

        class FakeProgress:
            def __init__(self, *args):
                seen["shown"] = True
                seen["closed"] = False

            def setWindowModality(self, *args):
                pass

            def setMinimumDuration(self, *args):
                pass

            def setAutoClose(self, *args):
                pass

            def setAutoReset(self, *args):
                pass

            def show(self, *args):
                pass

            def setValue(self, *args):
                pass

            def wasCanceled(self):
                return False

            def close(self):
                seen["closed"] = True

        with patch("PyQt6.QtWidgets.QProgressDialog", FakeProgress):
            dlg.group_same_models()
        self.assertTrue(
            self._pump_until(lambda: seen.get("closed")),
            "chunked restore did not drain")
        self.assertTrue(seen.get("shown"))
        self.assertTrue(seen.get("closed"))
        self.assertEqual(dlg.enabled_table.rowCount(), 20)
        got = [dlg._row_pair(dlg.enabled_table, r) for r in range(20)]
        self.assertEqual(got, cluster_pairs_by_model(rows))

    def test_reorder_cancel_keeps_table_complete(self):
        from unittest.mock import patch

        rows = [(f"p{i % 5}", f"model-{i % 4}") for i in range(20)]
        dlg = self._make_dialog(rows)
        dlg._reorder_progress_after = 5
        seen = {}

        class FakeProgress:
            def __init__(self, *args):
                seen["closed"] = False

            def setWindowModality(self, *args):
                pass

            def setMinimumDuration(self, *args):
                pass

            def setAutoClose(self, *args):
                pass

            def setAutoReset(self, *args):
                pass

            def show(self, *args):
                pass

            def setValue(self, *args):
                pass

            def wasCanceled(self):
                return True

            def close(self):
                seen["closed"] = True

        with patch("PyQt6.QtWidgets.QProgressDialog", FakeProgress):
            dlg.group_same_models()
        self.assertTrue(
            self._pump_until(lambda: seen.get("closed")),
            "chunked restore did not drain")
        self.assertTrue(seen.get("closed"))
        got = [dlg._row_pair(dlg.enabled_table, r) for r in range(dlg.enabled_table.rowCount())]
        self.assertEqual(dlg.enabled_table.rowCount(), 20)
        self.assertEqual(sorted(got), sorted(rows))


class ProviderDialogHeaderSortTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _make_dialog(self):
        class FakeSettingsDialog(QtWidgets.QWidget):
            disabled_fallback_models_data = {}
            model_timeouts_data = {"p": {"m-slow": 42}}

        parent = FakeSettingsDialog()
        return FallbackOrderDialog(parent, "p", "m-zed", ["m-zed", "m-high", "m-low", "m-slow"], [])

    def _names(self, dlg):
        return [dlg.table.item(i, 0).data(Qt.ItemDataRole.UserRole) for i in range(dlg.table.rowCount())]

    def test_header_click_sorts_model_and_keeps_values(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_dialog()
        dlg._on_header_clicked(0)
        names = self._names(dlg)
        self.assertEqual(names, sorted(names, key=lambda n: (normalized_model_key(n), n.casefold())))
        self.assertEqual(dlg.get_model_timeouts()["m-slow"], 42)
        dlg._on_header_clicked(0)
        self.assertEqual(self._names(dlg), list(reversed(names)))

    def test_header_click_sorts_timeout(self):
        dlg = self._make_dialog()
        dlg._on_header_clicked(1)
        # Only m-slow has an override (42s); the other rows all use 0.
        self.assertEqual(self._names(dlg)[-1], "m-slow")

    def _names_in(self, dlg, table):
        return [table.item(i, 0).data(Qt.ItemDataRole.UserRole) for i in range(table.rowCount())]

    def test_uncheck_moves_to_disabled(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_dialog()
        dlg.enabled_table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(self._names_in(dlg, dlg.enabled_table), ["m-zed", "m-low", "m-slow"])
        self.assertEqual(self._names_in(dlg, dlg.disabled_table), ["m-high"])
        self.assertEqual(dlg.get_disabled_list(), ["m-high"])
        self.assertEqual(dlg.get_active_model(), "m-zed")

    def test_uncheck_active_promotes_next(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_dialog()
        dlg.enabled_table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(dlg.get_active_model(), "m-high")
        self.assertEqual(self._names_in(dlg, dlg.disabled_table), ["m-zed"])

    def test_can_disable_last_enabled(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_dialog()
        for _ in range(3):
            dlg.enabled_table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(dlg.enabled_table.rowCount(), 1)
        dlg.enabled_table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)
        self.assertEqual(dlg.enabled_table.rowCount(), 0)
        self.assertEqual(dlg.get_active_model(), "")

    def test_check_in_disabled_moves_to_enabled(self):
        from PyQt6.QtCore import Qt

        class FakeSettingsDialog(QtWidgets.QWidget):
            disabled_fallback_models_data = {"p": ["m-low"]}
            thinking_levels_data = {}
            model_timeouts_data = {}

        parent = FakeSettingsDialog()
        dlg = FallbackOrderDialog(parent, "p", "m-zed", ["m-zed", "m-high", "m-low", "m-slow"], [])
        self.assertEqual(self._names_in(dlg, dlg.disabled_table), ["m-low"])
        dlg.disabled_table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        self.assertEqual(dlg.disabled_table.rowCount(), 0)
        self.assertIn("m-low", self._names_in(dlg, dlg.enabled_table))
        self.assertEqual(dlg.get_disabled_list(), [])

    def test_global_match_provider_membership_preserves_global_order(self):
        owner = QtWidgets.QWidget()
        owner.config = {}
        owner.custom_providers_data = {}
        owner.disabled_global_model_priority_data = []
        dlg = GlobalFallbackOrderDialog(
            owner,
            [("openai", "gpt-4o"), ("gemini", "gemini-flash"), ("openrouter", "openai/gpt-4o")],
        )
        owner.model_fallbacks_data = {
            "openai": ["gpt-4o"],
            "gemini": ["gemini-flash"],
            "openrouter": ["openai/gpt-4o"],
        }
        owner.config["models"] = {}
        owner.disabled_fallback_models_data = {"openrouter": ["openai/gpt-4o"]}
        dlg.match_provider_enabled()
        enabled = [dlg._row_pair(dlg.enabled_table, r) for r in range(dlg.enabled_table.rowCount())]
        disabled = [dlg._row_pair(dlg.disabled_table, r) for r in range(dlg.disabled_table.rowCount())]
        self.assertEqual(
            enabled,
            [("openai", "gpt-4o"), ("gemini", "gemini-flash")],
        )
        self.assertEqual(disabled, [("openrouter", "openai/gpt-4o")])

    def test_provider_match_global_membership_preserves_provider_order(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_provider_dialog(["m1", "m2", "m3"], "m1")
        dlg.main_dialog.global_model_priority_data = [["p", "m1"], ["p", "m3"]]
        dlg.enabled_table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
        dlg.match_global_enabled()
        self.assertEqual(self._names_in(dlg, dlg.enabled_table), ["m1", "m3"])
        self.assertEqual(self._names_in(dlg, dlg.disabled_table), ["m2"])

    def _make_provider_dialog(self, models, active, disabled=()):
        class FakeSettingsDialog(QtWidgets.QWidget):
            disabled_fallback_models_data = {"p": list(disabled)}
            thinking_levels_data = {}
            model_timeouts_data = {}

        return FallbackOrderDialog(FakeSettingsDialog(), "p", active, models, [])

    def test_ok_roundtrip_keeps_disabled_provider(self):
        from PyQt6.QtCore import Qt

        dlg = self._make_provider_dialog(["m1", "m2", "m3"], "m1")
        dlg.enabled_table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
        saved_fallbacks = dlg.get_ordered_list() + dlg.get_disabled_list()
        saved_disabled = dlg.get_disabled_list()
        self.assertEqual(saved_disabled, ["m2"])
        dlg2 = self._make_provider_dialog(saved_fallbacks, "m1", disabled=saved_disabled)
        self.assertEqual(self._names_in(dlg2, dlg2.disabled_table), ["m2"])
        self.assertEqual(dlg2.get_active_model(), "m1")

    def test_ok_button_keeps_disabled_provider(self):
        from PyQt6.QtCore import Qt

        pkg = types.ModuleType("addon")
        pkg.__path__ = [os.path.join(PROJECT_ROOT, "addon")]
        pkg.__package__ = "addon"
        saved = {k: sys.modules.get(k) for k in list(sys.modules)
                 if k == "addon" or k.startswith("addon.") or k in ("aqt", "aqt.qt", "aqt.utils")}
        for k in ("addon.config_ui.widgets", "addon.config_ui.tab_providers", "addon.config_ui"):
            sys.modules.pop(k, None)
        sys.modules["addon"] = pkg
        sys.modules["aqt"] = aqt_mod
        sys.modules["aqt.qt"] = qt_mod
        sys.modules["aqt.utils"] = utils_mod
        try:
            from addon.config_ui.widgets import ProviderRowWidget as FreshRowWidget
            owner = QtWidgets.QWidget()
            owner.config = {"disabled_providers": [], "api_keys": {}}
            owner.model_fallbacks_data = {"p": ["m1", "m2", "m3"]}
            owner.disabled_fallback_models_data = {}
            owner.thinking_levels_data = {}
            owner.model_timeouts_data = {}
            owner.custom_providers_data = {}
            row = FreshRowWidget("p", owner)
            row.on_fallbacks_clicked()
            dlg = row.fallback_dialog
            dlg.enabled_table.item(1, 0).setCheckState(Qt.CheckState.Unchecked)
            dlg.accepted.emit()
            self.assertIn("m2", owner.model_fallbacks_data["p"])
            self.assertEqual(owner.disabled_fallback_models_data["p"], ["m2"])
        finally:
            for k in list(sys.modules):
                if k == "addon" or k.startswith("addon.") or k in ("aqt", "aqt.qt", "aqt.utils"):
                    del sys.modules[k]
            for k, v in saved.items():
                if v is not None:
                    sys.modules[k] = v


class ProviderRowActiveModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _make_row(self, fallbacks, disabled, saved_model):
        saved = {k: sys.modules.get(k) for k in list(sys.modules)
                 if k == "addon" or k.startswith("addon.") or k in ("aqt", "aqt.qt", "aqt.utils")}
        for k in ("addon.config_ui.widgets", "addon.config_ui.tab_providers", "addon.config_ui"):
            sys.modules.pop(k, None)
        pkg = types.ModuleType("addon")
        pkg.__path__ = [os.path.join(PROJECT_ROOT, "addon")]
        pkg.__package__ = "addon"
        sys.modules["addon"] = pkg
        sys.modules["aqt"] = aqt_mod
        sys.modules["aqt.qt"] = qt_mod
        sys.modules["aqt.utils"] = utils_mod
        try:
            from addon.config_ui.widgets import ProviderRowWidget

            owner = QtWidgets.QWidget()
            owner.config = {"disabled_providers": [], "api_keys": {}, "models": {"p": saved_model}}
            owner.model_fallbacks_data = {"p": list(fallbacks)}
            owner.disabled_fallback_models_data = {"p": list(disabled)}
            owner.thinking_levels_data = {}
            owner.model_timeouts_data = {}
            owner.custom_providers_data = {}
            row = ProviderRowWidget("p", owner)
            return [row.edit.itemText(i) for i in range(row.edit.count())]
        finally:
            for k in list(sys.modules):
                if k == "addon" or k.startswith("addon.") or k in ("aqt", "aqt.qt", "aqt.utils"):
                    del sys.modules[k]
            for k, v in saved.items():
                if v is not None:
                    sys.modules[k] = v

    def test_combo_lists_saved_plus_enabled_fallbacks(self):
        items = self._make_row(["m1", "m2", "m3"], ["m2"], "m1")
        self.assertEqual(items[0], "m1")
        self.assertIn("m3", items)
        self.assertNotIn("m2", items)

    def test_combo_keeps_unlisted_saved_model_first(self):
        items = self._make_row(["m1", "m3"], [], "m-custom")
        self.assertEqual(items[0], "m-custom")
        self.assertIn("m1", items)
        self.assertIn("m3", items)

    def test_no_wheel_combo_ignores_wheel_when_closed(self):
        from unittest.mock import MagicMock

        from PyQt6.QtWidgets import QComboBox

        saved = {k: sys.modules.get(k) for k in list(sys.modules)
                 if k == "addon" or k.startswith("addon.") or k in ("aqt", "aqt.qt", "aqt.utils")}
        for k in ("addon.config_ui.widgets", "addon.config_ui.tab_providers", "addon.config_ui"):
            sys.modules.pop(k, None)
        pkg = types.ModuleType("addon")
        pkg.__path__ = [os.path.join(PROJECT_ROOT, "addon")]
        pkg.__package__ = "addon"
        sys.modules["addon"] = pkg
        sys.modules["aqt"] = aqt_mod
        sys.modules["aqt.qt"] = qt_mod
        sys.modules["aqt.utils"] = utils_mod
        try:
            from addon.config_ui.widgets import NoWheelComboBox

            self.assertTrue(issubclass(NoWheelComboBox, QComboBox))
            combo = NoWheelComboBox()
            combo.addItems(["a", "b", "c"])
            combo.setCurrentIndex(1)
            ev = MagicMock()
            combo.wheelEvent(ev)
            ev.ignore.assert_called_once_with()
            self.assertEqual(combo.currentIndex(), 1)
        finally:
            for k in list(sys.modules):
                if k == "addon" or k.startswith("addon.") or k in ("aqt", "aqt.qt", "aqt.utils"):
                    del sys.modules[k]
            for k, v in saved.items():
                if v is not None:
                    sys.modules[k] = v


if __name__ == "__main__":
    unittest.main()
