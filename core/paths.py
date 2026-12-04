"""Runtime path helpers supporting both source execution and PyInstaller frozen builds."""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    """Return True when running inside a PyInstaller frozen executable."""
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def bundle_dir() -> Path:
    """Read-only root containing bundled JSON data and custom UI assets."""
    if is_frozen():
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


def user_data_dir() -> Path:
    """Writable root beside the .exe (or repository root when running from source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def extracted_icons_dir() -> Path:
    """Writable directory where official Anno 2070 resource icons are cached locally."""
    if is_frozen():
        return user_data_dir() / "icons"
    return bundle_dir() / "core" / "data" / "icons"


def mod_cache_path() -> Path:
    """Writable path for the local RDA mod-override fingerprint cache."""
    if is_frozen():
        return user_data_dir() / ".mod_cache.json"
    return bundle_dir() / "core" / "data" / ".mod_cache.json"
