"""Live memory reader for Anno5.exe: discovers all player islands, population, and factories."""

from __future__ import annotations

import ctypes
import json
import struct
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Dict, List, Tuple

from core.paths import bundle_dir
from core.reader.base import BuildingInstance, GameSnapshot, IslandState

DEFAULT_OFFSETS_PATH = bundle_dir() / "core" / "reader" / "offsets.json"
DEFAULT_ITEM_BUFFS_PATH = bundle_dir() / "core" / "data" / "item_buffs.json"

# Official Anno 2070 + Deep Ocean Product enum (patch8.rda -> datasets.xml -> DataSet 'Product')
# Used as the key in CWarehouse+0x3E8 std::map<ProductEnum, int32_milli_tons>.
PRODUCT_ENUM_TO_GOOD_ID: Dict[int, str] = {
    1: "building_modules",
    2: "tools",
    3: "wood",
    4: "glass",
    5: "concrete",
    6: "steel",
    7: "carbon",
    8: "fish",
    9: "pasta_dishes",
    10: "health_food",
    11: "convenience_food",
    12: "luxury_meals",
    13: "functional_food",
    14: "tea",
    15: "bio_drinks",
    16: "liquor",
    17: "champagne",
    18: "energy_drinks",
    19: "plastics",
    20: "jewelry",
    21: "pharmaceuticals",
    22: "communicators",
    23: "3d_projectors",
    24: "service_bots",
    25: "coal",
    26: "basalt",
    27: "iron_ore",
    28: "iron",
    29: "copper",
    30: "limestone",
    31: "sand",
    32: "crude_oil",
    33: "oil",
    34: "microchips",
    35: "sugar",
    36: "manganese_nodules",
    37: "rare_earths",
    38: "diamonds",
    39: "uranium",
    40: "meat",
    41: "flavoring",
    42: "weapons",
    43: "lobster",
    44: "truffles",
    45: "grapes",
    46: "gold_nuggets",
    47: "gold",
    48: "fat",
    49: "secret_ingredients",
    50: "rice",
    51: "vegetables",
    52: "fruit",
    53: "milk",
    54: "grain",
    55: "flour",
    56: "corn",
    57: "biopolymers",
    58: "coffee",
    59: "algae",
    60: "fuel_rods",
    61: "kerosene",
    62: "weapons",
    63: "weapons",
    64: "weapons",
    65: "immunity_drugs",
    66: "lab_instruments",
    67: "neuroimplants",
    68: "bionic_suits",
    69: "enzymes",
    70: "platinum",
    71: "sponges",
    72: "lithium",
    73: "energy_cells",
    74: "exoskeleton",
    75: "coral",
}

_MEM_COMMIT = 0x1000
_PAGE_READWRITE = 0x04
_PAGE_EXECUTE_READWRITE = 0x40


class _MEMORY_BASIC_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", wintypes.DWORD),
        ("PartitionId", wintypes.WORD),
        ("RegionSize", ctypes.c_size_t),
        ("State", wintypes.DWORD),
        ("Protect", wintypes.DWORD),
        ("Type", wintypes.DWORD),
    ]


def _iter_rw_regions(handle: int):
    addr = 0
    mbi = _MEMORY_BASIC_INFORMATION()
    vqe = ctypes.windll.kernel32.VirtualQueryEx
    vqe.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.POINTER(_MEMORY_BASIC_INFORMATION),
        ctypes.c_size_t,
    ]
    vqe.restype = ctypes.c_size_t

    while addr < 0x7FFFFFFFFFFF:
        if vqe(handle, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi)) == 0:
            break
        base_addr = mbi.BaseAddress or 0
        if (
            mbi.State == _MEM_COMMIT
            and mbi.Protect in (_PAGE_READWRITE, _PAGE_EXECUTE_READWRITE)
            and mbi.RegionSize <= 64 * 1024 * 1024
            and base_addr > 0
        ):
            yield base_addr, mbi.RegionSize
        addr = base_addr + mbi.RegionSize


