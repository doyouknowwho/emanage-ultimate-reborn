"""Live A/F (λ) sampler — the tuning core (Lot 1 of plan_data_sampling_autotune).

Restores the dead "Échantillonnage de données (A/F)" feature: it bins the live λ reading into
a 16×16 grid keyed by (regime RPM × airflow tension V) — the SAME axes as the maps we will
later correct (`data_sampling` for display, `ij_adj_p` for the I/J correction). Per cell it keeps
count / running mean / min / max / std (Welford) / freshness so the UI and the MCP "tuning brain"
can judge which cells are well-sampled and stable enough to act on.

Everything is in **lambda** internally (universal); A/F display is derived at the UI from the
configured fuel stoich. This module owns its own grid (source of truth) and never mutates the
decoded EM2 map — it consumes the telemetry stream read-only.

Gating (configurable) drops samples that would poison the average: decel / fuel-cut states,
λ railed at the sensor limits, hard transients (rpm slewing too fast). A sensor-lag realignment
pairs the current λ with the rpm/V from N ms earlier (default 0 ms — to be measured on the car).
"""
from __future__ import annotations

import threading
import time
from collections import deque

# Channel ids consumed (shared by sim catalog and the box LIVE_CHANNELS).
LAMBDA_ID = 1141      # A/F sensor, λ
RPM_ID = 1101         # engine speed -> column axis
LOAD_ID = 1104        # airflow input tension (V) -> row axis (no MAP/TPS on this car)
DUTY_ID = 1110        # I/J input duty % (used only for diagnostics)

# Fallback axes when no calibration is loaded (offline dev). Real runs read the loaded map's
# axes so the sampler bins onto the exact breakpoints of the map it will correct.
_DEFAULT_COL_AXIS = [400, 800, 1200, 1600, 2000, 2400, 2800, 3200,
                     3600, 4000, 4400, 4800, 5200, 5600, 6400, 7000]
_DEFAULT_ROW_AXIS = [2.0, 2.2, 2.4, 2.6, 2.8, 3.0, 3.2, 3.4,
                     3.6, 3.8, 4.0, 4.2, 4.4, 4.6, 4.8, 5.0]

# Map whose axes drive the grid, in preference order. **ij_adj_p first**: the sampler grid, the
# λ target and the error grid must sit on the SAME breakpoints as the map we correct, so a cell
# index maps 1:1 onto ij_adj_p. (The box's `data_sampling` map has DIFFERENT rpm breakpoints —
# binning on it would misalign every correction.) Same row (V) axis, different rpm columns.
_AXIS_SOURCE_MAPS = ("ij_adj_p", "data_sampling")

DEFAULT_GATE = {
    "exclude_states": ["decel", "fuel_cut"],  # λ is cut/false on overrun
    "lambda_min": 0.70,                        # below -> railed rich / cold sensor -> drop
    "lambda_max": 1.35,                        # above -> railed lean / fuel cut -> drop
    "max_rpm_per_s": 1500.0,                   # transient throttle -> drop
    "sensor_delay_ms": 0,                      # pair λ with rpm/V from this far back (measure it)
    "min_count_display": 1,                    # cells below this are treated as empty in the grid
    "drift_threshold": 0.05,                   # λ deviation vs baseline that flags an anomaly
}


def _nearest(axis: list[float], v: float) -> int:
    return min(range(len(axis)), key=lambda i: abs(axis[i] - v))


