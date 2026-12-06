"""Automatic, zero-intervention local mod / balance-patch synchronization.

Reads the user's own installed `patch8.rda` and `addon1.rda` (e.g., Vanilla or
A.R.R.C. 2170) and caches any extra productivity items, new production building
GUIDs, or modified production times in `core/data/.mod_cache.json` keyed by RDA
file size & mtime. Never modifies tracked Vanilla JSON files.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from core.data.icon_extractor import _extract_dds_from_rda, find_anno_install_dir
from core.paths import mod_cache_path

MOD_CACHE_PATH = mod_cache_path()
MOD_CACHE_VERSION = 3

# Maps Anno 2070 XML <Product> names to our internal good_id keys
XML_PRODUCT_TO_GOOD_ID: Dict[str, str] = {
    "BuildingModules": "building_modules",
    "Tools": "tools",
    "Wood": "wood",
    "Glass": "glass",
    "Concrete": "concrete",
    "Steel": "steel",
    "Carbon": "carbon",
    "Fish": "fish",
    "ComfortFood": "pasta_dishes",
    "HealthFood": "health_food",
    "TVDinner": "convenience_food",
    "LuxuryMeal": "luxury_meals",
    "FunctionalFood": "functional_food",
    "Tea": "tea",
    "HealthDrink": "bio_drinks",
    "Liquor": "liquor",
    "Champagne": "champagne",
    "EnergyDrink": "energy_drinks",
    "Toys": "plastics",
    "Jewelry": "jewelry",
    "Pharmaceuticals": "pharmaceuticals",
    "Communicator": "communicators",
    "Holographer": "3d_projectors",
    "HomeRobot": "service_bots",
    "Coal": "coal",
    "Granulate": "basalt",
    "IronOre": "iron_ore",
    "Iron": "iron",
    "Copper": "copper",
    "Limestone": "limestone",
    "Sand": "sand",
    "RawOil": "crude_oil",
    "Oil": "oil",
    "Microchips": "microchips",
    "Sugar": "sugar",
    "ManganeseNodules": "manganese_nodules",
    "RareEarths": "rare_earths",
    "Diamonds": "diamonds",
    "Uranium": "uranium",
    "Meat": "meat",
    "SuperFlavor": "flavoring",
    "Explosives": "weapons",
    "Lobster": "lobster",
    "Truffles": "truffles",
    "Grapes": "grapes",
    "GoldNuggets": "gold_nuggets",
    "Gold": "gold",
    "OmegaAcids": "fat",
    "SecretIngredient": "secret_ingredients",
    "Soy": "rice",
    "Vegetables": "vegetables",
    "Fruits": "fruit",
    "Milk": "milk",
    "Grain": "grain",
    "Flour": "flour",
    "Corn": "corn",
    "Biopolymer": "biopolymers",
    "Caffeine": "coffee",
    "Algae": "algae",
    "FuleRod": "fuel_rods",
    "Kerosene": "kerosene",
    "Weapons": "weapons",
    "HeavyWeapons": "weapons",
    "AdvancedWeapons": "weapons",
    "CoralExtract": "immunity_drugs",
    "LaboratoryInstruments": "lab_instruments",
    "NeuroImplants": "neuroimplants",
    "BioSuites": "bionic_suits",
    "Enzymes": "enzymes",
    "Platinum": "platinum",
    "Sponges": "sponges",
    "Lithium": "lithium",
    "EnergyCells": "energy_cells",
    "Exoskeleton": "exoskeleton",
    "Coral": "coral",
}


@dataclass
class ModOverrides:
    """In-memory dynamic overrides extracted from the user's installed game RDAs."""

    mod_name: str = "Vanilla"
    item_buffs: Dict[int, float] = field(default_factory=dict)  # item_guid -> boost (e.g. 0.25)
    building_guids: Dict[int, str] = field(default_factory=dict)  # bld_guid -> good_id
    building_names: Dict[int, str] = field(default_factory=dict)  # bld_guid -> display name
    good_rate_overrides: Dict[str, float] = field(default_factory=dict)  # good_id -> base_prod/min
    # Per-building recipe overrides for mod-added buildings (e.g. A.R.R.C. Sand-Processing Plant,
    # Crude Oil Powerplant, Synthetic Coal Factory): guid -> (base_prod_per_min, {input_good_id: rate/min})
    building_recipes: Dict[int, Tuple[float, Dict[str, float]]] = field(default_factory=dict)


