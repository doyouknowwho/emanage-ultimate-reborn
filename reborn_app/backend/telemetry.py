"""Telemetry simulator + capture buffer for the logger (L3) and the MCP capture-of-pass model.

No hardware is attached in this build, so a SimEngine produces a coherent driving cycle
(idle -> accel -> cruise -> decel -> fuel-cut) for the Mazda 626 NA E85 channel set, with the
vehicle's real sensor reality encoded: NO TPS / pressure / knock / temp -> those channels are
marked phantom/not_connected so the AI never trusts them (per the MCP contract). A background
thread feeds a rolling ring buffer (powers live view + get_window) and, while capturing, a
full-pass list (capture_start/capture_stop). Channels carry physical value + raw + scale +
validity so an AI can audit scaling.
"""
from __future__ import annotations

import math
import random
import threading
import time
from collections import deque

# (channel_id, label, unit, scale_status, validity)
CATALOG = [
    (1101, "Régime moteur", "tr/min", "confirmed", "ok"),
    (1104, "Entrée débit d'air", "V", "correlation-partial", "ok"),
    (1141, "Sonde A/F (λ)", "lambda", "ground-truth", "ok"),
    (1110, "Rapport cyclique inj.", "%", "confirmed", "ok"),
    (1111, "Durée d'injection", "ms", "confirmed", "ok"),
    (1113, "Correction injection", "%", "confirmed", "ok"),
    (1123, "Avance allumage", "deg", "ground-truth", "ok"),
    (1102, "Correction débit d'air", "%", "raw", "ok"),
    (1103, "Position papillon", "%", "raw", "phantom_no_sensor"),  # no TPS on this car
    (1131, "Pression", "PSI", "raw", "phantom_no_sensor"),         # no MAP sensor (~28 float)
    (1149, "Temp. eau", "C", "confirmed", "not_connected"),        # no temp sensor
    (1150, "Niveau cliquetis", "", "raw", "not_connected"),        # no knock sensor
]
_RAW_SCALE = {1101: 1.0, 1104: 0.01, 1141: 0.01, 1110: 0.1, 1111: 0.1,
              1113: 0.1, 1123: 0.1, 1102: 0.1, 1103: 0.1, 1131: 0.1, 1149: 1.0, 1150: 1.0}

# --- derived fuel-consumption estimate --------------------------------------
# Injectors: 4 x genuine-Denso-550 clones (RX-7 13B-T 195500-2020 donor, confirmed by deep
# research), 550 cc/min @ 3 bar, high-Z. PREFERRED model = injector OUTPUT pulse width minus
# dead-time (much better at idle than raw duty): per sequential injection (one per 720 deg),
# effective open time = output_ms - deadtime; L/h = N * (rpm/2) * eff_ms * cc_per_min * 1e-6.
# Dead-time 0.70 ms is the Denso-550 published curve interpolated to ~13.5V (10V=1.24..15V=0.55);
# no battery-voltage channel is logged so it's a constant. Caveat: below ~2 ms pulse the injector
# is non-linear, so idle figures stay estimates (a 0.1 ms dead-time error ~= 11% fuel error).
# Falls back to a duty-cycle estimate if pulse width / rpm aren't available (e.g. sim).
CONSUMPTION_ID = 1190
_INJECTOR_CC_PER_MIN = 550.0
_INJECTOR_COUNT = 4
_INJECTOR_DEADTIME_MS = 0.70    # Denso 550 proxy @ ~13.5V (research-derived)
_RPM_ID = 1101
_OUTPUT_DURATION_ID = 1111      # box: I/J Output Duration (ms) — preferred
_OUTPUT_DUTY_ID = 1112          # box: I/J Output Duty cycle (%) — fallback
_FALLBACK_DUTY_ID = 1110        # sim / older catalogs: generic I/J duty (%)
CONSUMPTION_CHANNEL = {
    "channel_id": CONSUMPTION_ID, "label": "Consommation", "unit": "L/h",
    "scale": 1.0, "scale_status": "derived", "validity": "ok",
}


def _consumption_lph_pw(rpm: float, dur_ms: float) -> float:
    """Dead-time-corrected, pulse-width based L/h (sequential: one injection per injector / 720 deg)."""
    eff_ms = max(0.0, dur_ms - _INJECTOR_DEADTIME_MS)
    return round(_INJECTOR_COUNT * (rpm / 2.0) * eff_ms * _INJECTOR_CC_PER_MIN * 1e-6, 3)