class SamplingAccumulator:
    """16×16 grid of per-cell λ statistics (Welford running mean/variance)."""

    def __init__(self, col_axis: list[float], row_axis: list[float]) -> None:
        self.col_axis = list(col_axis)
        self.row_axis = list(row_axis)
        self.rows = len(row_axis)
        self.cols = len(col_axis)
        self.clear()

    def clear(self) -> None:
        n = self.rows
        m = self.cols
        self.count = [[0] * m for _ in range(n)]
        self.mean = [[0.0] * m for _ in range(n)]
        self._m2 = [[0.0] * m for _ in range(n)]      # Welford sum of squared deviations
        self.vmin = [[None] * m for _ in range(n)]
        self.vmax = [[None] * m for _ in range(n)]
        self.last_ts = [[None] * m for _ in range(n)]

    def add(self, rpm: float, load_v: float, lam: float, ts_ms: float) -> tuple[int, int]:
        c = _nearest(self.col_axis, rpm)
        r = _nearest(self.row_axis, load_v)
        n = self.count[r][c] + 1
        self.count[r][c] = n
        d = lam - self.mean[r][c]
        self.mean[r][c] += d / n
        self._m2[r][c] += d * (lam - self.mean[r][c])
        self.vmin[r][c] = lam if self.vmin[r][c] is None else min(self.vmin[r][c], lam)
        self.vmax[r][c] = lam if self.vmax[r][c] is None else max(self.vmax[r][c], lam)
        self.last_ts[r][c] = ts_ms
        return r, c

    def std(self, r: int, c: int) -> float | None:
        n = self.count[r][c]
        return (self._m2[r][c] / n) ** 0.5 if n >= 2 else (0.0 if n == 1 else None)

    def grids(self, min_count: int) -> dict:
        """Return display-ready grids. Cells below `min_count` are blanked (None)."""
        mean: list[list[float | None]] = []
        std: list[list[float | None]] = []
        cmin: list[list[float | None]] = []
        cmax: list[list[float | None]] = []
        hit = 0
        for r in range(self.rows):
            mrow: list[float | None] = []
            srow: list[float | None] = []
            nrow_min: list[float | None] = []
            nrow_max: list[float | None] = []
            for c in range(self.cols):
                if self.count[r][c] >= max(1, min_count):
                    hit += 1
                    mrow.append(round(self.mean[r][c], 3))
                    s = self.std(r, c)
                    srow.append(None if s is None else round(s, 4))
                    nrow_min.append(round(self.vmin[r][c], 3))
                    nrow_max.append(round(self.vmax[r][c], 3))
                else:
                    mrow.append(None)
                    srow.append(None)
                    nrow_min.append(None)
                    nrow_max.append(None)
            mean.append(mrow)
            std.append(srow)
            cmin.append(nrow_min)
            cmax.append(nrow_max)
        total = self.rows * self.cols
        return {
            "cells": mean, "std": std, "min": cmin, "max": cmax,
            "count": [row[:] for row in self.count],
            "last_ts": [row[:] for row in self.last_ts],
            "cells_hit": hit, "cells_total": total,
            "coverage_pct": round(100.0 * hit / total, 1) if total else 0.0,
        }