def _rda_fingerprint(game_dir: Path) -> List[List]:
    md = game_dir / "maindata"
    fp: List[List] = []
    for name in ("Data1.rda", "patch8.rda", "addon1.rda"):
        p = md / name
        if p.exists():
            st = p.stat()
            fp.append([name, st.st_size, st.st_mtime_ns])
    return fp


def _detect_mod_name(game_dir: Path) -> str:
    if (game_dir / "Backup_ARRC").exists() or (game_dir / "Uninstall_A.R.R.C..lnk").exists():
        return "A.R.R.C. 2170"
    return "Vanilla"


def _extract_productivity_buffs(xml_bytes: bytes) -> Dict[int, float]:
    out: Dict[int, float] = {}
    try:
        root = ET.fromstring(xml_bytes)
        for asset in root.iter("Asset"):
            pu = asset.find("./Values/ProductionUpgrade")
            if pu is None:
                continue
            pct = 0.0
            for tag in ("ProductionCount", "ProductionTime", "ProductivityUpgrade", "ProductionSpeed"):
                val_txt = (pu.findtext(f"./{tag}/Value") or "").strip()
                if val_txt:
                    try:
                        pct += abs(float(val_txt))
                    except ValueError:
                        pass
            if pct <= 0:
                continue
            guid_txt = (asset.findtext("./Values/Standard/GUID") or "").strip()
            if guid_txt.isdigit():
                out[int(guid_txt)] = pct / 100.0
        return out
    except ET.ParseError:
        # Some mods (e.g. A.R.R.C. 2170's features.xml) contain minor XML tag typos that
        # cause strict ElementTree parsing to abort the whole file. Fall back to tolerant
        # per-<Asset> regex extraction so all productivity items are still recovered.
        text = xml_bytes.decode("utf-8", errors="ignore")
        for m in re.finditer(r"<Asset\b[^>]*>(.*?)</Asset>", text, re.DOTALL):
            block = m.group(1)
            pu_m = re.search(r"<ProductionUpgrade>(.*?)</ProductionUpgrade>", block, re.DOTALL)
            if not pu_m:
                continue
            pu_txt = pu_m.group(1)
            pct = 0.0
            for tag in ("ProductionCount", "ProductionTime", "ProductivityUpgrade", "ProductionSpeed"):
                vm = re.search(rf"<{tag}>.*?<Value>\s*([-+]?\d+(?:\.\d+)?)\s*</Value>.*?</{tag}>", pu_txt, re.DOTALL)
                if vm:
                    pct += abs(float(vm.group(1)))
            if pct <= 0:
                continue
            gm = re.search(r"<Standard>.*?<GUID>\s*(\d+)\s*</GUID>.*?</Standard>", block, re.DOTALL)
            if gm:
                out[int(gm.group(1))] = pct / 100.0
        return out


