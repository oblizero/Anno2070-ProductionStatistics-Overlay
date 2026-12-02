"""Lightweight int32 memory scanner for Anno5.exe to locate live population/production addresses."""

from __future__ import annotations

import argparse
import ctypes
import json
import struct
from ctypes import wintypes
from pathlib import Path

import pymem

SCAN_CACHE = Path(__file__).resolve().parent / ".scan_cache.json"

MEM_COMMIT = 0x1000
PAGE_READWRITE = 0x04
PAGE_EXECUTE_READWRITE = 0x40


class MEMORY_BASIC_INFORMATION(ctypes.Structure):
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


def iter_rw_regions(handle: int):
    addr = 0
    mbi = MEMORY_BASIC_INFORMATION()
    vqe = ctypes.windll.kernel32.VirtualQueryEx
    vqe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(MEMORY_BASIC_INFORMATION), ctypes.c_size_t]
    vqe.restype = ctypes.c_size_t

    while addr < 0x7FFFFFFFFFFF:
        res = vqe(handle, ctypes.c_void_p(addr), ctypes.byref(mbi), ctypes.sizeof(mbi))
        if res == 0:
            break
        base_addr = mbi.BaseAddress or 0
        if (
            mbi.State == MEM_COMMIT
            and mbi.Protect in (PAGE_READWRITE, PAGE_EXECUTE_READWRITE)
            and mbi.RegionSize <= 64 * 1024 * 1024
            and base_addr > 0
        ):
            yield base_addr, mbi.RegionSize
        addr = base_addr + mbi.RegionSize


def scan_int32(pm: pymem.Pymem, value: int) -> list[int]:
    target = struct.pack("<i", value)
    hits: list[int] = []
    for base, size in iter_rw_regions(pm.process_handle):
        try:
            buf = pm.read_bytes(base, size)
        except Exception:
            continue
        start = 0
        while True:
            idx = buf.find(target, start)
            if idx == -1:
                break
            if idx % 4 == 0:
                hits.append(base + idx)
            start = idx + 4
    return hits


def filter_int32(pm: pymem.Pymem, addresses: list[int], value: int) -> list[int]:
    kept: list[int] = []
    for addr in addresses:
        try:
            if pm.read_int(addr) == value:
                kept.append(addr)
        except Exception:
            continue
    return kept


def dump_nearby(pm: pymem.Pymem, addr: int, span: int = 64) -> None:
    start = max(0, addr - span)
    data = pm.read_bytes(start, span * 2)
    print(f"\nDump ao redor de 0x{addr:X}:")
    for off in range(0, len(data), 4):
        val = struct.unpack_from("<i", data, off)[0]
        cur = start + off
        marker = " <-- ALVO" if cur == addr else ""
        print(f"  0x{cur:X} ({cur - addr:+4d}): {val}{marker}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["scan", "filter", "dump"])
    parser.add_argument("value", type=int, help="Valor inteiro (ex: população) ou índice para dump")
    args = parser.parse_args()

    pm = pymem.Pymem("Anno5.exe")

    if args.action == "scan":
        hits = scan_int32(pm, args.value)
        SCAN_CACHE.write_text(json.dumps(hits))
        print(f"[SCAN] Encontrados {len(hits)} endereços com valor {args.value}.")
    elif args.action == "filter":
        if not SCAN_CACHE.exists():
            print("Rode 'scan' primeiro.")
            return 1
        prev = json.loads(SCAN_CACHE.read_text())
        hits = filter_int32(pm, prev, args.value)
        SCAN_CACHE.write_text(json.dumps(hits))
        print(f"[FILTER] Restam {len(hits)} endereços com valor {args.value}:")
        for i, a in enumerate(hits[:20]):
            print(f"  [{i}] 0x{a:X}")
    elif args.action == "dump":
        prev = json.loads(SCAN_CACHE.read_text())
        dump_nearby(pm, prev[args.value])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
