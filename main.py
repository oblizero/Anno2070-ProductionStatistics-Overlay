"""Entry point for Anno 2070 Production Statistics Overlay."""

from __future__ import annotations

import ctypes
import sys
import threading

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from core.config import load_config, save_config
from core.data.icon_extractor import ensure_icons_extracted
from core.data.loader import load_database
from core.reader.memory_reader import AnnoMemoryReader
from ui.overlay.hotkey import WinHotkeyFilter
from ui.overlay.icons import clear_icon_cache
from ui.overlay.settings_dialog import SettingsDialog
from ui.overlay.tray import OverlayTrayIcon, create_overlay_icon
from ui.overlay.window import OverlayWindow

_SINGLE_INSTANCE_MUTEX_NAME = "Local\\Anno2070ProductionStatisticsOverlay_SingleInstance"
_ERROR_ALREADY_EXISTS = 183


def acquire_single_instance_mutex(name: str = _SINGLE_INSTANCE_MUTEX_NAME) -> int | None:
    """Acquire a named Windows kernel mutex so only one overlay instance can run.

    Returns the mutex handle on success, or None if another instance is already running.
    """
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, name)
    if not handle:
        return None
    if ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
        kernel32.CloseHandle(ctypes.c_void_p(handle))
        return None
    return int(handle)


def release_single_instance_mutex(handle: int | None) -> None:
    if handle:
        ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))


def main() -> int:
    mutex_handle = acquire_single_instance_mutex()
    if mutex_handle is None:
        return 0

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

    hotkey_filter = WinHotkeyFilter(hotkey_id=1, callback=window.toggle_visibility)
    if not hotkey_filter.register(config.hotkey):
        print(
            f"[Aviso] Não foi possível registrar o atalho global '{config.hotkey}'. "
            "Verifique se outro app já está usando este atalho.",
            file=sys.stderr,
        )
    else:
        app.installNativeEventFilter(hotkey_filter)

    _settings_open = False

    def _open_settings() -> None:
        nonlocal _settings_open
        if _settings_open:
            return
        _settings_open = True
        orig_cfg = window.config
        orig_pos = window.pos()
        # Temporarily unregister the global hotkey while Settings is open so pressing
        # the current hotkey (e.g. Ctrl+Q) never toggles the overlay on top of Settings
        # and can be freely captured inside the Hotkey field.
        hotkey_filter.unregister()
        final_hotkey = orig_cfg.hotkey
        try:
            dlg = SettingsDialog(orig_cfg, on_preview=window.apply_config)
            if dlg.exec():
                new_cfg = dlg.result_config()
                if new_cfg is not None:
                    if hotkey_filter.register(new_cfg.hotkey):
                        final_hotkey = new_cfg.hotkey
                    else:
                        # Keep previous hotkey if OS rejected the new one
                        from dataclasses import replace

                        new_cfg = replace(new_cfg, hotkey=orig_cfg.hotkey)
                        hotkey_filter.register(orig_cfg.hotkey)
                        final_hotkey = orig_cfg.hotkey
                    save_config(new_cfg)
                    window.apply_config(new_cfg)
                    tray.update_hotkey(new_cfg.hotkey)
            else:
                # Revert any live preview changes back to pre-dialog state
                window.apply_config(orig_cfg)
                window.move(orig_pos)
                hotkey_filter.register(orig_cfg.hotkey)
        finally:
            if not hotkey_filter._registered:
                hotkey_filter.register(final_hotkey)
            _settings_open = False

    tray = OverlayTrayIcon(
        app=app,
        window=window,
        hotkey=config.hotkey,
        on_settings=_open_settings,
    )
    tray.show()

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
        release_single_instance_mutex(mutex_handle)


if __name__ == "__main__":
    raise SystemExit(main())
