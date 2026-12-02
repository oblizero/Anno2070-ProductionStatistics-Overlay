"""Configuration loader for Anno 2070 Production Statistics Overlay."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = ROOT_DIR / "config.json"


@dataclass(frozen=True)
class AppConfig:
    name: str = "anno2070-production-statistics-overlay"
    version: str = "0.1.0"
    target_process: str = "Anno5.exe"
    hotkey: str = "Ctrl+Q"
    refresh_interval_ms: int = 2000
    opacity: float = 0.88
    language: str = "en"
    screen_coverage: float = 0.84
    window_width: int = 1280
    window_height: int = 760


def load_config(path: Path | None = None) -> AppConfig:
    cfg_path = path or DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        return AppConfig()
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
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
    )
