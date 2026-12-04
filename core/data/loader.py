"""Data loader and schema validation for Anno 2070 goods and population tiers."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List


from core.paths import bundle_dir

DATA_DIR = bundle_dir() / "core" / "data"


@dataclass(frozen=True)
class Good:
    """Represents a consumable/producible good (or power plant consumer) in Anno 2070."""

    id: str
    name: str
    name_pt: str
    category: str
    factions: tuple[str, ...]
    building: str
    base_production_per_min: float
    inputs_per_min: Dict[str, float]
    eco_sensitive: bool = False
    expansion: str = "Base"


@dataclass(frozen=True)
class PopulationTier:
    """Represents a citizen tier and its per-100-resident consumption rates."""

    id: str
    name: str
    name_pt: str
    faction: str
    level: int
    consumption_per_100: Dict[str, float]
    expansion: str = "Base"
    unlock_thresholds: Dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class GameDatabase:
    """In-memory lookup container for goods and population tiers."""

    goods: Dict[str, Good]
    tiers: Dict[str, PopulationTier]

    def list_goods(self) -> List[Good]:
        return list(self.goods.values())

    def list_tiers(self) -> List[PopulationTier]:
        return list(self.tiers.values())

    def good_tier_levels(self) -> Dict[str, frozenset[int]]:
        """Map each good_id to the set of citizen tier levels (1..4) that consume it."""
        mapping: Dict[str, set[int]] = {gid: set() for gid in self.goods}
        for tier in self.tiers.values():
            for good_id in tier.consumption_per_100:
                mapping.setdefault(good_id, set()).add(tier.level)
        return {gid: frozenset(levels) for gid, levels in mapping.items()}


def load_database(
    data_dir: Path | None = None,
    apply_local_mod_overrides: bool = True,
) -> GameDatabase:
    """Load and validate goods.json and population.json into a GameDatabase.

    When apply_local_mod_overrides=True and using the default data_dir, merges any
    balance rate overrides detected from the user's installed RDAs (e.g. A.R.R.C. 2170).
    """
    base_dir = data_dir or DATA_DIR

    goods_raw = json.loads((base_dir / "goods.json").read_text(encoding="utf-8"))
    pop_raw = json.loads((base_dir / "population.json").read_text(encoding="utf-8"))

    rate_overrides: Dict[str, float] = {}
    if apply_local_mod_overrides and data_dir is None:
        try:
            from core.data.mod_sync import load_local_mod_overrides

            rate_overrides = load_local_mod_overrides().good_rate_overrides
        except Exception:
            rate_overrides = {}

    goods: Dict[str, Good] = {}
    for item in goods_raw["goods"]:
        rate = float(rate_overrides.get(item["id"], item["base_production_per_min"]))
        if rate < 0:
            raise ValueError(f"Good '{item['id']}' cannot have negative production rate.")
        inputs = {k: float(v) for k, v in item.get("inputs_per_min", {}).items()}
        good = Good(
            id=item["id"],
            name=item["name"],
            name_pt=item["name_pt"],
            category=item["category"],
            factions=tuple(item["factions"]),
            building=item["building"],
            base_production_per_min=rate,
            inputs_per_min=inputs,
            eco_sensitive=bool(item.get("eco_sensitive", False)),
            expansion=item.get("expansion", "Base"),
        )
        goods[good.id] = good

    tiers: Dict[str, PopulationTier] = {}
    for item in pop_raw["tiers"]:
        consumption: Dict[str, float] = {}
        for good_id, rate in item["consumption_per_100"].items():
            if good_id not in goods:
                raise ValueError(
                    f"Tier '{item['id']}' references unknown good '{good_id}'."
                )
            val = float(rate)
            if val <= 0:
                raise ValueError(
                    f"Tier '{item['id']}' has non-positive rate for '{good_id}'."
                )
            consumption[good_id] = val

        thresholds = {
            gid: int(val)
            for gid, val in item.get("unlock_thresholds", {}).items()
            if gid in goods and int(val) > 0
        }
        tier = PopulationTier(
            id=item["id"],
            name=item["name"],
            name_pt=item["name_pt"],
            faction=item["faction"],
            level=int(item["level"]),
            consumption_per_100=consumption,
            expansion=item.get("expansion", "Base"),
            unlock_thresholds=thresholds,
        )
        tiers[tier.id] = tier

    return GameDatabase(goods=goods, tiers=tiers)