def _consumption_lph(duty_pct: float) -> float:
    """Fallback: simple duty-cycle based L/h (no dead-time; over-estimates at idle)."""
    return round(_INJECTOR_COUNT * _INJECTOR_CC_PER_MIN * (duty_pct / 100.0) * 0.06, 3)


class SimEngine:
    """A small driving-cycle state machine producing one sample per tick."""

    PHASES = [("idle", 60), ("accel", 80), ("cruise", 120), ("decel", 40), ("fuel_cut", 20)]

    def __init__(self) -> None:
        self._i = 0
        self._phase_idx = 0
        self._phase_t = 0
        self.rpm = 850.0

    def _advance_phase(self) -> str:
        name, dur = self.PHASES[self._phase_idx]
        self._phase_t += 1
        if self._phase_t >= dur:
            self._phase_t = 0
            self._phase_idx = (self._phase_idx + 1) % len(self.PHASES)
        return name

    def tick(self) -> dict:
        self._i += 1
        state = self._advance_phase()
        # rpm target by phase
        target = {"idle": 850, "accel": 5200, "cruise": 3200, "decel": 1500, "fuel_cut": 1200}[state]
        self.rpm += (target - self.rpm) * 0.08 + random.uniform(-25, 25)
        self.rpm = max(600, min(7200, self.rpm))
        load = max(0.0, min(1.0, (self.rpm - 800) / 5000))
        airflow_v = round(1.2 + load * 3.0 + random.uniform(-0.05, 0.05), 3)
        # A/F lambda: target ~1.0 cruise, ~0.88 high load; fuel-cut rails lean
        if state == "fuel_cut":
            lam = 1.50
        else:
            tgt = 1.0 - 0.12 * load
            lam = round(tgt + random.uniform(-0.04, 0.04), 3)
        duty = round(load * 70 + 5 + random.uniform(-1, 1), 1)
        dur = round(load * 9 + 1.5, 2)
        ij_adj = round(5 + 4 * math.sin(self._i / 30), 1)
        ign = round(15 + load * 18 + random.uniform(-1, 1), 1)
        values = {
            1101: round(self.rpm, 0), 1104: airflow_v, 1141: lam, 1110: duty,
            1111: dur, 1113: ij_adj, 1123: ign, 1102: round(ij_adj, 1),
            1103: 0.0, 1131: round(28 + random.uniform(-0.3, 0.3), 1), 1149: 0.0, 1150: 0.0,
        }
        raw = {cid: int(round(v / _RAW_SCALE[cid])) for cid, v in values.items()}
        return {"t": 0.0, "state": state, "v": values, "raw": raw}


