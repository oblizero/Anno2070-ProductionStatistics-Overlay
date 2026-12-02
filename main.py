"""Entry point for Anno 2070 Production Statistics Overlay."""

from __future__ import annotations

import sys
import threading

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from core.config import load_config
from core.data.icon_extractor import ensure_icons_extracted
from core.data.loader import load_database
from core.reader.memory_reader import AnnoMemoryReader
from ui.overlay.hotkey import WinHotkeyFilter
from ui.overlay.icons import clear_icon_cache
from ui.overlay.tray import OverlayTrayIcon, create_overlay_icon
from ui.overlay.window import OverlayWindow


def main() -> int:
    config = load_config()
    db = load_database()

    live_reader = AnnoMemoryReader(process_name=config.target_process)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(create_overlay_icon())

    window = OverlayWindow(
        config=config,
        db=db,
        live_reader=live_reader,
        fallback_reader=None,
    )

    tray = OverlayTrayIcon(app=app, window=window, hotkey=config.hotkey)
    tray.show()

    hotkey_filter = WinHotkeyFilter(hotkey_id=1, callback=window.toggle_visibility)
    if not hotkey_filter.register(config.hotkey):
        print(
            f"[Aviso] Não foi possível registrar o atalho global '{config.hotkey}'. "
            "Verifique se outro app já está usando este atalho.",
            file=sys.stderr,
        )
    else:
        app.installNativeEventFilter(hotkey_filter)

    window.show()

    def _on_icons_extracted(_count: int) -> None:
        clear_icon_cache()
        QTimer.singleShot(0, window.reload_icons)

    threading.Thread(
        target=ensure_icons_extracted,
        kwargs={"on_extracted": _on_icons_extracted},
        daemon=True,
    ).start()

    try:
        return app.exec()
    finally:
        hotkey_filter.unregister()


if __name__ == "__main__":
    raise SystemExit(main())
