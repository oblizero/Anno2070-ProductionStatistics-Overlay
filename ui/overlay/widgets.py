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


class ProductBadgeWidget(QWidget):
    """Clickable sci-fi HUD card showing icon, resource name, category, building count, and expand chevron."""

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
        accent = _CATEGORY_ACCENT.get(category, "#38bdf8")

        outer = QHBoxLayout(self)
        outer.setContentsMargins(6, 4, 8, 4)
        outer.setSpacing(0)

        border_col = "#38bdf8" if expanded else "rgba(56, 189, 248, 85)"
        card = QWidget(self)
        card.setObjectName("ProductCard")
        card.setStyleSheet(
            f"""
            #ProductCard {{
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 rgba(17, 38, 62, 235),
                    stop:1 rgba(11, 25, 42, 224)
                );
                border: 1px solid {border_col};
                border-left: 3px solid {accent};
                border-radius: 6px;
            }}
            """
        )
        outer.addWidget(card)

        layout = QHBoxLayout(card)
        layout.setContentsMargins(8, 3, 8, 3)
        layout.setSpacing(8)

        icon_lbl = QLabel(card)
        icon_lbl.setPixmap(icon.pixmap(40, 40))
        icon_lbl.setFixedSize(40, 40)
        icon_lbl.setStyleSheet("background: transparent; border: none;")

        # Inline building count pill directly between resource icon and resource name
        self._count_lbl = QLabel(card)
        self._count_lbl.setFont(QFont("Bahnschrift", 11, QFont.Weight.Bold))
        self._count_lbl.setFixedWidth(40)
        self._count_lbl.setFixedHeight(24)
        self._count_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_counts(active_buildings, total_buildings or active_buildings)

        text_box = QVBoxLayout()
        text_box.setContentsMargins(0, 0, 0, 0)
        text_box.setSpacing(0)

        name_lbl = QLabel(label, card)
        name_lbl.setFont(QFont("Bahnschrift", 13, QFont.Weight.DemiBold))
        name_lbl.setStyleSheet(
            "color: #f8fafc; background: transparent; border: none; letter-spacing: 0.3px;"
        )
        text_box.addWidget(name_lbl)

        if category:
            cat_lbl = QLabel(category.upper(), card)
            cat_lbl.setFont(QFont("Bahnschrift", 8, QFont.Weight.Normal))
            cat_lbl.setStyleSheet(
                f"color: {accent}; background: transparent; border: none; letter-spacing: 0.9px;"
            )
            text_box.addWidget(cat_lbl)

        chevron = QLabel("▾" if expanded else "▸", card)
        chevron.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        chevron.setStyleSheet(
            f"color: {'#38bdf8' if expanded else '#64748b'}; background: transparent; border: none;"
        )
        chevron.setFixedWidth(16)
        chevron.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(icon_lbl)
        layout.addWidget(self._count_lbl)
        layout.addLayout(text_box)
        layout.addStretch()
        layout.addWidget(chevron)

    def set_counts(self, active_buildings: int, total_buildings: int) -> None:
        tot = max(active_buildings, total_buildings)
        if tot <= 0:
            self._count_lbl.setText("—")
            self._count_lbl.setStyleSheet(
                "color: #475569; background: rgba(15, 23, 42, 95); "
                "border: 1px solid rgba(71, 85, 105, 65); border-radius: 4px;"
            )
            self._count_lbl.setToolTip("No production buildings on selected scope.")
        elif active_buildings < tot:
            self._count_lbl.setText(f"{active_buildings}/{tot}")
            self._count_lbl.setStyleSheet(
                "color: #fbbf24; background: rgba(120, 53, 15, 165); "
                "border: 1px solid rgba(245, 158, 11, 180); border-radius: 4px;"
            )
            paused = tot - active_buildings
            self._count_lbl.setToolTip(f"{active_buildings} active / {tot} total ({paused} paused).")
        else:
            self._count_lbl.setText(str(active_buildings))
            self._count_lbl.setStyleSheet(
                "color: #7dd3fc; background: rgba(12, 46, 74, 175); "
                "border: 1px solid rgba(56, 189, 248, 110); border-radius: 4px;"
            )
            self._count_lbl.setToolTip(f"{active_buildings} active buildings.")

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()


