"""Production vs. Consumption balance calculator with grouped building/population breakdown."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from core.data.loader import GameDatabase
from core.reader.base import GameSnapshot, IslandState


@dataclass(frozen=True)
class BreakdownEntry:
    """Grouped producer or consumer entry for a resource's expandable detail panel."""

    label: str
    count: int  # active buildings (or resident count for consumer_pop)
    rate_per_min: float
    kind: str  # "producer" | "consumer_building" | "consumer_pop"
    total_count: int = 0  # total built buildings (active + paused); equals count for pop


@dataclass(frozen=True)
class GoodBalance:
    """Net production and consumption summary for a single good (tons/min)."""

    good_id: str
    name: str
    name_pt: str
    category: str
    production_per_min: float
    consumption_per_min: float
    net_per_min: float
    active_buildings: int
    total_buildings: int = 0
    potential_production_per_min: float = 0.0
    potential_consumption_per_min: float = 0.0
    stock: int = 0
    stock_capacity: int = 0
    producers: Tuple[BreakdownEntry, ...] = ()
    consumers: Tuple[BreakdownEntry, ...] = ()


def format_stock_eta(stock: int, capacity: int, net_per_min: float) -> Tuple[str, str]:
    """Return (short_eta_text, hex_color) estimating time until stock empties or fills."""
    if capacity <= 0:
        return "", "#64748b"
    if net_per_min < -0.005:
        if stock <= 0:
            return "EMPTY", "#f87171"
        mins = stock / abs(net_per_min)
        if mins < 1.0:
            return "<1m left", "#f87171"
        if mins < 60.0:
            return f"~{int(round(mins))}m left", "#f87171" if mins < 10.0 else "#fbbf24"
        if mins < 600.0:
            return f"~{mins / 60.0:.1f}h left", "#94a3b8"
        return "~10h+ left", "#64748b"
    if net_per_min > 0.005:
        if stock >= capacity:
            return "FULL", "#38bdf8"
        mins = (capacity - stock) / net_per_min
        if mins < 1.0:
            return "Full <1m", "#38bdf8"
        if mins < 60.0:
            return f"Full ~{int(round(mins))}m", "#7dd3fc"
        if mins < 600.0:
            return f"Full ~{mins / 60.0:.1f}h", "#64748b"
        return "Full ~10h+", "#64748b"
    if stock >= capacity:
        return "FULL", "#38bdf8"
    return "", "#64748b"


def eco_balance_multiplier(eco_balance: int) -> float:
    """Compute Eco-Balance productivity multiplier (clamped between 0.5x and 1.5x)."""
    return max(0.5, min(1.5, 1.0 + eco_balance / 1000.0))


