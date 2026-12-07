"""Translucent always-on-top overlay window for Anno 2070 production statistics."""

from __future__ import annotations

from datetime import datetime
import os
import threading
from typing import List

from PySide6.QtCore import QEasingCurve, QPoint, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.calculator.engine import (
    GoodBalance,
    calculate_global_balance,
    calculate_island_balance,
)
from core.config import AppConfig, save_window_position
from core.data.loader import GameDatabase
from core.data.mod_sync import load_local_mod_overrides
from core.reader.base import GameReader, GameSnapshot
from ui.overlay.icons import get_good_icon, get_island_zone_icon
from ui.overlay.widgets import (
    BalanceBarWidget,
    ConsCellWidget,
    DetailBreakdownWidget,
    ProdCellWidget,
    ProductBadgeWidget,
    RefreshIndicatorWidget,
    StockCellWidget,
)


class OverlayWindow(QWidget):
    """Frameless translucent HUD overlay showing production vs consumption."""

    _snapshot_ready = Signal(object)

    def __init__(
        self,
        config: AppConfig,
        db: GameDatabase,
        live_reader: GameReader | None,
        fallback_reader: GameReader | None = None,
    ) -> None:
        super().__init__()
        self.config = config
        self.db = db
        self.live_reader = live_reader
        self.fallback_reader = fallback_reader

        self._mode = "island"  # "island" | "global"
        self._zone_filter = "all"  # "surface" | "all" | "underwater"
        self._drag_pos: QPoint | None = None
        self._last_snapshot: GameSnapshot | None = None
        self._last_render_key: tuple | None = None
        self._last_row_ids: tuple[str, ...] | None = None
        self._expanded_goods: set[str] = set()
        self._row_to_good_id: dict[int, str] = {}
        self._last_balances: dict[str, GoodBalance] = {}
        self._detail_anims: dict[str, QVariantAnimation] = {}
        self._pending_anim_expand: str | None = None
        self._animate_details: bool = os.environ.get("QT_QPA_PLATFORM", "").lower() != "offscreen"
        self._poll_in_flight: bool = False
        self._good_tiers = self.db.good_tier_levels()
        self._sort_col: int | None = None
        self._sort_desc: bool = True
        self._base_headers = [
            "Resource",
            "Production vs Consumption",
            "Prod./min",
            "Cons./min",
            "Net/min",
            "Stock",
        ]

        self._setup_window()
        self._build_ui()
        self._apply_styles()

        self._snapshot_ready.connect(self._apply_snapshot)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh_data)
        self._timer.start(max(500, self.config.refresh_interval_ms))

        # Lightweight header clock animation timer (150ms, only repaints on visual change)
        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick_refresh_clock)
        self._clock_timer.start(150)

        self._search_debounce = QTimer(self)
        self._search_debounce.setSingleShot(True)
        self._search_debounce.setInterval(80)
        self._search_debounce.timeout.connect(self._on_filter_changed)

        if self.live_reader is not None and self.fallback_reader is None:
            # Show window immediately and run first memory scan in background
            self.source_badge.setText("CONNECTING...")
            self.table.setVisible(False)
            self.empty_state_label.setText(
                "CONNECTING TO ANNO 2070...\n\n"
                "Scanning process memory in background."
            )
            self.empty_state_label.setVisible(True)
            QTimer.singleShot(50, self.refresh_data)
        else:
            self.refresh_data(sync=True)

    def _setup_window(self) -> None:
        self.setWindowTitle("Anno 2070 - Production Statistics Overlay")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowOpacity(self.config.opacity)

        screen = QGuiApplication.primaryScreen()
        if screen is not None and self.config.screen_coverage > 0:
            avail = screen.availableGeometry()
            w = max(960, int(avail.width() * self.config.screen_coverage))
            h = max(560, int(avail.height() * self.config.screen_coverage))
            w = min(w, avail.width())
            h = min(h, avail.height())
            self.resize(w, h)
            if self.config.window_x is not None and self.config.window_y is not None:
                self.move(self._clamp_to_screen(QPoint(self.config.window_x, self.config.window_y)))
            else:
                self.move(
                    avail.x() + (avail.width() - w) // 2,
                    avail.y() + (avail.height() - h) // 2,
                )
        else:
            self.resize(self.config.window_width, self.config.window_height)
            if self.config.window_x is not None and self.config.window_y is not None:
                self.move(self._clamp_to_screen(QPoint(self.config.window_x, self.config.window_y)))

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.panel = QWidget(self)
        self.panel.setObjectName("OverlayPanel")
        outer.addWidget(self.panel)

        root = QVBoxLayout(self.panel)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Header bar (Anno 2070 E.V.E. / S.A.A.T. top frame)
        header_frame = QWidget(self.panel)
        header_frame.setObjectName("HeaderBar")
        header = QHBoxLayout(header_frame)
        header.setContentsMargins(18, 12, 14, 12)
        header.setSpacing(10)

        accent_dot = QLabel("◆")
        accent_dot.setObjectName("AccentGlyph")
        header.addWidget(accent_dot)

        title = QLabel("ANNO 2070  //  PRODUCTION TELEMETRY")
        title.setObjectName("TitleLabel")
        header.addWidget(title)

        version_badge = QLabel("v0.9.1 BETA")
        version_badge.setObjectName("VersionBadge")
        version_badge.setToolTip("Beta release — still in active development.")
        header.addWidget(version_badge)

        mod_name = "VANILLA"
        try:
            detected = load_local_mod_overrides().mod_name
            if detected:
                mod_name = detected.upper()
        except Exception:
            pass
        self.mod_badge = QLabel(mod_name)
        self.mod_badge.setObjectName("ModBadge")
        self.mod_badge.setProperty("modded", "true" if mod_name != "VANILLA" else "false")
        self.mod_badge.setToolTip(
            "Automatically detected game profile from local RDA files (Vanilla or A.R.R.C. 2170)."
        )
        header.addWidget(self.mod_badge)
        header.addStretch()

        self.refresh_clock = RefreshIndicatorWidget(header_frame)
        self.refresh_clock.clicked.connect(self._on_manual_rescan)
        header.addWidget(self.refresh_clock)

        self.source_badge = QLabel("MOCK")
        self.source_badge.setObjectName("SourceBadge")
        self.source_badge.setFixedWidth(138)
        self.source_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(self.source_badge)

        close_btn = QPushButton("✕")
        close_btn.setObjectName("CloseButton")
        close_btn.setFixedSize(30, 30)
        close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        header.addWidget(close_btn)
        root.addWidget(header_frame)

        # Body container
        body_widget = QWidget(self.panel)
        body = QVBoxLayout(body_widget)
        body.setContentsMargins(16, 12, 16, 10)
        body.setSpacing(10)
        root.addWidget(body_widget, 1)

        # Controls bar (recessed sci-fi glass strip)
        controls_frame = QWidget(body_widget)
        controls_frame.setObjectName("ControlsBar")
        controls = QHBoxLayout(controls_frame)
        controls.setContentsMargins(10, 8, 10, 8)
        controls.setSpacing(10)

        self.btn_global = QPushButton("Global (Empire)")
        self.btn_global.setObjectName("ModeButton")
        self.btn_global.setCheckable(True)
        self.btn_global.setChecked(False)
        self.btn_global.setFixedWidth(148)
        self.btn_global.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_global.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_global.toggled.connect(self._on_global_toggled)

        island_col = QWidget(controls_frame)
        island_col_layout = QVBoxLayout(island_col)
        island_col_layout.setContentsMargins(0, 0, 0, 0)
        island_col_layout.setSpacing(4)

        # 3-way segmented zone filter directly above the island selectors
        zone_bar = QWidget(island_col)
        zone_bar.setObjectName("ZoneToggleBar")
        zone_layout = QHBoxLayout(zone_bar)
        zone_layout.setContentsMargins(2, 2, 2, 2)
        zone_layout.setSpacing(2)

        self.btn_zone_surface = QPushButton("Surface")
        self.btn_zone_surface.setObjectName("ZoneBtnSurface")
        self.btn_zone_all = QPushButton("All")
        self.btn_zone_all.setObjectName("ZoneBtnAll")
        self.btn_zone_underwater = QPushButton("Underwater")
        self.btn_zone_underwater.setObjectName("ZoneBtnUnderwater")

        self.zone_btn_group = QButtonGroup(self)
        self.zone_btn_group.setExclusive(True)
        for btn, mode_key, tip in (
            (self.btn_zone_surface, "surface", "Show Surface Islands only"),
            (self.btn_zone_all, "all", "Show all islands (Surface A–Z, then Underwater A–Z)"),
            (self.btn_zone_underwater, "underwater", "Show Deep Ocean Underwater Plateaus only"),
        ):
            btn.setCheckable(True)
            btn.setFixedHeight(22)
            btn.setFixedWidth(92)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setToolTip(tip)
            btn.setProperty("zoneKey", mode_key)
            self.zone_btn_group.addButton(btn)
            zone_layout.addWidget(btn)
        self.btn_zone_all.setChecked(True)
        self.zone_btn_group.buttonClicked.connect(self._on_zone_filter_clicked)

        zone_row = QHBoxLayout()
        zone_row.setContentsMargins(4, 0, 4, 0)
        zone_row.addWidget(zone_bar)
        zone_row.addStretch()
        island_col_layout.addLayout(zone_row)

        self.merge_group = QWidget(island_col)
        self.merge_group.setObjectName("MergeGroup")
        self.merge_group.setProperty("merged", "false")
        merge_layout = QHBoxLayout(self.merge_group)
        merge_layout.setContentsMargins(4, 3, 4, 3)
        merge_layout.setSpacing(6)

        self.island_combo = QComboBox()
        self.island_combo.setObjectName("IslandCombo")
        self.island_combo.setProperty("merged", "false")
        self.island_combo.setMinimumWidth(180)
        self.island_combo.setIconSize(QSize(22, 22))
        self.island_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.island_combo.currentIndexChanged.connect(self._on_island_changed)

        self.btn_merge = QPushButton("+ Merge")
        self.btn_merge.setObjectName("MergeButton")
        self.btn_merge.setCheckable(True)
        self.btn_merge.setChecked(False)
        self.btn_merge.setFixedWidth(96)
        self.btn_merge.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.btn_merge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_merge.setToolTip(
            "Merge two islands into a single combined production & consumption report\n"
            "(ideal for producer + consumer trade route pairs)."
        )
        self.btn_merge.toggled.connect(self._on_merge_toggled)

        self.island_combo_2 = QComboBox()
        self.island_combo_2.setObjectName("IslandCombo2")
        self.island_combo_2.setProperty("merged", "false")
        self.island_combo_2.setMinimumWidth(180)
        self.island_combo_2.setIconSize(QSize(22, 22))
        self.island_combo_2.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.island_combo_2.setToolTip("Secondary island to combine when Merge is active.")
        self.island_combo_2.currentIndexChanged.connect(self._on_island_2_changed)

        merge_layout.addWidget(self.island_combo, 1)
        merge_layout.addWidget(self.btn_merge)
        merge_layout.addWidget(self.island_combo_2, 1)
        island_col_layout.addWidget(self.merge_group)

        self.tier_combo = QComboBox()
        self.tier_combo.setObjectName("TierCombo")
        self.tier_combo.setProperty("filtered", "false")
        self.tier_combo.setMinimumWidth(185)
        self.tier_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tier_combo.addItem("All Resources", 0)
        self.tier_combo.addItem("Tier 1 (Workers / Assist.)", 1)
        self.tier_combo.addItem("Tier 2 (Employees / Res.)", 2)
        self.tier_combo.addItem("Tier 3 (Engineers / Geniuses)", 3)
        self.tier_combo.addItem("Tier 4 (Executives)", 4)
        self.tier_combo.addItem("Construction / Industry / Raw", -1)
        self.tier_combo.currentIndexChanged.connect(self._on_filter_changed)

        self.search_input = QLineEdit()
        self.search_input.setObjectName("SearchInput")
        self.search_input.setProperty("filtered", "false")
        self.search_input.setPlaceholderText("Filter resource...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.search_input.textChanged.connect(self._on_search_text_changed)

        controls.addWidget(self.btn_global, 0, Qt.AlignmentFlag.AlignBottom)
        controls.addWidget(island_col, 2)
        controls.addWidget(self.tier_combo, 1, Qt.AlignmentFlag.AlignBottom)
        controls.addWidget(self.search_input, 1, Qt.AlignmentFlag.AlignBottom)
        body.addWidget(controls_frame)

        # Table (6 columns: Resource w/ inline building count, Bar, Prod, Cons, Net, Stock)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(self._base_headers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(60)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setShowGrid(False)
        self.table.setIconSize(QSize(40, 40))
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        # Column 0 clicks are handled directly by ProductBadgeWidget.clicked (preventing
        # duplicate press+release toggles from QTableWidget.cellClicked propagation).
        hdr = self.table.horizontalHeader()
        hdr.setSectionsClickable(True)
        hdr.setCursor(Qt.CursorShape.PointingHandCursor)
        hdr.sectionClicked.connect(self._on_header_clicked)
        hdr.sectionDoubleClicked.connect(self._on_header_clicked)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (2, 3, 4, 5):
            hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
        self._apply_responsive_column_widths()
        self._update_header_arrows()
        body.addWidget(self.table, 1)

        self.empty_state_label = QLabel(
            "WAITING FOR ANNO 2070 (Anno5.exe)\n\n"
            "Launch the game and load a save to display live production & consumption telemetry."
        )
        self.empty_state_label.setObjectName("EmptyStateLabel")
        self.empty_state_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state_label.setVisible(False)
        body.addWidget(self.empty_state_label, 1)

        # Footer
        footer = QHBoxLayout()
        footer.setContentsMargins(4, 2, 4, 2)
        self.footer_left = QLabel(
            f"HOTKEY: {self.config.hotkey}   •   DRAG HEADER TO MOVE   •   GREEN/ORANGE: PROD  •  RED/PURPLE: CONS"
        )
        self.footer_left.setObjectName("FooterLabel")
        self.footer_right = QLabel("UPDATED: --:--:--")
        self.footer_right.setObjectName("FooterLabel")
        self.footer_right.setFixedWidth(150)
        self.footer_right.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        footer.addWidget(self.footer_left)
        footer.addStretch()
        footer.addWidget(self.footer_right)
        body.addLayout(footer)

    def _apply_styles(self) -> None:
        self.setStyleSheet(
            """
            #OverlayPanel {
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(9, 20, 35, 224),
                    stop:0.5 rgba(12, 26, 44, 214),
                    stop:1 rgba(7, 16, 29, 230)
                );
                border: 1.5px solid rgba(56, 189, 248, 135);
                border-radius: 12px;
            }
            #HeaderBar {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(12, 46, 74, 210),
                    stop:0.6 rgba(14, 34, 58, 195),
                    stop:1 rgba(9, 22, 38, 215)
                );
                border-top-left-radius: 11px;
                border-top-right-radius: 11px;
                border-bottom: 1px solid rgba(56, 189, 248, 110);
            }
            #ControlsBar {
                background-color: rgba(8, 18, 32, 165);
                border: 1px solid rgba(56, 189, 248, 55);
                border-radius: 8px;
            }
            QLabel {
                color: #e2e8f0;
                font-family: "Bahnschrift", "Segoe UI", sans-serif;
            }
            #AccentGlyph {
                font-size: 16px;
                color: #38bdf8;
            }
            #TitleLabel {
                font-size: 18px;
                font-weight: 700;
                letter-spacing: 1.6px;
                color: #e0f2fe;
            }
            #VersionBadge {
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 0.9px;
                padding: 3px 8px;
                border-radius: 4px;
                background-color: rgba(245, 158, 11, 32);
                color: #fcd34d;
                border: 1px solid rgba(245, 158, 11, 125);
            }
            #ModBadge {
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 0.9px;
                padding: 3px 8px;
                border-radius: 4px;
                background-color: rgba(56, 189, 248, 28);
                color: #7dd3fc;
                border: 1px solid rgba(56, 189, 248, 100);
            }
            #ModBadge[modded="true"] {
                background-color: rgba(139, 92, 246, 48);
                color: #ddd6fe;
                border: 1px solid rgba(167, 139, 250, 165);
            }
            #SourceBadge {
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.8px;
                padding: 4px 10px;
                border-radius: 5px;
                background-color: rgba(245, 158, 11, 40);
                color: #fbbf24;
                border: 1px solid rgba(245, 158, 11, 130);
            }
            #SourceBadge[live="true"] {
                background-color: rgba(34, 197, 94, 42);
                color: #4ade80;
                border: 1px solid rgba(34, 197, 94, 135);
            }
            #FooterLabel {
                font-size: 11px;
                letter-spacing: 0.7px;
                color: #7dd3fc;
            }
            #EmptyStateLabel {
                font-size: 16px;
                font-weight: 600;
                letter-spacing: 0.8px;
                color: #94a3b8;
                background-color: rgba(7, 15, 27, 140);
                border: 1px dashed rgba(56, 189, 248, 80);
                border-radius: 8px;
                padding: 36px;
            }
            QPushButton {
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(26, 45, 68, 210),
                    stop:1 rgba(16, 30, 48, 210)
                );
                color: #cbd5e1;
                border: 1px solid rgba(56, 189, 248, 65);
                border-radius: 6px;
                padding: 7px 14px;
                font-family: "Bahnschrift", "Segoe UI", sans-serif;
                font-size: 14px;
                font-weight: 600;
                letter-spacing: 0.4px;
            }
            QPushButton:checked {
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(14, 140, 185, 225),
                    stop:1 rgba(10, 92, 130, 225)
                );
                color: #ffffff;
                border: 1px solid #7dd3fc;
            }
            QPushButton:hover {
                border-color: #38bdf8;
                color: #ffffff;
            }
            #CloseButton {
                padding: 0px;
                font-size: 14px;
                border-radius: 6px;
                background: rgba(15, 28, 46, 180);
            }
            #CloseButton:hover {
                background: rgba(220, 38, 38, 175);
                border-color: #f87171;
            }
            QComboBox, QLineEdit {
                background-color: rgba(11, 24, 40, 225);
                color: #f1f5f9;
                border: 1px solid rgba(56, 189, 248, 75);
                border-radius: 6px;
                padding: 6px 11px;
                font-family: "Bahnschrift", "Segoe UI", sans-serif;
                font-size: 14px;
            }
            QComboBox:hover, QLineEdit:focus {
                border-color: #38bdf8;
            }
            QComboBox:disabled {
                color: #475569;
                border-color: rgba(56, 189, 248, 25);
                background-color: rgba(9, 18, 30, 140);
            }
            #ZoneToggleBar {
                background-color: rgba(8, 18, 32, 210);
                border: 1px solid rgba(56, 189, 248, 65);
                border-radius: 6px;
            }
            #ZoneBtnSurface, #ZoneBtnAll, #ZoneBtnUnderwater {
                background: transparent;
                color: #94a3b8;
                border: 1px solid transparent;
                border-radius: 4px;
                padding: 1px 6px;
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 0.5px;
            }
            #ZoneBtnSurface:hover, #ZoneBtnAll:hover, #ZoneBtnUnderwater:hover {
                color: #e2e8f0;
                background: rgba(56, 189, 248, 28);
            }
            #ZoneBtnSurface:checked {
                background: rgba(22, 163, 74, 175);
                color: #ecfdf5;
                border: 1px solid #4ade80;
            }
            #ZoneBtnAll:checked {
                background: rgba(14, 116, 144, 195);
                color: #f0f9ff;
                border: 1px solid #38bdf8;
            }
            #ZoneBtnUnderwater:checked {
                background: rgba(37, 99, 235, 175);
                color: #e0f2fe;
                border: 1px solid #60a5fa;
            }
            #MergeGroup {
                background-color: transparent;
                border: 1.5px solid transparent;
                border-radius: 8px;
            }
            #MergeGroup[merged="true"] {
                background-color: rgba(16, 185, 129, 32);
                border: 1.5px solid rgba(52, 211, 153, 210);
                border-radius: 8px;
            }
            #IslandCombo[merged="false"] {
                border: 1.5px solid rgba(56, 189, 248, 75);
            }
            #IslandCombo2[merged="false"] {
                color: #94a3b8;
                border: 1.5px dashed rgba(56, 189, 248, 60);
                background-color: rgba(11, 24, 40, 155);
            }
            #IslandCombo2[merged="false"]:hover {
                color: #e2e8f0;
                border-color: rgba(56, 189, 248, 160);
            }
            #IslandCombo[merged="true"], #IslandCombo2[merged="true"] {
                color: #ecfdf5;
                border: 1.5px solid #34d399;
                background-color: rgba(6, 48, 42, 215);
            }
            #IslandCombo:disabled, #IslandCombo2:disabled {
                color: #475569;
                border: 1.5px solid rgba(56, 189, 248, 25);
                background-color: rgba(9, 18, 30, 140);
            }
            #MergeButton:checked {
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(16, 185, 129, 235),
                    stop:1 rgba(5, 122, 85, 240)
                );
                color: #ffffff;
                border: 1.5px solid #6ee7b7;
            }
            #TierCombo[filtered="false"], #SearchInput[filtered="false"] {
                border: 1.5px solid rgba(56, 189, 248, 75);
            }
            #TierCombo[filtered="true"], #SearchInput[filtered="true"] {
                color: #fef3c7;
                border: 1.5px solid #f59e0b;
                background-color: rgba(120, 53, 15, 175);
            }
            #TierCombo[filtered="true"]:hover, #SearchInput[filtered="true"]:focus {
                border-color: #fbbf24;
            }
            QToolTip {
                background-color: #0b1829;
                color: #e0f2fe;
                border: 1px solid #38bdf8;
                padding: 6px 8px;
                font-family: "Bahnschrift", "Segoe UI", sans-serif;
                font-size: 12px;
            }
            QComboBox::drop-down {
                border: none;
                width: 24px;
            }
            QComboBox QAbstractItemView {
                background-color: #0b1829;
                color: #e2e8f0;
                border: 1px solid #38bdf8;
                selection-background-color: #0e7490;
                selection-color: #ffffff;
                outline: none;
                padding: 4px;
            }
            QTableWidget {
                background-color: rgba(7, 15, 27, 110);
                color: #f1f5f9;
                border: 1px solid rgba(56, 189, 248, 50);
                border-radius: 8px;
                font-family: "Bahnschrift", "Segoe UI", sans-serif;
                font-size: 16px;
            }
            QHeaderView::section {
                background: qlineargradient(
                    x1:0, y1:0, x2:0, y2:1,
                    stop:0 rgba(18, 42, 68, 225),
                    stop:1 rgba(12, 28, 48, 225)
                );
                color: #7dd3fc;
                border: none;
                border-bottom: 1.5px solid rgba(56, 189, 248, 110);
                padding: 10px 12px;
                font-family: "Bahnschrift", "Segoe UI", sans-serif;
                font-size: 13px;
                font-weight: 700;
                letter-spacing: 0.8px;
            }
            QHeaderView::section:hover {
                background: rgba(14, 116, 144, 185);
                color: #ffffff;
            }
            QTableWidget::item {
                padding: 6px 12px;
                border-bottom: 1px solid rgba(56, 189, 248, 30);
            }
            QScrollBar:vertical {
                background: rgba(10, 20, 34, 140);
                width: 9px;
                margin: 4px 2px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: rgba(56, 189, 248, 130);
                min-height: 28px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(125, 211, 252, 220);
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            """
        )

    def _update_merge_visuals(self) -> None:
        active = (self._mode != "global") and self.btn_merge.isChecked()
        state = "true" if active else "false"
        self.btn_merge.setText("⇄ Merged" if active else "+ Merge")
        for widget in (self.merge_group, self.island_combo, self.island_combo_2):
            widget.setProperty("merged", state)
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def _set_mode(self, mode: str) -> None:
        self._mode = mode
        is_global = mode == "global"
        self.btn_global.blockSignals(True)
        self.btn_global.setChecked(is_global)
        self.btn_global.blockSignals(False)
        self.island_combo.setEnabled(not is_global)
        self.btn_merge.setEnabled(not is_global)
        self.island_combo_2.setEnabled(not is_global)
        self._update_merge_visuals()
        self._render_table()
        if self.live_reader is not None and self.isVisible():
            self.refresh_data()

    def _on_global_toggled(self, checked: bool) -> None:
        self._set_mode("global" if checked else "island")

    def _on_merge_toggled(self, checked: bool) -> None:
        self._update_merge_visuals()
        self._render_table()
        if self.live_reader is not None and self.isVisible() and self._mode == "island":
            self.refresh_data()

    def _on_island_changed(self) -> None:
        self._render_table()
        if self.live_reader is not None and self.isVisible() and self._mode == "island":
            self.refresh_data()

    def _on_island_2_changed(self) -> None:
        if not self.btn_merge.isChecked():
            return
        self._render_table()
        if self.live_reader is not None and self.isVisible() and self._mode == "island":
            self.refresh_data()

    def _on_zone_filter_clicked(self, button: QPushButton) -> None:
        key = str(button.property("zoneKey") or "all")
        if key == self._zone_filter:
            return
        self._zone_filter = key
        self._sync_island_combos()
        self._render_table()
        if self.live_reader is not None and self.isVisible():
            self.refresh_data()

    def _filtered_snapshot_islands(self) -> list:
        if not self._last_snapshot:
            return []
        islands = list(self._last_snapshot.islands)
        if self._zone_filter == "surface":
            islands = [i for i in islands if not i.is_underwater]
        elif self._zone_filter == "underwater":
            islands = [i for i in islands if i.is_underwater]
        islands.sort(key=lambda isl: (0 if not isl.is_underwater else 1, isl.name.lower()))
        return islands

    def _sync_island_combos(self) -> None:
        if not self._last_snapshot:
            return
        visible_islands = self._filtered_snapshot_islands()
        new_islands = [(isl.island_id, isl.name, isl.is_underwater) for isl in visible_islands]
        old_islands = [
            (self.island_combo.itemData(i), self.island_combo.itemText(i))
            for i in range(self.island_combo.count())
        ]
        if [(i, n) for i, n, _ in new_islands] == old_islands:
            return

        new_ids = [i for i, _, _ in new_islands]
        old_ids = [i for i, _ in old_islands]

        # Fast in-place label update when the island IDs and order are unchanged (e.g. only
        # population numbers ticked): never calls clear(), so dropdown scroll never resets!
        if new_ids == old_ids and len(new_ids) > 0:
            for combo in (self.island_combo, self.island_combo_2):
                combo.blockSignals(True)
                for idx, (_, isl_name, _) in enumerate(new_islands):
                    if combo.itemText(idx) != isl_name:
                        combo.setItemText(idx, isl_name)
                combo.blockSignals(False)
            return

        # If the user currently has either island dropdown open and scrolling, defer full
        # structural rebuild until the popup closes so navigation is never interrupted.
        if self.island_combo.view().isVisible() or self.island_combo_2.view().isVisible():
            return

        current_id_1 = self.island_combo.currentData()
        current_id_2 = self.island_combo_2.currentData()
        # Populate primary island selector first
        self.island_combo.blockSignals(True)
        self.island_combo.clear()
        for isl_id, isl_name, is_uw in new_islands:
            self.island_combo.addItem(get_island_zone_icon(is_uw), isl_name, isl_id)
        target_id_1 = current_id_1 or self._last_snapshot.selected_island_id
        idx1 = self.island_combo.findData(target_id_1) if target_id_1 else -1
        if idx1 >= 0:
            self.island_combo.setCurrentIndex(idx1)
        elif self.island_combo.count() > 0:
            self.island_combo.setCurrentIndex(0)
        self.island_combo.blockSignals(False)

        # Populate secondary merge selector, defaulting to a different island than primary
        chosen_id_1 = self.island_combo.currentData()
        self.island_combo_2.blockSignals(True)
        self.island_combo_2.clear()
        for isl_id, isl_name, is_uw in new_islands:
            self.island_combo_2.addItem(get_island_zone_icon(is_uw), isl_name, isl_id)
        idx2 = self.island_combo_2.findData(current_id_2) if current_id_2 else -1
        if idx2 >= 0:
            self.island_combo_2.setCurrentIndex(idx2)
        elif self.island_combo_2.count() > 1:
            alt = next(
                (i for i in range(self.island_combo_2.count()) if self.island_combo_2.itemData(i) != chosen_id_1),
                0,
            )
            self.island_combo_2.setCurrentIndex(alt)
        elif self.island_combo_2.count() > 0:
            self.island_combo_2.setCurrentIndex(0)
        self.island_combo_2.blockSignals(False)

    def _on_search_text_changed(self) -> None:
        if self._animate_details:
            self._search_debounce.start()
        else:
            self._on_filter_changed()

    def _on_filter_changed(self) -> None:
        tier_active = bool(self.tier_combo.currentData())
        search_active = bool(self.search_input.text().strip())
        for widget, active in (
            (self.tier_combo, tier_active),
            (self.search_input, search_active),
        ):
            state = "true" if active else "false"
            if widget.property("filtered") != state:
                widget.setProperty("filtered", state)
                widget.style().unpolish(widget)
                widget.style().polish(widget)
        self._render_table()

    def _stop_detail_anim(self, good_id: str) -> None:
        anim = self._detail_anims.pop(good_id, None)
        if anim is not None:
            anim.stop()
            anim.deleteLater()

    def _animate_detail_row(
        self,
        good_id: str,
        detail_row: int,
        start_h: int,
        end_h: int,
        duration_ms: int,
        easing: QEasingCurve.Type,
        on_finished=None,
    ) -> None:
        self._stop_detail_anim(good_id)
        anim = QVariantAnimation(self)
        anim.setDuration(duration_ms)
        anim.setStartValue(start_h)
        anim.setEndValue(end_h)
        anim.setEasingCurve(easing)

        def _on_val(val) -> None:
            if 0 <= detail_row < self.table.rowCount():
                self.table.setRowHeight(detail_row, max(0, int(val)))

        def _on_done() -> None:
            self._detail_anims.pop(good_id, None)
            anim.deleteLater()
            if on_finished is not None:
                on_finished()

        anim.valueChanged.connect(_on_val)
        anim.finished.connect(_on_done)
        self._detail_anims[good_id] = anim
        anim.start()

    def _sync_layout_sig_after_toggle(self) -> None:
        if self._last_row_ids is not None:
            self._last_row_ids = tuple(
                (gid, gid in self._expanded_goods) for gid, _ in self._last_row_ids
            )
        self._last_render_key = None

    def _toggle_good_expanded(self, good_id: str) -> None:
        good_row = next(
            (r for r, gid in self._row_to_good_id.items() if gid == good_id),
            None,
        )
        if good_id in self._expanded_goods:
            if good_row is not None and (good_row + 1) < self.table.rowCount():
                detail_row = good_row + 1
                badge = self.table.cellWidget(good_row, 0)
                if isinstance(badge, ProductBadgeWidget):
                    badge.set_expanded(False)

                def _finish_collapse() -> None:
                    # Re-resolve current row index in case another row toggled concurrently
                    cur_good_row = next(
                        (r for r, gid in self._row_to_good_id.items() if gid == good_id),
                        None,
                    )
                    self._expanded_goods.discard(good_id)
                    if cur_good_row is not None and (cur_good_row + 1) < self.table.rowCount():
                        d_row = cur_good_row + 1
                        self.table.removeRow(d_row)
                        self._row_to_good_id = {
                            (r - 1 if r > d_row else r): gid
                            for r, gid in self._row_to_good_id.items()
                        }
                        self._sync_layout_sig_after_toggle()
                    else:
                        self._last_render_key = None
                        self._last_row_ids = None
                        self._render_table()

                if self._animate_details:
                    cur_h = self.table.rowHeight(detail_row)
                    if cur_h > 2:
                        self._animate_detail_row(
                            good_id=good_id,
                            detail_row=detail_row,
                            start_h=cur_h,
                            end_h=0,
                            duration_ms=155,
                            easing=QEasingCurve.Type.InCubic,
                            on_finished=_finish_collapse,
                        )
                        return
                self._stop_detail_anim(good_id)
                _finish_collapse()
                return

            self._stop_detail_anim(good_id)
            self._expanded_goods.discard(good_id)
            self._last_render_key = None
            self._last_row_ids = None
            self._render_table()
            return

        # Expanding: insert only 1 detail row in-place (zero rebuild of existing table rows!)
        self._stop_detail_anim(good_id)
        bal = self._last_balances.get(good_id)
        if good_row is not None and bal is not None:
            badge = self.table.cellWidget(good_row, 0)
            if isinstance(badge, ProductBadgeWidget):
                badge.set_expanded(True)
            detail_row = good_row + 1
            detail = DetailBreakdownWidget(
                producers=bal.producers,
                consumers=bal.consumers,
            )
            target_h = detail.preferred_height()
            self.table.insertRow(detail_row)
            self.table.setSpan(detail_row, 0, 1, 6)
            self.table.setCellWidget(detail_row, 0, detail)
            self._expanded_goods.add(good_id)
            self._row_to_good_id = {
                (r + 1 if r >= detail_row else r): gid
                for r, gid in self._row_to_good_id.items()
            }
            self._sync_layout_sig_after_toggle()
            if self._animate_details:
                self.table.setRowHeight(detail_row, 1)
                self._animate_detail_row(
                    good_id=good_id,
                    detail_row=detail_row,
                    start_h=1,
                    end_h=target_h,
                    duration_ms=185,
                    easing=QEasingCurve.Type.OutCubic,
                )
            else:
                self.table.setRowHeight(detail_row, target_h)
            return

        self._expanded_goods.add(good_id)
        self._pending_anim_expand = good_id if self._animate_details else None
        self._last_render_key = None
        self._last_row_ids = None
        self._render_table()

    def _on_table_cell_clicked(self, row: int, col: int) -> None:
        if col != 0:
            return
        good_id = self._row_to_good_id.get(row)
        if good_id:
            self._toggle_good_expanded(good_id)

    def _on_manual_rescan(self) -> None:
        if self.live_reader is not None and hasattr(self.live_reader, "trigger_rescan"):
            self.live_reader.trigger_rescan(force_full=True)
        self.refresh_data()

    def reload_icons(self) -> None:
        """Force full table rebuild after on-demand icon extraction finishes."""
        self._last_render_key = None
        self._last_row_ids = None
        self._render_table()

    def apply_config(self, new_config: AppConfig) -> None:
        """Apply updated settings live without restarting the overlay."""
        self.config = new_config
        self.setWindowOpacity(new_config.opacity)
        self._timer.setInterval(max(500, new_config.refresh_interval_ms))
        self.footer_left.setText(
            f"HOTKEY: {new_config.hotkey}   •   DRAG HEADER TO MOVE   •   GREEN/ORANGE: PROD  •  RED/PURPLE: CONS"
        )
        screen = QGuiApplication.primaryScreen()
        if screen is not None and new_config.screen_coverage > 0:
            avail = screen.availableGeometry()
            w = min(avail.width(), max(960, int(avail.width() * new_config.screen_coverage)))
            h = min(avail.height(), max(560, int(avail.height() * new_config.screen_coverage)))
            self.resize(w, h)
            self.move(self._clamp_to_screen(self.pos()))
            self._apply_responsive_column_widths()
        if self.live_reader is not None and hasattr(self.live_reader, "process_name"):
            self.live_reader.process_name = new_config.target_process

    def _tick_refresh_clock(self) -> None:
        if not self.isVisible():
            return
        scanning = bool(
            self._poll_in_flight
            or (self.live_reader is not None and getattr(self.live_reader, "is_scanning", False))
        )
        progress = (
            float(getattr(self.live_reader, "scan_progress", 0.0))
            if self.live_reader is not None
            else 0.0
        )
        self.refresh_clock.set_state(progress=progress, scanning=scanning)
        if (
            self.empty_state_label.isVisible()
            and self._poll_in_flight
            and self.live_reader is not None
            and (self._last_snapshot is None or self._last_snapshot.source == "waiting")
            and getattr(self.live_reader, "initial_scan_progress", 0.0) > 0.0
        ):
            pct = int(getattr(self.live_reader, "initial_scan_progress", 0.0) * 100)
            self.empty_state_label.setText(
                f"CONNECTING TO ANNO 2070...\n\n"
                f"Scanning game memory...  {pct}%"
            )

    def _apply_responsive_column_widths(self) -> None:
        """Scale fixed column widths cleanly for 720p/768p/1080p/1440p/4K screens."""
        w = self.width()
        if w < 1200:
            self.table.setColumnWidth(0, 275)
            self.table.setColumnWidth(2, 118)
            self.table.setColumnWidth(3, 118)
            self.table.setColumnWidth(4, 92)
            self.table.setColumnWidth(5, 116)
        else:
            self.table.setColumnWidth(0, 315)
            self.table.setColumnWidth(2, 142)
            self.table.setColumnWidth(3, 142)
            self.table.setColumnWidth(4, 112)
            self.table.setColumnWidth(5, 134)

    def _on_header_clicked(self, col: int) -> None:
        if col not in (0, 2, 3, 4, 5):
            return
        if self._sort_col != col:
            self._sort_col = col
            self._sort_desc = col != 0  # Numbers: highest first; Name: A-Z first
        elif self._sort_desc:
            self._sort_desc = False
        else:
            self._sort_col = None  # 3rd click restores default sorting
        self._update_header_arrows()
        self._render_table()

    def _update_header_arrows(self) -> None:
        labels = []
        for idx, text in enumerate(self._base_headers):
            if idx == self._sort_col:
                arrow = "▼" if self._sort_desc else "▲"
                labels.append(f"{text} {arrow}")
            elif idx in (0, 2, 3, 4, 5):
                # Reserve space for the arrow so header text never shifts
                labels.append(f"{text} \u2003")
            else:
                labels.append(text)
        self.table.setHorizontalHeaderLabels(labels)

    def toggle_visibility(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            if self.live_reader is not None and hasattr(self.live_reader, "trigger_rescan"):
                self.live_reader.trigger_rescan()
            self.refresh_data()

    def _selected_island_ids(self) -> set[str] | None:
        if self._mode == "global":
            return None
        ids: set[str] = set()
        id1 = self.island_combo.currentData()
        if id1:
            ids.add(id1)
        if self.btn_merge.isChecked():
            id2 = self.island_combo_2.currentData()
            if id2:
                ids.add(id2)
        return ids or None

    def _fetch_snapshot(self, target_island_ids: set[str] | None = None) -> GameSnapshot:
        reader = (
            self.live_reader
            if self.live_reader is not None and self.live_reader.is_available()
            else self.fallback_reader
        )
        if reader is None:
            if self.live_reader is not None and getattr(self.live_reader, "unsupported_reason", None):
                return GameSnapshot(selected_island_id=None, islands=[], source="unsupported")
            return GameSnapshot(selected_island_id=None, islands=[], source="waiting")
        try:
            if target_island_ids is not None and hasattr(reader, "read_snapshot"):
                try:
                    return reader.read_snapshot(target_island_ids=target_island_ids)  # type: ignore[call-arg]
                except TypeError:
                    return reader.read_snapshot()
            return reader.read_snapshot()
        except Exception:
            return GameSnapshot(selected_island_id=None, islands=[], source="waiting")

    def refresh_data(self, sync: bool = False) -> None:
        target_ids = self._selected_island_ids()
        if sync:
            self._apply_snapshot(self._fetch_snapshot(target_island_ids=target_ids))
            return
        if not self.isVisible() or self._poll_in_flight:
            return
        self._poll_in_flight = True

        def _worker() -> None:
            try:
                snap = self._fetch_snapshot(target_island_ids=target_ids)
                self._snapshot_ready.emit(snap)
            finally:
                self._poll_in_flight = False

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_snapshot(self, snapshot: GameSnapshot) -> None:
        self._last_snapshot = snapshot

        is_live = snapshot.source == "live" and bool(snapshot.islands)
        if is_live:
            badge_text = "LIVE (Anno5.exe)"
        elif snapshot.source == "live":
            badge_text = "NO SAVE LOADED"
        elif snapshot.source == "mock":
            badge_text = "TEST MODE"
        elif snapshot.source == "unsupported":
            badge_text = "UNSUPPORTED"
        else:
            badge_text = "WAITING GAME"

        if self.source_badge.text() != badge_text:
            self.source_badge.setText(badge_text)
            self.source_badge.setProperty("live", "true" if is_live else "false")
            self.source_badge.style().unpolish(self.source_badge)
            self.source_badge.style().polish(self.source_badge)

        has_data = bool(snapshot.islands)
        self.table.setVisible(has_data)
        self.empty_state_label.setVisible(not has_data)
        if not has_data:
            if snapshot.source == "live":
                self.empty_state_label.setText(
                    "ANNO 2070 DETECTED  —  NO ACTIVE SAVE\n\n"
                    "Load a game or start a match to display live production & consumption telemetry."
                )
            elif snapshot.source == "unsupported":
                reason = getattr(
                    self.live_reader,
                    "unsupported_reason",
                    "Unsupported Anno5.exe build — official 64-bit version required.",
                )
                self.empty_state_label.setText(f"UNSUPPORTED GAME BUILD\n\n{reason}")
            else:
                self.empty_state_label.setText(
                    "WAITING FOR ANNO 2070 (Anno5.exe)\n\n"
                    "Launch the game and load a save to display live production & consumption telemetry."
                )

        self._sync_island_combos()

        self.footer_right.setText(f"UPDATED: {datetime.now().strftime('%H:%M:%S')}")
        self._render_table()

    def _render_table(self) -> None:
        if not self._last_snapshot or self._detail_anims:
            return

        is_live = self._last_snapshot.source == "live"
        apply_eco = not is_live
        visible_islands = self._filtered_snapshot_islands()

        balances: List[GoodBalance] = []
        if self._mode == "global":
            scoped_snap = GameSnapshot(
                selected_island_id=None,
                islands=visible_islands,
                source=self._last_snapshot.source,
            )
            balances = calculate_global_balance(
                scoped_snap, self.db, apply_eco_modifier=apply_eco
            )
        elif self.btn_merge.isChecked():
            id1 = self.island_combo.currentData()
            id2 = self.island_combo_2.currentData()
            selected_ids = {x for x in (id1, id2) if x}
            merged_islands = [
                i for i in visible_islands if i.island_id in selected_ids
            ]
            if merged_islands:
                merged_snap = GameSnapshot(
                    selected_island_id=None,
                    islands=merged_islands,
                    source=self._last_snapshot.source,
                )
                balances = calculate_global_balance(
                    merged_snap, self.db, apply_eco_modifier=apply_eco
                )
        else:
            sel_id = self.island_combo.currentData()
            island = next(
                (i for i in visible_islands if i.island_id == sel_id),
                visible_islands[0] if visible_islands else None,
            )
            if island:
                balances = calculate_island_balance(
                    island, self.db, apply_eco_modifier=apply_eco
                )

        selected_tier = self.tier_combo.currentData()
        if selected_tier == -1:
            balances = [
                b for b in balances if not self._good_tiers.get(b.good_id)
            ]
        elif selected_tier:
            balances = [
                b for b in balances if selected_tier in self._good_tiers.get(b.good_id, ())
            ]

        query = self.search_input.text().strip().lower()
        if query:
            balances = [
                b
                for b in balances
                if query in b.name.lower() or query in b.name_pt.lower()
            ]

        if self._sort_col is not None:
            key_map = {
                0: lambda b: (b.name_pt if self.config.language == "pt" else b.name).lower(),
                2: lambda b: b.production_per_min,
                3: lambda b: b.consumption_per_min,
                4: lambda b: b.net_per_min,
                5: lambda b: b.stock,
            }
            balances.sort(key=key_map[self._sort_col], reverse=self._sort_desc)

        self._last_balances = {b.good_id: b for b in balances}
        render_key = tuple(
            (
                b.good_id,
                b.production_per_min,
                b.potential_production_per_min,
                b.consumption_per_min,
                b.potential_consumption_per_min,
                b.net_per_min,
                b.stock,
                b.stock_capacity,
                b.active_buildings,
                b.total_buildings,
                b.good_id in self._expanded_goods,
                b.producers if b.good_id in self._expanded_goods else (),
                b.consumers if b.good_id in self._expanded_goods else (),
            )
            for b in balances
        )
        if render_key == self._last_render_key:
            return
        self._last_render_key = render_key

        layout_sig = tuple((b.good_id, b.good_id in self._expanded_goods) for b in balances)
        bold_font = QFont("Bahnschrift", 13, QFont.Weight.Bold)
        total_rows = len(balances) + sum(
            1 for b in balances if b.good_id in self._expanded_goods
        )

        # Fast in-place update whenever row order & expanded set are unchanged (EVEN when
        # detail panels are open — prevents destroying/recreating 200+ widgets every 2s!)
        if (
            layout_sig == self._last_row_ids
            and self.table.rowCount() == total_rows
        ):
            row = 0
            for item in balances:
                badge = self.table.cellWidget(row, 0)
                if isinstance(badge, ProductBadgeWidget):
                    badge.set_counts(item.active_buildings, item.total_buildings)
                bar = self.table.cellWidget(row, 1)
                if isinstance(bar, BalanceBarWidget):
                    bar.set_values(
                        item.production_per_min,
                        item.consumption_per_min,
                        item.potential_production_per_min,
                        item.potential_consumption_per_min,
                    )
                prod_w = self.table.cellWidget(row, 2)
                if isinstance(prod_w, ProdCellWidget):
                    prod_w.set_values(
                        item.production_per_min,
                        item.potential_production_per_min,
                    )
                cons_w = self.table.cellWidget(row, 3)
                if isinstance(cons_w, ConsCellWidget):
                    cons_w.set_values(
                        item.consumption_per_min,
                        item.potential_consumption_per_min,
                    )
                sign = "+" if item.net_per_min > 0 else ""
                net_item = self.table.item(row, 4)
                if net_item is not None:
                    net_txt = f"{sign}{item.net_per_min:.2f}"
                    if net_item.text() != net_txt:
                        net_item.setText(net_txt)
                    net_item.setForeground(
                        QColor("#4ade80") if item.net_per_min >= 0 else QColor("#f87171")
                    )
                stk_w = self.table.cellWidget(row, 5)
                if isinstance(stk_w, StockCellWidget):
                    stk_w.set_values(
                        item.stock,
                        item.stock_capacity,
                        item.net_per_min,
                        item.consumption_per_min,
                    )
                row += 1
                if item.good_id in self._expanded_goods:
                    cur_detail = self.table.cellWidget(row, 0)
                    new_key = (item.producers, item.consumers)
                    if not isinstance(cur_detail, DetailBreakdownWidget) or cur_detail.data_key != new_key:
                        detail = DetailBreakdownWidget(
                            producers=item.producers,
                            consumers=item.consumers,
                        )
                        self.table.setCellWidget(row, 0, detail)
                        self.table.setRowHeight(row, detail.preferred_height())
                    row += 1
            return

        self._last_row_ids = layout_sig
        self._row_to_good_id.clear()

        scroll_val = self.table.verticalScrollBar().value()
        self.table.setUpdatesEnabled(False)
        self.table.clearSpans()
        self.table.clearContents()
        self.table.setRowCount(total_rows)

        anim_expand_target: tuple[str, int, int] | None = None
        row = 0
        for item in balances:
            is_expanded = item.good_id in self._expanded_goods
            self._row_to_good_id[row] = item.good_id

            label = item.name_pt if self.config.language == "pt" else item.name
            icon = get_good_icon(item.good_id, item.category)

            badge = ProductBadgeWidget(
                icon=icon,
                label=label,
                category=item.category,
                active_buildings=item.active_buildings,
                total_buildings=item.total_buildings,
                expanded=is_expanded,
            )
            badge.clicked.connect(lambda gid=item.good_id: self._toggle_good_expanded(gid))
            bar = BalanceBarWidget(
                production=item.production_per_min,
                consumption=item.consumption_per_min,
                potential_production=item.potential_production_per_min,
                potential_consumption=item.potential_consumption_per_min,
            )
            prod_widget = ProdCellWidget(
                actual=item.production_per_min,
                potential=item.potential_production_per_min,
            )
            cons_widget = ConsCellWidget(
                actual=item.consumption_per_min,
                potential=item.potential_consumption_per_min,
            )
            stk_widget = StockCellWidget(
                stock=item.stock,
                capacity=item.stock_capacity,
                net_per_min=item.net_per_min,
                consumption_per_min=item.consumption_per_min,
            )

            sign = "+" if item.net_per_min > 0 else ""
            net_item = QTableWidgetItem(f"{sign}{item.net_per_min:.2f}")
            net_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )

            net_item.setFont(bold_font)
            net_item.setForeground(
                QColor("#4ade80") if item.net_per_min >= 0 else QColor("#f87171")
            )

            self.table.setRowHeight(row, 60)
            self.table.setCellWidget(row, 0, badge)
            self.table.setCellWidget(row, 1, bar)
            self.table.setCellWidget(row, 2, prod_widget)
            self.table.setCellWidget(row, 3, cons_widget)
            self.table.setItem(row, 4, net_item)
            self.table.setCellWidget(row, 5, stk_widget)
            row += 1

            if is_expanded:
                detail = DetailBreakdownWidget(
                    producers=item.producers,
                    consumers=item.consumers,
                )
                target_h = detail.preferred_height()
                self.table.setSpan(row, 0, 1, 6)
                self.table.setCellWidget(row, 0, detail)
                if self._pending_anim_expand == item.good_id and self._animate_details:
                    self.table.setRowHeight(row, 1)
                    anim_expand_target = (item.good_id, row, target_h)
                    self._pending_anim_expand = None
                else:
                    self.table.setRowHeight(row, target_h)
                row += 1

        self.table.verticalScrollBar().setValue(scroll_val)
        self.table.setUpdatesEnabled(True)

        if anim_expand_target is not None:
            gid, d_row, d_h = anim_expand_target
            self._animate_detail_row(
                good_id=gid,
                detail_row=d_row,
                start_h=1,
                end_h=d_h,
                duration_ms=190,
                easing=QEasingCurve.Type.OutCubic,
            )

    def _clamp_to_screen(self, pos: QPoint) -> QPoint:
        """Keep the overlay window completely inside the active monitor's available area."""
        screen = (
            QGuiApplication.screenAt(pos + QPoint(self.width() // 2, self.height() // 2))
            or QGuiApplication.primaryScreen()
        )
        if screen is None:
            return pos
        avail = screen.availableGeometry()
        min_x = avail.left()
        min_y = avail.top()
        max_x = max(min_x, avail.right() - self.width() + 1)
        max_y = max(min_y, avail.bottom() - self.height() + 1)
        return QPoint(
            max(min_x, min(pos.x(), max_x)),
            max(min_y, min(pos.y(), max_y)),
        )

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            target = event.globalPosition().toPoint() - self._drag_pos
            self.move(self._clamp_to_screen(target))
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if self._drag_pos is not None:
            pos = self.pos()
            save_window_position(pos.x(), pos.y())
        self._drag_pos = None
        super().mouseReleaseEvent(event)
