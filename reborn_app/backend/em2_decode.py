"""Read-side decoder for GReddy e-Manage Ultimate .EM2 files / runtime blobs.

Ported from the canonical, ground-truthed parser in vscode-em2-viewer
(src/em2parser.ts + src/em2params.ts). Offsets/scales confirmed against
EMU REVERSE ENGINEERING - librairie/40_Formats_Offline/EM2_Cartes_Decodage_RETEX.md
and verified on real sample files (e.g. save1.EM2, mazda 626 e85 550cc).

A .EM2 file is 0x337C bytes = 0x2730 snapshot + 0x0800 + 0x044C (two opaque tails).
All maps + parameters live in the snapshot at fixed page bases.

This is the single source of truth for decoding, reused by the desktop app server
and the MCP server. It is read-only: it never mutates the blob.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Optional

# Fixed preset lists for list-backed string params (engine code, crank type).
# Loaded from engine.dat / crank.dat by core via set_code_lists().
_ENGINE_CODES: list[str] = []
_CRANK_TYPES: list[str] = []


def set_code_lists(engine_codes: list[str], crank_types: list[str]) -> None:
    global _ENGINE_CODES, _CRANK_TYPES
    _ENGINE_CODES = list(engine_codes)
    _CRANK_TYPES = list(crank_types)


_LIST_TABLES = {"engine": lambda: _ENGINE_CODES, "crank": lambda: _CRANK_TYPES}

EM2_FILE_SIZE = 0x337C
MAP_COLS = 16
MAP_ROWS = 16

_COL_AXIS_OFFSET = 0x00
_ROW_AXIS_OFFSET = 0x24
_DATA_OFFSET = 0x64
_CONTIG_ROW_AXIS_OFFSET = 0x20
_CONTIG_DATA_OFFSET = 0x40
_UNUSED = -1  # int16 0xFFFF


@dataclass(frozen=True)
class MapSpec:
    id: str
    name: str
    group: str
    base: int
    row_unit: str          # 'V' | 'PSI' | '%'
    value_unit: str
    value_scale: float
    blank_zeros: bool = False
    layout: str = "generic"  # 'generic' | 'contig'
    measured: bool = False   # cells are MEASURED telemetry (read-only sampling), not a tuning grid


# Catalogue of maps visible in the original software (offsets confirmed vs save1.EM2 captures).
MAP_SPECS: list[MapSpec] = [
    MapSpec("airflow_adj", "Correction débit d'air", "Débit d'air", 0x0244, "V", "%", 0.1),
    MapSpec("ij_adj_p", "Correction injecteurs P (I/J Map1)", "Injecteurs", 0x07B0, "V", "Duty %", 0.1),
    MapSpec("ij_adj_q", "Correction injecteurs Q (I/J Map2)", "Injecteurs", 0x0A1C, "PSI", "Duty %", 0.1),
    MapSpec("af_target", "Cible A/F", "Injecteurs", 0x1018, "V", "A/F", 0.1),
    MapSpec("ign_adj_p", "Correction allumage P (Map1)", "Allumage", 0x1880, "V", "deg", 0.1),
    MapSpec("ign_adj_q", "Correction allumage Q (Map2)", "Allumage", 0x1AEC, "PSI", "deg", 0.1),
    MapSpec("data_sampling", "Échantillonnage de données (A/F)", "Échantillonnage", 0x2358, "V", "A/F", 0.1, blank_zeros=True, measured=True),
]


# --- little-endian readers -------------------------------------------------
def _i16(buf: bytes, off: int) -> int:
    return int.from_bytes(buf[off:off + 2], "little", signed=True)


def _i32(buf: bytes, off: int) -> int:
    return int.from_bytes(buf[off:off + 4], "little", signed=True)


def _u8(buf: bytes, off: int) -> int:
    return buf[off]


def _string(buf: bytes, off: int, maxlen: int) -> str:
    out = bytearray()
    for i in range(maxlen):
        c = buf[off + i]
        if c == 0:
            break
        out.append(c)
    return out.decode("latin-1", errors="replace")


@dataclass
class DecodedMap:
    id: str
    name: str
    group: str
    base: int
    row_unit: str
    value_unit: str
    value_scale: float
    col_axis: list[int]
    row_axis: list[float]
    cells: list[list[Optional[float]]]   # cells[row][col]; None = unused/blank
    min: Optional[float]
    max: Optional[float]
    filled_count: int
    measured: bool = False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "group": self.group,
            "base": self.base,
            "page_hex": f"0x{self.base:04X}",
            "rowUnit": self.row_unit,
            "valueUnit": self.value_unit,
            "valueScale": self.value_scale,
            "colAxis": self.col_axis,
            "rowAxis": self.row_axis,
            "cells": self.cells,
            "min": self.min,
            "max": self.max,
            "filledCount": self.filled_count,
            "measured": self.measured,
            "rows": MAP_ROWS,
            "cols": MAP_COLS,
        }


def decode_map(buf: bytes, spec: MapSpec) -> DecodedMap:
    contig = spec.layout == "contig"
    data_off = _CONTIG_DATA_OFFSET if contig else _DATA_OFFSET

    col_axis = [_i16(buf, spec.base + _COL_AXIS_OFFSET + c * 2) for c in range(MAP_COLS)]
    if contig:
        row_axis = [float(_i16(buf, spec.base + _CONTIG_ROW_AXIS_OFFSET + r * 2)) for r in range(MAP_ROWS)]
    else:
        row_axis = [_i32(buf, spec.base + _ROW_AXIS_OFFSET + r * 4) / 1000 for r in range(MAP_ROWS)]

    cells: list[list[Optional[float]]] = []
    vmin = float("inf")
    vmax = float("-inf")
    filled = 0
    for r in range(MAP_ROWS):
        row: list[Optional[float]] = []
        for c in range(MAP_COLS):
            raw = _i16(buf, spec.base + data_off + (r * MAP_COLS + c) * 2)
            if raw == _UNUSED or (spec.blank_zeros and raw == 0):
                row.append(None)
                continue
            v = round(raw * spec.value_scale, 6)
            row.append(v)
            vmin = min(vmin, v)
            vmax = max(vmax, v)
            filled += 1
        cells.append(row)

    return DecodedMap(
        id=spec.id, name=spec.name, group=spec.group, base=spec.base,
        row_unit=spec.row_unit, value_unit=spec.value_unit, value_scale=spec.value_scale,
        col_axis=col_axis, row_axis=row_axis, cells=cells,
        min=(vmin if filled else None), max=(vmax if filled else None), filled_count=filled,
        measured=spec.measured,
    )


# --- scalar parameters (page 0x01) -----------------------------------------
_AIRFLOW_METER_TYPE = {0: "Hotwire", 1: "Pressure", 2: "Flap", 3: "Karman"}

# Airflow Meter Spec id->name from afc_sw.dat (id stored directly in EM2 @0x97).
_AFC_SW = {
    1: "NS_HW-2", 2: "NS_HW-3", 4: "NS_HW-5", 5: "NS_HW-6", 6: "NS_HW-7", 7: "NS_HW-8",
    9: "NS_HW-10", 10: "NS_HW-11", 11: "NS_HW-12", 32: "TY_HW-1", 33: "TY_HW-2", 34: "TY_HW-3",
    35: "TY_HW-4", 36: "TY_HW-5", 37: "TY_HW-6", 64: "TY_PR-1", 65: "TY_PR-2", 66: "TY_PR-3",
    67: "NS_PR-3", 71: "TY_FL-1", 72: "TY_FL-2", 74: "TY_FL-4", 96: "SB_HW-1", 97: "SB_HW-2",
    98: "SB_HW-3", 99: "SB_HW-4", 131: "MT_KR-1", 132: "MT_KR-2", 135: "MT_HW-1", 138: "HN_PR-1",
    139: "HN_PR-2", 140: "HN_PR-3", 141: "HN_PR-4", 160: "MZ_HW-1", 162: "MZ_HW-3", 163: "MZ_HW-4",
    166: "MZ_PR-1", 170: "MZ_FL-2", 172: "MZ_FL-4", 173: "MZ_FL-5", 192: "SD_PR-1", 193: "SD_PR-2",
    194: "SD_PR-3",
}
_ENUM_TABLES = {"afc_sw": _AFC_SW, "airflow_type": _AIRFLOW_METER_TYPE}


@dataclass(frozen=True)
class ParamSpec:
    tab: str
    label: str
    offset: int
    kind: str               # 'i16' | 'u8' | 'string' | 'enum'
    scale: float = 1.0
    unit: str = ""
    decimals: Optional[int] = None
    maxlen: int = 16
    enum_key: Optional[str] = None
    list_key: Optional[str] = None   # 'engine' | 'crank' — string picked from a fixed list


# Confirmed scalar fields per Parameter-Setting tab (ground-truthed vs save1.EM2 captures).
PARAM_SPECS: list[ParamSpec] = [
    ParamSpec("Vehicle", "Code moteur", 0x9D, "string", maxlen=16, list_key="engine"),
    ParamSpec("Vehicle", "Cylindrée", 0x82, "i16", unit="cc"),
    ParamSpec("Vehicle", "Nb de cylindres", 0x92, "u8"),
    ParamSpec("Vehicle", "Type débitmètre", 0x90, "enum", enum_key="airflow_type"),
    ParamSpec("Vehicle", "Spéc. débitmètre", 0x97, "enum", enum_key="afc_sw"),
    ParamSpec("Vehicle", "Type capteur PMH", 0x88, "string", maxlen=8, list_key="crank"),
    ParamSpec("Vehicle", "Impulsions vitesse", 0x94, "u8"),
    ParamSpec("Vehicle", "Réglage vitesse", 0x95, "u8", unit="%"),
    ParamSpec("Throttle", "Papillon MIN", 0xD8, "i16", scale=0.01, unit="V", decimals=2),
    ParamSpec("Throttle", "Papillon MAX", 0xDC, "i16", scale=0.01, unit="V", decimals=2),
    ParamSpec("CH Setting", "Anti-calage ON", 0x100, "i16", scale=0.1, unit="C", decimals=1),
    ParamSpec("Front Panel", "OPTION1 plage basse", 0x10C, "i16", scale=0.01, unit="A/F", decimals=2),
    ParamSpec("Front Panel", "OPTION1 plage haute", 0x10E, "i16", scale=0.01, unit="A/F", decimals=2),
    ParamSpec("Front Panel", "Régime d'alerte", 0x168, "i16", unit="tr/min"),
    ParamSpec("A/F Target", "Régime de départ", 0x184, "i16", unit="tr/min"),
    ParamSpec("A/F Target", "Temp. eau haute", 0x17A, "i16", unit="C"),
    ParamSpec("A/F Target", "Temps de départ", 0x17C, "i16", unit="s"),
    ParamSpec("A/F Target", "Cycle de rétroaction", 0x17E, "i16", unit="ms"),
    ParamSpec("A/F Target", "Quantité de rétroaction", 0x180, "i16", scale=0.1, unit="%", decimals=1),
    ParamSpec("I/J", "Taille inj. avant", 0x1C4, "i16", unit="cc/min"),
    ParamSpec("I/J", "Taille inj. après", 0x1CC, "i16", unit="cc/min"),
    ParamSpec("IGN", "Début coupure allumage", 0x1EA, "i16", unit="tr/min"),
    ParamSpec("IGN", "Régime coupure allumage", 0x1EC, "i16", unit="tr/min"),
    ParamSpec("IGN", "Passage supérieur", 0x1EE, "i16", unit="tr/min"),
    ParamSpec("IGN", "Position papillon", 0x1FA, "i16", unit="%"),
    ParamSpec("Main Logger", "Cycle", 0x218, "i16", unit="ms"),
    ParamSpec("A/T Shift", "Condition régime", 0x22C, "i16", unit="tr/min"),
    ParamSpec("A/T Shift", "Condition passage sup.", 0x22E, "i16", unit="tr/50ms"),
    ParamSpec("A/T Shift", "Temps passage sup.", 0x230, "i16", unit="ms"),
    ParamSpec("A/T Shift", "Condition rétrogradage", 0x234, "i16", unit="tr/50ms"),
    ParamSpec("A/T Shift", "Temps rétrogradage", 0x236, "i16", unit="ms"),
    ParamSpec("A/T Shift", "Condition pos. papillon", 0x23A, "i16", unit="%"),
]

# Main Logger: 8 channel codes after the cycle word; channel_id = 1100 + code.
_MAIN_LOGGER_CODES_OFFSET = 0x21B
_MAIN_LOGGER_CHANNEL_COUNT = 8
_LOGGER_CHANNEL_NAMES = {
    1101: "Régime moteur (tr/min)", 1104: "Entrée débit d'air (V)", 1110: "Rapport cyclique inj.",
    1111: "Durée d'injection", 1113: "Correction injection (%)", 1117: "Correction allumage",
    1123: "Avance allumage", 1141: "Sonde A/F (0-5 V)",
}


def _decode_param(buf: bytes, spec: ParamSpec) -> dict:
    out = {
        "tab": spec.tab, "label": spec.label, "offset": spec.offset,
        "unit": spec.unit, "kind": spec.kind, "scale": spec.scale,
        "decimals": spec.decimals, "maxlen": spec.maxlen,
    }
    if spec.kind == "string":
        text = _string(buf, spec.offset, spec.maxlen)
        out["value"] = text or "(vide)"
        out["text"] = text
        if spec.list_key:
            choices = list(_LIST_TABLES.get(spec.list_key, lambda: [])())
            if text and text not in choices:
                choices = [text] + choices  # keep the current value selectable (e.g. 'Universal')
            out["options"] = [{"value": c, "label": c} for c in choices]
    elif spec.kind == "enum":
        raw = _u8(buf, spec.offset)
        table = _ENUM_TABLES.get(spec.enum_key or "", {})
        out["value"] = table.get(raw, f"index {raw}")
        out["raw"] = raw
        out["options"] = [{"value": k, "label": v} for k, v in sorted(table.items())]
    else:
        raw = _u8(buf, spec.offset) if spec.kind == "u8" else _i16(buf, spec.offset)
        scaled = raw * spec.scale
        if spec.decimals is not None:
            out["value"] = f"{scaled:.{spec.decimals}f}"
        elif scaled == int(scaled):
            out["value"] = str(int(scaled))
        else:
            out["value"] = str(scaled)
        out["num"] = round(scaled, 6)
    return out


def find_param_spec(tab: str, label: str) -> Optional[ParamSpec]:
    for spec in PARAM_SPECS:
        if spec.tab == tab and spec.label == label:
            return spec
    return None


def encode_param(buf: bytearray, spec: ParamSpec, value) -> None:
    """Write a single parameter value into the .EM2 buffer at spec.offset (in place).
    Conservative: clamps to the field's range and only touches the field's own bytes."""
    o = spec.offset
    if spec.kind == "string":
        raw = str(value).encode("ascii", errors="replace")[: spec.maxlen]
        buf[o:o + spec.maxlen] = raw + b"\x00" * (spec.maxlen - len(raw))
    elif spec.kind in ("enum", "u8"):
        iv = int(round(float(value) / (spec.scale or 1.0))) if spec.kind == "u8" else int(value)
        iv = max(0, min(255, iv))
        buf[o] = iv & 0xFF
    else:  # i16
        iv = int(round(float(value) / (spec.scale or 1.0)))
        iv = max(-32768, min(32767, iv))
        struct.pack_into("<h", buf, o, iv)


def decode_main_logger_channels(buf: bytes) -> list[dict]:
    out = []
    for i in range(_MAIN_LOGGER_CHANNEL_COUNT):
        code = _u8(buf, _MAIN_LOGGER_CODES_OFFSET + i)
        cid = 1100 + code
        out.append({"slot": i + 1, "channel_id": cid,
                    "label": _LOGGER_CHANNEL_NAMES.get(cid, f"channel {cid}")})
    return out


def decode_settings(buf: bytes) -> dict:
    """Return settings grouped by Parameter-Setting tab, for the dialog."""
    tabs: dict[str, list[dict]] = {}
    for spec in PARAM_SPECS:
        tabs.setdefault(spec.tab, []).append(_decode_param(buf, spec))
    return {"tabs": tabs, "main_logger_channels": decode_main_logger_channels(buf)}


def decode_em2(blob: bytes) -> dict:
    """Decode a full .EM2 snapshot/blob into maps + settings (read-only)."""
    if len(blob) < EM2_FILE_SIZE:
        raise ValueError(
            f"Taille .EM2 inattendue: attendu {EM2_FILE_SIZE} (0x337C), obtenu {len(blob)}."
        )
    maps = [decode_map(blob, spec).to_dict() for spec in MAP_SPECS]
    return {"file_size": len(blob), "maps": maps, "settings": decode_settings(blob)}


def load_em2_file(path: str) -> dict:
    with open(path, "rb") as f:
        blob = f.read()
    result = decode_em2(blob)
    result["source"] = path
    return result


if __name__ == "__main__":
    import json
    import sys

    target = sys.argv[1] if len(sys.argv) > 1 else None
    if not target:
        print("usage: python em2_decode.py <file.EM2>")
        raise SystemExit(2)
    data = load_em2_file(target)
    for m in data["maps"]:
        print(f"{m['id']:14s} {m['name'][:34]:34s} filled={m['filledCount']:3d} "
              f"min={m['min']} max={m['max']} col0..3={m['colAxis'][:4]} row0..3={m['rowAxis'][:4]}")
    print("\n-- settings --")
    for tab, fields in data["settings"]["tabs"].items():
        vals = ", ".join(f"{f['label']}={f['value']}{f['unit']}" for f in fields)
        print(f"[{tab}] {vals}")
    print("\nMain Logger channels:",
          ", ".join(c["label"] for c in data["settings"]["main_logger_channels"]))
