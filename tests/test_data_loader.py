"""Unit tests for core.data.loader and icon_extractor."""

from pathlib import Path

from core.data.icon_extractor import (
    GOOD_ICON_INDICES,
    GOOD_ITEM_MAP_INDICES,
    extract_icons_from_game,
    find_anno_install_dir,
)
from core.data.loader import load_database


def test_load_database_succeeds() -> None:
    db = load_database()
    assert len(db.goods) >= 20
    assert len(db.tiers) == 11


def test_deep_ocean_genius_and_goods_present() -> None:
    db = load_database()
    assert "tech_genius" in db.tiers
    genius = db.tiers["tech_genius"]
    assert genius.expansion == "Deep Ocean"
    for expected_good in ("immunity_drugs", "neuroimplants", "lab_instruments", "bionic_suits"):
        assert expected_good in db.goods
        assert expected_good in genius.consumption_per_100


def test_icon_extractor_extracts_official_icons_on_demand(tmp_path: Path) -> None:
    game_dir = find_anno_install_dir()
    if game_dir is None:
        # On CI or PCs without Anno 2070 installed, extractor gracefully writes 0 files
        assert extract_icons_from_game(install_dir=tmp_path / "none", output_dir=tmp_path) == 0
        return

    count = extract_icons_from_game(install_dir=game_dir, output_dir=tmp_path, only_missing=True)
    assert count == len(GOOD_ICON_INDICES) + len(GOOD_ITEM_MAP_INDICES)
    for expected in (
        "building_modules.png",
        "fish.png",
        "immunity_drugs.png",
        "neuroimplants.png",
        "lab_instruments.png",
        "bionic_suits.png",
    ):
        assert (tmp_path / expected).exists()
    # Second run with only_missing=True is a 0-work no-op
    assert extract_icons_from_game(install_dir=game_dir, output_dir=tmp_path, only_missing=True) == 0


def test_local_mod_sync_caches_and_loads_cleanly(tmp_path: Path) -> None:
    from core.data.mod_sync import load_local_mod_overrides

    cache_file = tmp_path / ".mod_cache.json"
    ov = load_local_mod_overrides(cache_path=cache_file)
    assert isinstance(ov.mod_name, str)
    if find_anno_install_dir() is not None:
        assert cache_file.exists()
        assert len(ov.item_buffs) > 0
        # Second call hits mtime/size cache cleanly
        ov2 = load_local_mod_overrides(cache_path=cache_file)
        assert ov2.mod_name == ov.mod_name
        assert ov2.item_buffs == ov.item_buffs
