"""Real-hardware link to the GReddy e-Manage Ultimate box, via the emu_client client.

READ paths reuse the capture-validated emu_client protocol and are SAFE:
  - connect()              : open USB (VID 0D89 / PID 0301) + A0 connect handshake
  - import_calibration()   : read all map pages and project them into a full .EM2 blob
  - start_live()/stop_live(): stream live runtime telemetry (extended poll)

The WRITE/export path (Cmd0=03) is code-derived, NOT capture-validated → BRICK RISK.
It stays gated behind explicit confirmation in core.export_to_box(); this module only
exposes a low-level send_frames() that the caller must justify.

No box / no pyusb → connect() raises a clear RuntimeError and the app stays in sim mode.
"""
from __future__ import annotations

import glob
import os
import sys
import threading
import time

_THIS = os.path.dirname(os.path.abspath(__file__))


def _workspace_root() -> str:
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
    return os.path.normpath(os.path.join(_THIS, "..", ".."))


def _emu():
    """Import the emu_client package (its src/ is not installed, only on sys.path)."""
    src = os.path.join(_workspace_root(), "rebuild_client", "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from emu_client.client import EmuClient
    from emu_client.transport import PyUsbTransport
    from emu_client.protocol import build_poll_frame, build_map_read_frame
    from emu_client.realtime import is_live_runtime_frame, parse_live_runtime_sample
    from emu_client.em2 import project_map_read_reply_to_em2, apply_projection
    from emu_client.models import MapReadReply
    return {
        "EmuClient": EmuClient, "PyUsbTransport": PyUsbTransport,
        "build_poll_frame": build_poll_frame, "build_map_read_frame": build_map_read_frame,
        "is_live_runtime_frame": is_live_runtime_frame,
        "parse_live_runtime_sample": parse_live_runtime_sample,
        "project_map_read_reply_to_em2": project_map_read_reply_to_em2,
        "apply_projection": apply_projection, "MapReadReply": MapReadReply,
    }


EM2_FILE_SIZE = 0x337C

# Map id -> box write page (derived from the read projection AND confirmed byte-identical
# against captured original-software writes: pages 0x06/0x07/0x1E matched). A map data row r
# is written to subpage (r + 2). data_sampling is measured/read-only and never written.
_MAP_PAGE = {
    "airflow_adj": 0x02, "ij_adj_p": 0x06, "ij_adj_q": 0x07,
    "af_target": 0x0A, "ign_adj_p": 0x10, "ign_adj_q": 0x11,
}

_INVALID_RAW = -4096   # LG2/live "no data" marker; must never be exposed as a real value

# LIVE runtime-frame channel map for THIS vehicle's config, ground-truthed (2026-06) against the
# original software's on-screen values AND the .lg2 header code_table (live slot layout == that
# code_table). The box streams a fixed ~106-slot record but ONLY these slots carry meaningful
# channels for this car; every other slot is unlogged/zero/invalid. Exposing all 106 was the
# root cause of the huge payloads, the -4096 leakage and the duplicate columns (e.g. the old
# emu_client fixed order put I/J Output Duration at slot 10 == the I/J Adjustment Map slot).
# record_index = slot in the LIVE runtime frame.
LIVE_CHANNELS: list[dict] = [
    {"channel_id": 1101, "record_index": 0,  "scale": 1.0,  "offset": 0.0,  "unit": "tr/min", "label": "Régime moteur",                 "scale_status": "ground-truth",       "validity": "ok"},
    {"channel_id": 1104, "record_index": 3,  "scale": 0.01, "offset": 0.0,  "unit": "V",      "label": "Entrée débit d'air",             "scale_status": "ground-truth",       "validity": "ok"},  # load axis
    {"channel_id": 1141, "record_index": 22, "scale": 0.01, "offset": 0.0,  "unit": "λ",      "label": "Sonde A/F",                      "scale_status": "ground-truth",       "validity": "ok"},  # raw ~109 = lambda x100
    {"channel_id": 1123, "record_index": 29, "scale": 0.1,  "offset": 0.0,  "unit": "deg",    "label": "Avance allumage",                "scale_status": "ground-truth",       "validity": "ok"},
    # I/J cluster — logged consecutively (header slots 6..10), anchored by the ground-truthed 1113@10.
    {"channel_id": 1109, "record_index": 6,  "scale": 0.1,  "offset": 0.0,  "unit": "ms",     "label": "Durée injection (entrée)",       "scale_status": "ground-truth",       "validity": "ok"},
    {"channel_id": 1110, "record_index": 7,  "scale": 0.1,  "offset": 0.0,  "unit": "%",      "label": "Rapport cyclique inj. (entrée)", "scale_status": "ground-truth",       "validity": "ok"},
    {"channel_id": 1111, "record_index": 8,  "scale": 0.1,  "offset": 0.0,  "unit": "ms",     "label": "Durée injection (sortie)",       "scale_status": "ground-truth",       "validity": "ok"},
    {"channel_id": 1112, "record_index": 9,  "scale": 0.1,  "offset": 0.0,  "unit": "%",      "label": "Rapport cyclique inj. (sortie)", "scale_status": "ground-truth",       "validity": "ok"},
    # Correction injection (% d'essence appliqué). LIVE encoding: raw = %*10 + 50 -> % = raw*0.1 - 5.
    {"channel_id": 1113, "record_index": 10, "scale": 0.1,  "offset": -5.0, "unit": "%",      "label": "Correction injection (I/J Adj Map)", "scale_status": "ground-truth",   "validity": "ok"},
    {"channel_id": 1117, "record_index": 14, "scale": 0.1,  "offset": 0.0,  "unit": "deg",    "label": "Correction allumage (map)",      "scale_status": "correlation-partial", "validity": "ok"},
    {"channel_id": 1120, "record_index": 15, "scale": 1.0,  "offset": 0.0,  "unit": "%",      "label": "Efficacité de charge",           "scale_status": "correlation-partial", "validity": "ok"},
    {"channel_id": 1102, "record_index": 1,  "scale": 0.1,  "offset": 0.0,  "unit": "%",      "label": "Correction débit d'air",         "scale_status": "correlation-partial", "validity": "ok"},
    # Present in the frame but NO sensor wired on this car -> flagged so the AI never trusts them.
    {"channel_id": 1103, "record_index": 2,  "scale": 0.1,  "offset": 0.0,  "unit": "%",      "label": "Position papillon",              "scale_status": "raw",                "validity": "phantom_no_sensor"},
]

# Explicit calibration download list (the box does NOT volunteer pages on short polls;
# the original software requests each page/subpage). Mirrors emu_client.cli._DOWNLOAD_PAGE_SUBPAGES.
_DOWNLOAD_PAGES: tuple[tuple[int, int], ...] = tuple(
    (page, sub)
    for page, count in [
        (0x00, 1), (0x01, 10), (0x02, 18), (0x03, 18), (0x04, 1), (0x05, 1), (0x06, 18),
        (0x07, 18), (0x08, 19), (0x09, 9), (0x0A, 18), (0x0B, 18), (0x0C, 1), (0x0D, 1),
        (0x0E, 2), (0x0F, 18), (0x10, 18), (0x11, 18), (0x12, 19), (0x13, 7), (0x14, 3),
        (0x15, 3), (0x16, 1), (0x17, 1), (0x1A, 1), (0x1B, 1), (0x1C, 1), (0x1D, 1), (0x1E, 19),
    ]
    for sub in range(count)
)


class HardwareLink:
    def __init__(self) -> None:
        self._m: dict | None = None        # cached emu_client module handles
        self._client = None
        self._transport = None
        self.connected = False
        self.info: dict = {}
        self._live_thread: threading.Thread | None = None
        self._live_stop = threading.Event()
        self._busy = threading.Lock()      # serialize transport access (import vs live)
        self._suspend_live = threading.Event()  # writes pause the poll loop for a clean slot
        self._catalog: list | None = None  # box channel catalog (app shape)
        self._prev_rpm: float | None = None  # for engine-state classification

    # --- status ----------------------------------------------------------
    def status(self) -> dict:
        return {
            "connected": self.connected,
            "info": self.info,
            "live": bool(self._live_thread and self._live_thread.is_alive()),
        }

    # --- connect / disconnect -------------------------------------------
    def connect(self, timeout_ms: int = 1000) -> dict:
        if self.connected:
            return self.status()
        self._m = _emu()
        transport = self._m["PyUsbTransport"](timeout_ms=timeout_ms)
        client = self._m["EmuClient"](transport)
        client.open()                                  # raises if no pyusb / no device
        outcome = client.connect(timeout_ms=timeout_ms)
        hs = outcome.handshake
        self._transport, self._client = transport, client
        self.connected = True
        self.info = {
            "model": getattr(hs, "model_code", None) if hs else None,
            "version": getattr(hs, "version_word", None) if hs else None,
        }
        return self.status()

    def disconnect(self) -> dict:
        self.stop_live()
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass
        self._client = self._transport = None
        self.connected = False
        self.info = {}
        return self.status()

    # --- import full calibration → .EM2 blob -----------------------------
    def import_calibration(self, timeout_ms: int = 1000, max_polls: int = 600) -> bytes:
        if not self.connected:
            raise RuntimeError("boîtier non connecté")
        m, client = self._m, self._client
        pages: dict[tuple[int, int], bytes] = {}
        with self._busy:
            client.session.disable_extended_poll()
            for page, sub in _DOWNLOAD_PAGES:        # request each page explicitly
                try:
                    mo = client.send(m["build_map_read_frame"](page, sub), timeout_ms=timeout_ms)
                except Exception:  # noqa: BLE001
                    continue
                if mo.map_read_reply is not None and mo.map_read_reply.data:
                    pages[(page, sub)] = mo.map_read_reply.data
        if not pages:
            raise RuntimeError("aucune page lue depuis le boîtier")
        image = bytearray(EM2_FILE_SIZE)
        for (pg, sp), data in pages.items():
            try:
                proj = m["project_map_read_reply_to_em2"](m["MapReadReply"](page=pg, subpage=sp, data=data))
                m["apply_projection"](image, proj)
            except Exception:  # noqa: BLE001
                pass  # skip pages the projector doesn't map (best-effort, conservative)
        return bytes(image)

    # --- live telemetry --------------------------------------------------
    def build_catalog(self) -> list[dict]:
        """Box live channels in the app's catalog shape (channel dicts).

        Only the meaningful live-frame channels for this vehicle are exposed (see LIVE_CHANNELS);
        the box's fixed ~106-slot record carries unlogged/invalid junk in every other slot, which
        used to leak through as bloat / -4096 values / duplicate columns.
        """
        out = [{
            "channel_id": c["channel_id"], "label": c["label"], "unit": c["unit"],
            "scale": c["scale"], "scale_status": c["scale_status"], "validity": c["validity"],
            "_record_index": c["record_index"], "_offset": c["offset"],
        } for c in LIVE_CHANNELS]
        self._catalog = out
        return out

    def start_live(self, on_sample, selector: int = 1, timeout_ms: int = 1000) -> None:
        if not self.connected or (self._live_thread and self._live_thread.is_alive()):
            return
        if self._catalog is None:
            self.build_catalog()
        self._live_stop.clear()
        self._live_thread = threading.Thread(
            target=self._live_loop, args=(on_sample, selector, timeout_ms),
            name="reborn-hw-live", daemon=True,
        )
        self._live_thread.start()

    def stop_live(self) -> None:
        self._live_stop.set()
        t = self._live_thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=2.0)
        self._live_thread = None

    def _live_loop(self, on_sample, selector: int, timeout_ms: int) -> None:
        m = self._m
        poll = m["build_poll_frame"](True, selector=selector)
        next_keepalive = 0.0
        errors = 0   # consecutive transport write failures (transient glitches must NOT kill the stream)
        # NB: the lock is taken PER ITERATION (around the poll write + its reply read), NOT for
        # the whole loop — otherwise the live thread would starve write_map_row()/send_frames()
        # of the transport and a live map edit would hang forever.
        while not self._live_stop.is_set() and self.connected:
            if self._suspend_live.is_set():   # a write is in progress -> yield the transport
                time.sleep(0.004)
                continue
            now = time.monotonic()
            frame = None
            with self._busy:
                transport = self._transport
                if transport is None:
                    break
                if now >= next_keepalive:
                    try:
                        transport.write(poll.to_bytes())
                        next_keepalive = now + 0.2
                    except Exception:  # noqa: BLE001 — transient USB write error: tolerate it
                        errors += 1
                        if errors >= 15:   # sustained failure -> drop the link so the UI reconnects
                            self.connected = False
                            break
                        transport = None   # skip the read this cycle, retry shortly
                if transport is not None:
                    try:
                        frame = transport.read_frame(timeout_ms=min(timeout_ms, 120))
                        errors = 0         # a clean transport cycle clears the error streak
                    except Exception:  # noqa: BLE001 — a read timeout is normal, not a failure
                        frame = None
            # lock released here -> a pending live write can grab the transport between polls
            if frame is None:
                if errors:
                    time.sleep(0.05)
                continue
            if getattr(frame, "cmd0", None) == 0x06:
                continue
            if not m["is_live_runtime_frame"](frame):
                continue
            try:
                sample = m["parse_live_runtime_sample"](frame)
                on_sample(self._to_app_sample(sample))
            except Exception:  # noqa: BLE001
                continue

    def _dump_slots(self, values) -> None:
        """Diagnostic: write the FULL live-frame slot array (index -> raw) to a file, throttled.
        Used to ground-truth which live record index carries a channel (e.g. the I/J adjustment %)
        by watching which slot tracks a known edit. Best-effort; never raises into the live loop."""
        try:
            now = time.monotonic()
            if now - getattr(self, "_last_dump", 0.0) < 0.25:
                return
            self._last_dump = now
            import json
            d = os.path.join(_workspace_root(), "reborn_logs")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "live_raw_slots.json"), "w", encoding="utf-8") as f:
                json.dump({"t": round(now, 2), "slots": [int(x) for x in values]}, f)
        except Exception:  # noqa: BLE001
            pass

    def _to_app_sample(self, sample) -> dict:
        """Convert a box LiveRuntimeSample into the app's {v, raw} sample dict."""
        values = sample.channel_values
        self._dump_slots(values)
        v: dict[int, float | None] = {}
        raw: dict[int, int] = {}
        for ch in self._catalog or []:
            ri = ch["_record_index"]
            if ri is None or ri >= len(values):
                continue
            r = values[ri]
            raw[ch["channel_id"]] = r
            # The invalid marker must never become a real physical value.
            v[ch["channel_id"]] = None if r == _INVALID_RAW else round(r * ch["scale"] + ch["_offset"], 3)
        return {"v": v, "raw": raw, "state": self._classify_state(v)}

    def _classify_state(self, v: dict) -> str:
        """Light engine-state classifier from rpm trend + injection duty (no TPS on this car).
        Lets the AI exclude decel/fuel-cut samples from mixture analysis."""
        rpm = v.get(1101) or 0.0
        duty = v.get(1110)            # I/J input duty %
        prev, self._prev_rpm = self._prev_rpm, rpm
        drpm = (rpm - prev) if prev is not None else 0.0
        if drpm < -45:
            if duty is not None and duty < 0.5 and rpm > 1500:
                return "fuel_cut"     # injectors cut on overrun
            return "decel"
        if drpm > 45:
            return "accel"
        if rpm < 1100:
            return "idle"
        return "cruise"

    # --- live write (Cmd0=03) — VALIDATED byte-identical vs original software ----
    def can_write_map(self, map_id: str) -> bool:
        return self.connected and map_id in _MAP_PAGE

    def write_map_row(self, map_id: str, row: int, words: list[int]) -> bool:
        """Write one 16-cell map row to the box live (page = _MAP_PAGE[map_id], subpage = row+2).
        Frame format is confirmed byte-identical to the original software (see bridge capture)."""
        page = _MAP_PAGE.get(map_id)
        if page is None or not self.connected or not (0 <= row <= 15):
            return False
        from . import frames as _f  # reborn_app.backend.frames (Cmd0=03 builder)
        frame = _f.build_map_write_frame(page, row + 2, list(words))
        fb = bytes(frame if isinstance(frame, (bytes, bytearray)) else frame.to_bytes())
        self.send_frames([fb])
        return True

    def write_map_rows(self, map_id: str, rows: dict[int, list[int]]) -> int:
        """Write several map rows in one shot (one transport lock acquisition, so a multi-row
        selection edit doesn't fight the live poll loop N times). Returns frames sent."""
        page = _MAP_PAGE.get(map_id)
        if page is None or not self.connected or not rows:
            return 0
        from . import frames as _f
        out: list[bytes] = []
        for row, words in sorted(rows.items()):
            if not (0 <= row <= 15):
                continue
            frame = _f.build_map_write_frame(page, row + 2, list(words))
            out.append(bytes(frame if isinstance(frame, (bytes, bytearray)) else frame.to_bytes()))
        return self.send_frames(out) if out else 0

    def send_frames(self, frames: list[bytes]) -> int:
        """Send raw Cmd0=03 write frames to the box. The live poll loop is suspended for the
        duration so each write gets a clean, exclusive transport slot (otherwise a write could be
        lost in the poll stream), with a small gap between frames so the box ingests each row."""
        if not self.connected:
            raise RuntimeError("boîtier non connecté")
        sent = 0
        self._suspend_live.set()
        try:
            with self._busy:
                for fb in frames:
                    self._transport.write(fb)
                    sent += 1
                    time.sleep(0.008)   # let the box latch each row before the next frame
        finally:
            self._suspend_live.clear()
        return sent
