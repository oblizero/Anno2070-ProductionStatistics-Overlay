"""Abstract reader interface and snapshot models for Anno 2070 game state."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Protocol


@dataclass(frozen=True)
class BuildingInstance:
    """Represents one or more production buildings for a specific good."""

    good_id: str
    count: int = 1
    productivity: float = 1.0  # 1.0 == 100%
    active: bool = True
    building_name: str = ""
    # Max potential productivity when active (1.0 + item boosts, incl. Eco-Balance/fields for farms).
    # When None, calculator defaults potential to `productivity`.
    potential_productivity: float | None = None
    # Optional per-building recipe overrides (used for mod-added buildings like A.R.R.C. 2170
    # that have custom production rates or alternative raw-material inputs).
    base_prod_per_min: float | None = None
    inputs_per_min: Dict[str, float] | None = None


@dataclass(frozen=True)
class IslandState:
    """Represents population and production state on a single island."""

    island_id: str
    name: str
    population: Dict[str, int] = field(default_factory=dict)
    buildings: List[BuildingInstance] = field(default_factory=list)
    eco_balance: int = 0
    is_underwater: bool = False
    stock: Dict[str, int] = field(default_factory=dict)
    stock_capacity: int = 0
    # Optional live population demand (good_id -> tons/min) read directly from Anno5.exe
    # CWarehouse+0x408. Automatically reflects consumption locks (padlocks), global unlock
    # thresholds, and mod/item consumption modifiers. None falls back to population.json.
    live_pop_demand: Dict[str, float] | None = None


@dataclass(frozen=True)
class GameSnapshot:
    """Complete snapshot of all player islands at a point in time."""

    selected_island_id: str | None
    islands: List[IslandState]
    source: str = "unknown"


class GameReader(Protocol):
    """Protocol implemented by both live memory readers and mock/manual readers."""

    def is_available(self) -> bool:
        """Return True if this reader can currently provide game data."""
        ...

    def read_snapshot(self) -> GameSnapshot:
        """Read the current state of islands, population, and production."""
        ...
