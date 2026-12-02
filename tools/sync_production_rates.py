"""Sync BOTH base_production_per_min AND inputs_per_min in core/data/goods.json
directly from Anno 2070's official assets.xml (eliminating fake farm inputs)."""

from __future__ import annotations

import json
import struct
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

# Maps assets.xml RawMaterial XML names -> our goods.json IDs
_RAW_MATERIAL_MAP = {
    "Coal": "coal",
    "IronOre": "iron_ore",
    "Iron": "iron",
    "Sand": "sand",
    "Limestone": "limestone",
    "RawOil": "crude_oil",
    "Oil": "oil",
    "Copper": "copper",
    "Microchips": "microchips",
    "GoldNuggets": "gold_nuggets",
    "Gold": "gold",
    "Diamonds": "diamonds",
    "Uranium": "uranium",
    "FuleRod": "fuel_rods",
    "Biopolymer": "biopolymers",
    "Soy": "rice",
    "Vegetables": "vegetables",
    "Grain": "grain",
    "Flour": "flour",
    "Fruits": "fruit",
    "Milk": "milk",
    "Meat": "meat",
    "Grapes": "grapes",
    "Sugar": "sugar",
    "Caffeine": "coffee",
    "Algae": "algae",
    "SuperFlavor": "fat",
    "Glass": "glass",
}


def _decrypt(data: bytes) -> bytes:
    out = bytearray(data)
    seed = 0xA2C2A
    for i in range(0, len(out) - 1, 2):
        seed = (seed * 0x343FD + 0x269EC3) & 0xFFFFFFFF
        k = (seed >> 16) & 0x7FFF
        w = struct.unpack_from("<H", out, i)[0] ^ k
        struct.pack_into("<H", out, i, w)
    return bytes(out)


def extract_assets_xml(rda_path: Path) -> bytes | None:
    with rda_path.open("rb") as fp:
        fp.seek(0x414)
        pos = struct.unpack("<I", fp.read(4))[0]
        fp.seek(0, 2)
        flen = fp.tell()
        while 0 < pos < flen:
            fp.seek(pos)
            flags, nfiles, csize, usize, next_pos = struct.unpack("<IIIII", fp.read(20))
            if nfiles > 0 and csize > 0 and csize < 20_000_000:
                fp.seek(pos - csize)
                raw = fp.read(csize)
                if flags & 2:
                    raw = _decrypt(raw)
                if flags & 1:
                    raw = zlib.decompress(raw)
                entry_sz = len(raw) // nfiles
                for i in range(nfiles):
                    ent = raw[i * entry_sz : (i + 1) * entry_sz]
                    fname = ent[:520].decode("utf-16le", errors="ignore").split("\x00")[0]
                    if fname.lower() == "data/config/game/assets.xml":
                        foff, fcsize, _ = struct.unpack_from("<III", ent, 520)
                        fp.seek(foff)
                        fraw = fp.read(fcsize)
                        if flags & 2:
                            fraw = _decrypt(fraw)
                        if flags & 1:
                            fraw = zlib.decompress(fraw)
                        return fraw
            if next_pos <= pos:
                break
            pos = next_pos
    return None


def main() -> int:
    rda = Path(r"D:\SteamLibrary\steamapps\common\Anno 2070\maindata\Data1.rda")
    xml_bytes = extract_assets_xml(rda)
    if not xml_bytes:
        print("assets.xml not found")
        return 1

    root = ET.fromstring(xml_bytes)
    guid_info: dict[int, tuple[float, dict[str, float]]] = {}
    for asset in root.iter("Asset"):
        g = asset.findtext("./Values/Standard/GUID")
        if not g or not g.isdigit():
            continue
        pt = asset.findtext("./Values/WareProduction/ProductionTime")
        pc = asset.findtext("./Values/WareProduction/ProductionCount")
        tpl = asset.findtext("./Template") or ""
        if pt and pt.isdigit() and int(pt) > 0:
            ms = int(pt)
        elif "Factory" in tpl or "Farm" in tpl or "Power" in tpl:
            ms = 20000
        else:
            continue
        cnt = int(pc) if (pc and pc.isdigit() and int(pc) > 0) else 1000
        cycles_per_min = 60000.0 / ms
        prod_per_min = round(cycles_per_min * (cnt / 1000.0), 4)

        inputs: dict[str, float] = {}
        fac = asset.find("./Values/Factory")
        if fac is not None:
            for idx in ("1", "2"):
                rm = fac.findtext(f"./RawMaterial{idx}")
                if not rm:
                    continue
                mapped = _RAW_MATERIAL_MAP.get(rm)
                if not mapped:
                    continue
                rn_txt = fac.findtext(f"./RawNeeded{idx}")
                rn = int(rn_txt) if (rn_txt and rn_txt.isdigit() and int(rn_txt) > 0) else 1000
                inputs[mapped] = round(cycles_per_min * (rn / 1000.0), 4)

        guid_info[int(g)] = (prod_per_min, inputs)

    offsets = json.loads(Path("core/reader/offsets.json").read_text(encoding="utf-8"))
    goods_path = Path("core/data/goods.json")
    goods_doc = json.loads(goods_path.read_text(encoding="utf-8"))
    good_to_guids: dict[str, list[int]] = {}
    for g_str, gid in offsets["building_guids"].items():
        good_to_guids.setdefault(gid, []).append(int(g_str))

    for item in goods_doc["goods"]:
        guids = good_to_guids.get(item["id"], [])
        matches = [guid_info[g] for g in guids if g in guid_info]
        if not matches:
            continue
        official_prod, official_inputs = matches[0]
        if item["base_production_per_min"] > 0:
            item["base_production_per_min"] = official_prod
        old_inputs = item.get("inputs_per_min", {})
        if old_inputs != official_inputs:
            print(f"  INPUTS {item['id']:22s}: {old_inputs} -> {official_inputs}")
            if official_inputs:
                item["inputs_per_min"] = official_inputs
            else:
                item.pop("inputs_per_min", None)

    goods_path.write_text(json.dumps(goods_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Synced all production & input rates directly from assets.xml!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
