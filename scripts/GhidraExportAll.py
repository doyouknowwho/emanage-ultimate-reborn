# -*- coding: utf-8 -*-
# GhidraExportAll.py
# Ghidra headless script (Jython) — exports all RE data from a loaded binary
#
# Usage:
#   analyzeHeadless.bat C:\Users\<you> EMU_ReverseEngineering \
#       -process "eManagerII.exe" -noanalysis \
#       -ScriptPath "<workspace>\scripts" \
#       -postScript GhidraExportAll.py
#
# Outputs into ghidra_exports/ :
#   functions.json    — all functions with metadata
#   imports.json      — all PE imports grouped by DLL
#   exports.json      — all PE exports
#   strings.json      — all defined strings
#   call_graph.json   — caller→callees mapping
#   decompiled/       — one .c file per function

from __future__ import print_function
import json
import os

from ghidra.app.decompiler import DecompInterface, DecompileOptions
from ghidra.util.task import ConsoleTaskMonitor

# ── OUTPUT DIR ─────────────────────────────────────────────────────────────────
OUTPUT_DIR = r"C:\path\to\emanage-ultimate-reborn\ghidra_exports"


def ensure_dir(d):
    if not os.path.exists(d):
        os.makedirs(d)


def write_json(path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    print("  -> written: " + path)


# ── FUNCTIONS ──────────────────────────────────────────────────────────────────
def export_functions():
    funcs = []
    fm = currentProgram.getFunctionManager()
    func_iter = fm.getFunctions(True)
    while func_iter.hasNext():
        func = func_iter.next()
        try:
            params = []
            for p in func.getParameters():
                params.append({
                    "name": str(p.getName()),
                    "type": str(p.getDataType())
                })
            funcs.append({
                "name": str(func.getName()),
                "name_full": str(func.getName(True)),
                "address": str(func.getEntryPoint()),
                "size": int(func.getBody().getNumAddresses()),
                "is_external": bool(func.isExternal()),
                "is_thunk": bool(func.isThunk()),
                "calling_convention": str(func.getCallingConventionName()) if func.getCallingConventionName() else "",
                "return_type": str(func.getReturnType()) if func.getReturnType() else "",
                "params": params
            })
        except Exception as e:
            funcs.append({
                "name": str(func.getName()),
                "address": str(func.getEntryPoint()),
                "error": str(e)
            })
    return funcs


# ── IMPORTS ────────────────────────────────────────────────────────────────────
def export_imports():
    imports = []
    ext_mgr = currentProgram.getExternalManager()
    for lib_name in ext_mgr.getExternalLibraryNames():
        loc_iter = ext_mgr.getExternalLocations(lib_name)
        while loc_iter.hasNext():
            loc = loc_iter.next()
            try:
                imports.append({
                    "library": str(lib_name),
                    "name": str(loc.getLabel()) if loc.getLabel() else "",
                    "original_name": str(loc.getOriginalImportedName()) if loc.getOriginalImportedName() else "",
                    "address": str(loc.getAddress()) if loc.getAddress() else ""
                })
            except Exception as e:
                imports.append({
                    "library": str(lib_name),
                    "error": str(e)
                })
    return imports


# ── EXPORTS ────────────────────────────────────────────────────────────────────
def export_exports():
    exports = []
    sym_table = currentProgram.getSymbolTable()
    ep_iter = sym_table.getExternalEntryPointIterator()
    while ep_iter.hasNext():
        addr = ep_iter.next()
        sym = sym_table.getPrimarySymbol(addr)
        if sym:
            exports.append({
                "name": str(sym.getName()),
                "address": str(addr)
            })
    return exports


# ── STRINGS ────────────────────────────────────────────────────────────────────
def export_strings():
    strings = []
    listing = currentProgram.getListing()
    data_iter = listing.getDefinedData(True)
    while data_iter.hasNext():
        d = data_iter.next()
        try:
            dt = d.getDataType()
            type_name = dt.getName().lower()
            if "string" in type_name or "unicode" in type_name:
                val = d.getValue()
                if val:
                    strings.append({
                        "address": str(d.getAddress()),
                        "type": dt.getName(),
                        "value": str(val)[:500]
                    })
        except Exception:
            pass
    return strings


# ── CALL GRAPH ─────────────────────────────────────────────────────────────────
def export_call_graph(monitor):
    graph = {}
    fm = currentProgram.getFunctionManager()
    func_iter = fm.getFunctions(True)
    count = 0
    while func_iter.hasNext():
        func = func_iter.next()
        if func.isExternal():
            continue
        count += 1
        try:
            callees = []
            for called in func.getCalledFunctions(monitor):
                callees.append({
                    "name": str(called.getName()),
                    "address": str(called.getEntryPoint()),
                    "is_external": bool(called.isExternal())
                })
            key = "{}@{}".format(str(func.getName()), str(func.getEntryPoint()))
            graph[key] = {
                "name": str(func.getName()),
                "address": str(func.getEntryPoint()),
                "callees": callees
            }
        except Exception as e:
            print("  [call_graph] ERROR on {}: {}".format(func.getName(), str(e)))
    print("  -> {} functions in call graph".format(count))
    return graph


# ── DECOMPILE ──────────────────────────────────────────────────────────────────
def decompile_functions(monitor):
    decomp_dir = os.path.join(OUTPUT_DIR, "decompiled")
    ensure_dir(decomp_dir)

    decomp = DecompInterface()
    opts = DecompileOptions()
    decomp.setOptions(opts)
    decomp.openProgram(currentProgram)

    fm = currentProgram.getFunctionManager()
    total = fm.getFunctionCount()
    count = 0
    success = 0
    failed = 0

    func_iter = fm.getFunctions(True)
    while func_iter.hasNext():
        func = func_iter.next()
        if func.isExternal():
            continue
        count += 1

        if count % 100 == 0:
            print("  [decompile] {}/{} (ok={}, fail={})".format(count, total, success, failed))

        try:
            res = decomp.decompileFunction(func, 60, monitor)
            if res and res.decompileCompleted():
                dc = res.getDecompiledFunction()
                if dc:
                    # Build safe filename: name__address.c
                    safe_name = str(func.getName())
                    for ch in r'/\:*?"<>|':
                        safe_name = safe_name.replace(ch, "_")
                    safe_name = safe_name[:80]
                    addr_str = str(func.getEntryPoint())
                    fname = "{}__{}.c".format(safe_name, addr_str)
                    fpath = os.path.join(decomp_dir, fname)
                    with open(fpath, "w") as f:
                        f.write("// Function: {} @ {}\n".format(func.getName(), addr_str))
                        f.write("// Size: {} bytes\n\n".format(func.getBody().getNumAddresses()))
                        f.write(dc.getC())
                    success += 1
            else:
                failed += 1
        except Exception as e:
            print("  [decompile] ERROR on {}: {}".format(func.getName(), str(e)))
            failed += 1

    decomp.dispose()
    print("  -> decompiled: {}/{} success, {} failed".format(success, count, failed))
    return success


# ── MAIN ───────────────────────────────────────────────────────────────────────
def main():
    ensure_dir(OUTPUT_DIR)
    monitor = ConsoleTaskMonitor()

    print("")
    print("=" * 60)
    print("GhidraExportAll — " + currentProgram.getName())
    print("Output: " + OUTPUT_DIR)
    print("=" * 60)

    print("\n[1/5] Exporting functions...")
    funcs = export_functions()
    write_json(os.path.join(OUTPUT_DIR, "functions.json"), funcs)
    print("  -> {} functions".format(len(funcs)))

    print("\n[2/5] Exporting imports...")
    imports = export_imports()
    write_json(os.path.join(OUTPUT_DIR, "imports.json"), imports)
    print("  -> {} imports".format(len(imports)))

    print("\n[3/5] Exporting exports...")
    exports_list = export_exports()
    write_json(os.path.join(OUTPUT_DIR, "exports.json"), exports_list)
    print("  -> {} exports".format(len(exports_list)))

    print("\n[4/5] Exporting strings...")
    strings = export_strings()
    write_json(os.path.join(OUTPUT_DIR, "strings.json"), strings)
    print("  -> {} strings".format(len(strings)))

    print("\n[5/5] Building call graph...")
    cg = export_call_graph(monitor)
    write_json(os.path.join(OUTPUT_DIR, "call_graph.json"), cg)

    print("\n[+] Decompiling all functions (may take 5-20 min)...")
    n = decompile_functions(monitor)

    print("\n" + "=" * 60)
    print("EXPORT COMPLETE")
    print("  functions : {}".format(len(funcs)))
    print("  imports   : {}".format(len(imports)))
    print("  strings   : {}".format(len(strings)))
    print("  decompiled: {}".format(n))
    print("  output    : " + OUTPUT_DIR)
    print("=" * 60)


main()
