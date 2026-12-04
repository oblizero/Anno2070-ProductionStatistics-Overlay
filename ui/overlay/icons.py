"""Resource icon loader with automatic game-icon override and HUD badge fallback."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from core.paths import bundle_dir, extracted_icons_dir

ICONS_DIR = extracted_icons_dir()

_CATEGORY_COLORS = {
    "Food": ("#14532d", "#4ade80"),
    "Drink": ("#1e3a5f", "#38bdf8"),
    "Lifestyle": ("#4c1d95", "#c084fc"),
    "Feel-good": ("#7c2d12", "#fb923c"),
    "Scientific": ("#164e63", "#22d3ee"),
    "Construction": ("#451a03", "#f59e0b"),
    "Industrial": ("#334155", "#94a3b8"),
    "Intermediate": ("#365314", "#a3e635"),
}

_GOOD_GLYPHS = {
    "fish": "🐟",
    "tea": "🍃",
    "health_food": "🥗",
    "communicators": "📡",
    "pasta_dishes": "🍝",
    "bio_drinks": "🧃",
    "service_bots": "🤖",
    "3d_projectors": "📽",
    "liquor": "🥃",
    "convenience_food": "🥫",
    "plastics": "🧴",
    "luxury_meals": "🍽",
    "champagne": "🍾",
    "jewelry": "💎",
    "pharmaceuticals": "💊",
    "functional_food": "🧬",
    "energy_drinks": "⚡",
    "immunity_drugs": "🛡",
    "neuroimplants": "🧠",
    "lab_instruments": "🔬",
    "bionic_suits": "🦾",
    "building_modules": "🧱",
    "tools": "🔧",
    "concrete": "🏗",
    "steel": "⚙",
    "glass": "🪟",
    "carbon": "⬛",
    "coal": "🪨",
    "iron_ore": "⛏",
    "iron": "🔩",
    "sand": "⏳",
    "limestone": "🪨",
    "crude_oil": "🛢",
    "oil": "⛽",
    "kerosene": "🔥",
    "copper": "🟠",
    "microchips": "💻",
    "gold_nuggets": "✨",
    "gold": "🪙",
    "diamonds": "💠",
    "uranium": "☢",
    "fuel_rods": "🔋",
    "biopolymers": "🧪",
    "weapons": "🎯",
    "rice": "🌾",
    "vegetables": "🥕",
    "grain": "🌾",
    "flour": "🥡",
    "fruit": "🍎",
    "milk": "🥛",
    "meat": "🥩",
    "grapes": "🍇",
    "sugar": "🧂",
    "coffee": "☕",
    "algae": "🌿",
    "fat": "🧈",
}


@lru_cache(maxsize=64)
def get_good_icon(good_id: str, category: str = "Food", size: int = 32) -> QIcon:
    """Return official game icon from core/data/icons/<good_id>.png if present,
    otherwise render a clean Anno-themed badge icon."""
    for ext in (".png", ".ico", ".svg"):
        candidate = ICONS_DIR / f"{good_id}{ext}"
        if candidate.exists():
            return QIcon(str(candidate))

    bg_hex, border_hex = _CATEGORY_COLORS.get(category, ("#1e293b", "#94a3b8"))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(bg_hex))
    painter.setPen(QPen(QColor(border_hex), 1.5))
    painter.drawRoundedRect(1, 1, size - 2, size - 2, 5, 5)

    glyph = _GOOD_GLYPHS.get(good_id, good_id[:2].upper())
    painter.setPen(QColor("#f8fafc"))
    painter.setFont(QFont("Segoe UI Emoji", int(size * 0.48)))
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()

    return QIcon(pixmap)


def clear_icon_cache() -> None:
    """Clear cached QIcons so newly extracted game PNGs take effect immediately."""
    get_good_icon.cache_clear()


@lru_cache(maxsize=8)
def get_island_zone_icon(is_underwater: bool, size: int = 22) -> QIcon:
    """Return a custom futuristic HUD emblem distinguishing Surface Islands from
    Deep Ocean Underwater Plateaus (original artwork, zero Ubisoft assets)."""
    overlay_dir = bundle_dir() / "ui" / "overlay"
    png_path = overlay_dir / ("zone_underwater.png" if is_underwater else "zone_surface.png")
    if png_path.exists():
        return QIcon(str(png_path))

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor("#082f49" if is_underwater else "#0f2942"))
    p.setPen(QPen(QColor("#22d3ee" if is_underwater else "#4ade80"), 1.5))
    p.drawRoundedRect(QRectF(1.0, 1.0, size - 2.0, size - 2.0), 4.5, 4.5)
    p.end()
    return QIcon(pixmap)
