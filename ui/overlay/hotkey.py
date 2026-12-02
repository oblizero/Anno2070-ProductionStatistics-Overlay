"""Native Windows global hotkey registration via Win32 RegisterHotKey."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Callable, Tuple

from PySide6.QtCore import QAbstractNativeEventFilter

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MOD_MAP = {
    "ALT": MOD_ALT,
    "CTRL": MOD_CONTROL,
    "CONTROL": MOD_CONTROL,
    "SHIFT": MOD_SHIFT,
    "WIN": MOD_WIN,
}


def parse_hotkey(hotkey_str: str) -> Tuple[int, int]:
    """Parse strings like 'Ctrl+Q' or 'Ctrl+Shift+F9' into (modifiers, vk_code)."""
    parts = [p.strip().upper() for p in hotkey_str.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty hotkey string.")

    modifiers = MOD_NOREPEAT
    key_part = parts[-1]
    for mod in parts[:-1]:
        if mod not in _MOD_MAP:
            raise ValueError(f"Unsupported modifier '{mod}' in hotkey '{hotkey_str}'.")
        modifiers |= _MOD_MAP[mod]

    if len(key_part) == 1 and key_part.isalnum():
        vk_code = ord(key_part)
    elif key_part.startswith("F") and key_part[1:].isdigit():
        fn_num = int(key_part[1:])
        if not 1 <= fn_num <= 12:
            raise ValueError(f"Unsupported function key '{key_part}'.")
        vk_code = 0x70 + (fn_num - 1)
    else:
        raise ValueError(f"Unsupported key '{key_part}' in hotkey '{hotkey_str}'.")

    return modifiers, vk_code


class WinHotkeyFilter(QAbstractNativeEventFilter):
    """Qt native event filter that listens for a registered Win32 WM_HOTKEY."""

    def __init__(self, hotkey_id: int, callback: Callable[[], None]) -> None:
        super().__init__()
        self.hotkey_id = hotkey_id
        self.callback = callback
        self._registered = False

    def register(self, hotkey_str: str) -> bool:
        modifiers, vk_code = parse_hotkey(hotkey_str)
        ok = bool(ctypes.windll.user32.RegisterHotKey(None, self.hotkey_id, modifiers, vk_code))
        self._registered = ok
        return ok

    def unregister(self) -> None:
        if self._registered:
            ctypes.windll.user32.UnregisterHotKey(None, self.hotkey_id)
            self._registered = False

    def nativeEventFilter(self, event_type, message):  # type: ignore[override]
        if event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
            if msg.message == WM_HOTKEY and msg.wParam == self.hotkey_id:
                self.callback()
                return True, 0
        return False, 0