def _extract_production_buildings(
    xml_bytes: bytes,
) -> Dict[int, Tuple[str, str, int, Dict[str, float]]]:
    """Return {guid: (name, xml_product, production_time_ms, inputs_per_min)} for WareProduction assets.

    Also captures resource-consuming power plants (no <Product>, <SpecialProductIcon>Energy</SpecialProductIcon>,
    and <Factory><RawMaterial1>) when ProductionTime > 0.
    """
    out: Dict[int, Tuple[str, str, int, Dict[str, float]]] = {}
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return out
    for asset in root.iter("Asset"):
        wp = asset.find("./Values/WareProduction")
        if wp is None:
            continue
        guid_txt = (asset.findtext("./Values/Standard/GUID") or "").strip()
        if not guid_txt.isdigit():
            continue
        prod = (wp.findtext("Product") or "").strip()
        spec = (wp.findtext("SpecialProductIcon") or "").strip()
        pt_txt = (wp.findtext("ProductionTime") or "").strip()
        pt = int(pt_txt) if pt_txt.isdigit() else 0

        # Parse Factory raw-material inputs (RawNeeded defaults to 1000 milli-tons = 1.0t/cycle)
        inputs_per_min: Dict[str, float] = {}
        fac = asset.find("./Values/Factory")
        if fac is not None and pt > 0:
            cycles_per_min = 60000.0 / pt
            for idx in ("1", "2"):
                raw_xml = (fac.findtext(f"RawMaterial{idx}") or "").strip()
                if not raw_xml:
                    continue
                raw_gid = XML_PRODUCT_TO_GOOD_ID.get(raw_xml)
                if not raw_gid:
                    continue
                rn_txt = (fac.findtext(f"RawNeeded{idx}") or "").strip()
                rn = int(rn_txt) if rn_txt.isdigit() else 1000
                rate = round((rn / 1000.0) * cycles_per_min, 4)
                if rate > 0:
                    inputs_per_min[raw_gid] = inputs_per_min.get(raw_gid, 0.0) + rate

        if not prod and not (spec == "Energy" and inputs_per_min):
            continue

        name = (asset.findtext("./Values/Standard/Name") or "").strip()
        out[int(guid_txt)] = (name, prod, pt, inputs_per_min)
    return out