class ProdCellWidget(QWidget):
    """Compact colored 'X / Y' production cell (green actual / orange max potential)."""

    def __init__(
        self,
        actual: float,
        potential: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 8, 0)
        layout.setSpacing(0)
        self._lbl = QLabel(self)
        self._lbl.setFont(QFont("Bahnschrift", 12, QFont.Weight.DemiBold))
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._lbl.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(self._lbl)
        self._actual: float = -1.0
        self._potential: float = -1.0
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
        a_str = self._fmt(a)
        p_str = self._fmt(p)
        if a <= 0.0 and p <= 0.0:
            self._lbl.setText(
                "<span style='color:#64748b;'>0.00 / 0.00</span>"
            )
        else:
            a_col = "#4ade80" if a > 0.0 else "#94a3b8"
            self._lbl.setText(
                f"<span style='color:{a_col};'>{a_str}</span>"
                f"<span style='color:#64748b;'> / </span>"
                f"<span style='color:#fb923c;'>{p_str}</span>"
            )
        self.setToolTip(f"Actual: {a:.2f} t/min  |  Max Potential: {p:.2f} t/min")


class ConsCellWidget(QWidget):
    """Compact colored 'X / Y' consumption cell (red actual / purple max potential)."""

    def __init__(
        self,
        actual: float,
        potential: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 8, 0)
        layout.setSpacing(0)
        self._lbl = QLabel(self)
        self._lbl.setFont(QFont("Bahnschrift", 12, QFont.Weight.DemiBold))
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._lbl.setStyleSheet("background: transparent; border: none;")
        layout.addWidget(self._lbl)
        self._actual: float = -1.0
        self._potential: float = -1.0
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
        a_str = self._fmt(a)
        p_str = self._fmt(p)
        if a <= 0.0 and p <= 0.0:
            self._lbl.setText(
                "<span style='color:#64748b;'>0.00 / 0.00</span>"
            )
        else:
            a_col = "#f87171" if a > 0.0 else "#94a3b8"
            self._lbl.setText(
                f"<span style='color:{a_col};'>{a_str}</span>"
                f"<span style='color:#64748b;'> / </span>"
                f"<span style='color:#a855f7;'>{p_str}</span>"
            )
        self.setToolTip(f"Actual: {a:.2f} t/min  |  Max Potential: {p:.2f} t/min")


class StockCellWidget(QWidget):
    """Compact two-line stock readout: 'X / Y' on top and ETA ('~14m left' / 'Full ~8m') below."""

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
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 12, 6)
        layout.setSpacing(1)
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self._main_lbl = QLabel(self)
        self._main_lbl.setFont(QFont("Bahnschrift", 12, QFont.Weight.DemiBold))
        self._main_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._eta_lbl = QLabel(self)
        self._eta_lbl.setFont(QFont("Bahnschrift", 9, QFont.Weight.Normal))
        self._eta_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self._main_lbl)
        layout.addWidget(self._eta_lbl)
        self.set_values(stock, capacity, net_per_min, consumption_per_min)

    def set_values(
        self,
        stock: int,
        capacity: int,
        net_per_min: float,
        consumption_per_min: float,
    ) -> None:
        if capacity <= 0:
            self._main_lbl.setText("—")
            self._main_lbl.setStyleSheet("color: #64748b; background: transparent; border: none;")
            self._eta_lbl.setText("")
            self._eta_lbl.setVisible(False)
            return

        self._main_lbl.setText(f"{stock} / {capacity}")
        if stock >= capacity:
            main_col = "#38bdf8"
        elif stock == 0 and consumption_per_min > 0:
            main_col = "#f87171"
        else:
            main_col = "#e2e8f0"
        self._main_lbl.setStyleSheet(f"color: {main_col}; background: transparent; border: none;")

        eta_txt, eta_col = format_stock_eta(stock, capacity, net_per_min)
        if eta_txt:
            self._eta_lbl.setText(eta_txt)
            self._eta_lbl.setStyleSheet(f"color: {eta_col}; background: transparent; border: none;")
            self._eta_lbl.setVisible(True)
        else:
            self._eta_lbl.setText("")
            self._eta_lbl.setVisible(False)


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

    def set_state(self, progress: float, scanning: bool) -> None:
        self._progress = max(0.0, min(1.0, progress))
        self._scanning = scanning
        if scanning:
            self._spin_angle = (self._spin_angle + 28) % 360
        self.update()

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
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
