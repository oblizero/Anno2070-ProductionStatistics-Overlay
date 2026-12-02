"""Mock / manual JSON reader for testing and fallback when Anno5.exe is not running."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from core.reader.base import BuildingInstance, GameSnapshot, IslandState

DEFAULT_MOCK_PATH = Path(__file__).resolve().parent / "mock_state.json"


class MockGameReader:
    """Reads a realistic sample or user-edited JSON snapshot."""

    def __init__(self, mock_path: Path | None = None) -> None:
        self.mock_path = mock_path or DEFAULT_MOCK_PATH

    def is_available(self) -> bool:
        return self.mock_path.exists()

    def read_snapshot(self) -> GameSnapshot:
        raw = json.loads(self.mock_path.read_text(encoding="utf-8"))
        islands: List[IslandState] = []
        for isl in raw.get("islands", []):
            buildings = [
                BuildingInstance(
                    good_id=b["good_id"],
                    count=int(b.get("count", 1)),
                    productivity=float(b.get("productivity", 1.0)),
                    active=bool(b.get("active", True)),
                )
                for b in isl.get("buildings", [])
            ]
            islands.append(
                IslandState(
                    island_id=isl["island_id"],
                    name=isl["name"],
                    population={k: int(v) for k, v in isl.get("population", {}).items()},
                    buildings=buildings,
                    eco_balance=int(isl.get("eco_balance", 0)),
                )
            )
        return GameSnapshot(
            selected_island_id=raw.get("selected_island_id"),
            islands=islands,
            source="mock",
        )
