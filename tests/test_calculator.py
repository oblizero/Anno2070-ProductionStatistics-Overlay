"""Unit tests for the production/consumption calculator engine."""

import pytest

from core.calculator.engine import calculate_global_balance, calculate_island_balance
from core.data.loader import load_database
from core.reader.base import BuildingInstance, GameSnapshot, IslandState
from core.reader.mock_reader import MockGameReader


def test_island_balance_fish_and_inactive_building() -> None:
    db = load_database()
    island = IslandState(
        island_id="test_1",
        name="Test Island",
        population={"eco_worker": 200},  # 2 * 0.80 = 1.60 t/min fish, 2 * 0.40 = 0.80 t/min tea
        buildings=[
            BuildingInstance(good_id="fish", count=1, productivity=1.0, active=True),  # 2.0 t/min
            BuildingInstance(good_id="tea", count=1, productivity=1.0, active=False),  # inactive
        ],
        eco_balance=0,
    )
    balances = {b.good_id: b for b in calculate_island_balance(island, db)}
    assert balances["fish"].production_per_min == pytest.approx(2.0)
    assert balances["fish"].consumption_per_min == pytest.approx(1.6)
    assert balances["fish"].net_per_min == pytest.approx(0.4)

    assert balances["tea"].production_per_min == pytest.approx(0.0)
    assert balances["tea"].consumption_per_min == pytest.approx(0.8)
    assert balances["tea"].net_per_min == pytest.approx(-0.8)


def test_eco_balance_affects_tea_only() -> None:
    db = load_database()
    island = IslandState(
        island_id="test_eco",
        name="Eco Boost",
        population={},
        buildings=[
            BuildingInstance(good_id="tea", count=1, productivity=1.0, active=True),
            BuildingInstance(good_id="fish", count=1, productivity=1.0, active=True),
        ],
        eco_balance=200,  # +20% for eco-sensitive
    )
    balances = {b.good_id: b for b in calculate_island_balance(island, db)}
    assert balances["tea"].production_per_min == pytest.approx(1.8)
    assert balances["fish"].production_per_min == pytest.approx(2.0)


def test_coal_power_station_consumes_coal() -> None:
    db = load_database()
    island = IslandState(
        island_id="power_test",
        name="Coal Test",
        population={},
        buildings=[
            BuildingInstance(good_id="coal", count=2, productivity=1.0, active=True),
            BuildingInstance(good_id="coal_power_station", count=3, productivity=1.0, active=True),
        ],
    )
    balances = {b.good_id: b for b in calculate_island_balance(island, db)}
    assert "coal_power_station" not in balances
    assert balances["coal"].production_per_min == pytest.approx(4.0)
    assert balances["coal"].consumption_per_min == pytest.approx(6.0)
    assert balances["coal"].net_per_min == pytest.approx(-2.0)


def test_productivity_boost_does_not_inflate_input_consumption() -> None:
    db = load_database()
    island = IslandState(
        island_id="boost_test",
        name="Boost Test",
        population={},
        buildings=[
            BuildingInstance(good_id="convenience_food", count=2, productivity=1.75, active=True),
        ],
    )
    balances = {b.good_id: b for b in calculate_island_balance(island, db, apply_eco_modifier=False)}
    # Output scales to 175%: 2 * 3.0 * 1.75 = 10.5
    assert balances["convenience_food"].production_per_min == pytest.approx(10.5)
    # Input (meat) stays at 100%: 2 * 3.0 * 1.0 = 6.0 (NOT 10.5!)
    assert balances["meat"].consumption_per_min == pytest.approx(6.0)


def test_distillery_is_farm_with_no_rice_input() -> None:
    db = load_database()
    island = IslandState(
        island_id="distillery_test",
        name="Distillery Test",
        population={},
        buildings=[BuildingInstance(good_id="liquor", count=7, productivity=1.0, active=True)],
    )
    balances = {b.good_id: b for b in calculate_island_balance(island, db, apply_eco_modifier=False)}
    assert "rice" not in balances
    assert balances["liquor"].production_per_min == pytest.approx(10.5)


def test_grouped_multi_source_coal_breakdown() -> None:
    db = load_database()
    island = IslandState(
        island_id="coal_multi",
        name="Coal Hub",
        population={},
        buildings=[
            BuildingInstance(good_id="coal", count=2, productivity=1.0, active=True, building_name="Coal Mine"),
            BuildingInstance(good_id="coal", count=8, productivity=1.0, active=True, building_name="Rotary Excavator"),
            BuildingInstance(good_id="iron", count=4, productivity=1.0, active=True, building_name="Iron Smelter"),
            BuildingInstance(good_id="coal_power_station", count=3, productivity=1.0, active=True, building_name="Coal Power Station"),
        ],
    )
    coal = {b.good_id: b for b in calculate_island_balance(island, db, apply_eco_modifier=False)}["coal"]
    assert coal.active_buildings == 10
    prod_map = {e.label: (e.count, e.rate_per_min) for e in coal.producers}
    cons_map = {e.label: (e.count, e.rate_per_min) for e in coal.consumers}
    assert prod_map["Rotary Excavator"] == (8, pytest.approx(16.0))
    assert prod_map["Coal Mine"] == (2, pytest.approx(4.0))
    assert cons_map["Iron Smelter"] == (4, pytest.approx(8.0))
    assert cons_map["Coal Power Station"] == (3, pytest.approx(6.0))


