# Changelog

## [0.9.1-beta] - 2026-12-07
- Smooth expand/collapse animation on resource details.
- Fixed island dropdown scroll resetting during live updates.
- Major UI performance improvements when switching islands, merging, filtering, or searching.

## [0.9.0-beta] - 2026-12-06
- Added potential consumption bar (dark purple) and `Actual / Potential` display in `Cons./min`.
- Reads live population demand directly from the game, respecting manual consumption locks (padlocks) and unlock thresholds.
- Fixed missing A.R.R.C. 2170 productivity boost items.
- Reduced memory polling overhead.

## [0.8.3-beta] - 2026-12-06
- Added max potential production bar (orange) and `Actual / Potential` display in `Prod./min` (excluding paused buildings).
- Newly colonized islands with only a Warehouse/Kontor now appear in the island list.

## [0.8.2-beta] - 2026-12-04
- Respects population unlock thresholds per tier.
- Pauses global toggle hotkey while the Settings dialog is open.
- Simplified Settings dialog to Hotkey, Opacity, and Window Size.

## [0.8.0-beta] - 2026-12-04
- First public beta standalone Windows 64-bit `.exe` release.
- Live production vs. consumption (`t/min`), warehouse stock + ETA, 2-island `+ Merge`, Surface/Underwater filter, and automatic Vanilla & A.R.R.C. 2170 support.
- Automatic local extraction of official resource icons from your Anno 2070 installation.
