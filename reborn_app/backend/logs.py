"""Open recorded .lg2 logs into the same "window" shape as a live capture.

Reuses the proven decoder in rebuild_client/src/emu_client/lg2.py (header-driven channel
mapping: each record slot stores channel 1100 + code_table[slot]). Lets the user re-read a
saved box log even with hardware connected (it's file-based). Best-effort: surfaces decode
errors rather than crashing.
"""
from __future__ import annotations

import glob
import json
import os
import re
import struct
import sys
import time

def _guess_root() -> str:
    """Workspace root. When frozen (PyInstaller), __file__ points inside the bundle, so
    walk up from the executable to find the dir that actually holds original_software*."""
    if getattr(sys, "frozen", False):
        d = os.path.dirname(sys.executable)
        for _ in range(8):
            if glob.glob(os.path.join(d, "original_software*")):
                return d
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
        return os.path.dirname(sys.executable)
    return os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))


_ROOT = _guess_root()
LOGS_DIR = os.path.join(_ROOT, "reborn_logs")


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "passe"


_UI_STATE = os.path.join(LOGS_DIR, "ui_state.json")


def get_ui_state() -> dict:
    """Whole UI-prefs blob (theme, last save dir, …) persisted in reborn_logs/ui_state.json."""
    try:
        with open(_UI_STATE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def set_ui_pref(key: str, value) -> None:
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        state = get_ui_state()
        state[key] = value
        with open(_UI_STATE, "w", encoding="utf-8") as f:
            json.dump(state, f)
    except Exception:
        pass


def get_last_save_dir() -> str:
    """Last directory the user saved a pass into (for the native Save-As dialog)."""
    try:
        with open(_UI_STATE, encoding="utf-8") as f:
            d = json.load(f).get("last_save_dir", "")
        return d if isinstance(d, str) and os.path.isdir(d) else ""
    except Exception:
        return ""


def set_last_save_dir(path: str) -> None:
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        state: dict = {}
        if os.path.exists(_UI_STATE):
            try:
                with open(_UI_STATE, encoding="utf-8") as f:
                    state = json.load(f)
            except Exception:
                state = {}
        state["last_save_dir"] = path
        with open(_UI_STATE, "w", encoding="utf-8") as f:
            json.dump(state, f)
    except Exception:
        pass


def _ref_lg2_path() -> str | None:
    """A real box .lg2 to use as a byte-faithful header template for export."""
    for ext in ("*.lg2", "*.LG2"):
        hits = glob.glob(os.path.join(_ROOT, "original_software*", "**", ext), recursive=True)
        if hits:
            return hits[0]
    return None


def save_window_as_lg2(window: dict, path: str) -> dict:
    """Export a captured pass to the box .lg2 format (CONSERVATIVE / EXPERIMENTAL).

    Strategy mirrors the .EM2 encoder: clone a real .lg2 header byte-for-byte (all the
    colour/profile/code tables stay valid), patch only sample_count + timestamp, then
    rewrite the data records. Each captured channel is written into the template slot that
    holds the same channel id (1100 + code_table[slot]); channels with no slot are dropped.
    Round-trips through open_log(); original-software compatibility is unverified (no box).
    """
    if not path.lower().endswith(".lg2"):
        path += ".lg2"
    path = os.path.abspath(path)
    ref = _ref_lg2_path()
    if not ref:
        raise LookupError(
            "aucun .lg2 de référence trouvé sous original_software* (gabarit d'en-tête requis pour l'export .lg2)")
    lg2 = _lg2_module()
    us = _find_resource("e*manage2US.txt")
    scale = _find_resource("em2_scale.def")
    if not us:
        raise LookupError("ressource e-manage2US.txt introuvable (nécessaire au mapping des canaux)")
    catalog = lg2.build_channel_catalog_by_id(us, scale)
    f = lg2.load_lg2_with_header_order(ref, catalog_by_id=catalog)
    ref_blob = bytes(f.blob)
    H, RS, INVALID = lg2.LG2_HEADER_SIZE, lg2.LG2_RECORD_SIZE, lg2.LG2_INVALID_VALUE
    cols = RS // 2

    wvals = {c["channel_id"]: c.get("values", []) for c in window.get("channels", [])}
    n = int(window.get("sample_count", 0))

    header = bytearray(ref_blob[:H])
    struct.pack_into("<I", header, 0x04, n)  # sample_count
    t = time.localtime()
    struct.pack_into("<6H", header, 0x08, t.tm_year, t.tm_mon, t.tm_mday,
                     t.tm_hour, t.tm_min, t.tm_sec)

    out = bytearray(header) + bytearray(b"\x00" * (n * RS))
    written: set[int] = set()
    for i in range(n):
        rec_off = H + i * RS
        for col in range(cols):
            struct.pack_into("<h", out, rec_off + col * 2, INVALID)
        for ch in f.channels:
            vals = wvals.get(ch.channel_id)
            if not vals or i >= len(vals):
                continue
            v = vals[i]
            if v is None or not (0 <= ch.record_index < cols):
                continue
            sf = ch.scale_factor or 1.0
            raw = int(round((v - ch.offset) / sf))
            raw = max(-32768, min(32767, raw))
            struct.pack_into("<h", out, rec_off + ch.record_index * 2, raw)
            written.add(ch.channel_id)

    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fp:
        fp.write(out)
    set_last_save_dir(os.path.dirname(path))
    dropped = sorted(set(wvals) - written)
    return {
        "saved": path, "name": os.path.basename(path), "sample_count": n,
        "format": "lg2", "template": os.path.basename(ref),
        "channels_written": sorted(written), "channels_dropped": dropped,
    }


def save_window(window: dict, label: str | None = None, path: str | None = None) -> dict:
    """Persist a captured pass. Default is .reblog (JSON, re-openable here).

    If `path` is given (native Save-As), write exactly there and remember its directory; a
    `.lg2` extension routes to the box-format exporter. Without a path, falls back to an
    auto-named .reblog under reborn_logs/ (used by MCP/headless).
    """
    if path and path.lower().endswith(".lg2"):
        return save_window_as_lg2(window, path)
    if path:
        if not path.lower().endswith(".reblog"):
            path += ".reblog"
        path = os.path.abspath(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fname = os.path.basename(path)
        set_last_save_dir(os.path.dirname(path))
    else:
        os.makedirs(LOGS_DIR, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        fname = f"{stamp}_{_safe(label or window.get('label') or 'passe')}.reblog"
        path = os.path.join(LOGS_DIR, fname)
    payload = dict(window)
    payload["label"] = label or window.get("label") or fname
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f)
    return {"saved": path, "name": fname, "sample_count": window.get("sample_count", 0)}


def _orig_dir() -> str:
    hits = glob.glob(os.path.join(_ROOT, "original_software*"))
    return hits[0] if hits else _ROOT


def _find_resource(name_glob: str) -> str | None:
    base = _orig_dir()
    hits = glob.glob(os.path.join(base, "**", name_glob), recursive=True)
    return hits[0] if hits else None


def _lg2_module():
    src = os.path.join(_ROOT, "rebuild_client", "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from emu_client import lg2  # type: ignore

    return lg2


def list_logs() -> list[dict]:
    out: list[dict] = []
    seen: set[str] = set()
    # saved passes (reborn) first, then box .lg2
    for p in glob.glob(os.path.join(LOGS_DIR, "*.reblog")):
        seen.add(os.path.normcase(p))
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        out.append({"path": p, "name": os.path.basename(p), "size": size, "kind": "reborn"})
    for ext in ("*.lg2", "*.LG2"):
        for p in glob.glob(os.path.join(_ROOT, "original_software*", "**", ext), recursive=True):
            key = os.path.normcase(p)
            if key in seen:
                continue
            seen.add(key)
            try:
                size = os.path.getsize(p)
            except OSError:
                continue
            out.append({"path": p, "name": os.path.basename(p), "size": size, "kind": "box"})
    return sorted(out, key=lambda s: (s["kind"] != "reborn", s["name"].lower()))


def open_log(path: str) -> dict:
    if path.lower().endswith(".reblog"):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    lg2 = _lg2_module()
    us = _find_resource("e*manage2US.txt")
    scale = _find_resource("em2_scale.def")
    if not us:
        raise LookupError("ressource e-manage2US.txt introuvable (nécessaire au décodage des canaux)")
    catalog = lg2.build_channel_catalog_by_id(us, scale)
    f = lg2.load_lg2_with_header_order(path, catalog_by_id=catalog)
    hdr, blob = f.header, f.blob
    H, RS, INVALID = lg2.LG2_HEADER_SIZE, lg2.LG2_RECORD_SIZE, lg2.LG2_INVALID_VALUE
    payload = bytes(blob[H:])
    n = min(hdr.sample_count, len(payload) // RS)

    chans = []
    for ch in f.channels:
        idx = ch.record_index
        values: list[float | None] = []
        raws: list[int] = []
        for r in range(n):
            off = r * RS + idx * 2
            raw = int.from_bytes(payload[off:off + 2], "little", signed=True)
            raws.append(raw)
            values.append(None if raw == INVALID else round(raw * ch.scale_factor + ch.offset, 3))
        chans.append({
            "channel_id": ch.channel_id, "label": ch.label,
            "unit": ch.display_unit or "", "scale": ch.scale_factor,
            "scale_status": ch.scale_status, "validity": "ok",
            "values": values, "raw": raws,
        })
    cycle = hdr.cycle_ms or 50
    return {
        "label": os.path.basename(path),
        "sample_rate_hz": hdr.sample_rate_hz,
        "sample_count": n,
        "timestamps_ms": [round(r * cycle, 1) for r in range(n)],
        "engine_state": ["?"] * n,
        "channels": chans,
    }
