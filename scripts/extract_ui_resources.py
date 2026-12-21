"""Extract Win32/MFC UI resources (string tables, dialog & menu captions) from the
original e-Manage Ultimate binaries, to reconstruct the exact UI inventory.

Read-only: loads the modules as data files (no code executes). Writes plain-text
inventories under notes/ui_reference/.
"""
from __future__ import annotations

import ctypes as C
import os
import re
from ctypes import wintypes

LOAD_LIBRARY_AS_DATAFILE = 0x2
LOAD_LIBRARY_AS_IMAGE_RESOURCE = 0x20

RT = {1: "CURSOR", 2: "BITMAP", 3: "ICON", 4: "MENU", 5: "DIALOG", 6: "STRING",
      8: "FONT", 9: "ACCELERATOR", 10: "RCDATA", 11: "MESSAGETABLE",
      12: "GROUP_CURSOR", 14: "GROUP_ICON", 16: "VERSION", 24: "MANIFEST"}

k32 = C.WinDLL("kernel32", use_last_error=True)

k32.LoadLibraryExW.restype = wintypes.HMODULE
k32.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
k32.FindResourceW.restype = wintypes.HANDLE
k32.FindResourceW.argtypes = [wintypes.HMODULE, C.c_void_p, C.c_void_p]
k32.LoadResource.restype = wintypes.HANDLE
k32.LoadResource.argtypes = [wintypes.HMODULE, wintypes.HANDLE]
k32.LockResource.restype = C.c_void_p
k32.LockResource.argtypes = [wintypes.HANDLE]
k32.SizeofResource.restype = wintypes.DWORD
k32.SizeofResource.argtypes = [wintypes.HMODULE, wintypes.HANDLE]

ENUMTYPESPROC = C.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, C.c_void_p, C.c_void_p)
ENUMNAMESPROC = C.WINFUNCTYPE(wintypes.BOOL, wintypes.HMODULE, C.c_void_p, C.c_void_p, C.c_void_p)
k32.EnumResourceTypesW.argtypes = [wintypes.HMODULE, ENUMTYPESPROC, C.c_void_p]
k32.EnumResourceNamesW.argtypes = [wintypes.HMODULE, C.c_void_p, ENUMNAMESPROC, C.c_void_p]


def is_int_id(ptr) -> bool:
    return ptr is None or (ptr >> 16) == 0


def res_bytes(hmod, type_id, name_ptr):
    if not is_int_id(name_ptr):
        return b""  # named (non-integer) resources not needed for this inventory
    hrsrc = k32.FindResourceW(hmod, name_ptr, type_id)
    if not hrsrc:
        return b""
    size = k32.SizeofResource(hmod, hrsrc)
    hglob = k32.LoadResource(hmod, hrsrc)
    ptr = k32.LockResource(hglob)
    if not ptr or not size:
        return b""
    return C.string_at(ptr, size)


def utf16_runs(data: bytes, min_len: int = 2):
    """Pull printable UTF-16LE runs out of a resource blob (rough caption scan)."""
    runs, cur = [], []
    for i in range(0, len(data) - 1, 2):
        ch = data[i] | (data[i + 1] << 8)
        if 0x20 <= ch <= 0x7E or ch in (0x9, 0xA):
            cur.append(chr(ch))
        else:
            if len(cur) >= min_len:
                runs.append("".join(cur))
            cur = []
    if len(cur) >= min_len:
        runs.append("".join(cur))
    return runs


def decode_string_block(data: bytes, base_id: int):
    """RT_STRING block = 16 entries: [WORD len][WCHAR*len]."""
    out, off = [], 0
    for i in range(16):
        if off + 2 > len(data):
            break
        ln = data[off] | (data[off + 1] << 8)
        off += 2
        if ln:
            raw = data[off:off + ln * 2]
            off += ln * 2
            try:
                s = raw.decode("utf-16-le")
            except Exception:
                s = repr(raw)
            out.append((base_id + i, s))
    return out


