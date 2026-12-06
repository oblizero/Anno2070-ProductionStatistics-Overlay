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
    assert w.tier_combo.property("filtered") == "false"
    idx = w.tier_combo.findData(1)
    assert idx >= 0
    w.tier_combo.setCurrentIndex(idx)
    assert w.tier_combo.property("filtered") == "true"
    tier1_rows = w.table.rowCount()
    assert 0 < tier1_rows < total_rows

    # Back to All Resources clears amber filter highlight
    w.tier_combo.setCurrentIndex(w.tier_combo.findData(0))
    assert w.tier_combo.property("filtered") == "false"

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
    prods_desc = [float(w.table.cellWidget(r, 2)._actual) for r in range(w.table.rowCount())]
    assert prods_desc == sorted(prods_desc, reverse=True)

    # 2nd click on Prod./min -> ascending (▲)
    w._on_header_clicked(2)
    assert "▲" in w.table.horizontalHeaderItem(2).text()
    prods_asc = [float(w.table.cellWidget(r, 2)._actual) for r in range(w.table.rowCount())]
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


def test_zone_three_way_toggle_and_alphabetical_sorting() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from core.reader.base import GameSnapshot, IslandState

    app = QApplication.instance() or QApplication([])
    w = OverlayWindow(load_config(), load_database(), None, None)
    snap = GameSnapshot(
        selected_island_id="s2",
        islands=[
            IslandState(island_id="u2", name="Poseidon", is_underwater=True),
            IslandState(island_id="s1", name="Venera", is_underwater=False),
            IslandState(island_id="u1", name="Algamagation", is_underwater=True),
            IslandState(island_id="s2", name="Alpha", is_underwater=False),
        ],
        source="live",
    )
    w._apply_snapshot(snap)

    # Default 'All': Surface A-Z first, then Underwater A-Z
    assert w.btn_zone_all.isChecked() is True
    assert [w.island_combo.itemText(i) for i in range(w.island_combo.count())] == [
        "Alpha",
        "Venera",
        "Algamagation",
        "Poseidon",
    ]

    # Surface only
    w.btn_zone_surface.click()
    assert [w.island_combo.itemText(i) for i in range(w.island_combo.count())] == [
        "Alpha",
        "Venera",
    ]

    # Underwater only
    w.btn_zone_underwater.click()
    assert [w.island_combo.itemText(i) for i in range(w.island_combo.count())] == [
        "Algamagation",
        "Poseidon",
    ]

    # Back to All
    w.btn_zone_all.click()
    assert w.island_combo.count() == 4

    # Combos & buttons must not steal keyboard focus (prevents accidental A/W/S/D selection jumps)
    from PySide6.QtCore import Qt

    for ctrl in (w.island_combo, w.island_combo_2, w.tier_combo, w.btn_global, w.btn_merge, w.table):
        assert ctrl.focusPolicy() == Qt.FocusPolicy.NoFocus
