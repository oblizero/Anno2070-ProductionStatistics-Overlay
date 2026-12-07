"""Anno 2070-themed HUD widgets for resource badges and telemetry supply/demand bars."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from core.calculator.engine import BreakdownEntry, format_stock_eta

_CATEGORY_ACCENT = {
    "Food": "#34d399",
    "Drink": "#38bdf8",
    "Lifestyle": "#c084fc",
    "Feel-good": "#fb923c",
    "Scientific": "#22d3ee",
    "Construction": "#f59e0b",
    "Industrial": "#94a3b8",
    "Intermediate": "#a3e635",
}


_FONT_BADGE_NAME = QFont("Bahnschrift", 13, QFont.Weight.DemiBold)
_FONT_BADGE_CAT = QFont("Bahnschrift", 8, QFont.Weight.Normal)
_FONT_BADGE_COUNT = QFont("Bahnschrift", 11, QFont.Weight.Bold)
_FONT_BADGE_CHEV = QFont("Segoe UI", 12, QFont.Weight.Bold)
_FONT_CELL_NUM = QFont("Bahnschrift", 12, QFont.Weight.DemiBold)
_FONT_CELL_ETA = QFont("Bahnschrift", 9, QFont.Weight.Normal)


class ProductBadgeWidget(QWidget):
    """Clickable sci-fi HUD card rendered via native QPainter (zero child QLabels/QSS)."""

    clicked = Signal()

    def __init__(
        self,
        icon: QIcon,
        label: str,
        category: str = "",
        active_buildings: int = 0,
        total_buildings: int = 0,
        expanded: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ProductBadge")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pixmap = icon.pixmap(40, 40)
        self._label = label
        self._category = category.upper() if category else ""
        self._accent = QColor(_CATEGORY_ACCENT.get(category, "#38bdf8"))
        self._expanded = expanded
        self._active = active_buildings
        self._total = max(active_buildings, total_buildings or active_buildings)
        self._count_text = "—"
        self._count_fg = QColor("#475569")
        self._count_bg = QColor(15, 23, 42, 95)
        self._count_border = QColor(71, 85, 105, 65)
        self._last_counts: tuple[int, int] | None = None
        self.set_counts(active_buildings, total_buildings or active_buildings)

    def set_expanded(self, expanded: bool) -> None:
        if self._expanded != expanded:
            self._expanded = expanded
            self.update()

    def set_counts(self, active_buildings: int, total_buildings: int) -> None:
        tot = max(active_buildings, total_buildings)
        key = (active_buildings, tot)
        if key == self._last_counts:
            return
        self._last_counts = key
        self._active = active_buildings
        self._total = tot
        if tot <= 0:
            self._count_text = "—"
            self._count_fg = QColor("#475569")
            self._count_bg = QColor(15, 23, 42, 95)
            self._count_border = QColor(71, 85, 105, 65)
            self.setToolTip("No production buildings on selected scope.")
        elif active_buildings < tot:
            self._count_text = f"{active_buildings}/{tot}"
            self._count_fg = QColor("#fbbf24")
            self._count_bg = QColor(120, 53, 15, 165)
            self._count_border = QColor(245, 158, 11, 180)
            paused = tot - active_buildings
            self.setToolTip(f"{active_buildings} active / {tot} total ({paused} paused).")
        else:
            self._count_text = str(active_buildings)
            self._count_fg = QColor("#7dd3fc")
            self._count_bg = QColor(12, 46, 74, 175)
            self._count_border = QColor(56, 189, 248, 110)
            self.setToolTip(f"{active_buildings} active buildings.")
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        x0, y0 = 6.0, 4.0
        cw = max(10.0, self.width() - 14.0)
        ch = max(10.0, self.height() - 8.0)

        # Card background gradient + rounded border
        card_path = QPainterPath()
        card_path.addRoundedRect(x0, y0, cw, ch, 6.0, 6.0)
        grad = QLinearGradient(x0, y0, x0 + cw, y0)
        grad.setColorAt(0.0, QColor(17, 38, 62, 235))
        grad.setColorAt(1.0, QColor(11, 25, 42, 224))
        painter.fillPath(card_path, grad)

        border_col = QColor("#38bdf8") if self._expanded else QColor(56, 189, 248, 85)
        painter.setPen(QPen(border_col, 1.0))
        painter.drawPath(card_path)

        # Left category accent stripe
        painter.save()
        painter.setClipPath(card_path)
        painter.fillRect(QRectF(x0, y0, 3.0, ch), self._accent)
        painter.restore()

        # Resource icon (40x40)
        ix = int(x0 + 9)
        iy = int(y0 + (ch - 40) / 2)
        painter.drawPixmap(ix, iy, 40, 40, self._pixmap)

        # Inline building count pill (40x24)
        px = ix + 48.0
        py = y0 + (ch - 24.0) / 2.0
        pill = QPainterPath()
        pill.addRoundedRect(px, py, 40.0, 24.0, 4.0, 4.0)
        painter.fillPath(pill, self._count_bg)
        painter.setPen(QPen(self._count_border, 1.0))
        painter.drawPath(pill)
        painter.setFont(_FONT_BADGE_COUNT)
        painter.setPen(self._count_fg)
        painter.drawText(QRectF(px, py, 40.0, 24.0), Qt.AlignmentFlag.AlignCenter, self._count_text)

        # Resource name + category
        tx = px + 48.0
        tw = max(20.0, (x0 + cw) - tx - 24.0)
        if self._category:
            painter.setFont(_FONT_BADGE_NAME)
            painter.setPen(QColor("#f8fafc"))
            painter.drawText(
                QRectF(tx, y0 + 5.0, tw, 24.0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._label,
            )
            painter.setFont(_FONT_BADGE_CAT)
            painter.setPen(self._accent)
            painter.drawText(
                QRectF(tx, y0 + 28.0, tw, 16.0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._category,
            )
        else:
            painter.setFont(_FONT_BADGE_NAME)
            painter.setPen(QColor("#f8fafc"))
            painter.drawText(
                QRectF(tx, y0, tw, ch),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._label,
            )

        # Expand/collapse chevron
        painter.setFont(_FONT_BADGE_CHEV)
        painter.setPen(QColor("#38bdf8") if self._expanded else QColor("#64748b"))
        painter.drawText(
            QRectF(x0 + cw - 22.0, y0, 18.0, ch),
            Qt.AlignmentFlag.AlignCenter,
            "▾" if self._expanded else "▸",
        )
        painter.end()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()


class _DualRateCellWidget(QWidget):
    """Base native-QPainter 'X / Y' colored rate cell (zero QLabels/HTML/QSS)."""

    def __init__(
        self,
        actual: float,
        potential: float,
        actual_hex: str,
        potential_hex: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._actual_col = QColor(actual_hex)
        self._pot_col = QColor(potential_hex)
        self._muted_col = QColor("#64748b")
        self._zero_act_col = QColor("#94a3b8")
        self._actual: float = -1.0
        self._potential: float = -1.0
        self._a_str = "0.00"
        self._p_str = "0.00"
        self.set_values(actual, potential)

    @staticmethod
    def _fmt(val: float) -> str:
        return f"{val:.1f}" if val >= 100.0 else f"{val:.2f}"

    def set_values(self, actual: float, potential: float) -> None:
        a = max(0.0, actual)
        p = max(a, potential)
        if a == self._actual and p == self._potential:
            return
        self._actual = a
        self._potential = p
        self._a_str = self._fmt(a)
        self._p_str = self._fmt(p)
        self.setToolTip(f"Actual: {a:.2f} t/min  |  Max Potential: {p:.2f} t/min")
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setFont(_FONT_CELL_NUM)
        fm = painter.fontMetrics()
        h = self.height()
        right = self.width() - 8

        if self._actual <= 0.0 and self._potential <= 0.0:
            painter.setPen(self._muted_col)
            painter.drawText(
                QRectF(2, 0, right - 2, h),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                "0.00 / 0.00",
            )
            painter.end()
            return

        sep = " / "
        pw = fm.horizontalAdvance(self._p_str)
        sw = fm.horizontalAdvance(sep)
        aw = fm.horizontalAdvance(self._a_str)

        px = right - pw
        sx = px - sw
        ax = sx - aw

        painter.setPen(self._actual_col if self._actual > 0.0 else self._zero_act_col)
        painter.drawText(QRectF(ax, 0, aw + 2, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._a_str)
        painter.setPen(self._muted_col)
        painter.drawText(QRectF(sx, 0, sw + 2, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sep)
        painter.setPen(self._pot_col)
        painter.drawText(QRectF(px, 0, pw + 2, h), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._p_str)
        painter.end()


class ProdCellWidget(_DualRateCellWidget):
    """Compact colored 'X / Y' production cell (green actual / orange max potential)."""

    def __init__(self, actual: float, potential: float, parent: QWidget | None = None) -> None:
        super().__init__(actual, potential, "#4ade80", "#fb923c", parent)


class ConsCellWidget(_DualRateCellWidget):
    """Compact colored 'X / Y' consumption cell (red actual / purple max potential)."""

    def __init__(self, actual: float, potential: float, parent: QWidget | None = None) -> None:
        super().__init__(actual, potential, "#f87171", "#a855f7", parent)


class StockCellWidget(QWidget):
    """Compact two-line native-QPainter stock readout: 'X / Y' on top and ETA below."""

    def __init__(
        self,
        stock: int,
        capacity: int,
        net_per_min: float,
        consumption_per_min: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._key: tuple | None = None
        self._main_text = "—"
        self._main_col = QColor("#64748b")
        self._eta_text = ""
        self._eta_col = QColor("#64748b")
        self.set_values(stock, capacity, net_per_min, consumption_per_min)

    def set_values(
        self,
        stock: int,
        capacity: int,
        net_per_min: float,
        consumption_per_min: float,
    ) -> None:
        eta_txt, eta_col = format_stock_eta(stock, capacity, net_per_min) if capacity > 0 else ("", "#64748b")
        key = (stock, capacity, eta_txt, consumption_per_min > 0)
        if key == self._key:
            return
        self._key = key
        if capacity <= 0:
            self._main_text = "—"
            self._main_col = QColor("#64748b")
            self._eta_text = ""
        else:
            self._main_text = f"{stock} / {capacity}"
            if stock >= capacity:
                self._main_col = QColor("#38bdf8")
            elif stock == 0 and consumption_per_min > 0:
                self._main_col = QColor("#f87171")
            else:
                self._main_col = QColor("#e2e8f0")
            self._eta_text = eta_txt
            self._eta_col = QColor(eta_col)
        self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        w = self.width() - 12
        h = self.height()
        if self._eta_text:
            painter.setFont(_FONT_CELL_NUM)
            painter.setPen(self._main_col)
            painter.drawText(
                QRectF(4, 10, w - 4, 22),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self._main_text,
            )
            painter.setFont(_FONT_CELL_ETA)
            painter.setPen(self._eta_col)
            painter.drawText(
                QRectF(4, 33, w - 4, 16),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self._eta_text,
            )
        else:
            painter.setFont(_FONT_CELL_NUM)
            painter.setPen(self._main_col)
            painter.drawText(
                QRectF(4, 0, w - 4, h),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self._main_text,
            )
        painter.end()


class DetailBreakdownWidget(QWidget):
    """Expandable grouped breakdown of producers and consumers for a resource."""

    def __init__(
        self,
        producers: tuple[BreakdownEntry, ...],
        consumers: tuple[BreakdownEntry, ...],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._row_lines = 0
        self.data_key = (producers, consumers)

        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 4, 16, 8)
        outer.setSpacing(0)

        panel = QWidget(self)
        panel.setObjectName("DetailPanel")
        panel.setStyleSheet(
            """
            #DetailPanel {
                background-color: rgba(8, 19, 34, 232);
                border: 1px solid rgba(56, 189, 248, 85);
                border-left: 3px solid #38bdf8;
                border-radius: 7px;
            }
            """
        )
        outer.addWidget(panel)

        vbox = QVBoxLayout(panel)
        vbox.setContentsMargins(14, 8, 14, 8)
        vbox.setSpacing(4)

        # Producers section
        prod_hdr = QLabel("▲  PRODUCERS", panel)
        prod_hdr.setFont(QFont("Bahnschrift", 10, QFont.Weight.Bold))
        prod_hdr.setStyleSheet("color: #4ade80; letter-spacing: 1.0px; background: transparent;")
        vbox.addWidget(prod_hdr)
        self._row_lines += 1

        if producers:
            for entry in producers:
                vbox.addLayout(self._make_line(entry, is_producer=True, parent=panel))
                self._row_lines += 1
        else:
            empty_p = QLabel("No active producers", panel)
            empty_p.setFont(QFont("Bahnschrift", 11))
            empty_p.setStyleSheet("color: #64748b; padding-left: 10px; background: transparent;")
            vbox.addWidget(empty_p)
            self._row_lines += 1

        # Visual divider separating Production and Consumption
        divider = QFrame(panel)
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: rgba(56, 189, 248, 70); border: none;")
        vbox.addSpacing(4)
        vbox.addWidget(divider)
        vbox.addSpacing(4)

        # Consumers section
        cons_hdr = QLabel("▼  CONSUMERS", panel)
        cons_hdr.setFont(QFont("Bahnschrift", 10, QFont.Weight.Bold))
        cons_hdr.setStyleSheet("color: #f87171; letter-spacing: 1.0px; background: transparent;")
        vbox.addWidget(cons_hdr)
        self._row_lines += 1

        if consumers:
            for entry in consumers:
                vbox.addLayout(self._make_line(entry, is_producer=False, parent=panel))
                self._row_lines += 1
        else:
            empty_c = QLabel("No active consumers", panel)
            empty_c.setFont(QFont("Bahnschrift", 11))
            empty_c.setStyleSheet("color: #64748b; padding-left: 10px; background: transparent;")
            vbox.addWidget(empty_c)
            self._row_lines += 1

    @staticmethod
    def _make_line(entry: BreakdownEntry, is_producer: bool, parent: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setContentsMargins(10, 1, 6, 1)
        row.setSpacing(12)

        # Fixed-width count column (X/Y for buildings, resident count for population)
        if entry.kind == "consumer_pop":
            cnt_text = f"{entry.count:,}"
            cnt_color = "#94a3b8"
        else:
            tot = entry.total_count if entry.total_count > 0 else entry.count
            cnt_text = f"{entry.count}/{tot}"
            cnt_color = "#fbbf24" if entry.count < tot else "#7dd3fc"

        cnt_lbl = QLabel(cnt_text, parent)
        cnt_lbl.setFont(QFont("Bahnschrift", 11, QFont.Weight.Bold))
        cnt_lbl.setStyleSheet(f"color: {cnt_color}; background: transparent;")
        cnt_lbl.setFixedWidth(74)
        cnt_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        # Fixed-width name column (anchored left, never shifts)
        name_lbl = QLabel(entry.label, parent)
        name_lbl.setFont(QFont("Bahnschrift", 11, QFont.Weight.DemiBold))
        name_lbl.setStyleSheet("color: #e2e8f0; background: transparent;")
        name_lbl.setFixedWidth(235)
        name_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        # Fixed-width rate column (close to name, anchored left as a compact telemetry block)
        sign = "+" if is_producer else "-"
        rate_lbl = QLabel(f"{sign}{entry.rate_per_min:.2f} /min", parent)
        rate_lbl.setFont(QFont("Bahnschrift", 11, QFont.Weight.Bold))
        if entry.rate_per_min <= 0:
            rate_color = "#64748b"
        else:
            rate_color = "#4ade80" if is_producer else "#f87171"
        rate_lbl.setStyleSheet(f"color: {rate_color}; background: transparent;")
        rate_lbl.setFixedWidth(105)
        rate_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        row.addWidget(cnt_lbl)
        row.addWidget(name_lbl)
        row.addWidget(rate_lbl)
        row.addStretch()
        return row

    def preferred_height(self) -> int:
        return max(96, 36 + self._row_lines * 24)


class BalanceBarWidget(QWidget):
    """Futuristic dual telemetry bar comparing Production (green/orange) vs Consumption (red/purple)."""

    def __init__(
        self,
        production: float,
        consumption: float,
        potential_production: float = 0.0,
        potential_consumption: float = 0.0,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.production = max(0.0, production)
        self.potential_production = max(self.production, potential_production)
        self.consumption = max(0.0, consumption)
        self.potential_consumption = max(self.consumption, potential_consumption)
        self.setMinimumWidth(140)
        self.setMinimumHeight(40)

    def set_values(
        self,
        production: float,
        consumption: float,
        potential_production: float | None = None,
        potential_consumption: float | None = None,
    ) -> None:
        new_p = max(0.0, production)
        new_pot = max(new_p, potential_production if potential_production is not None else new_p)
        new_c = max(0.0, consumption)
        new_pc = max(new_c, potential_consumption if potential_consumption is not None else new_c)
        if (
            new_p != self.production
            or new_pot != self.potential_production
            or new_c != self.consumption
            or new_pc != self.potential_consumption
        ):
            self.production = new_p
            self.potential_production = new_pot
            self.consumption = new_c
            self.potential_consumption = new_pc
            self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width() - 20
        h = self.height()
        if w <= 8:
            painter.end()
            return

        x0 = 10
        bar_h = 11
        gap = 6
        y_prod = (h - (bar_h * 2 + gap)) // 2
        y_cons = y_prod + bar_h + gap

        max_val = max(
            self.production,
            self.potential_production,
            self.consumption,
            self.potential_consumption,
            0.001,
        )
        pot_w = int(w * (self.potential_production / max_val))
        prod_w = int(w * (self.production / max_val))
        pot_cons_w = int(w * (self.potential_consumption / max_val))
        cons_w = int(w * (self.consumption / max_val))

        # Recessed dark telemetry tracks with subtle cyan outline
        track_fill = QColor(10, 22, 38, 195)
        track_border = QPen(QColor(56, 189, 248, 45), 1.0)
        for y in (y_prod, y_cons):
            path = QPainterPath()
            path.addRoundedRect(x0, y, w, bar_h, 4, 4)
            painter.fillPath(path, track_fill)
            painter.setPen(track_border)
            painter.drawPath(path)

        # Subtle telemetry quarter ticks (25%, 50%, 75%)
        tick_pen = QPen(QColor(148, 163, 184, 38), 1.0)
        painter.setPen(tick_pen)
        for frac in (0.25, 0.5, 0.75):
            tx = int(x0 + w * frac)
            painter.drawLine(tx, y_prod + 1, tx, y_cons + bar_h - 1)

        # Orange Max Potential bar in the background of the Production track
        if pot_w > 0:
            mw = max(6, pot_w)
            pot_path = QPainterPath()
            pot_path.addRoundedRect(x0, y_prod, mw, bar_h, 4, 4)
            pot_grad = QLinearGradient(x0, y_prod, x0 + mw, y_prod)
            pot_grad.setColorAt(0.0, QColor("#c2410c"))
            pot_grad.setColorAt(0.65, QColor("#f97316"))
            pot_grad.setColorAt(1.0, QColor("#fdba74"))
            painter.fillPath(pot_path, pot_grad)

        # Green Actual Production bar overlapping the Orange Potential bar
        if prod_w > 0:
            pw = max(6, prod_w)
            p_path = QPainterPath()
            p_path.addRoundedRect(x0, y_prod, pw, bar_h, 4, 4)
            grad = QLinearGradient(x0, y_prod, x0 + pw, y_prod)
            grad.setColorAt(0.0, QColor("#15803d"))
            grad.setColorAt(0.65, QColor("#22c55e"))
            grad.setColorAt(1.0, QColor("#86efac"))
            painter.fillPath(p_path, grad)

        # Dark Purple Max Potential Consumption bar in the background of the Consumption track
        if pot_cons_w > 0:
            pcw = max(6, pot_cons_w)
            pc_path = QPainterPath()
            pc_path.addRoundedRect(x0, y_cons, pcw, bar_h, 4, 4)
            pc_grad = QLinearGradient(x0, y_cons, x0 + pcw, y_cons)
            pc_grad.setColorAt(0.0, QColor("#3b0764"))
            pc_grad.setColorAt(0.60, QColor("#6b21a8"))
            pc_grad.setColorAt(1.0, QColor("#9333ea"))
            painter.fillPath(pc_path, pc_grad)

        # Red Actual Consumption bar overlapping the Dark Purple Potential Consumption bar
        if cons_w > 0:
            cw = max(6, cons_w)
            c_path = QPainterPath()
            c_path.addRoundedRect(x0, y_cons, cw, bar_h, 4, 4)
            grad = QLinearGradient(x0, y_cons, x0 + cw, y_cons)
            grad.setColorAt(0.0, QColor("#b91c1c"))
            grad.setColorAt(0.65, QColor("#ef4444"))
            grad.setColorAt(1.0, QColor("#fca5a5"))
            painter.fillPath(c_path, grad)

        painter.end()


class RefreshIndicatorWidget(QWidget):
    """Fixed-width header clock/ring showing live scan progress and active rescan spinner."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(108, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to force a full rescan now")
        self._progress: float = 0.0
        self._scanning: bool = False
        self._spin_angle: int = 0
        self._last_paint_step: int = -1

    def set_state(self, progress: float, scanning: bool) -> None:
        new_prog = max(0.0, min(1.0, progress))
        step = int(new_prog * 24)
        changed = (scanning != self._scanning) or scanning or (step != self._last_paint_step)
        self._progress = new_prog
        self._scanning = scanning
        self._last_paint_step = step
        if scanning:
            self._spin_angle = (self._spin_angle + 30) % 360
        if changed:
            self.update()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Subtle fixed-width sci-fi pill background
        bg = QPainterPath()
        bg.addRoundedRect(0.5, 0.5, self.width() - 1, self.height() - 1, 5, 5)
        painter.fillPath(bg, QColor(11, 24, 40, 195))
        border_col = QColor("#38bdf8") if self._scanning else QColor(56, 189, 248, 80)
        painter.setPen(QPen(border_col, 1.0))
        painter.drawPath(bg)

        # Circular clock/progress ring on the left
        ring_rect = QRectF(8.0, 5.5, 17.0, 17.0)
        painter.setPen(QPen(QColor(51, 65, 85, 180), 2.2))
        painter.drawEllipse(ring_rect)

        if self._scanning:
            painter.setPen(QPen(QColor("#38bdf8"), 2.4))
            painter.drawArc(ring_rect, -self._spin_angle * 16, 120 * 16)
            label = "SCANNING"
            txt_col = QColor("#7dd3fc")
        else:
            span = int(360 * self._progress)
            painter.setPen(QPen(QColor("#4ade80"), 2.2))
            painter.drawArc(ring_rect, 90 * 16, -span * 16)
            label = "SYNC"
            txt_col = QColor("#94a3b8")

        painter.setPen(txt_col)
        painter.setFont(QFont("Bahnschrift", 9, QFont.Weight.Bold))
        painter.drawText(
            QRectF(30.0, 0.0, self.width() - 36.0, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            label,
        )
        painter.end()
