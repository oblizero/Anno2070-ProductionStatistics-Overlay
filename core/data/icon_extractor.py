"""Automatic first-run official icon extractor for Anno 2070.

Extracts 46x46 resource PNG icons directly from the user's local Anno 2070
installation (`maindata/Data2.rda` -> `gui_icon_map_0.dds`) so no copyrighted
Ubisoft artwork needs to be bundled in the public repository.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import io
import re
import struct
import zlib
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional

from PIL import Image

from core.paths import extracted_icons_dir

ICONS_DIR = extracted_icons_dir()

# Official 46x46 slot indices in gui_icon_map_0.dds (IconFileID = 27, 22 cols/row)
# Loaded from patch7.rda (Deep Ocean) with fallback to Data2.rda.
GOOD_ICON_INDICES: Dict[str, int] = {
    "wood": 0,
    "tools": 1,
    "vegetables": 2,
    "meat": 3,
    "fish": 4,
    "coal": 5,
    "coal_power_station": 12,
    "sponges": 13,
    "iron_ore": 17,
    "tea": 19,
    "liquor": 20,
    "nuclear_power_station": 21,
    "uranium": 22,
    "energy_cells": 23,
    "iron": 29,
    "fuel_rods": 30,
    "algae": 31,
    "lithium": 32,
    "steel": 34,
    "kerosene": 47,
    "oil": 51,
    "weapons": 53,
    "limestone": 61,
    "sand": 63,
    "carbon": 73,
    "immunity_drugs": 80,
    "coral": 81,
    "glass": 89,
    "enzymes": 101,
    "crude_oil": 124,
    "health_food": 134,
    "grain": 135,
    "flour": 136,
    "pasta_dishes": 137,
    "fruit": 138,
    "milk": 139,
    "bio_drinks": 140,
    "communicators": 141,
    "3d_projectors": 142,
    "corn": 143,
    "biopolymers": 144,
    "service_bots": 145,
    "concrete": 151,
    "flavoring": 153,
    "lobster": 154,
    "truffles": 155,
    "luxury_meals": 156,
    "grapes": 157,
    "champagne": 158,
    "plastics": 160,
    "gold_nuggets": 161,
    "gold": 162,
    "jewelry": 163,
    "fat": 164,
    "secret_ingredients": 165,
    "pharmaceuticals": 167,
    "functional_food": 171,
    "coffee": 172,
    "energy_drinks": 173,
    "sugar": 181,
    "copper": 182,
    "microchips": 183,
    "rare_earths": 184,
    "diamonds": 186,
    "rice": 194,
    "convenience_food": 203,
    "manganese_nodules": 210,
    "building_modules": 211,
    "basalt": 212,
}

# Official 46x46 slot indices in gui_item_map_01_0.dds (IconFileID = 30, Deep Ocean goods)
GOOD_ITEM_MAP_INDICES: Dict[str, int] = {
    "lab_instruments": 7,
    "bionic_suits": 12,
    "exoskeleton": 13,
    "neuroimplants": 32,
    "platinum": 279,
}


def _decrypt_rda_block(data: bytes) -> bytes:
    out = bytearray(data)
    seed = 0xA2C2A
    for i in range(0, len(out) - 1, 2):
        seed = (seed * 0x343FD + 0x269EC3) & 0xFFFFFFFF
        k = (seed >> 16) & 0x7FFF
        w = struct.unpack_from("<H", out, i)[0] ^ k
        struct.pack_into("<H", out, i, w)
    return bytes(out)


def _extract_dds_from_rda(rda_path: Path, target_relpath: str) -> Optional[bytes]:
    """Read a single file from an Anno 2070 RDA v2.2 archive."""
    if not rda_path.exists():
        return None
    target_lo = target_relpath.lower()
    with rda_path.open("rb") as fp:
        fp.seek(0x414)
        raw_pos = fp.read(4)
        if len(raw_pos) < 4:
            return None
        pos = struct.unpack("<I", raw_pos)[0]
        fp.seek(0, 2)
        flen = fp.tell()
        while 0 < pos < flen:
            fp.seek(pos)
            hdr = fp.read(20)
            if len(hdr) < 20:
                break
            flags, nfiles, csize, _usize, next_pos = struct.unpack("<IIIII", hdr)
            if 0 < nfiles and 0 < csize < 40_000_000:
                try:
                    fp.seek(pos - csize)
                    raw = fp.read(csize)
                    if flags & 2:
                        raw = _decrypt_rda_block(raw)
                    if flags & 1:
                        raw = zlib.decompress(raw)
                    entry_sz = len(raw) // nfiles
                    for i in range(nfiles):
                        ent = raw[i * entry_sz : (i + 1) * entry_sz]
                        fname = ent[:520].decode("utf-16le", errors="ignore").split("\x00")[0]
                        if fname.lower() == target_lo:
                            foff, fcsize, _ = struct.unpack_from("<III", ent, 520)
                            fp.seek(foff)
                            fraw = fp.read(fcsize)
                            if flags & 2:
                                fraw = _decrypt_rda_block(fraw)
                            if flags & 1:
                                fraw = zlib.decompress(fraw)
                            return fraw
                except Exception:
                    pass
            if next_pos <= pos:
                break
            pos = next_pos
    return None


def _get_running_process_dir(process_name: str = "Anno5.exe") -> Optional[Path]:
    """If Anno5.exe is currently running, return its installation directory."""
    try:
        import pymem

        pm = pymem.Pymem(process_name)
        handle = pm.process_handle
        buf = ctypes.create_unicode_buffer(1024)
        size = ctypes.wintypes.DWORD(len(buf))
        ok = ctypes.windll.kernel32.QueryFullProcessImageNameW(
            handle, 0, buf, ctypes.byref(size)
        )
        pm.close_process()
        if ok and buf.value:
            return Path(buf.value).parent
    except Exception:
        pass
    return None


def _discover_steam_library_roots() -> List[Path]:
    roots: List[Path] = []
    try:
        import winreg

        for hive, subkey in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
        ):
            try:
                with winreg.OpenKey(hive, subkey) as key:
                    val, _ = winreg.QueryValueEx(key, "SteamPath")
                    if val:
                        p = Path(str(val))
                        if p.exists() and p not in roots:
                            roots.append(p)
            except OSError:
                continue
    except ImportError:
        return roots

    # Parse libraryfolders.vdf inside each Steam root to find secondary drives
    extra: List[Path] = []
    for root in list(roots):
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if not vdf.exists():
            continue
        try:
            text = vdf.read_text(encoding="utf-8", errors="ignore")
            for match in re.finditer(r'"path"\s+"([^"]+)"', text):
                lib = Path(match.group(1).replace("\\\\", "\\"))
                if lib.exists() and lib not in roots and lib not in extra:
                    extra.append(lib)
        except OSError:
            continue
    return roots + extra


def _discover_ubisoft_installs() -> List[Path]:
    found: List[Path] = []
    try:
        import winreg

        base_key = r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base_key) as root:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, idx)
                    idx += 1
                    with winreg.OpenKey(root, sub) as k:
                        val, _ = winreg.QueryValueEx(k, "InstallDir")
                        if val and "2070" in str(val):
                            p = Path(str(val))
                            if p.exists():
                                found.append(p)
                except OSError:
                    break
    except Exception:
        pass
    return found


def find_anno_install_dir(explicit_dir: Optional[Path] = None) -> Optional[Path]:
    """Locate the local Anno 2070 installation directory containing maindata/Data2.rda."""
    candidates: List[Path] = []
    if explicit_dir is not None:
        candidates.append(Path(explicit_dir))

    running = _get_running_process_dir()
    if running is not None:
        candidates.append(running)

    for steam_lib in _discover_steam_library_roots():
        candidates.append(steam_lib / "steamapps" / "common" / "Anno 2070")

    candidates.extend(_discover_ubisoft_installs())

    for drive in ("C", "D", "E", "F", "G"):
        candidates.extend(
            [
                Path(f"{drive}:/SteamLibrary/steamapps/common/Anno 2070"),
                Path(f"{drive}:/Program Files (x86)/Steam/steamapps/common/Anno 2070"),
                Path(f"{drive}:/Games/Anno 2070"),
                Path(f"{drive}:/Program Files (x86)/Ubisoft/Ubisoft Game Launcher/games/Anno 2070"),
            ]
        )

    seen = set()
    for cand in candidates:
        key = str(cand).lower()
        if key in seen:
            continue
        seen.add(key)
        if (cand / "maindata" / "Data2.rda").exists():
            return cand
    return None


def _load_latest_atlas(
    maindata: Path, relpath: str, rda_priority: Iterable[str]
) -> Optional[Image.Image]:
    for rda_name in rda_priority:
        dds_bytes = _extract_dds_from_rda(maindata / rda_name, relpath)
        if dds_bytes:
            return Image.open(io.BytesIO(dds_bytes)).convert("RGBA")
    return None


def _slice_icons_from_atlas(
    atlas: Image.Image,
    needed: List[tuple[str, int]],
    output_dir: Path,
) -> int:
    cols = atlas.width // 46  # 1024 // 46 == 22
    written = 0
    for good_id, idx in needed:
        col = idx % cols
        row = idx // cols
        x0, y0 = col * 46, row * 46
        if x0 + 46 > atlas.width or y0 + 46 > atlas.height:
            continue
        tile = atlas.crop((x0, y0, x0 + 46, y0 + 46))
        tile.save(output_dir / f"{good_id}.png")
        written += 1
    return written


def extract_icons_from_game(
    install_dir: Optional[Path] = None,
    output_dir: Path = ICONS_DIR,
    only_missing: bool = True,
) -> int:
    """Extract missing official 46x46 icons from the local Anno 2070 RDA archives.

    Returns the number of PNG files newly written.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    needed_main = [
        (good_id, idx)
        for good_id, idx in GOOD_ICON_INDICES.items()
        if (not only_missing) or not (output_dir / f"{good_id}.png").exists()
    ]
    needed_item = [
        (good_id, idx)
        for good_id, idx in GOOD_ITEM_MAP_INDICES.items()
        if (not only_missing) or not (output_dir / f"{good_id}.png").exists()
    ]
    if not needed_main and not needed_item:
        return 0

    game_dir = find_anno_install_dir(explicit_dir=install_dir)
    if game_dir is None:
        return 0

    maindata = game_dir / "maindata"
    written = 0
    if needed_main:
        atlas_main = _load_latest_atlas(
            maindata,
            "data/graphics/ui/icons/gui_icon_map_0.dds",
            ("patch7.rda", "patch6.rda", "patch1.rda", "Data2.rda"),
        )
        if atlas_main is not None:
            written += _slice_icons_from_atlas(atlas_main, needed_main, output_dir)

    if needed_item:
        atlas_item = _load_latest_atlas(
            maindata,
            "data/graphics/ui/icons/gui_item_map_01_0.dds",
            ("patch7.rda", "patch6.rda", "patch5.rda", "Data2.rda"),
        )
        if atlas_item is not None:
            written += _slice_icons_from_atlas(atlas_item, needed_item, output_dir)

    return written


def ensure_icons_extracted(
    on_extracted: Optional[Callable[[int], None]] = None,
) -> int:
    """Ensure all official game icons are present locally; extract on demand if missing."""
    try:
        count = extract_icons_from_game(only_missing=True)
    except Exception:
        count = 0
    if count > 0 and on_extracted is not None:
        on_extracted(count)
    return count