class AnnoMemoryReader:
    """Reads live island population and production buildings (with productivity) from Anno5.exe."""

    def __init__(
        self,
        process_name: str = "Anno5.exe",
        offsets_path: Path | None = None,
        item_buffs_path: Path | None = None,
    ) -> None:
        self.process_name = process_name
        self.offsets_path = offsets_path or DEFAULT_OFFSETS_PATH
        self.item_buffs_path = item_buffs_path or DEFAULT_ITEM_BUFFS_PATH
        self._pm = None
        self._cfg: dict | None = None
        self._item_buffs: Dict[int, float] | None = None
        self._mod_overrides = None
        self._cached_island_addrs: List[int] = []
        # List of (comp_addr, bld_addr, island_addr, good_id, comp_kind, bld_name, bld_guid)
        # comp_kind: "factory7" (0x16B2F48) | "farm7" (0x16B3070) | "generic" (0x17064E0)
        self._cached_factories: List[Tuple[int, int, int, str, str, str, int]] = []
        # Map island_addr -> name_component_addr
        self._cached_name_comps: Dict[int, int] = {}
        self._last_pid: int | None = None
        self._last_scan_time: float = 0.0
        self._last_full_scan_time: float = 0.0
        self._scan_interval_sec: float = 6.0
        self._full_scan_interval_sec: float = 30.0
        self._scan_in_progress: bool = False
        self._initial_scan_progress: float = 0.0
        self._last_name_repair_time: float = 0.0
        self.unsupported_reason: str | None = None
        self._hot_regions: set[int] = set()
        self._known_regions: set[int] = set()
        self._ignored_blds: set[int] = set()
        self._cache_lock = threading.Lock()

    @property
    def is_scanning(self) -> bool:
        return self._scan_in_progress

    @property
    def initial_scan_progress(self) -> float:
        """Return 0.0..1.0 live progress of the current memory scan."""
        return self._initial_scan_progress

    @property
    def scan_progress(self) -> float:
        """Return 0.0..1.0 progress until the next scheduled incremental scan."""
        if self._last_scan_time <= 0:
            return 0.0
        elapsed = max(0.0, time.monotonic() - self._last_scan_time)
        return min(1.0, elapsed / max(1.0, self._scan_interval_sec))

    def _get_mod_overrides(self):
        if self._mod_overrides is None:
            try:
                from core.data.mod_sync import load_local_mod_overrides

                self._mod_overrides = load_local_mod_overrides()
            except Exception:
                from core.data.mod_sync import ModOverrides

                self._mod_overrides = ModOverrides()
        return self._mod_overrides

    def _load_item_buffs(self) -> Dict[int, float]:
        if self._item_buffs is None:
            buffs: Dict[int, float] = {}
            if self.item_buffs_path.exists():
                raw = json.loads(self.item_buffs_path.read_text(encoding="utf-8"))
                buffs = {
                    int(k): float(v["boost_pct"]) / 100.0
                    for k, v in raw.items()
                    if "boost_pct" in v
                }
            # Merge any extra productivity items/modules from local mod RDAs (e.g. A.R.R.C. 2170)
            mod_buffs = self._get_mod_overrides().item_buffs
            if mod_buffs:
                buffs.update(mod_buffs)
            self._item_buffs = buffs
        return self._item_buffs

    def _read_item_boost(self, bld_addr: int) -> float:
        """Read active item productivity bonuses from Building+0xB0 (0x28-byte Item structs).

        Uses bulk ReadProcessMemory reads (3 syscalls total regardless of item count).
        """
        assert self._pm is not None
        buffs = self._load_item_buffs()
        if not buffs:
            return 0.0
        try:
            bmgr = self._pm.read_ulonglong(bld_addr + 0xB0)
            if not (0x10000000000 <= bmgr <= 0x7FFFFFFFFFFF):
                return 0.0
            beg, end = struct.unpack("<QQ", self._pm.read_bytes(bmgr + 0x08, 16))
            byte_len = end - beg
            if byte_len <= 0 or byte_len % 0x28 != 0:
                return 0.0
            cnt = byte_len // 0x28
            if cnt <= 0 or cnt > 32:
                return 0.0
            raw = self._pm.read_bytes(beg, byte_len)
            total = 0.0
            for i in range(cnt):
                iguid = struct.unpack_from("<i", raw, i * 0x28 + 0x08)[0]
                boost = buffs.get(iguid)
                if boost:
                    total += boost
            return total
        except Exception:
            return 0.0

    def _load_offsets(self) -> dict:
        if self._cfg is None and self.offsets_path.exists():
            self._cfg = json.loads(self.offsets_path.read_text(encoding="utf-8"))
        return self._cfg or {}

    def is_available(self) -> bool:
        """Return True when offsets are calibrated and Anno5.exe is accessible."""
        cfg = self._load_offsets()
        if not cfg.get("calibrated", False):
            return False
        try:
            import pymem

            if self._pm is not None:
                # Verify the previously attached Anno5.exe process is still alive.
                # Steam / Ubisoft Connect launches a short-lived bootstrapper Anno5.exe
                # that exits and relaunches the real game process; without this check,
                # pymem would stay bound to the dead handle forever.
                exit_code = wintypes.DWORD(0)
                alive = bool(
                    ctypes.windll.kernel32.GetExitCodeProcess(
                        wintypes.HANDLE(self._pm.process_handle), ctypes.byref(exit_code)
                    )
                    and exit_code.value == 259  # STILL_ACTIVE
                )
                if not alive:
                    try:
                        self._pm.close_process()
                    except Exception:
                        pass
                    self._pm = None

            if self._pm is None:
                self._pm = pymem.Pymem(self.process_name)

            # Verify target process is 64-bit (not legacy 32-bit Wow64 Anno5.exe)
            is_wow64 = ctypes.c_bool(False)
            try:
                if ctypes.windll.kernel32.IsWow64Process(
                    self._pm.process_handle, ctypes.byref(is_wow64)
                ) and is_wow64.value:
                    self.unsupported_reason = (
                        "32-bit Anno5.exe detected — this overlay requires the official 64-bit version."
                    )
                    try:
                        self._pm.close_process()
                    except Exception:
                        pass
                    self._pm = None
                    return False
            except Exception:
                pass
            self.unsupported_reason = None

            pid = self._pm.process_id
            if pid != self._last_pid:
                with self._cache_lock:
                    self._cached_island_addrs.clear()
                    self._cached_factories.clear()
                    self._cached_name_comps.clear()
                    self._hot_regions.clear()
                    self._known_regions.clear()
                    self._ignored_blds.clear()
                    self._last_scan_time = 0.0
                    self._last_full_scan_time = 0.0
                self._last_pid = pid
            return True
        except Exception:
            self._pm = None
            self.unsupported_reason = None
            with self._cache_lock:
                self._cached_island_addrs.clear()
                self._cached_factories.clear()
                self._cached_name_comps.clear()
                self._hot_regions.clear()
                self._known_regions.clear()
                self._ignored_blds.clear()
                self._last_scan_time = 0.0
                self._last_full_scan_time = 0.0
            self._last_pid = None
            return False

    def _read_msvc_product_map(self, head_ptr_addr: int) -> Dict[str, int]:
        """Traverse an MSVC std::map<ProductEnum, int32> at *head_ptr_addr."""
        assert self._pm is not None
        head = self._pm.read_ulonglong(head_ptr_addr)
        if not (0x10000000000 <= head <= 0x7FFFFFFFFFFF):
            return {}
        root = self._pm.read_ulonglong(head + 0x08)
        out: Dict[str, int] = {}
        stack = [root]
        seen = set()
        while stack and len(seen) < 128:
            node = stack.pop()
            if node == head or node in seen or not (0x10000000000 <= node <= 0x7FFFFFFFFFFF):
                continue
            seen.add(node)
            nb = self._pm.read_bytes(node, 0x28)
            left, _parent, right = struct.unpack_from("<QQQ", nb, 0)
            if nb[0x19]:  # MSVC _Isnil sentinel
                continue
            key, val = struct.unpack_from("<ii", nb, 0x1C)
            gid = PRODUCT_ENUM_TO_GOOD_ID.get(key)
            if gid is not None and val > 0:
                out[gid] = out.get(gid, 0) + val
            stack.append(right)
            stack.append(left)
        return out

    def _read_island_stock(
        self, island_addr: int
    ) -> Tuple[Dict[str, int], int, Dict[str, float] | None]:
        """Read Player Slot 0's CWarehouse stock (tons), capacity, and live population demand.

        CWarehouse+0x3E8: std::map<ProductEnum, int32_milli_tons> (live stock)
        CWarehouse+0x408: std::map<ProductEnum, int32_milli_tons_per_4s> (live pop demand, *15/1000 = t/min)
        CWarehouse+0x424: int32 capacity
        """
        assert self._pm is not None
        try:
            wh = self._pm.read_ulonglong(island_addr + 0x7C48)
            if not (0x10000000000 <= wh <= 0x7FFFFFFFFFFF):
                return {}, 0, None
            cap = self._pm.read_int(wh + 0x424)
            if cap < 0 or cap > 100000:
                cap = 0
            raw_stock = self._read_msvc_product_map(wh + 0x3E8)
            stock = {gid: mt // 1000 for gid, mt in raw_stock.items() if mt >= 1000}
            raw_demand = self._read_msvc_product_map(wh + 0x408)
            # Anno 2070 ticks population demand every 4 seconds (15 ticks/min) in milli-tons
            live_demand = {
                gid: round((mt_4s * 15.0) / 1000.0, 4)
                for gid, mt_4s in raw_demand.items()
                if mt_4s > 0
            }
            return stock, cap, live_demand
        except Exception:
            return {}, 0, None

    def _read_msvc_wstring(self, addr: int) -> str:
        """Read an MSVC 64-bit std::wstring (SSO <= 7 chars inline, else heap pointer)."""
        assert self._pm is not None
        length = self._pm.read_ulonglong(addr + 0x10)
        capacity = self._pm.read_ulonglong(addr + 0x18)
        if length == 0 or length > 128 or capacity > 512:
            return ""
        if capacity <= 7:
            raw = self._pm.read_bytes(addr, length * 2)
        else:
            ptr = self._pm.read_ulonglong(addr)
            if not (0x10000 <= ptr <= 0x7FFFFFFFFFFF):
                return ""
            raw = self._pm.read_bytes(ptr, length * 2)
        return raw.decode("utf-16le", errors="ignore").strip("\x00").strip()

    def _discover_world(self, incremental: bool = False, fast: bool = False) -> None:
        """Scan RW memory for Islands, Factories, Processors, and Names.
        When incremental=True, scans only known hot regions + newly allocated regions
        (typically ~10x faster than a full scan)."""
        assert self._pm is not None
        cfg = self._load_offsets()
        base = self._pm.process_base.lpBaseOfDll
        island_vt = struct.pack("<Q", base + int(cfg["island_vtable_rva"], 16))
        factory_vt = struct.pack("<Q", base + int(cfg["factory_vtable_rva"], 16))
        proc_rva = cfg.get("processor_vtable_rva")
        proc_vt = struct.pack("<Q", base + int(proc_rva, 16)) if proc_rva else None
        farm_rva = cfg.get("farm_vtable_rva")
        farm_vt = struct.pack("<Q", base + int(farm_rva, 16)) if farm_rva else None
        name_vt_rva = cfg.get("name_vtable_rva")
        name_vt = struct.pack("<Q", base + int(name_vt_rva, 16)) if name_vt_rva else None

        f_fields = cfg["factory_fields"]
        off_bld_ptr = int(f_fields["building_ptr"], 16)
        off_guid = int(f_fields["building_guid"], 16)
        off_bld_owner = int(f_fields.get("building_owner", "0x58"), 16)
        off_isl_ptr = int(f_fields["building_island_ptr"], 16)
        guid_to_good: Dict[int, str] = {
            int(k): v for k, v in cfg.get("building_guids", {}).items()
        }
        guid_to_name: Dict[int, str] = {
            int(k): v for k, v in cfg.get("building_names", {}).items()
        }
        mod_ov = self._get_mod_overrides()
        for g, gid in mod_ov.building_guids.items():
            guid_to_good.setdefault(g, gid)
        for g, bname in mod_ov.building_names.items():
            guid_to_name.setdefault(g, bname)

        all_regions = list(_iter_rw_regions(self._pm.process_handle))
        current_bases = {rbase for rbase, _ in all_regions}

        with self._cache_lock:
            hot = set(self._hot_regions)
            known = set(self._known_regions)
            ignored_blds = set(self._ignored_blds)

        is_initial = not bool(hot)
        use_incremental = incremental and bool(hot)
        if use_incremental:
            regions_to_scan = [
                (rb, sz) for rb, sz in all_regions if rb in hot or rb not in known
            ]
        else:
            regions_to_scan = all_regions

        islands: List[int] = []
        # Map bld_addr -> (comp_addr, bld_addr, island_addr, good_id, comp_kind, bld_name, bld_guid)
        by_bld: Dict[int, Tuple[int, int, int, str, str, str, int]] = {}
        name_comps: Dict[int, int] = {}
        new_hot: set[int] = set()

        total_regions = max(1, len(regions_to_scan))
        self._initial_scan_progress = 0.0
        region_idx = 0
        for rbase, size in regions_to_scan:
            region_idx += 1
            self._initial_scan_progress = region_idx / total_regions
            # Fast startup / manual rescan; gentle GIL-friendly pacing on automatic background rescans
            if is_initial or fast:
                if region_idx % 12 == 0:
                    time.sleep(0.001)
            else:
                time.sleep(0.005 if size > 4 * 1024 * 1024 else 0.002)
            try:
                buf = self._pm.read_bytes(rbase, size)
            except Exception:
                continue

            hit_in_region = False

            # Find Islands
            pos = 0
            while True:
                idx = buf.find(island_vt, pos)
                if idx == -1:
                    break
                if idx % 8 == 0:
                    islands.append(rbase + idx)
                    hit_in_region = True
                pos = idx + 8

            # Find Factory7 Processors (0x16B2F48)
            if proc_vt is not None:
                pos = 0
                while True:
                    idx = buf.find(proc_vt, pos)
                    if idx == -1:
                        break
                    if idx % 8 == 0:
                        p_addr = rbase + idx
                        try:
                            bld_addr = self._pm.read_ulonglong(p_addr + off_bld_ptr)
                            if bld_addr in ignored_blds:
                                pos = idx + 8
                                continue
                            if self._pm.read_int(bld_addr + off_bld_owner) != 0:
                                ignored_blds.add(bld_addr)
                                pos = idx + 8
                                continue
                            guid = self._pm.read_int(bld_addr + off_guid)
                            good_id = guid_to_good.get(guid)
                            if good_id is not None:
                                isl_addr = self._pm.read_ulonglong(bld_addr + off_isl_ptr)
                                bld_name = guid_to_name.get(guid, "")
                                by_bld[bld_addr] = (p_addr, bld_addr, isl_addr, good_id, "factory7", bld_name, guid)
                                hit_in_region = True
                        except Exception:
                            pass
                    pos = idx + 8

            # Find Farm7 Farms & Extractors (0x16B3070: exact Eco-Balance +18% & Pause +1C)
            if farm_vt is not None:
                pos = 0
                while True:
                    idx = buf.find(farm_vt, pos)
                    if idx == -1:
                        break
                    if idx % 8 == 0:
                        fm_addr = rbase + idx
                        try:
                            bld_addr = self._pm.read_ulonglong(fm_addr + off_bld_ptr)
                            if bld_addr in ignored_blds:
                                pos = idx + 8
                                continue
                            if self._pm.read_int(bld_addr + off_bld_owner) != 0:
                                ignored_blds.add(bld_addr)
                                pos = idx + 8
                                continue
                            if bld_addr not in by_bld or by_bld[bld_addr][4] == "generic":
                                guid = self._pm.read_int(bld_addr + off_guid)
                                good_id = guid_to_good.get(guid)
                                if good_id is not None:
                                    isl_addr = self._pm.read_ulonglong(bld_addr + off_isl_ptr)
                                    bld_name = guid_to_name.get(guid, "")
                                    by_bld[bld_addr] = (fm_addr, bld_addr, isl_addr, good_id, "farm7", bld_name, guid)
                                    hit_in_region = True
                        except Exception:
                            pass
                    pos = idx + 8

            # All 86 Base + Deep Ocean production buildings use Factory7 (0x16B2F48) or
            # Farm7 (0x16B3070), so scanning the generic 0x17064E0 vtable (8,700+ roads/houses)
            # is no longer needed and skipping it makes full scans ~5x faster.

            # Find Island NameComponents (warehouse/kontor -> island ptr)
            if name_vt is not None:
                pos = 0
                while True:
                    idx = buf.find(name_vt, pos)
                    if idx == -1:
                        break
                    if idx % 8 == 0:
                        n_addr = rbase + idx
                        try:
                            bld_addr = self._pm.read_ulonglong(n_addr + 0x08)
                            # Only bind human player's (slot 0) Warehouse/Kontor name so AI/NPC
                            # Kontors never overwrite or leak onto shared islands.
                            if self._pm.read_int(bld_addr + off_bld_owner) != 0:
                                pos = idx + 8
                                continue
                            isl_addr = self._pm.read_ulonglong(bld_addr + off_isl_ptr)
                            if 0x10000000000 <= isl_addr <= 0x7FFFFFFFFFFF:
                                txt = self._read_msvc_wstring(n_addr + 0x10)
                                if txt and isl_addr not in name_comps:
                                    name_comps[isl_addr] = n_addr
                                    hit_in_region = True
                        except Exception:
                            pass
                    pos = idx + 8

            if hit_in_region:
                new_hot.add(rbase)

        now = time.monotonic()
        with self._cache_lock:
            self._cached_island_addrs = islands
            self._cached_factories = list(by_bld.values())
            if use_incremental:
                merged_names = {
                    k: v for k, v in self._cached_name_comps.items() if k in islands
                }
                merged_names.update(name_comps)
                self._cached_name_comps = merged_names
            else:
                self._cached_name_comps = name_comps
            self._hot_regions = (new_hot | (hot & current_bases)) if use_incremental else new_hot
            self._known_regions = current_bases
            self._ignored_blds = ignored_blds if len(ignored_blds) < 16384 else set()
            self._last_scan_time = now
            if not use_incremental:
                self._last_full_scan_time = now

    def trigger_rescan(self, force_full: bool = False) -> None:
        """Request an immediate async background rescan for newly built/demolished buildings."""
        if self._pm is not None:
            self._trigger_bg_rescan(incremental=not force_full, fast=force_full)

    def _trigger_bg_rescan(self, incremental: bool = True, fast: bool = False) -> None:
        if self._scan_in_progress:
            return
        self._scan_in_progress = True

        def _worker() -> None:
            try:
                # Lower thread priority so Windows schedules scans on idle/secondary cores
                try:
                    k32 = ctypes.windll.kernel32
                    k32.SetThreadPriority(k32.GetCurrentThread(), -1)  # THREAD_PRIORITY_BELOW_NORMAL
                except Exception:
                    pass
                if self._pm is not None:
                    self._discover_world(incremental=incremental, fast=fast)
            except Exception:
                pass
            finally:
                self._scan_in_progress = False

        threading.Thread(target=_worker, daemon=True).start()

    def _ensure_world_cached(self) -> None:
        assert self._pm is not None
        now = time.monotonic()
        with self._cache_lock:
            has_cache = bool(self._cached_island_addrs)
            stale = (now - self._last_scan_time) >= self._scan_interval_sec
            full_stale = (now - self._last_full_scan_time) >= self._full_scan_interval_sec

        if not has_cache:
            self._discover_world(incremental=False)
        elif stale:
            self._trigger_bg_rescan(incremental=not full_stale)

    def read_snapshot(
        self,
        target_island_id: str | None = None,
        target_island_ids: set[str] | None = None,
    ) -> GameSnapshot:
        """Read player islands and live factories.
        When target_island_id / target_island_ids is provided (single or merged 2-island view),
        only polls live building stats for those in-scope islands."""
        if not self.is_available() or self._pm is None:
            raise RuntimeError("Anno5.exe is not available or offsets are not calibrated.")

        self._ensure_world_cached()
        cfg = self._load_offsets()
        i_fields = cfg["island_fields"]
        f_fields = cfg["factory_fields"]

        off_owner_id = int(i_fields["owner_id"], 16)
        off_owner_type = int(i_fields["owner_type"], 16)
        off_total_pop = int(i_fields["total_population"], 16)
        tier_offsets: Dict[str, int] = {
            tier_id: int(off_hex, 16)
            for tier_id, off_hex in i_fields["population_tiers"].items()
        }

        off_p1 = int(f_fields["prod_mult_1"], 16)
        off_p2 = int(f_fields["prod_mult_2"], 16)
        off_active = int(f_fields["active_mult"], 16)

        with self._cache_lock:
            island_addrs = list(self._cached_island_addrs)
            factories = list(self._cached_factories)
            name_comps = dict(self._cached_name_comps)

        raw_ids: set[str] = set()
        if target_island_ids:
            raw_ids.update(target_island_ids)
        if target_island_id:
            raw_ids.add(target_island_id)

        target_addrs: set[int] | None = None
        if raw_ids:
            parsed: set[int] = set()
            for rid in raw_ids:
                if rid and rid.startswith("0x"):
                    try:
                        parsed.add(int(rid, 16))
                    except ValueError:
                        pass
            if parsed:
                target_addrs = parsed

        # 1. Determine human player's surface owner_id dynamically from any populated player island
        player_owner_id: int | None = None
        for addr in island_addrs:
            try:
                oid = self._pm.read_int(addr + off_owner_id)
                if (
                    self._pm.read_int(addr + off_total_pop) > 0
                    and self._pm.read_ulonglong(addr + 0x98) != 0
                    and not (oid & 0x10)
                ):
                    player_owner_id = oid
                    break
            except Exception:
                continue

        # 2. Count factories per island (cheap) and poll live stats only for in-scope islands
        factory_counts_by_island: Dict[int, int] = {}
        for _, _, isl_addr, _, _, _, _ in factories:
            factory_counts_by_island[isl_addr] = factory_counts_by_island.get(isl_addr, 0) + 1

        mod_recipes = self._get_mod_overrides().building_recipes
        buildings_by_island: Dict[int, List[BuildingInstance]] = {}
        polled = 0
        for comp_addr, bld_addr, isl_addr, good_id, comp_kind, bld_name, bld_guid in factories:
            if target_addrs is not None and isl_addr not in target_addrs:
                continue
            polled += 1
            if polled % 45 == 0:
                time.sleep(0.002)
            try:
                if comp_kind == "factory7":
                    # Factory7 (0x16B2F48) bulk read (+0x1C..+0x6C = 0x50 bytes in 1 syscall):
                    # +0x1C (raw[0]) = paused byte, +0x60 (raw[0x44]) = base ticks, +0x68 (raw[0x4C]) = effective ticks.
                    raw_f = self._pm.read_bytes(comp_addr + 0x1C, 0x50)
                    is_paused = raw_f[0] != 0
                    base_ticks = struct.unpack_from("<i", raw_f, 0x44)[0]
                    eff_ticks = struct.unpack_from("<i", raw_f, 0x4C)[0]
                    is_active = not is_paused
                    base_prod = (
                        (eff_ticks / base_ticks)
                        if (is_active and base_ticks > 0 and eff_ticks > 0)
                        else 0.0
                    )
                    pot_base = 1.0 if is_active else 0.0
                elif comp_kind == "farm7":
                    # Farm7 (0x16B3070) bulk read (+0x18..+0x20 = 8 bytes in 1 syscall):
                    # +0x18 (raw[0:4]) = live productivity %, +0x1C (raw[4]) = paused byte.
                    raw_fm = self._pm.read_bytes(comp_addr + 0x18, 8)
                    prod_pct = struct.unpack_from("<i", raw_fm, 0)[0]
                    is_paused = raw_fm[4] != 0
                    is_active = not is_paused
                    base_prod = (prod_pct / 100.0) if (is_active and prod_pct > 0) else 0.0
                    pot_base = base_prod
                else:
                    p1 = self._pm.read_float(comp_addr + off_p1)
                    p2 = self._pm.read_float(comp_addr + off_p2)
                    act_mult = self._pm.read_float(comp_addr + off_active)
                    is_active = act_mult > 0.01 and p1 > 0.01
                    base_prod = (p1 * p2 * act_mult) if is_active else 0.0
                    pot_base = base_prod
            except Exception:
                continue

            item_boost = self._read_item_boost(bld_addr) if is_active else 0.0
            productivity = (
                max(0.0, min(5.0, base_prod * (1.0 + item_boost)))
                if (is_active and base_prod > 0)
                else 0.0
            )
            potential_productivity = (
                max(0.0, min(5.0, pot_base * (1.0 + item_boost)))
                if (is_active and pot_base > 0)
                else 0.0
            )

            recipe = mod_recipes.get(bld_guid)
            buildings_by_island.setdefault(isl_addr, []).append(
                BuildingInstance(
                    good_id=good_id,
                    count=1,
                    productivity=productivity,
                    active=is_active,
                    building_name=bld_name,
                    potential_productivity=potential_productivity,
                    base_prod_per_min=recipe[0] if recipe is not None else None,
                    inputs_per_min=recipe[1] if recipe is not None else None,
                )
            )

        # 3. Assemble ALL player islands (populated + production-only + underwater plateaus)
        islands: List[IslandState] = []
        pop_idx = 1
        prod_idx = 1
        uw_idx = 1
        missing_names = False
        for addr in island_addrs:
            try:
                owner_id = self._pm.read_int(addr + off_owner_id)
                owner_type = self._pm.read_int(addr + off_owner_type)
                total_pop = self._pm.read_int(addr + off_total_pop)
                settlement_ptr = self._pm.read_ulonglong(addr + 0x98)
            except Exception:
                continue

            is_underwater = bool(owner_id & 0x10)
            # Player islands have non-null settlement_ptr (+0x98) and are not NPC (owner_type == 3).
            # Surface islands match player_owner_id (e.g. 5); Underwater Plateaus have bit 0x10 set (e.g. 17).
            if settlement_ptr == 0 or owner_type == 3:
                continue
            if (not is_underwater) and player_owner_id is not None and owner_id != player_owner_id:
                continue

            isl_buildings = buildings_by_island.get(addr, [])
            isl_fac_count = factory_counts_by_island.get(addr, 0)
            n_comp = name_comps.get(addr)
            # Keep any island owned by the human player (populated, has factories, OR already
            # has a human-owned Kontor/Warehouse even before the first factory is built).
            if total_pop <= 0 and isl_fac_count <= 0 and n_comp is None:
                continue

            pop: Dict[str, int] = {}
            if total_pop > 0 and (target_addrs is None or addr in target_addrs):
                for tier_id, off in tier_offsets.items():
                    val = self._pm.read_int(addr + off)
                    if val > 0:
                        pop[tier_id] = val

            real_name = ""
            if n_comp is not None:
                try:
                    real_name = self._read_msvc_wstring(n_comp + 0x10)
                except Exception:
                    real_name = ""

            if not real_name:
                missing_names = True

            if total_pop > 0:
                base_label = real_name or f"Island #{pop_idx}"
                name = f"{base_label} ({total_pop:,} pop.)"
                pop_idx += 1
            elif is_underwater:
                name = real_name or f"Underwater Plateau #{uw_idx}"
                uw_idx += 1
            else:
                name = real_name or f"Prod. Island #{prod_idx}"
                prod_idx += 1

            isl_stock: Dict[str, int] = {}
            isl_cap = 0
            isl_pop_demand: Dict[str, float] | None = None
            if target_addrs is None or addr in target_addrs:
                isl_stock, isl_cap, isl_pop_demand = self._read_island_stock(addr)

            islands.append(
                IslandState(
                    island_id=f"0x{addr:X}",
                    name=name,
                    population=pop,
                    buildings=isl_buildings,
                    eco_balance=0,
                    is_underwater=is_underwater,
                    stock=isl_stock,
                    stock_capacity=isl_cap,
                    live_pop_demand=isl_pop_demand,
                )
            )

        # Pick default selected island as the largest populated surface island (or first island)
        default_isl = max(
            islands,
            key=lambda isl: (0 if isl.is_underwater else 1, sum(isl.population.values()), len(isl.buildings)),
            default=None,
        )

        # Sort alphabetically, segregated: Surface Islands (A-Z) first, then Underwater Plateaus (A-Z)
        islands.sort(key=lambda isl: (0 if not isl.is_underwater else 1, isl.name.lower()))
        # Auto-recover on save reload / switch: if cached island pointers all went stale
        # (0 active player islands found despite cached addresses), clear hot cache and
        # immediately launch a fast full rescan for the newly loaded save.
        if not islands and island_addrs:
            with self._cache_lock:
                self._cached_island_addrs.clear()
                self._cached_factories.clear()
                self._cached_name_comps.clear()
                self._hot_regions.clear()
                self._known_regions.clear()
                self._ignored_blds.clear()
                self._last_scan_time = 0.0
                self._last_full_scan_time = 0.0
            self._trigger_bg_rescan(incremental=False, fast=True)
        elif (
            missing_names
            and (time.monotonic() - self._last_name_repair_time) >= 8.0
            and not self._scan_in_progress
        ):
            # After save switch or settling a new island, NameComponents may live outside
            # previously hot regions — trigger a fast full rescan to recover real names.
            self._last_name_repair_time = time.monotonic()
            self._trigger_bg_rescan(incremental=False, fast=True)

        selected_id = default_isl.island_id if default_isl else None
        return GameSnapshot(selected_island_id=selected_id, islands=islands, source="live")
