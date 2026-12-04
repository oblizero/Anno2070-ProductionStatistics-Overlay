"""Configuration loader for Anno 2070 Production Statistics Overlay."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from core.paths import user_data_dir

ROOT_DIR = user_data_dir()
DEFAULT_CONFIG_PATH = ROOT_DIR / "config.json"


@dataclass(frozen=True)
class AppConfig:
    name: str = "anno2070-production-statistics-overlay"
    version: str = "0.8.0-beta"
    target_process: str = "Anno5.exe"
    hotkey: str = "Ctrl+Q"
    refresh_interval_ms: int = 2000
    opacity: float = 0.88
    language: str = "en"
    screen_coverage: float = 0.84
    window_width: int = 1280
    window_height: int = 760
    window_x: int | None = None
    window_y: int | None = None


def load_config(path: Path | None = None) -> AppConfig:
    cfg_path = path or DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        return AppConfig()
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    wx = raw.get("window_x")
    wy = raw.get("window_y")
    return AppConfig(
        name=raw.get("name", AppConfig.name),
        version=raw.get("version", AppConfig.version),
        target_process=raw.get("target_process", AppConfig.target_process),
        hotkey=raw.get("hotkey", AppConfig.hotkey),
        refresh_interval_ms=int(raw.get("refresh_interval_ms", AppConfig.refresh_interval_ms)),
        opacity=float(raw.get("opacity", AppConfig.opacity)),
        language=raw.get("language", AppConfig.language),
        screen_coverage=float(raw.get("screen_coverage", AppConfig.screen_coverage)),
        window_width=int(raw.get("window_width", AppConfig.window_width)),
        window_height=int(raw.get("window_height", AppConfig.window_height)),
        window_x=int(wx) if isinstance(wx, int) else None,
        window_y=int(wy) if isinstance(wy, int) else None,
    )


def save_config(cfg: AppConfig, path: Path | None = None) -> None:
    """Persist full AppConfig to config.json while keeping clean formatting."""
    cfg_path = path or DEFAULT_CONFIG_PATH
    data: dict = {
        "name": cfg.name,
        "version": cfg.version,
        "target_process": cfg.target_process,
        "hotkey": cfg.hotkey,
        "refresh_interval_ms": int(cfg.refresh_interval_ms),
        "opacity": round(float(cfg.opacity), 2),
        "language": cfg.language,
        "screen_coverage": round(float(cfg.screen_coverage), 2),
        "window_width": int(cfg.window_width),
        "window_height": int(cfg.window_height),
    }
    if cfg.window_x is not None and cfg.window_y is not None:
        data["window_x"] = int(cfg.window_x)
        data["window_y"] = int(cfg.window_y)
    cfg_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def save_window_position(x: int, y: int, path: Path | None = None) -> None:
    """Persist the last dragged overlay window position into config.json."""
    cfg_path = path or DEFAULT_CONFIG_PATH
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        if raw.get("window_x") == int(x) and raw.get("window_y") == int(y):
            return
        raw["window_x"] = int(x)
        raw["window_y"] = int(y)
        cfg_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