def calculate_island_balance(
    island: IslandState,
    db: GameDatabase,
    apply_eco_modifier: bool = True,
) -> List[GoodBalance]:
    """Calculate per-minute production, consumption, net balance, and grouped breakdown."""
    prod_totals: Dict[str, float] = {}
    pot_totals: Dict[str, float] = {}
    cons_totals: Dict[str, float] = {}
    pot_cons_totals: Dict[str, float] = {}
    building_counts: Dict[str, int] = {}
    # good_id -> { (kind, label): [active_count, total_count, rate_per_min] }
    prod_groups: Dict[str, Dict[Tuple[str, str], List[float]]] = {}
    cons_groups: Dict[str, Dict[Tuple[str, str], List[float]]] = {}

    # 1. Consumption from population
    # Prefer live engine demand (CWarehouse+0x408) when available — it reflects manual
    # consumption locks (padlocks), global unlock thresholds, and exact Vanilla/mod rates.
    if island.live_pop_demand is not None:
        total_residents = sum(r for r in island.population.values() if r > 0)
        for good_id, live_rate in island.live_pop_demand.items():
            if live_rate <= 0 or good_id not in db.goods:
                continue
            cons_totals[good_id] = cons_totals.get(good_id, 0.0) + live_rate
            pot_cons_totals[good_id] = pot_cons_totals.get(good_id, 0.0) + live_rate
            grp = cons_groups.setdefault(good_id, {})
            key = ("consumer_pop", "Citizens")
            entry = grp.get(key)
            if entry is None:
                grp[key] = [float(total_residents), float(total_residents), live_rate]
            else:
                entry[0] += total_residents
                entry[1] += total_residents
                entry[2] += live_rate
    else:
        # Fallback: theoretical consumption from population.json (respecting unlock thresholds)
        max_level_by_faction: Dict[str, int] = {}
        for tid, res in island.population.items():
            if res > 0 and tid in db.tiers:
                t = db.tiers[tid]
                if t.level > max_level_by_faction.get(t.faction, 0):
                    max_level_by_faction[t.faction] = t.level

        for tier_id, residents in island.population.items():
            if residents <= 0 or tier_id not in db.tiers:
                continue
            tier = db.tiers[tier_id]
            has_higher_tier = max_level_by_faction.get(tier.faction, 0) > tier.level
            for good_id, rate_per_100 in tier.consumption_per_100.items():
                min_pop = tier.unlock_thresholds.get(good_id, 0)
                if min_pop > 0 and residents < min_pop and not has_higher_tier:
                    continue
                cons = (residents / 100.0) * rate_per_100
                cons_totals[good_id] = cons_totals.get(good_id, 0.0) + cons
                pot_cons_totals[good_id] = pot_cons_totals.get(good_id, 0.0) + cons
                grp = cons_groups.setdefault(good_id, {})
                key = ("consumer_pop", tier.name)
                entry = grp.get(key)
                if entry is None:
                    grp[key] = [float(residents), float(residents), cons]
                else:
                    entry[0] += residents
                    entry[1] += residents
                    entry[2] += cons

    # 2. Production & factory/power-plant input consumption (tracking both active & paused totals)
    eco_mult = eco_balance_multiplier(island.eco_balance) if apply_eco_modifier else 1.0
    for b in island.buildings:
        if b.count <= 0:
            continue
        good = db.goods.get(b.good_id)
        if good is None and not b.inputs_per_min:
            continue
        bld_label = b.building_name or (good.building if good is not None else b.good_id)
        eco_sensitive = good.eco_sensitive if good is not None else False
        mult = (b.productivity * (eco_mult if eco_sensitive else 1.0)) if b.active else 0.0
        pot_p = b.potential_productivity if b.potential_productivity is not None else b.productivity
        pot_mult = (pot_p * (eco_mult if eco_sensitive else 1.0)) if b.active else 0.0

        base_prod = (
            b.base_prod_per_min
            if b.base_prod_per_min is not None
            else (good.base_production_per_min if good is not None else 0.0)
        )
        if good is not None and base_prod > 0:
            output = b.count * base_prod * mult if b.active else 0.0
            pot_output = b.count * base_prod * pot_mult if b.active else 0.0
            prod_totals[b.good_id] = prod_totals.get(b.good_id, 0.0) + output
            pot_totals[b.good_id] = pot_totals.get(b.good_id, 0.0) + max(output, pot_output)
            if b.active:
                building_counts[b.good_id] = building_counts.get(b.good_id, 0) + b.count
            grp = prod_groups.setdefault(b.good_id, {})
            key = ("producer", bld_label)
            entry = grp.get(key)
            act_add = float(b.count) if b.active else 0.0
            if entry is None:
                grp[key] = [act_add, float(b.count), output]
            else:
                entry[0] += act_add
                entry[1] += b.count
                entry[2] += output

        # Item productivity boosts (> 100%) increase output count without increasing
        # raw-material input consumption (which stays capped at 100% base rate).
        input_mult = min(1.0, mult) if b.active else 0.0
        pot_input_mult = min(1.0, max(mult, pot_mult)) if b.active else 0.0
        inputs_map = (
            b.inputs_per_min
            if b.inputs_per_min is not None
            else (good.inputs_per_min if good is not None else {})
        )
        for inp_id, inp_rate in inputs_map.items():
            if inp_id in db.goods:
                cons = b.count * inp_rate * input_mult if b.active else 0.0
                pot_cons = b.count * inp_rate * pot_input_mult if b.active else 0.0
                cons_totals[inp_id] = cons_totals.get(inp_id, 0.0) + cons
                pot_cons_totals[inp_id] = pot_cons_totals.get(inp_id, 0.0) + max(cons, pot_cons)
                grp = cons_groups.setdefault(inp_id, {})
                key = ("consumer_building", bld_label)
                entry = grp.get(key)
                act_add = float(b.count) if b.active else 0.0
                if entry is None:
                    grp[key] = [act_add, float(b.count), cons]
                else:
                    entry[0] += act_add
                    entry[1] += b.count
                    entry[2] += cons

    return _build_balance_list(
        db,
        prod_totals,
        cons_totals,
        building_counts,
        prod_groups,
        cons_groups,
        pot_totals=pot_totals,
        pot_cons_totals=pot_cons_totals,
        stock_totals=island.stock,
        stock_capacity=island.stock_capacity,
    )