def test_breakdown_tracks_active_over_total_with_paused_buildings() -> None:
    db = load_database()
    island = IslandState(
        island_id="pause_xy",
        name="Pause Test",
        population={},
        buildings=[
            BuildingInstance(good_id="convenience_food", count=9, productivity=1.0, active=True),
            BuildingInstance(good_id="convenience_food", count=1, productivity=0.0, active=False),
            BuildingInstance(good_id="bio_drinks", count=5, productivity=0.0, active=False),
        ],
    )
    bals = {b.good_id: b for b in calculate_island_balance(island, db, apply_eco_modifier=False)}
    cf_prod = bals["convenience_food"].producers[0]
    assert cf_prod.count == 9
    assert cf_prod.total_count == 10
    bd_prod = bals["bio_drinks"].producers[0]
    assert bd_prod.count == 0
    assert bd_prod.total_count == 5
    assert bd_prod.rate_per_min == pytest.approx(0.0)


def test_global_balance_with_mock_reader() -> None:
    db = load_database()
    snapshot: GameSnapshot = MockGameReader().read_snapshot()
    global_bal = calculate_global_balance(snapshot, db)
    assert len(global_bal) > 0
    # Zero-production items must appear at the bottom, sorted by highest consumption first
    zero_idx = next((i for i, b in enumerate(global_bal) if b.production_per_min <= 0), len(global_bal))
    assert all(b.production_per_min > 0 for b in global_bal[:zero_idx])
    assert all(b.production_per_min <= 0 for b in global_bal[zero_idx:])
    zero_cons = [b.consumption_per_min for b in global_bal[zero_idx:]]
    assert zero_cons == sorted(zero_cons, reverse=True)


def test_potential_production_excludes_paused_and_tracks_clogged_and_debuff() -> None:
    db = load_database(apply_local_mod_overrides=False)
    island = IslandState(
        island_id="pot_test",
        name="PotTest",
        eco_balance=-250,  # 0.75x Eco-Balance debuff for eco-sensitive farms (tea)
        buildings=[
            # 1 active building modules smelter running at 50%, potential 125% (+25% item buff)
            BuildingInstance(
                good_id="building_modules",
                count=1,
                productivity=0.5,
                potential_productivity=1.25,
                active=True,
            ),
            # 1 clogged smelter (0% actual, 100% potential)
            BuildingInstance(
                good_id="building_modules",
                count=1,
                productivity=0.0,
                potential_productivity=1.0,
                active=True,
            ),
            # 1 manually paused smelter -> must NOT count toward potential
            BuildingInstance(
                good_id="building_modules",
                count=1,
                productivity=0.0,
                potential_productivity=1.0,
                active=False,
            ),
            # 1 tea farm under -250 Eco-Balance debuff (0.75x)
            BuildingInstance(
                good_id="tea",
                count=1,
                productivity=1.0,
                potential_productivity=1.0,
                active=True,
            ),
        ],
    )
    by_good = {b.good_id: b for b in calculate_island_balance(island, db, apply_eco_modifier=True)}
    bm = by_good["building_modules"]
    # Base rate 1.5/min: actual = 1.5 * 0.5 = 0.75; potential = 1.5 * (1.25 + 1.0) = 3.375
    assert abs(bm.production_per_min - 0.75) < 1e-3
    assert abs(bm.potential_production_per_min - 3.375) < 1e-3
    assert bm.active_buildings == 2
    assert bm.total_buildings == 3

    tea = by_good["tea"]
    # Base rate 1.5/min * 0.75 Eco debuff = 1.125 for both actual and potential
    assert abs(tea.production_per_min - 1.125) < 1e-3
    assert abs(tea.potential_production_per_min - 1.125) < 1e-3

    # Basalt is consumed by Building Modules smelters (1.5/min each, capped at 100% input even with +25% item buff):
    # - 1 active at 50% -> 0.75 actual, 1.50 potential
    # - 1 clogged at 0% -> 0.00 actual, 1.50 potential
    # - 1 paused -> 0.00 actual, 0.00 potential (excluded)
    basalt = by_good["basalt"]
    assert abs(basalt.consumption_per_min - 0.75) < 1e-3
    assert abs(basalt.potential_consumption_per_min - 3.0) < 1e-3