class CaptureManager:
    def __init__(self, cycle_ms: int = 50, ring_seconds: int = 30) -> None:
        self.cycle_ms = cycle_ms
        self.sim = SimEngine()
        self.ring: deque = deque(maxlen=int(ring_seconds * 1000 / cycle_ms))
        self._subs: list = []
        self._cap: list | None = None
        self._cap_label: str | None = None
        self._live = False
        self._t0 = time.monotonic()
        self._lock = threading.Lock()
        self.last_window: dict | None = None
        self._hw_active = False                  # True = real box feeds the ring (sim paused)
        self._hw_catalog: list | None = None      # box channel catalog when connected
        # offline log REPLAY player: when armed it becomes the live source (sim paused), so the
        # marker AND the sampler consume replayed samples exactly like live. Driven by the Logger.
        self._replay_samples: list | None = None
        self._replay_idx = 0
        self._replay_playing = False
        self._replay_cycle = 0.05
        # The simulator is OFF by default: a tuning tool must never show fabricated engine data as
        # if it were real. It only runs when explicitly toggled on (Logger "Démo"). With no box and
        # no demo, the live stream is intentionally silent (the UI shows "no live source").
        self.demo = False

    # --- telemetry source (sim vs real box) ------------------------------
    def set_hardware(self, catalog: list) -> None:
        """Switch the live source to the real box; `catalog` = list of channel dicts."""
        with self._lock:
            self._hw_catalog = list(catalog)
            self._hw_active = True
            self.ring.clear()

    def clear_hardware(self) -> None:
        with self._lock:
            self._hw_active = False
            self._hw_catalog = None
            self.ring.clear()

    def _augment(self, sample: dict) -> None:
        """Add derived channels in place (fuel consumption L/h). Prefer the dead-time-corrected
        pulse-width model (rpm + output duration); fall back to a duty-cycle estimate."""
        v = sample.get("v")
        if not isinstance(v, dict):
            return
        rpm = v.get(_RPM_ID)
        dur = v.get(_OUTPUT_DURATION_ID)
        if rpm is not None and dur is not None:
            lph = _consumption_lph_pw(rpm, dur)
        else:
            duty = v.get(_OUTPUT_DUTY_ID)
            if duty is None:
                duty = v.get(_FALLBACK_DUTY_ID)
            lph = _consumption_lph(duty) if duty is not None else None
        if lph is not None:
            v[CONSUMPTION_ID] = lph
            sample.setdefault("raw", {})[CONSUMPTION_ID] = int(round(lph * 100))

    def push_external(self, sample: dict) -> None:
        """Feed one externally-produced sample (from the box) into the ring/capture/subs."""
        sample.setdefault("t", round((time.monotonic() - self._t0) * 1000, 1))
        sample.setdefault("state", "")
        self._augment(sample)
        with self._lock:
            if not self._hw_active:
                return
            self.ring.append(sample)
            if self._cap is not None:
                self._cap.append(sample)
            subs = list(self._subs)
        for q in subs:
            try:
                q.append(sample)
            except Exception:
                pass

    def _active_catalog(self) -> list:
        """Unified channel list (dicts) for the current source, plus derived channels."""
        if self._hw_catalog is not None:
            base = list(self._hw_catalog)
        else:
            base = [{"channel_id": cid, "label": lbl, "unit": unit, "scale": _RAW_SCALE[cid],
                     "scale_status": ss, "validity": val} for cid, lbl, unit, ss, val in CATALOG]
        return base + [dict(CONSUMPTION_CHANNEL)]

    # --- live loop -------------------------------------------------------
    def start_live(self) -> None:
        if self._live:
            return
        self._live = True
        threading.Thread(target=self._loop, name="reborn-telemetry", daemon=True).start()

    def _emit(self, sample: dict) -> None:
        """Augment + fan a sample out to the ring, the active capture and all subscribers."""
        self._augment(sample)
        with self._lock:
            self.ring.append(sample)
            if self._cap is not None:
                self._cap.append(sample)
            subs = list(self._subs)
        for q in subs:
            try:
                q.append(sample)
            except Exception:
                pass

    def _loop(self) -> None:
        while self._live:
            if self._hw_active:        # real box feeds the ring via push_external()
                time.sleep(self.cycle_ms / 1000)
                continue
            if self._replay_samples is not None:   # offline replay is the source (sim paused)
                s = None
                with self._lock:
                    if self._replay_playing and self._replay_idx < len(self._replay_samples):
                        s = dict(self._replay_samples[self._replay_idx])
                        self._replay_idx += 1
                        if self._replay_idx >= len(self._replay_samples):
                            self._replay_playing = False   # reached the end -> stop
                if s is not None:
                    self._emit(s)
                time.sleep(self._replay_cycle)
                continue
            if not self.demo:                      # no box, no replay, demo off -> emit nothing
                time.sleep(self.cycle_ms / 1000)
                continue
            s = self.sim.tick()
            s["t"] = round((time.monotonic() - self._t0) * 1000, 1)
            self._emit(s)
            time.sleep(self.cycle_ms / 1000)

    def set_demo(self, on: bool) -> dict:
        """Turn the simulator on/off (explicit demo mode). Clears the ring when turning it off so
        no stale fabricated samples linger."""
        with self._lock:
            self.demo = bool(on)
            if not self.demo:
                self.ring.clear()
        return {"demo": self.demo}

    # --- offline replay player (drives the stream from a recorded log) ----
    def replay_load(self, window: dict) -> dict:
        """Arm the replay player with a decoded log window; pauses the sim. Not playing yet."""
        chans = {c["channel_id"]: c for c in window.get("channels", [])}
        n = int(window.get("sample_count", 0) or 0)
        states = window.get("engine_state", []) or []
        ts = window.get("timestamps_ms", []) or []
        ids = list(chans.keys())
        samples = []
        for i in range(n):
            v = {cid: (chans[cid].get("values", [None] * n)[i] if i < len(chans[cid].get("values", [])) else None)
                 for cid in ids}
            raw = {cid: chans[cid]["raw"][i] for cid in ids
                   if isinstance(chans[cid].get("raw"), list) and i < len(chans[cid]["raw"])}
            samples.append({"v": v, "raw": raw,
                            "state": states[i] if i < len(states) else "",
                            "t": ts[i] if i < len(ts) else i * 50.0})
        with self._lock:
            self._replay_samples = samples
            self._replay_idx = 0
            self._replay_playing = False
            self._replay_cycle = 1.0 / (window.get("sample_rate_hz") or 20)
            self.ring.clear()
        return self.replay_state()

    def replay_play(self) -> dict:
        with self._lock:
            if self._replay_samples is None:
                raise LookupError("aucun log chargé pour la lecture")
            if self._replay_idx >= len(self._replay_samples):
                self._replay_idx = 0           # restart from the top if at the end
            self._replay_playing = True
        return self.replay_state()

    def replay_pause(self) -> dict:
        with self._lock:
            self._replay_playing = False
        return self.replay_state()

    def replay_seek(self, idx: int) -> dict:
        s = None
        with self._lock:
            if self._replay_samples is not None:
                self._replay_idx = max(0, min(len(self._replay_samples) - 1, int(idx)))
                s = dict(self._replay_samples[self._replay_idx])
        if s is not None:
            self._emit(s)                      # push the sought sample so the marker follows scrub
        return self.replay_state()

    def replay_clear(self) -> dict:
        with self._lock:
            self._replay_samples = None
            self._replay_playing = False
            self.ring.clear()
        return {"active": False, "playing": False, "idx": 0, "count": 0, "rate_hz": 0}

    def replay_state(self) -> dict:
        with self._lock:
            n = len(self._replay_samples) if self._replay_samples is not None else 0
            return {"active": self._replay_samples is not None, "playing": self._replay_playing,
                    "idx": self._replay_idx, "count": n,
                    "rate_hz": round(1.0 / self._replay_cycle, 1) if self._replay_cycle else 0}

    def subscribe(self) -> deque:
        q: deque = deque(maxlen=600)
        with self._lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q) -> None:
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    # --- capture / window ------------------------------------------------
    def capture_start(self, label: str | None = None) -> dict:
        with self._lock:
            self._cap = []
            self._cap_label = label
        return {"capturing": True, "label": label}

    def capture_stop(self) -> dict:
        with self._lock:
            samples = self._cap or []
            label = self._cap_label
            self._cap = None
            self._cap_label = None
        return self._window(samples, label)

    def capture_state(self) -> dict:
        """Whether a capture is in progress (e.g. started by the AI over MCP) + its size."""
        with self._lock:
            return {"capturing": self._cap is not None, "label": self._cap_label,
                    "count": len(self._cap) if self._cap is not None else 0}

    def get_window(self, seconds: float) -> dict:
        n = int(seconds * 1000 / self.cycle_ms)
        with self._lock:
            samples = list(self.ring)[-n:]
        return self._window(samples, f"last {seconds}s")

    def latest(self) -> dict | None:
        with self._lock:
            return self.ring[-1] if self.ring else None

    def _window(self, samples: list, label: str | None) -> dict:
        win = self._build_window(samples, label)
        self.last_window = win
        return win

    def _build_window(self, samples: list, label: str | None) -> dict:
        chans = []
        for c in self._active_catalog():
            cid = c["channel_id"]
            vals = [s["v"].get(cid) for s in samples]
            valid = [x for x in vals if x is not None]
            summary = None
            if valid:
                summary = {
                    "min": round(min(valid), 3), "max": round(max(valid), 3),
                    "mean": round(sum(valid) / len(valid), 3), "last": valid[-1], "n": len(valid),
                }
            chans.append({
                "channel_id": cid, "label": c["label"], "unit": c["unit"],
                "scale": c.get("scale", 1.0), "offset": c.get("_offset", 0.0),
                "scale_status": c.get("scale_status", "raw"),
                "validity": c.get("validity", "ok"),
                "summary": summary,  # compact per-channel stats (read without parsing all samples)
                # value = raw * scale + offset (so the AI can reconcile raw <-> physical value)
                "values": vals,
                "raw": [s.get("raw", {}).get(cid) for s in samples],
            })
        state_counts: dict[str, int] = {}
        for s in samples:
            k = s.get("state", "") or "unknown"
            state_counts[k] = state_counts.get(k, 0) + 1
        return {
            "label": label,
            "sample_rate_hz": round(1000 / self.cycle_ms, 1),
            "sample_count": len(samples),
            "engine_state_counts": state_counts,  # histogram for quick filtering decisions
            "timestamps_ms": [s["t"] for s in samples],
            "engine_state": [s.get("state", "") for s in samples],
            "channels": chans,
        }

    def catalog(self) -> list[dict]:
        return [{"channel_id": c["channel_id"], "label": c["label"], "unit": c["unit"],
                 "scale_status": c.get("scale_status", "raw"), "validity": c.get("validity", "ok")}
                for c in self._active_catalog()]