def calculate_global_balance(
    snapshot: GameSnapshot,
    db: GameDatabase,
    apply_eco_modifier: bool = True,
) -> List[GoodBalance]:
    """Aggregate production, consumption, stock, and grouped breakdowns across all islands."""
    prod_totals: Dict[str, float] = {}
    pot_totals: Dict[str, float] = {}
    cons_totals: Dict[str, float] = {}
    pot_cons_totals: Dict[str, float] = {}
    building_counts: Dict[str, int] = {}
    stock_totals: Dict[str, int] = {}
    total_capacity = 0
    prod_groups: Dict[str, Dict[Tuple[str, str], List[float]]] = {}
    cons_groups: Dict[str, Dict[Tuple[str, str], List[float]]] = {}

    for island in snapshot.islands:
        total_capacity += island.stock_capacity
        for gid, amt in island.stock.items():
            if gid in db.goods:
                stock_totals[gid] = stock_totals.get(gid, 0) + amt
        for item in calculate_island_balance(
            island, db, apply_eco_modifier=apply_eco_modifier
        ):
            prod_totals[item.good_id] = (
                prod_totals.get(item.good_id, 0.0) + item.production_per_min
            )
            pot_totals[item.good_id] = (
                pot_totals.get(item.good_id, 0.0) + item.potential_production_per_min
            )
            cons_totals[item.good_id] = (
                cons_totals.get(item.good_id, 0.0) + item.consumption_per_min
            )
            pot_cons_totals[item.good_id] = (
                pot_cons_totals.get(item.good_id, 0.0) + item.potential_consumption_per_min
            )
            building_counts[item.good_id] = (
                building_counts.get(item.good_id, 0) + item.active_buildings
            )

            pgrp = prod_groups.setdefault(item.good_id, {})
            for pe in item.producers:
                key = (pe.kind, pe.label)
                tot = pe.total_count or pe.count
                cur = pgrp.get(key)
                if cur is None:
                    pgrp[key] = [float(pe.count), float(tot), pe.rate_per_min]
                else:
                    cur[0] += pe.count
                    cur[1] += tot
                    cur[2] += pe.rate_per_min

            cgrp = cons_groups.setdefault(item.good_id, {})
            for ce in item.consumers:
                key = (ce.kind, ce.label)
                tot = ce.total_count or ce.count
                cur = cgrp.get(key)
                if cur is None:
                    cgrp[key] = [float(ce.count), float(tot), ce.rate_per_min]
                else:
                    cur[0] += ce.count
                    cur[1] += tot
                    cur[2] += ce.rate_per_min

    return _build_balance_list(
        db,
        prod_totals,
        cons_totals,
        building_counts,
        prod_groups,
        cons_groups,
        pot_totals=pot_totals,
        pot_cons_totals=pot_cons_totals,
        stock_totals=stock_totals,
        stock_capacity=total_capacity,
    )


def _to_entries(group_map: Dict[Tuple[str, str], List[float]]) -> Tuple[BreakdownEntry, ...]:
    entries = [
        BreakdownEntry(
            label=label,
            count=int(round(act_cnt)),
            total_count=int(round(tot_cnt)),
            rate_per_min=round(rate, 3),
            kind=kind,
        )
        for (kind, label), (act_cnt, tot_cnt, rate) in group_map.items()
        if tot_cnt > 0
    ]
    entries.sort(key=lambda e: (-e.rate_per_min, -e.total_count, e.label))
    return tuple(entries)


def _build_balance_list(
    db: GameDatabase,
    prod_totals: Dict[str, float],
    cons_totals: Dict[str, float],
    building_counts: Dict[str, int],
    prod_groups: Dict[str, Dict[Tuple[str, str], List[float]]],
    cons_groups: Dict[str, Dict[Tuple[str, str], List[float]]],
    pot_totals: Dict[str, float] | None = None,
    pot_cons_totals: Dict[str, float] | None = None,
    stock_totals: Dict[str, int] | None = None,
    stock_capacity: int = 0,
) -> List[GoodBalance]:
    pots = pot_totals or {}
    pot_cons = pot_cons_totals or {}
    stocks = stock_totals or {}
    active_ids = (
        set(prod_totals.keys())
        | set(pots.keys())
        | set(cons_totals.keys())
        | set(pot_cons.keys())
        | {k for k, v in stocks.items() if v > 0 and k in db.goods}
    )
    results: List[GoodBalance] = []
    for good_id in active_ids:
        good = db.goods[good_id]
        prod = round(prod_totals.get(good_id, 0.0), 3)
        pot = round(max(prod, pots.get(good_id, 0.0)), 3)
        cons = round(cons_totals.get(good_id, 0.0), 3)
        pcons = round(max(cons, pot_cons.get(good_id, 0.0)), 3)
        prod_entries = _to_entries(prod_groups.get(good_id, {}))
        cons_entries = _to_entries(cons_groups.get(good_id, {}))
        total_blds = sum(e.total_count or e.count for e in prod_entries)
        results.append(
            GoodBalance(
                good_id=good_id,
                name=good.name,
                name_pt=good.name_pt,
                category=good.category,
                production_per_min=prod,
                consumption_per_min=cons,
                net_per_min=round(prod - cons, 3),
                active_buildings=building_counts.get(good_id, 0),
                total_buildings=total_blds,
                potential_production_per_min=pot,
                potential_consumption_per_min=pcons,
                stock=stocks.get(good_id, 0),
                stock_capacity=stock_capacity,
                producers=prod_entries,
                consumers=cons_entries,
            )
        )
    # Sort:
    # 1. Resources with active production (> 0) first (deficits first, then surpluses)
    # 2. Resources with zero production at the bottom, ordered by highest consumption first
    results.sort(
        key=lambda r: (
            r.production_per_min <= 0,
            -r.consumption_per_min if r.production_per_min <= 0 else (0 if r.net_per_min < 0 else 1),
            r.net_per_min if r.production_per_min > 0 else 0.0,
            r.name_pt,
        )
    )
    return results
