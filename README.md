# Anno 2070 — Production Statistics Overlay (v0.8 Beta)

[![Status](https://img.shields.io/badge/Status-v0.8%20Beta-f59e0b)](#features)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%2F11%20(64--bit)-0ea5e9)](#requirements)
[![Game](https://img.shields.io/badge/Anno%202070-Deep%20Ocean%20%2B%20A.R.R.C.%202170-22c55e)](#features)
[![License](https://img.shields.io/badge/License-MIT-a78bfa)](#legal--license)

An unofficial, **100% read-only**, real-time HUD overlay for **Anno 2070 + Deep Ocean (64-bit)** that brings a live **Production & Consumption Statistics screen** directly into Anno 2070.

> **Beta Release (`v0.8`):** This overlay is usable and has been tested across live Vanilla and A.R.R.C. 2170 sessions, but it is still a work in progress — edge cases or minor quirks may occur depending on your setup or mods. Bug reports and feedback via GitHub Issues are welcome!

> **Read-Only & Safe:** This tool only reads live game state from `Anno5.exe` via Windows `ReadProcessMemory`. It **never** writes to game memory, **never** modifies game files, and **never** distributes copyrighted Ubisoft assets.

---

## Screenshots

**Live Island Telemetry & Warehouse Stock ETA**
![Live Island Telemetry](docs/screenshots/overlay_main.jpg)

**2-Island `+ Merge` View & Tier Filtering**
![Merged Islands & Tier Filter](docs/screenshots/overlay_merged_islands.jpg)

**Surface Zone & Tier 1 Filter**
![Surface Zone & Tier 1 Filter](docs/screenshots/overlay_tier_filter.jpg)

---

## Features

- **Live Production vs. Consumption (`t/min`):** Net balance across all **74 goods** and **88 buildings** (Base Game + Deep Ocean).

- **Live Productivity Tracking:** Accounts for Eco-Balance, farm fields, power/shortages, paused buildings, and equipped Ark/Warehouse/Control Module buffs.

- **Warehouse Stock (`X / Y`) + ETA:** Live island stock, capacity, and estimated time until empty or full.

- **Flexible Island Views:** Switch between a **Single Island**, **`+ Merge`** (combine any 2 islands into one report), or **`Global (Empire)`**.

- **Expandable Breakdown:** Click any resource to inspect grouped producer buildings and consumers (factories & citizen tiers).

- **Vanilla & A.R.R.C. 2170 Ready:** Automatically adapts to Vanilla or A.R.R.C. 2170 with zero setup.

- **Quick Filters & HUD Controls:** Tier filter, instant search bar, sortable columns, **`Ctrl + Q`** toggle hotkey.

---

## Requirements

- **OS:** Windows 10 / 11 (64-bit)
- **Game:** **Anno 2070 + Deep Ocean** (Steam / Ubisoft Connect), Vanilla or **A.R.R.C. 2170**.
- **Display Mode:** **Borderless Windowed** or **Windowed** (required so the overlay renders over the game).
- **Local Game Files (Icons):** On first launch, resource icons are automatically extracted from your local Anno 2070 installation (no game artwork is bundled).
- **Python (Optional):** Not required for the standalone `.exe` release (only needed if you choose to run directly from source with Python 3.11+).

---

## Download & Quick Start

1. Go to the **[Releases](https://github.com/oblizero/Anno2070-ProductionStatistics-Overlay/releases)** page and download the latest ZIP.
2. Extract it anywhere and double-click **`Anno2070-Overlay.exe`**.
3. Launch Anno 2070 and press **`Ctrl + Q`** anytime to show/hide the overlay.

### Controls

| Action                  | How                                                       |
| ----------------------- | --------------------------------------------------------- |
| Show / Hide Overlay     | Press **`Ctrl + Q`** (customizable in Settings)           |
| Move Window             | Drag the top header bar (position is saved automatically) |
| Expand Resource Details | Click any resource card on the left column                |
| Combine 2 Islands       | Pick both islands and click **`+ Merge`**                 |
| Force Immediate Rescan  | Click the refresh indicator in the top-right header       |
| Open Settings           | Right-click the **`70`** tray icon → **Settings...**      |
| Exit Completely         | Right-click the **`70`** tray icon → **Exit Overlay**     |

---

## Configuration (`config.json`)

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

- **Overlay does not appear over Anno 2070:** Switch the game's display mode to **Borderless Windowed** (Exclusive Fullscreen blocks desktop overlays on Windows).

- **Stuck on `WAITING GAME` while Anno 2070 is running:** If you launch Anno 2070 as Administrator, launch the overlay as Administrator too so Windows allows `ReadProcessMemory`.

- **Antivirus / Windows Defender notice:** Because the overlay reads another process's memory (`ReadProcessMemory`), heuristic scanners can occasionally flag memory-reading tools. The entire source code is open in this repository for full inspection.

---

## Legal & License

- **Unofficial Fan Project:** This software is an independent, non-commercial, open-source community project. It is **not affiliated with, endorsed by, sponsored by, or associated with Ubisoft Entertainment, Related Designs, or Blue Byte**.
- **No Copyrighted Game Assets Included:** All Anno 2070 trademarks, names, and in-game artwork belong to their respective owners. **No Ubisoft icons, textures, or `.rda` files are stored or redistributed in this repository.** Resource icons are extracted locally on the user's own machine from their legally installed copy of Anno 2070.
- **Read-Only Guarantee:** Provided strictly as a single-player quality-of-life statistics viewer. It does not patch, hook, inject code into, or modify `Anno5.exe` or save files.
- **License:** Released under the **[MIT License](LICENSE)** — free to use, inspect, and modify.
