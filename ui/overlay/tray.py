"""System tray icon and menu for controlling the Anno 2070 overlay."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from core.paths import bundle_dir
from ui.overlay.window import OverlayWindow


def create_overlay_icon(size: int = 64) -> QIcon:
    """Return the custom rendered Anno 2070 overlay app icon (with vector fallback)."""
    overlay_dir = bundle_dir() / "ui" / "overlay"
    for fname in ("app_icon.png", "app_icon.ico"):
        cand = overlay_dir / fname
        if cand.exists():
            return QIcon(str(cand))

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    margin = 3
    painter.setBrush(QColor("#0d1520"))
    painter.setPen(QPen(QColor("#38bdf8"), 4))
    painter.drawRoundedRect(margin, margin, size - 2 * margin, size - 2 * margin, 14, 14)

    painter.setPen(QColor("#7dd3fc"))
    font = QFont("Segoe UI", int(size * 0.34), QFont.Weight.Bold)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "70")
    painter.end()

    return QIcon(pixmap)


class OverlayTrayIcon(QSystemTrayIcon):
    """System tray icon providing quick show/hide and full exit controls."""

    def __init__(
        self,
        app: QApplication,
        window: OverlayWindow,
        hotkey: str,
        on_settings: Callable[[], None] | None = None,
    ) -> None:
        icon = create_overlay_icon()
        super().__init__(icon, app)
        self.app = app
        self.window = window
        self.setToolTip(f"Anno 2070 Overlay ({hotkey})")

        menu = QMenu()
        self.toggle_action = QAction(f"Show / Hide ({hotkey})", menu)
        self.toggle_action.triggered.connect(self.window.toggle_visibility)
        menu.addAction(self.toggle_action)

        self.refresh_action = QAction("Refresh now", menu)
        self.refresh_action.triggered.connect(lambda: self.window.refresh_data())
        menu.addAction(self.refresh_action)

        self.settings_action = QAction("Settings...", menu)
        if on_settings is not None:
            self.settings_action.triggered.connect(on_settings)
        else:
            self.settings_action.setEnabled(False)
        menu.addAction(self.settings_action)

        menu.addSeparator()

        self.quit_action = QAction("Exit Overlay", menu)
        self.quit_action.triggered.connect(self.app.quit)
        menu.addAction(self.quit_action)

        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

    def update_hotkey(self, hotkey: str) -> None:
        self.setToolTip(f"Anno 2070 Overlay ({hotkey})")
        self.toggle_action.setText(f"Show / Hide ({hotkey})")

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.window.toggle_visibility()
