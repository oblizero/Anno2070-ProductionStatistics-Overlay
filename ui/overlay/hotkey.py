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

_SPECIAL_VK_MAP = {
    "INSERT": 0x2D,
    "INS": 0x2D,
    "DELETE": 0x2E,
    "DEL": 0x2E,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PGUP": 0x21,
    "PAGEDOWN": 0x22,
    "PGDN": 0x22,
    "PAUSE": 0x13,
    "SCROLLLOCK": 0x91,
    "TAB": 0x09,
    "SPACE": 0x20,
    "BACKSPACE": 0x08,
    "OEM_3": 0xC0,
    "`": 0xC0,
    "~": 0xC0,
    "-": 0xBD,
    "=": 0xBB,
    "[": 0xDB,
    "]": 0xDD,
}


def parse_hotkey(hotkey_str: str) -> Tuple[int, int]:
    """Parse 1-key ('F9', 'Insert') or 2/3-key combos ('Ctrl+Q', 'Alt+F8') into (modifiers, vk_code)."""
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
    elif key_part.startswith("NUMPAD") and key_part[6:].isdigit() and 0 <= int(key_part[6:]) <= 9:
        vk_code = 0x60 + int(key_part[6:])
    elif key_part in _SPECIAL_VK_MAP:
        vk_code = _SPECIAL_VK_MAP[key_part]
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
        self._current_hotkey = ""

    def register(self, hotkey_str: str) -> bool:
        modifiers, vk_code = parse_hotkey(hotkey_str)
        ok = bool(ctypes.windll.user32.RegisterHotKey(None, self.hotkey_id, modifiers, vk_code))
        self._registered = ok
        if ok:
            self._current_hotkey = hotkey_str
        return ok

    def rebind(self, hotkey_str: str) -> bool:
        """Unregister the previous hotkey and register a new one immediately."""
        prev = self._current_hotkey
        self.unregister()
        if self.register(hotkey_str):
            return True
        # Roll back to previous working hotkey if the new one failed
        if prev:
            self.register(prev)
        return False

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
