#!/usr/bin/env python3
"""Unlock resolutions >= 800x600 (including 2560x1440 and 3840x2160) in GOG swkotor.exe.

Unpatched GOG swkotor.exe has a hardcoded 5-entry resolution whitelist at VA 0x005f0c60
(file offset 0x1f0c60) allowing only 800x600, 1024x768, 1280x960, 1280x1024, and 1600x1200.
This script backs up swkotor.exe to swkotor.exe.orig and replaces 0x005f0c60 with a minimal
width >= 800 && height >= 600 check.
"""
import argparse
import os
import shutil
import struct
import sys


EXPECTED_ORIG_HEAD = bytes.fromhex("8b4424043d20030000")
PATCH_BYTES = bytes.fromhex(
    "817c240420030000"  # cmp dword ptr [esp+4], 800
    "7212"              # jb  reject (+0x12 -> 0x005f0c7c)
    "817c240858020000"  # cmp dword ptr [esp+8], 600
    "7208"              # jb  reject (+0x08 -> 0x005f0c7c)
    "b801000000"        # mov eax, 1
    "c20800"            # ret 8
    "31c0"              # xor eax, eax
    "c20800"            # ret 8
)
FUNC_VA = 0x005F0C60
FUNC_LEN = 0x75


def va_to_offset(buf: bytes, target_va: int) -> int:
    pe = struct.unpack_from("<I", buf, 0x3C)[0]
    nsec = struct.unpack_from("<H", buf, pe + 6)[0]
    optsz = struct.unpack_from("<H", buf, pe + 20)[0]
    base = struct.unpack_from("<I", buf, pe + 24 + 28)[0]
    rva = target_va - base
    for i in range(nsec):
        va, rsize, roff = struct.unpack_from("<III", buf, pe + 24 + optsz + i * 40 + 12)
        if va <= rva < va + rsize:
            return roff + (rva - va)
    raise RuntimeError(f"Could not map VA {hex(target_va)} to file offset")


def main() -> int:
    ap = argparse.ArgumentParser(description="Unlock >= 800x600 resolutions in GOG swkotor.exe")
    ap.add_argument("exe", help="Path to GOG swkotor.exe")
    args = ap.parse_args()

    exe = os.path.abspath(args.exe)
    if not os.path.isfile(exe):
        sys.exit(f"ERROR: file not found: {exe}")

    buf = bytearray(open(exe, "rb").read())
    off = va_to_offset(buf, FUNC_VA)
    head = bytes(buf[off : off + len(EXPECTED_ORIG_HEAD)])

    if bytes(buf[off : off + len(PATCH_BYTES)]) == PATCH_BYTES:
        print(f"Already patched at {hex(FUNC_VA)} (file offset {hex(off)}).")
        return 0
    if head != EXPECTED_ORIG_HEAD:
        sys.exit(
            f"ERROR: unexpected bytes at {hex(FUNC_VA)} (file offset {hex(off)}): "
            f"{head.hex()} (expected {EXPECTED_ORIG_HEAD.hex()}). "
            "Only the DRM-free GOG swkotor.exe is supported."
        )

    bak = exe + ".orig"
    if not os.path.exists(bak):
        shutil.copy2(exe, bak)
        print(f"Backed up original executable to: {bak}")

    buf[off : off + len(PATCH_BYTES)] = PATCH_BYTES
    buf[off + len(PATCH_BYTES) : off + FUNC_LEN] = b"\x90" * (FUNC_LEN - len(PATCH_BYTES))
    open(exe, "wb").write(buf)
    print(f"Patched {exe} at {hex(FUNC_VA)} (file offset {hex(off)}) — >= 800x600 unlocked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
