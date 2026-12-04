# Anno 2070 — Production Statistics Overlay (`Ctrl+Q`)

An unofficial, **read-only**, real-time HUD overlay for **Anno 2070 + Deep Ocean (64-bit)** that brings an **Anno 1800-style `Ctrl+Q` Production & Consumption Statistics screen** directly into Anno 2070.

> **Read-Only & Safe:** This tool only reads live game state from `Anno5.exe` using `ReadProcessMemory`. It never modifies game files, never writes to game memory, and does not distribute any copyrighted Ubisoft assets.

---

## Features

- **Real-Time Production vs. Consumption (`t/min`):** Live net balance ($\text{Production} - \text{Consumption}$) for all **74 resources** and **88 production & power buildings** across **Base Game + Deep Ocean**.
- **True Live Productivity:** Reads live productivity directly from memory — including **Eco-Balance**, farm field coverage, power/shortage states, **paused/shutdown buildings (`X/Y` active/total)**, and equipped **Ark / Warehouse / Control Module item buffs** (72 items supported).
- **Accurate Input Consumption:** Follows Anno 2070's real mechanics (item productivity boosts above 100% increase output without inflating raw material consumption; farms with field requirements are not double-counted).
- **Single Island, `+ Merge` (2-Island Pair), and `Global (Empire)` Modes:**
  - Inspect a single island with ultra-low scoped polling overhead.
  - Toggle **`+ Merge`** to combine any two islands (e.g. an exporter island or Underwater Plateau + your main city) into one unified report.
  - Switch to **`Global (Empire)`** for an empire-wide overview.
- **Surface Islands & Deep Ocean Underwater Plateaus:** Automatically detects and groups both Surface Islands and Deep Ocean **Underwater Plateaus**, with distinct custom icons.
- **Expandable Building Breakdown:** Click any resource card to expand a grouped breakdown of all producer buildings (e.g. `Coal Mine` + `Rotary Excavator`, `Oil Driller` + `Oil Rig`) and consumer buildings / citizen tiers.
- **Sorting, Tier Filters & Quick Search:** Clickable column headers, citizen tier filters (Tiers 1–4 + Construction/Industry/Raw), and instant search with a clear (`X`) button.
- **Automatic Local Icon Extraction (No Ubisoft Assets Bundled):** On first launch, the overlay automatically extracts official 46×46 resource icons directly from your local Anno 2070 installation (`maindata/patch7.rda` & `Data2.rda`).
- **Global Hotkey & System Tray:** Toggle visibility anytime with **`Ctrl + Q`** or manage from the Windows system tray icon (`70`).

---

## Requirements

- **OS:** Windows 10 / 11 (64-bit)
- **Game:** **Anno 2070 + Deep Ocean — Official 64-bit version** (Steam / Ubisoft Connect, Vanilla).
  - *Legacy 32-bit builds and gameplay overhaul mods (e.g. A.R.R.C. 2170) are not currently supported.*
- **Display Mode:** Run Anno 2070 in **Borderless Windowed** or **Windowed** mode so the overlay can render on top of the game.
- **Python:** Python 3.11+ (tested on Python 3.12)

---

## Installation & Quick Start

1. **Clone the repository:**
   ```powershell
   git clone https://github.com/oblizero/Anno2070-ProductionStatistics-Overlay.git
   cd Anno2070-ProductionStatistics-Overlay
   ```

2. **Create a virtual environment and install dependencies:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\pip install -r requirements.txt
   ```

3. **Launch the overlay:**
   - Double-click **`run_overlay.bat`** (starts cleanly without a terminal window), **or**
   - Run via terminal:
     ```powershell
     .\.venv\Scripts\python.exe main.py
     ```

4. **In-Game Usage:**
   - Press **`Ctrl + Q`** to show/hide the overlay at any time.
   - Drag the top header bar to reposition the window.
   - Click the **refresh indicator** in the top-right header to force an immediate full rescan.
   - Right-click the **`70`** tray icon to show/hide, refresh, or exit completely.

---

## Configuration (`config.json`)

You can customize the hotkey, refresh interval, and window opacity in `config.json`:

```json
{
  "hotkey": "Ctrl+Q",
  "refresh_interval_ms": 2000,
  "opacity": 0.88,
  "screen_coverage": 0.84,
  "target_process": "Anno5.exe"
}
```

---

## Troubleshooting

- **Overlay does not appear over the game:** Make sure Anno 2070 is set to **Borderless Windowed** (Exclusive Fullscreen hides desktop overlays on Windows).
- **Stuck on `WAITING GAME` while Anno 2070 is running:** If you run Anno 2070 as Administrator, launch the overlay as Administrator as well so Windows permits `ReadProcessMemory`.
- **`UNSUPPORTED` badge:** Ensure your game is updated to the official 64-bit `Anno5.exe` build.
- **Tests:** Run the automated test suite anytime with:
  ```powershell
  $env:QT_QPA_PLATFORM="offscreen"
  .\.venv\Scripts\python.exe -m pytest -v
  ```

---

## Project Structure

- `core/data/` — Official game constants (`goods.json`, `population.json`, `item_buffs.json`), typed loader, and first-run local icon extractor (`icon_extractor.py`).
- `core/reader/` — Live 64-bit `Anno5.exe` memory reader (`memory_reader.py`, `offsets.json`) and mock test reader.
- `core/calculator/` — Net production/consumption balance and grouped breakdown engine (`engine.py`).
- `ui/overlay/` — PySide6 sci-fi HUD window (`window.py`), custom widgets, global Win32 hotkey (`hotkey.py`), and system tray (`tray.py`).
- `tests/` — Unit and UI tests (`pytest`).

---

## Disclaimer & License

This is an **unofficial community fan project** and is **not affiliated with, endorsed by, or associated with Ubisoft, Related Designs, or Blue Byte**. All Anno 2070 trademarks and in-game artwork belong to their respective owners; in-game resource icons are never redistributed in this repository and are extracted locally from the user's own installed copy of the game.

Licensed under the [MIT License](LICENSE).