class SamplingManager:
    """Owns the live sampler: subscribes to the telemetry stream, accumulates, exposes state.

    Start/Stop/Clear control the run. Thread-safe: the drain thread feeds the accumulator under
    a lock; `state()` reads under the same lock.
    """

    def __init__(self, backend) -> None:
        self.backend = backend
        self.gate = dict(DEFAULT_GATE)
        self.acc: SamplingAccumulator | None = None
        self._axis_source: str | None = None
        self._active = False
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._queue: deque | None = None
        self._hist: deque = deque(maxlen=400)   # (t_ms, rpm, load) for sensor-delay realignment
        self._last_rate: tuple[float, float] | None = None  # (t_ms, rpm) for transient gate
        self.totals = {"seen": 0, "accepted": 0,
                       "dropped_state": 0, "dropped_lambda": 0,
                       "dropped_transient": 0, "dropped_nodata": 0}
        self.label: str | None = None
        self._snapshots: list[dict] = []       # in-session frozen grids (Lot 5)
        self._snap_counter = 0
        self._baseline: list[list[float | None]] | None = None  # drift baseline (transverse)

    # --- axes ------------------------------------------------------------
    def _resolve_axes(self) -> tuple[list[float], list[float], str]:
        for mid in _AXIS_SOURCE_MAPS:
            m = self.backend.working.get(mid)
            if m and m.get("colAxis") and m.get("rowAxis"):
                return list(m["colAxis"]), list(m["rowAxis"]), mid
        return list(_DEFAULT_COL_AXIS), list(_DEFAULT_ROW_AXIS), "(default)"

    # --- lifecycle -------------------------------------------------------
    def start(self, label: str | None = None) -> dict:
        with self._lock:
            if self._active:
                return self._state_locked()
            col, row, src = self._resolve_axes()
            # keep accumulated data if the axes are unchanged (resume); else start fresh
            if self.acc is None or self.acc.col_axis != col or self.acc.row_axis != row:
                self.acc = SamplingAccumulator(col, row)
                self.totals = {k: 0 for k in self.totals}
            self._axis_source = src
            self.label = label
            self._hist.clear()
            self._last_rate = None
            self._active = True
        self._queue = self.backend.telemetry.subscribe()
        self._thread = threading.Thread(target=self._drain, name="reborn-sampling", daemon=True)
        self._thread.start()
        return self.state()

    def stop(self) -> dict:
        with self._lock:
            self._active = False
        t = self._thread
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=1.5)
        self._thread = None
        if self._queue is not None:
            self.backend.telemetry.unsubscribe(self._queue)
            self._queue = None
        return self.state()

    def clear(self) -> dict:
        with self._lock:
            if self.acc is None:
                col, row, src = self._resolve_axes()
                self.acc = SamplingAccumulator(col, row)
                self._axis_source = src
            else:
                self.acc.clear()
            self.totals = {k: 0 for k in self.totals}
            self._hist.clear()
            self._last_rate = None
        return self.state()

    def configure(self, **kwargs) -> dict:
        with self._lock:
            for k, v in kwargs.items():
                if k in self.gate and v is not None:
                    self.gate[k] = v
        return self.state()

    # --- ingest ----------------------------------------------------------
    def _drain(self) -> None:
        q = self._queue
        while True:
            with self._lock:
                if not self._active:
                    return
            if q is None:
                return
            got = False
            while q:
                got = True
                try:
                    self._ingest(q.popleft())
                except Exception:  # noqa: BLE001 — never kill the drain loop on one bad sample
                    pass
            time.sleep(0.005 if got else 0.02)

    def _ingest(self, sample: dict) -> None:
        with self._lock:
            if not self._active or self.acc is None:
                return
            self._apply(sample)

    def _apply(self, sample: dict) -> None:
        """Gate + accumulate one sample. Caller MUST hold self._lock and ensure self.acc is set.
        Shared by the live drain loop and offline window replay."""
        v = sample.get("v") or {}
        rpm = v.get(RPM_ID)
        load = v.get(LOAD_ID)
        lam = v.get(LAMBDA_ID)
        ts = sample.get("t", 0.0) or 0.0
        state = sample.get("state", "") or ""
        self.totals["seen"] += 1
        if rpm is None or load is None or lam is None:
            self.totals["dropped_nodata"] += 1
            return
        # keep a short history for sensor-delay realignment (rpm/V only)
        self._hist.append((ts, rpm, load))
        # transient gate: rpm slew rate over the last interval
        if self._last_rate is not None:
            dt = (ts - self._last_rate[0]) / 1000.0
            if dt > 0:
                rate = abs(rpm - self._last_rate[1]) / dt
                if rate > self.gate["max_rpm_per_s"]:
                    self._last_rate = (ts, rpm)
                    self.totals["dropped_transient"] += 1
                    return
        self._last_rate = (ts, rpm)
        if state in self.gate["exclude_states"]:
            self.totals["dropped_state"] += 1
            return
        if lam < self.gate["lambda_min"] or lam > self.gate["lambda_max"]:
            self.totals["dropped_lambda"] += 1
            return
        # sensor-delay realignment: bin λ against the rpm/V from `sensor_delay_ms` ago
        b_rpm, b_load = rpm, load
        delay = self.gate["sensor_delay_ms"]
        if delay and delay > 0:
            target = ts - delay
            for ht, hr, hl in reversed(self._hist):
                if ht <= target:
                    b_rpm, b_load = hr, hl
                    break
        self.acc.add(b_rpm, b_load, lam, ts)
        self.totals["accepted"] += 1

    # --- offline replay (Lot 5) -----------------------------------------
    def replay_window(self, window: dict, label: str | None = None) -> dict:
        """Bin a recorded telemetry window (.reblog/.lg2 via logs.open_log, or a live capture)
        through the SAME gating/binner. Resets the grid first. Lets the user tune offline."""
        chans = {c["channel_id"]: c for c in window.get("channels", [])}
        n = int(window.get("sample_count", 0) or 0)
        states = window.get("engine_state", []) or []
        ts = window.get("timestamps_ms", []) or []
        rpm_v = (chans.get(RPM_ID) or {}).get("values", [])
        load_v = (chans.get(LOAD_ID) or {}).get("values", [])
        lam_v = (chans.get(LAMBDA_ID) or {}).get("values", [])
        with self._lock:
            if self._active:
                raise RuntimeError("arrête l'échantillonnage live avant de rejouer un log")
            col, row, src = self._resolve_axes()
            self.acc = SamplingAccumulator(col, row)
            self._axis_source = src
            self.totals = {k: 0 for k in self.totals}
            self._hist.clear()
            self._last_rate = None
            self.label = label or window.get("label")
            for i in range(n):
                self._apply({
                    "v": {RPM_ID: rpm_v[i] if i < len(rpm_v) else None,
                          LOAD_ID: load_v[i] if i < len(load_v) else None,
                          LAMBDA_ID: lam_v[i] if i < len(lam_v) else None},
                    "t": ts[i] if i < len(ts) else i * 50.0,
                    "state": states[i] if i < len(states) else "",
                })
            return self._state_locked()

    # --- snapshots & compare (Lot 5) ------------------------------------
    def snapshot(self, label: str | None = None) -> dict:
        """Freeze the current grid as a named snapshot (kept in-session)."""
        with self._lock:
            if self.acc is None:
                raise RuntimeError("aucune donnée à figer")
            self._snap_counter += 1
            sid = f"s{self._snap_counter}"
            grids = self.acc.grids(self.gate["min_count_display"])
            snap = {
                "id": sid, "label": label or self.label or sid,
                "colAxis": list(self.acc.col_axis), "rowAxis": list(self.acc.row_axis),
                "cells": grids["cells"], "count": grids["count"], "std": grids["std"],
                "coverage_pct": grids["coverage_pct"], "cells_hit": grids["cells_hit"],
                "totals": dict(self.totals),
            }
            self._snapshots.append(snap)
            return {"id": sid, "label": snap["label"], "coverage_pct": snap["coverage_pct"],
                    "cells_hit": snap["cells_hit"]}

    def list_snapshots(self) -> dict:
        with self._lock:
            return {"snapshots": [{"id": s["id"], "label": s["label"],
                                   "coverage_pct": s["coverage_pct"], "cells_hit": s["cells_hit"]}
                                  for s in self._snapshots]}

    def get_snapshot(self, sid: str) -> dict:
        with self._lock:
            for s in self._snapshots:
                if s["id"] == sid:
                    return dict(s)
        raise LookupError(f"snapshot inconnu: {sid}")

    def compare(self, sid_a: str, sid_b: str) -> dict:
        """Cell-by-cell λ diff (a − b) where both snapshots have data. Positive = a leaner."""
        a = self.get_snapshot(sid_a)
        b = self.get_snapshot(sid_b)
        rows = len(a["cells"])
        cols = len(a["cells"][0]) if rows else 0
        diff: list[list[float | None]] = []
        n_changed = 0
        for r in range(rows):
            drow: list[float | None] = []
            for c in range(cols):
                va = a["cells"][r][c]
                vb = b["cells"][r][c] if r < len(b["cells"]) and c < len(b["cells"][r]) else None
                if va is None or vb is None:
                    drow.append(None)
                else:
                    d = round(va - vb, 3)
                    drow.append(d)
                    if abs(d) >= 0.005:
                        n_changed += 1
            diff.append(drow)
        return {"a": {"id": a["id"], "label": a["label"]}, "b": {"id": b["id"], "label": b["label"]},
                "colAxis": a["colAxis"], "rowAxis": a["rowAxis"], "diff": diff, "changed": n_changed}

    # --- anomaly / drift baseline (transverse) --------------------------
    def set_baseline(self) -> dict:
        """Snapshot the current mean grid as the drift baseline (anomaly detection)."""
        with self._lock:
            if self.acc is None:
                raise RuntimeError("aucune donnée pour la baseline")
            self._baseline = self.acc.grids(self.gate["min_count_display"])["cells"]
            return {"baseline_set": True}

    def clear_baseline(self) -> dict:
        with self._lock:
            self._baseline = None
            return {"baseline_set": False}

    def _drift_locked(self) -> dict | None:
        """Cells whose current λ deviates from the baseline by more than `drift_threshold`."""
        if self._baseline is None or self.acc is None:
            return None
        grids = self.acc.grids(self.gate["min_count_display"])
        cur = grids["cells"]
        thr = self.gate["drift_threshold"]
        cells: list[dict] = []
        for r in range(len(cur)):
            for c in range(len(cur[r])):
                a = cur[r][c]
                b = self._baseline[r][c] if r < len(self._baseline) and c < len(self._baseline[r]) else None
                if a is not None and b is not None and abs(a - b) > thr:
                    cells.append({"row": r, "col": c, "now": a, "baseline": b,
                                  "delta": round(a - b, 3)})
        return {"threshold": thr, "cells": cells, "count": len(cells)}

    # --- state -----------------------------------------------------------
    def state(self) -> dict:
        with self._lock:
            return self._state_locked()

    def _state_locked(self) -> dict:
        if self.acc is None:
            col, row, src = self._resolve_axes()
            self._axis_source = src
            grids = {"cells": [], "std": [], "min": [], "max": [], "count": [],
                     "last_ts": [], "cells_hit": 0, "cells_total": len(col) * len(row),
                     "coverage_pct": 0.0}
        else:
            col, row = self.acc.col_axis, self.acc.row_axis
            grids = self.acc.grids(self.gate["min_count_display"])
        return {
            "active": self._active,
            "label": self.label,
            "axis_source": self._axis_source,
            "colAxis": col,            # regime (rpm)
            "rowAxis": row,            # airflow tension (V)
            "rowUnit": "V",
            "valueUnit": "λ",
            "rows": len(row),
            "cols": len(col),
            "gate": dict(self.gate),
            "totals": dict(self.totals),
            "channels": {"lambda": LAMBDA_ID, "rpm": RPM_ID, "load": LOAD_ID},
            "snapshots": [{"id": s["id"], "label": s["label"]} for s in self._snapshots],
            "drift": self._drift_locked(),
            **grids,
        }
