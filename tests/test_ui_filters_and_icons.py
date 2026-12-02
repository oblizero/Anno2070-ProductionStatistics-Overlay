"""Unit tests for resource icons, citizen tier filters, and table scrolling."""

import os

from PySide6.QtWidgets import QAbstractItemView, QApplication

from core.config import load_config
from core.data.loader import load_database
from core.reader.mock_reader import MockGameReader
from ui.overlay.icons import get_good_icon, get_island_zone_icon
from ui.overlay.window import OverlayWindow


def test_tier_filter_narrows_goods_and_icons_render() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    db = load_database()
    w = OverlayWindow(load_config(), db, None, MockGameReader())
    w._set_mode("global")
    total_rows = w.table.rowCount()
    assert total_rows >= 12

    # Filter to Tier 1 (Workers / Lab Assistants): fish, tea, functional_food, energy_drinks
    idx = w.tier_combo.findData(1)
    assert idx >= 0
    w.tier_combo.setCurrentIndex(idx)
    tier1_rows = w.table.rowCount()
    assert 0 < tier1_rows < total_rows

    # Verify ProductBadgeWidget (col 0), BalanceBarWidget (col 1) and smooth scroll
    assert w.table.cellWidget(0, 0) is not None
    assert w.table.cellWidget(0, 1) is not None
    assert w.table.verticalScrollMode() == QAbstractItemView.ScrollMode.ScrollPerPixel
    assert not get_good_icon("fish", "Food").isNull()
    assert not get_island_zone_icon(False).isNull()
    assert not get_island_zone_icon(True).isNull()


def test_clickable_column_header_sorting() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    w = OverlayWindow(load_config(), load_database(), None, MockGameReader())
    w._set_mode("global")

    # 1st click on Prod./min (col 2) -> descending (▼)
    w._on_header_clicked(2)
    assert "▼" in w.table.horizontalHeaderItem(2).text()
    prods_desc = [float(w.table.item(r, 2).text()) for r in range(w.table.rowCount())]
    assert prods_desc == sorted(prods_desc, reverse=True)

    # 2nd click on Prod./min -> ascending (▲)
    w._on_header_clicked(2)
    assert "▲" in w.table.horizontalHeaderItem(2).text()
    prods_asc = [float(w.table.item(r, 2).text()) for r in range(w.table.rowCount())]
    assert prods_asc == sorted(prods_asc)

    # 3rd click -> back to default (no arrow)
    w._on_header_clicked(2)
    assert "▼" not in w.table.horizontalHeaderItem(2).text()
    assert "▲" not in w.table.horizontalHeaderItem(2).text()


def test_waiting_state_without_mock_fallback() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    w = OverlayWindow(load_config(), load_database(), None, None)
    assert w.source_badge.text() == "WAITING GAME"
    assert w.table.rowCount() == 0
    assert not w.empty_state_label.isHidden()
    assert w.table.isHidden()


def test_clamp_to_screen_keeps_window_inside_bounds() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint

    app = QApplication.instance() or QApplication([])
    w = OverlayWindow(load_config(), load_database(), None, None)
    clamped_tl = w._clamp_to_screen(QPoint(-500, -500))
    clamped_br = w._clamp_to_screen(QPoint(99999, 99999))
    assert clamped_tl.x() >= 0
    assert clamped_tl.y() >= 0
    assert clamped_br.x() < 99999
    assert clamped_br.y() < 99999


def test_global_toggle_and_header_refresh_clock() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    w = OverlayWindow(load_config(), load_database(), None, MockGameReader())
    assert not hasattr(w, "btn_island")
    assert w.btn_global.isChecked() is False
    assert w.island_combo.isEnabled() is True

    # Toggle Global ON
    w.btn_global.setChecked(True)
    assert w._mode == "global"
    assert w.island_combo.isEnabled() is False

    # Toggle Global OFF -> back to island selector
    w.btn_global.setChecked(False)
    assert w._mode == "island"
    assert w.island_combo.isEnabled() is True

    # Verify fixed-width header refresh clock exists
    assert w.refresh_clock.width() == 108


def test_expand_and_collapse_resource_detail_panel() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    w = OverlayWindow(load_config(), load_database(), None, MockGameReader())
    w._set_mode("global")
    base_rows = w.table.rowCount()
    assert base_rows > 0

    # Expand 'fish' -> adds 1 detail row directly underneath
    w._toggle_good_expanded("fish")
    assert w.table.rowCount() == base_rows + 1

    # Collapse 'fish' -> returns to original row count
    w._toggle_good_expanded("fish")
    assert w.table.rowCount() == base_rows


def test_two_island_merge_toggle_and_search_clear_button() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    w = OverlayWindow(load_config(), load_database(), None, MockGameReader())

    assert w.search_input.isClearButtonEnabled() is True
    assert w.btn_merge.isChecked() is False
    # Second island selector stays freely selectable even with Merge OFF
    assert w.island_combo_2.isEnabled() is True
    assert w.merge_group.property("merged") == "false"
    assert w.btn_merge.text() == "+ Merge"
    assert "Merge two islands" in w.btn_merge.toolTip()

    single_rows = w.table.rowCount()
    # Enable + Merge (combines Island 1 + Island 2 from MockGameReader)
    w.btn_merge.setChecked(True)
    assert w.island_combo_2.isEnabled() is True
    assert w.merge_group.property("merged") == "true"
    assert w.island_combo.property("merged") == "true"
    assert w.island_combo_2.property("merged") == "true"
    assert w.btn_merge.text() == "⇄ Merged"
    merged_rows = w.table.rowCount()
    assert merged_rows > single_rows

    # Global ON disables both island combos and + Merge and clears merged visual highlight
    w.btn_global.setChecked(True)
    assert w.btn_merge.isEnabled() is False
    assert w.island_combo_2.isEnabled() is False
    assert w.merge_group.property("merged") == "false"
