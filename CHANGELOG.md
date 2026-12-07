# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

## [0.9.1-beta] - 2026-12-07

### Added
- **Smooth Detail Expand/Collapse Animation:** Expanding or collapsing a resource breakdown row now smoothly animates open (`OutCubic`) and closed (`InCubic`) instead of snapping abruptly.

### Fixed
- **Island Dropdown Scroll Reset:** Update island labels in-place (`setItemText`) when only population numbers change and defer structural rebuilds while either island dropdown popup is open, so live refreshes never reset the island list scroll during navigation.

### Performance
- **Native QPainter Table Cells (7.6× Faster Rebuild):** Replaced child `QLabel`/HTML/`setStyleSheet()` trees in `ProductBadgeWidget`, `ProdCellWidget`, `ConsCellWidget`, and `StockCellWidget` with pure native `QPainter` rendering — cutting full table rebuild time (used on `+ Merge`, island switches, tier filters, and search) from ~255 ms down to ~33 ms.
- **Instant Single-Row Detail Toggle & Zero Refresh Stutter:** Expanding/collapsing a detail row now uses `insertRow`/`removeRow` (zero table rebuild), enabled in-place updates even when details are open, stopped idle `RefreshIndicatorWidget` DWM repaints, added 80ms search debounce, and improved background-scan GIL yielding.

## [0.9.0-beta] - 2026-12-06

### Added
- **Actual vs. Potential Consumption (`X / Y` + Dark Purple Overlap Bar):** Consumption bar now renders max potential consumption in dark purple behind the red live consumption bar (excluding manually paused buildings), and the `Cons./min` column displays color-coded `X / Y` (red actual / purple potential).

### Fixed
- **Live Engine Population Demand & Consumption Locks (`CWarehouse+0x408`):** Read exact live citizen consumption directly from Anno 2070's warehouse demand table (`milli-tons / 4s × 15`), automatically respecting manual consumption padlocks per tier, global unlock thresholds, and Vanilla/A.R.R.C. consumption rates (even when island stock is `0t`).
- **A.R.R.C. 2170 Productivity Item Buffs (`features.xml`):** Added a tolerant regex fallback in `mod_sync.py` when a mod's `features.xml` has minor XML syntax typos, recovering all academy/island productivity boost items (such as `ProductionBoostArsenal` +25%).

### Performance
- **Bulk Memory Reads & Ignored-AI Building Cache:** Consolidated `Factory7`, `Farm7`, and equipped-item reads into single bulk `ReadProcessMemory` calls and cached AI/NPC building addresses during scans, cutting per-tick Windows kernel syscalls by ~65%.

## [0.8.3-beta] - 2026-12-06

### Added
- **Actual vs. Max Potential Production (`X / Y` + Orange Overlap Bar):** Production bar now renders max potential capacity in orange behind the green live production bar (excluding manually paused buildings, while accounting for equipped module buffs and Eco-Balance bonuses/debuffs), and the `Prod./min` column displays color-coded `X / Y` (green actual / orange potential).

### Fixed
- **Warehouse-Only Colonized Islands:** Newly settled Surface Islands and Underwater Plateaus that only have a Kontor/Warehouse (no factories or population yet) now appear in the island selector immediately, including their warehouse stock.

## [0.8.2-beta] - 2026-12-04

### Fixed
- **Population Need Unlock Thresholds:** Respect official Anno 2070 `IntermediateLevel` population thresholds per tier (e.g., `Plastics` requires 600 Tycoon Employees, `Convenience Food` requires 360, `Liquor`/`Tea` require 60, etc., unless a higher tier of the same faction is already present on the island) so locked needs are no longer counted as active consumption.
- **Settings Dialog Hotkey Lock:** Temporarily pause the global toggle hotkey while the Settings dialog is open (and prevent duplicate Settings windows), so pressing the current hotkey (e.g. `Ctrl+Q`) never toggles the overlay on top of Settings and can be freely captured in the hotkey field.
- **Streamlined Settings UI:** Keep only essential options (Hotkey, Opacity, Window Size) in the Settings dialog while preserving `refresh_interval_ms` and `target_process` in `config.json`.

## [0.8.0-beta] - 2026-12-04

### Added
- Standalone Windows 64-bit `.exe` release (portable ZIP, no Python or installer required).
- Live Warehouse Stock (`X / Y`) + ETA (`~Xm left`, `Full ~Xm`, `FULL`, `EMPTY`).
- 2-Island `+ Merge` view and Surface / All / Underwater zone toggle.
- Automatic local icon extraction (74 official resource icons extracted on first launch from user's Anno 2070 install).
- Automatic Vanilla & A.R.R.C. 2170 detection and synchronization (including custom ARRC buildings and productivity buffs).
- System tray Settings dialog with live preview, Cancel revert, and 1-key / 2-key global hotkey customization.
- Saved window position and responsive column widths.
