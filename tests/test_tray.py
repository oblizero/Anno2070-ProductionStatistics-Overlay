"""Unit tests for System Tray icon and menu actions."""

import os

from PySide6.QtWidgets import QApplication

from core.config import load_config
from core.data.loader import load_database
from core.reader.mock_reader import MockGameReader
from ui.overlay.tray import OverlayTrayIcon
from ui.overlay.window import OverlayWindow


def test_tray_icon_and_menu_actions() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    window = OverlayWindow(load_config(), load_database(), None, MockGameReader())
    tray = OverlayTrayIcon(app=app, window=window, hotkey="Ctrl+Q")

    assert "Ctrl+Q" in tray.toggle_action.text()
    assert tray.quit_action.text() == "Exit Overlay"
    assert tray.contextMenu() is not None