def dump_module(path: str):
    hmod = k32.LoadLibraryExW(path, None, LOAD_LIBRARY_AS_DATAFILE | LOAD_LIBRARY_AS_IMAGE_RESOURCE)
    if not hmod:
        return None
    inventory, names_by_type = {}, {}

    def on_name(h, t, name, _):
        tid = t if is_int_id(t) else None
        names_by_type.setdefault(tid, []).append(name)
        return True

    name_cb = ENUMNAMESPROC(on_name)

    def on_type(h, t, _):
        tid = t if is_int_id(t) else None
        names_by_type.setdefault(tid, [])
        k32.EnumResourceNamesW(hmod, t, name_cb, 0)
        return True

    k32.EnumResourceTypesW(hmod, ENUMTYPESPROC(on_type), 0)

    for tid, names in names_by_type.items():
        inventory[tid] = len(names)

    strings = []
    for name_ptr in names_by_type.get(6, []):
        if is_int_id(name_ptr):
            base = (name_ptr - 1) * 16
            strings.extend(decode_string_block(res_bytes(hmod, 6, name_ptr), base))

    dialog_caps = {}
    for name_ptr in names_by_type.get(5, []):
        key = name_ptr if is_int_id(name_ptr) else "?"
        dialog_caps[key] = utf16_runs(res_bytes(hmod, 5, name_ptr), min_len=2)

    menu_caps = {}
    for name_ptr in names_by_type.get(4, []):
        key = name_ptr if is_int_id(name_ptr) else "?"
        menu_caps[key] = utf16_runs(res_bytes(hmod, 4, name_ptr), min_len=2)

    return {"inventory": inventory, "strings": strings,
            "dialogs": dialog_caps, "menus": menu_caps,
            "dialog_count": len(names_by_type.get(5, [])),
            "menu_count": len(names_by_type.get(4, [])),
            "bitmap_count": len(names_by_type.get(2, []))}


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    orig = os.path.join(root, "original_software GReddy e-manage Ultimate")
    outdir = os.path.join(root, "notes", "ui_reference")
    os.makedirs(outdir, exist_ok=True)

    targets = ["e_manage2US.dll", "eManagerII.exe", "e_manage2JP.dll"]
    for fname in targets:
        path = os.path.join(orig, fname)
        if not os.path.exists(path):
            print(f"[skip] {fname} not found")
            continue
        res = dump_module(path)
        if res is None:
            print(f"[fail] could not load {fname}")
            continue
        inv = ", ".join(f"{RT.get(k, k)}={v}" for k, v in sorted(res['inventory'].items(), key=lambda x: (x[0] is None, x[0])))
        print(f"\n=== {fname} ===")
        print(f"  resource types: {inv}")
        print(f"  dialogs={res['dialog_count']} menus={res['menu_count']} bitmaps={res['bitmap_count']} strings={len(res['strings'])}")

        base = os.path.splitext(fname)[0]
        with open(os.path.join(outdir, f"strings_{base}.txt"), "w", encoding="utf-8") as f:
            for sid, s in sorted(res["strings"]):
                f.write(f"{sid}\t{s}\n")
        with open(os.path.join(outdir, f"dialogs_{base}.txt"), "w", encoding="utf-8") as f:
            for key, caps in res["dialogs"].items():
                f.write(f"--- DIALOG {key} ---\n")
                for c in caps:
                    f.write(f"  {c}\n")
        with open(os.path.join(outdir, f"menus_{base}.txt"), "w", encoding="utf-8") as f:
            for key, caps in res["menus"].items():
                f.write(f"--- MENU {key} ---\n")
                for c in caps:
                    f.write(f"  {c}\n")
        print(f"  wrote strings_{base}.txt / dialogs_{base}.txt / menus_{base}.txt")


if __name__ == "__main__":
    main()
