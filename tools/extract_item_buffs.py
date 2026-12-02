"""Extract ALL Anno 2070 productivity items/modules across Base, Patches 1-9, and Deep Ocean
in exact game load order into core/data/item_buffs.json."""

from __future__ import annotations

import json
import struct
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from typing import Dict, List, Tuple


def _decrypt(data: bytes) -> bytes:
    out = bytearray(data)
    seed = 0xA2C2A
    for i in range(0, len(out) - 1, 2):
        seed = (seed * 0x343FD + 0x269EC3) & 0xFFFFFFFF
        k = (seed >> 16) & 0x7FFF
        w = struct.unpack_from("<H", out, i)[0] ^ k
        struct.pack_into("<H", out, i, w)
    return bytes(out)


def extract_config_xmls(rda_path: Path) -> List[Tuple[str, bytes]]:
    """Extract non-texteditor XMLs (items.xml, features.xml, assets.xml) from an RDA archive."""
    results: List[Tuple[str, bytes]] = []
    if not rda_path.exists():
        return results
    with rda_path.open("rb") as fp:
        fp.seek(0x414)
        pos = struct.unpack("<I", fp.read(4))[0]
        fp.seek(0, 2)
        flen = fp.tell()
        while 0 < pos < flen:
            fp.seek(pos)
            flags, nfiles, csize, usize, next_pos = struct.unpack("<IIIII", fp.read(20))
            if nfiles > 0 and csize > 0 and csize < 30_000_000:
                try:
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
                        lo = fname.lower()
                        if (
                            lo.endswith(".xml")
                            and "texteditor" not in lo
                            and any(k in lo for k in ("items.xml", "features.xml", "assets.xml"))
                        ):
                            foff, fcsize, _ = struct.unpack_from("<III", ent, 520)
                            fp.seek(foff)
                            fraw = fp.read(fcsize)
                            if flags & 2:
                                fraw = _decrypt(fraw)
                            if flags & 1:
                                fraw = zlib.decompress(fraw)
                            results.append((fname, fraw))
                except Exception:
                    pass
            if next_pos <= pos:
                break
            pos = next_pos
    return results


def main() -> int:
    maindata = Path(r"D:\SteamLibrary\steamapps\common\Anno 2070\maindata")
    # Official Anno 2070 load order so newer patches override older base values
    rda_order = [
        "Data1.rda",
        "patch1.rda",
        "patch2.rda",
        "patch3.rda",
        "patch4.rda",
        "patch5.rda",
        "patch6.rda",
        "patch7.rda",
        "patch8.rda",
        "patch9.rda",
        "addon0.rda",
        "addon1.rda",
    ]

    buffs: Dict[str, dict] = {}
    for rda_name in rda_order:
        rda_path = maindata / rda_name
        for fname, xml_bytes in extract_config_xmls(rda_path):
            try:
                root = ET.fromstring(xml_bytes)
            except ET.ParseError:
                continue
            for asset in root.iter("Asset"):
                pu = asset.find("./Values/ProductionUpgrade")
                if pu is None:
                    continue
                val = 0.0
                for tag in (
                    "ProductionCount",
                    "ProductionTime",
                    "ProductivityUpgrade",
                    "ProductionSpeed",
                ):
                    v = pu.findtext(f"./{tag}/Value")
                    if v:
                        try:
                            val += abs(float(v))
                        except ValueError:
                            pass
                if val <= 0:
                    continue
                gid = asset.findtext("./Values/Standard/GUID")
                if not gid or not gid.isdigit():
                    continue
                name = asset.findtext("./Values/Standard/Name") or ""
                tpl = asset.findtext("./Template") or ""
                targets = [
                    int(e.text)
                    for e in asset.findall("./Values/Upgrade/TargetGUIDs/Item/UpgradeGUID")
                    if e.text and e.text.isdigit()
                ]
                buffs[gid] = {
                    "name": name,
                    "boost_pct": val,
                    "targets": targets,
                    "template": tpl,
                    "source": f"{rda_name}:{fname}",
                }

    out_path = Path("core/data/item_buffs.json")
    out_path.write_text(json.dumps(buffs, indent=2), encoding="utf-8")
    print(f"Saved {len(buffs)} total productivity items/modules to {out_path}!")
    print("Verify 60011 (Control Module):", buffs.get("60011"))
    print("Verify 60162 (Food Supply +25%):", buffs.get("60162"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