def load_local_mod_overrides(
    install_dir: Optional[Path] = None,
    cache_path: Path = MOD_CACHE_PATH,
) -> ModOverrides:
    """Detect and load dynamic mod overrides (e.g. A.R.R.C. 2170) from local RDAs.

    Uses an mtime/size cache so repeated startups take <1ms and falls back cleanly
    to empty overrides if Anno 2070 is not installed locally.
    """
    game_dir = find_anno_install_dir(explicit_dir=install_dir)
    if game_dir is None:
        return ModOverrides()

    fp = _rda_fingerprint(game_dir)
    mod_name = _detect_mod_name(game_dir)

    if cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if (
                cached.get("cache_version") == MOD_CACHE_VERSION
                and cached.get("fingerprint") == fp
                and cached.get("mod_name") == mod_name
            ):
                raw_recipes = cached.get("building_recipes", {})
                recipes: Dict[int, Tuple[float, Dict[str, float]]] = {
                    int(k): (
                        float(v[0]),
                        {str(ik): float(iv) for ik, iv in dict(v[1]).items()},
                    )
                    for k, v in raw_recipes.items()
                    if isinstance(v, list) and len(v) == 2
                }
                return ModOverrides(
                    mod_name=mod_name,
                    item_buffs={int(k): float(v) for k, v in cached.get("item_buffs", {}).items()},
                    building_guids={int(k): str(v) for k, v in cached.get("building_guids", {}).items()},
                    building_names={int(k): str(v) for k, v in cached.get("building_names", {}).items()},
                    good_rate_overrides={
                        str(k): float(v) for k, v in cached.get("good_rate_overrides", {}).items()
                    },
                    building_recipes=recipes,
                )
        except Exception:
            pass

    md = game_dir / "maindata"
    item_buffs: Dict[int, float] = {}
    for rda, rel in (
        ("patch8.rda", "data/config/features/items.xml"),
        ("patch8.rda", "data/config/features/features.xml"),
        ("patch8.rda", "data/config/game/assets.xml"),
        ("addon1.rda", "addondata/config/features/items.xml"),
        ("addon1.rda", "addondata/config/balancing/addon_01_features.xml"),
        ("addon1.rda", "addondata/config/balancing/addon_01_assets.xml"),
    ):
        xb = _extract_dds_from_rda(md / rda, rel)
        if xb:
            item_buffs.update(_extract_productivity_buffs(xb))

    # Compare Data1.rda (Vanilla baseline) vs patch8.rda / addon1.rda / mod XMLs
    base_blds: Dict[int, Tuple[str, str, int, Dict[str, float]]] = {}
    d1_bytes = _extract_dds_from_rda(md / "Data1.rda", "data/config/game/assets.xml")
    if d1_bytes:
        base_blds = _extract_production_buildings(d1_bytes)

    patched_blds: Dict[int, Tuple[str, str, int, Dict[str, float]]] = {}
    mod_custom_guids: set[int] = set()
    for rda, rel, is_mod_xml in (
        ("patch8.rda", "data/config/game/assets.xml", False),
        ("addon1.rda", "addondata/config/balancing/addon_01_assets.xml", False),
        ("patch8.rda", "data/config/arrc/buildings_arrc.xml", True),
        ("patch8.rda", "data/config/arrc/buildings_addon_arrc.xml", True),
        ("patch8.rda", "data/config/arrc/buildings_special_others_arrc.xml", True),
    ):
        xb = _extract_dds_from_rda(md / rda, rel)
        if xb:
            parsed = _extract_production_buildings(xb)
            patched_blds.update(parsed)
            if is_mod_xml:
                mod_custom_guids.update(parsed.keys())

    building_guids: Dict[int, str] = {}
    building_names: Dict[int, str] = {}
    good_rate_overrides: Dict[str, float] = {}
    building_recipes: Dict[int, Tuple[float, Dict[str, float]]] = {}

    for guid, (name, xml_prod, pt, inputs_per_min) in patched_blds.items():
        if xml_prod:
            gid = XML_PRODUCT_TO_GOOD_ID.get(xml_prod)
            if not gid:
                continue
        elif inputs_per_min and guid in mod_custom_guids:
            # Mod-added power plant / consumer-only building (e.g. Crude Oil Powerplant)
            gid = f"_mod_consumer_{guid}"
        else:
            continue

        building_guids[guid] = gid
        if guid not in base_blds and name:
            building_names[guid] = name.replace("_", " ").title()

        # Store per-building recipe overrides for mod-added custom buildings (so alternative
        # recipes like Basalt->Sand or Algae->Coal coexist with Vanilla buildings on the same island)
        if guid in mod_custom_guids and pt > 0:
            prod_rate = round(60000.0 / pt, 4) if xml_prod else 0.0
            building_recipes[guid] = (prod_rate, inputs_per_min)

        # Only override Vanilla good base_production_per_min when an explicit ProductionTime changed
        if guid in base_blds and xml_prod:
            base_pt = base_blds[guid][2]
            if pt > 0 and base_pt > 0 and pt != base_pt:
                good_rate_overrides[gid] = round(60000.0 / pt, 4)

    overrides = ModOverrides(
        mod_name=mod_name,
        item_buffs=item_buffs,
        building_guids=building_guids,
        building_names=building_names,
        good_rate_overrides=good_rate_overrides,
        building_recipes=building_recipes,
    )

    try:
        cache_path.write_text(
            json.dumps(
                {
                    "cache_version": MOD_CACHE_VERSION,
                    "fingerprint": fp,
                    "mod_name": mod_name,
                    "item_buffs": {str(k): v for k, v in item_buffs.items()},
                    "building_guids": {str(k): v for k, v in building_guids.items()},
                    "building_names": {str(k): v for k, v in building_names.items()},
                    "good_rate_overrides": good_rate_overrides,
                    "building_recipes": {
                        str(k): [v[0], v[1]] for k, v in building_recipes.items()
                    },
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass

    return overrides
