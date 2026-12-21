r"""Tests for the live A/F (λ) sampler — Lot 1 of plan_data_sampling_autotune.

Pure/offline: exercises the accumulator math and the manager's gating/realignment via
_ingest(), plus the full start/stop lifecycle over a fake telemetry stream. No hardware,
no real backend file.

Run from the workspace root:
    & .\.venv\Scripts\python.exe -m unittest discover -s reborn_app/tests -t reborn_app
"""
from __future__ import annotations

import time
import unittest
from collections import deque

from backend.sampling import (
    DEFAULT_GATE,
    LAMBDA_ID,
    LOAD_ID,
    RPM_ID,
    SamplingAccumulator,
    SamplingManager,
    _DEFAULT_COL_AXIS,
    _DEFAULT_ROW_AXIS,
    _nearest,
)


def sample(rpm, load, lam, t=0.0, state="cruise"):
    return {"v": {RPM_ID: rpm, LOAD_ID: load, LAMBDA_ID: lam}, "t": t, "state": state}


class FakeTelemetry:
    """Minimal subscribe/unsubscribe + a deque the test can push into."""

    def __init__(self) -> None:
        self.q: deque = deque(maxlen=600)
        self.subscribed = False

    def subscribe(self):
        self.subscribed = True
        return self.q

    def unsubscribe(self, q):
        self.subscribed = False


class FakeBackend:
    def __init__(self, working=None):
        self.working = working or {}
        self.telemetry = FakeTelemetry()


class AccumulatorTest(unittest.TestCase):
    def setUp(self):
        self.acc = SamplingAccumulator(_DEFAULT_COL_AXIS, _DEFAULT_ROW_AXIS)

    def test_dimensions(self):
        self.assertEqual(self.acc.rows, 16)
        self.assertEqual(self.acc.cols, 16)

    def test_nearest_binning(self):
        # rpm 805 -> nearest col is the 800 breakpoint (index 1); V 3.01 -> 3.0 (index 5)
        r, c = self.acc.add(805, 3.01, 0.95, 1.0)
        self.assertEqual(c, _nearest(_DEFAULT_COL_AXIS, 805))
        self.assertEqual(r, _nearest(_DEFAULT_ROW_AXIS, 3.01))

    def test_running_mean_and_count(self):
        for lam in (0.90, 1.00, 1.10):
            self.acc.add(800, 3.0, lam, 1.0)
        r, c = _nearest(_DEFAULT_ROW_AXIS, 3.0), _nearest(_DEFAULT_COL_AXIS, 800)
        self.assertEqual(self.acc.count[r][c], 3)
        self.assertAlmostEqual(self.acc.mean[r][c], 1.00, places=6)
        self.assertAlmostEqual(self.acc.vmin[r][c], 0.90, places=6)
        self.assertAlmostEqual(self.acc.vmax[r][c], 1.10, places=6)

    def test_std_welford(self):
        for lam in (0.90, 1.00, 1.10):
            self.acc.add(800, 3.0, lam, 1.0)
        r, c = _nearest(_DEFAULT_ROW_AXIS, 3.0), _nearest(_DEFAULT_COL_AXIS, 800)
        # population std of {0.9,1.0,1.1} = sqrt(0.02/3) ≈ 0.08165
        self.assertAlmostEqual(self.acc.std(r, c), 0.081649, places=4)
        # a single sample -> std 0, no samples -> None
        self.assertEqual(self.acc.std(0, 0), None)

    def test_grids_blank_below_min_count(self):
        self.acc.add(800, 3.0, 0.95, 1.0)
        g = self.acc.grids(min_count=2)
        self.assertEqual(g["cells_hit"], 0)            # 1 sample < min 2 -> blanked
        g2 = self.acc.grids(min_count=1)
        self.assertEqual(g2["cells_hit"], 1)
        self.assertEqual(g2["coverage_pct"], round(100 / 256, 1))

    def test_clear(self):
        self.acc.add(800, 3.0, 0.95, 1.0)
        self.acc.clear()
        self.assertEqual(self.acc.grids(1)["cells_hit"], 0)


class GatingTest(unittest.TestCase):
    def setUp(self):
        self.mgr = SamplingManager(FakeBackend())
        self.mgr.acc = SamplingAccumulator(_DEFAULT_COL_AXIS, _DEFAULT_ROW_AXIS)
        self.mgr._active = True

    def test_accepts_clean_cruise_sample(self):
        self.mgr._ingest(sample(3200, 3.5, 0.92, t=0.0, state="cruise"))
        self.assertEqual(self.mgr.totals["accepted"], 1)

    def test_drops_decel_and_fuel_cut(self):
        self.mgr._ingest(sample(2000, 3.0, 1.0, t=0.0, state="decel"))
        self.mgr._ingest(sample(2000, 3.0, 1.5, t=200.0, state="fuel_cut"))
        self.assertEqual(self.mgr.totals["accepted"], 0)
        self.assertEqual(self.mgr.totals["dropped_state"], 2)

    def test_drops_railed_lambda(self):
        self.mgr._ingest(sample(3000, 3.0, 0.60, t=0.0))       # < lambda_min
        self.mgr._ingest(sample(3000, 3.0, 1.50, t=200.0))     # > lambda_max
        self.assertEqual(self.mgr.totals["accepted"], 0)
        self.assertEqual(self.mgr.totals["dropped_lambda"], 2)

    def test_drops_missing_channel(self):
        bad = {"v": {RPM_ID: 3000, LOAD_ID: 3.0}, "t": 0.0, "state": "cruise"}  # no λ
        self.mgr._ingest(bad)
        self.assertEqual(self.mgr.totals["dropped_nodata"], 1)

    def test_drops_hard_transient(self):
        # 0 -> 3000 rpm in 100 ms = 30000 rpm/s, well over max_rpm_per_s
        self.mgr._ingest(sample(800, 3.0, 0.95, t=0.0))        # accepted, seeds rate
        self.mgr._ingest(sample(3000, 3.0, 0.95, t=100.0))     # transient -> dropped
        self.assertEqual(self.mgr.totals["accepted"], 1)
        self.assertEqual(self.mgr.totals["dropped_transient"], 1)

    def test_sensor_delay_realignment(self):
        self.mgr.configure(sensor_delay_ms=200, max_rpm_per_s=1e9)  # disable transient gate
        # λ measured "now" reflects the mixture from 200 ms ago (when rpm was 2000)
        self.mgr._ingest(sample(2000, 3.0, 0.95, t=0.0))
        self.mgr._ingest(sample(2000, 3.0, 0.95, t=200.0))
        self.mgr._ingest(sample(4000, 3.0, 0.88, t=200.0001))  # binned at rpm≈2000, not 4000
        col2000 = _nearest(_DEFAULT_COL_AXIS, 2000)
        col4000 = _nearest(_DEFAULT_COL_AXIS, 4000)
        r = _nearest(_DEFAULT_ROW_AXIS, 3.0)
        self.assertGreaterEqual(self.mgr.acc.count[r][col2000], 1)
        # the 0.88 sample should NOT have landed in the 4000 column
        self.assertEqual(self.mgr.acc.count[r][col4000], 0)


class AxisResolutionTest(unittest.TestCase):
    def test_falls_back_to_default_axes(self):
        mgr = SamplingManager(FakeBackend(working={}))
        col, row, src = mgr._resolve_axes()
        self.assertEqual(col, _DEFAULT_COL_AXIS)
        self.assertEqual(src, "(default)")

    def test_uses_loaded_map_axes(self):
        col = list(range(500, 8500, 500))[:16]
        row = [x / 10 for x in range(20, 52, 2)]
        working = {"data_sampling": {"colAxis": col, "rowAxis": row}}
        mgr = SamplingManager(FakeBackend(working=working))
        rc, rr, src = mgr._resolve_axes()
        self.assertEqual(rc, col)
        self.assertEqual(rr, row)
        self.assertEqual(src, "data_sampling")


class LifecycleTest(unittest.TestCase):
    def test_start_drain_stop(self):
        be = FakeBackend()
        mgr = SamplingManager(be)
        st = mgr.start("test")
        self.assertTrue(st["active"])
        self.assertTrue(be.telemetry.subscribed)
        # push a handful of clean samples through the real subscription deque
        for i in range(10):
            be.telemetry.q.append(sample(3200, 3.5, 0.92, t=i * 50.0))
        # let the drain thread consume them
        deadline = time.monotonic() + 2.0
        while mgr.totals["accepted"] < 10 and time.monotonic() < deadline:
            time.sleep(0.01)
        final = mgr.stop()
        self.assertFalse(final["active"])
        self.assertFalse(be.telemetry.subscribed)
        self.assertEqual(final["totals"]["accepted"], 10)
        self.assertGreaterEqual(final["cells_hit"], 1)

    def test_default_gate_unmodified_global(self):
        # configure() must not mutate the shared module default
        mgr = SamplingManager(FakeBackend())
        mgr.configure(lambda_min=0.5)
        self.assertEqual(DEFAULT_GATE["lambda_min"], 0.70)


def _window(rpm, load, lam, n=40, state="cruise"):
    return {
        "sample_count": n,
        "engine_state": [state] * n,
        "timestamps_ms": [i * 50.0 for i in range(n)],
        "channels": [
            {"channel_id": RPM_ID, "values": [rpm] * n},
            {"channel_id": LOAD_ID, "values": [load] * n},
            {"channel_id": LAMBDA_ID, "values": [lam] * n},
        ],
    }


class ReplayTest(unittest.TestCase):
    def test_replay_window_bins_offline(self):
        mgr = SamplingManager(FakeBackend())
        rpm, v = _DEFAULT_COL_AXIS[4], _DEFAULT_ROW_AXIS[7]
        st = mgr.replay_window(_window(rpm, v, 0.91), "log")
        self.assertEqual(st["totals"]["accepted"], 40)
        self.assertEqual(st["cells_hit"], 1)
        r, c = _nearest(_DEFAULT_ROW_AXIS, v), _nearest(_DEFAULT_COL_AXIS, rpm)
        self.assertAlmostEqual(st["cells"][r][c], 0.91, places=3)

    def test_replay_refused_while_live(self):
        mgr = SamplingManager(FakeBackend())
        mgr._active = True
        with self.assertRaises(RuntimeError):
            mgr.replay_window(_window(2000, 3.0, 0.9))

    def test_axis_preference_prefers_ij_adj_p(self):
        col_ij = list(range(400, 400 + 16 * 100, 100))
        col_ds = list(range(500, 500 + 16 * 100, 100))
        row = [x / 10 for x in range(20, 52, 2)]
        working = {
            "ij_adj_p": {"colAxis": col_ij, "rowAxis": row},
            "data_sampling": {"colAxis": col_ds, "rowAxis": row},
        }
        mgr = SamplingManager(FakeBackend(working=working))
        _, _, src = mgr._resolve_axes()
        self.assertEqual(src, "ij_adj_p")


class SnapshotDriftTest(unittest.TestCase):
    def setUp(self):
        self.mgr = SamplingManager(FakeBackend())
        self.rpm, self.v = _DEFAULT_COL_AXIS[6], _DEFAULT_ROW_AXIS[8]
        self.r = _nearest(_DEFAULT_ROW_AXIS, self.v)
        self.c = _nearest(_DEFAULT_COL_AXIS, self.rpm)

    def test_snapshot_and_compare(self):
        self.mgr.replay_window(_window(self.rpm, self.v, 0.90), "A")
        a = self.mgr.snapshot("A")
        self.mgr.clear()
        self.mgr.replay_window(_window(self.rpm, self.v, 1.00), "B")
        b = self.mgr.snapshot("B")
        cmp = self.mgr.compare(a["id"], b["id"])
        self.assertEqual(cmp["changed"], 1)
        self.assertAlmostEqual(cmp["diff"][self.r][self.c], -0.10, places=3)

    def test_baseline_drift(self):
        self.mgr.replay_window(_window(self.rpm, self.v, 0.90))
        self.mgr.set_baseline()
        self.mgr.clear()
        self.mgr.replay_window(_window(self.rpm, self.v, 1.05))  # +0.15 vs baseline > 0.05
        st = self.mgr.state()
        self.assertIsNotNone(st["drift"])
        self.assertEqual(st["drift"]["count"], 1)
        self.assertEqual(st["drift"]["cells"][0]["row"], self.r)


if __name__ == "__main__":
    unittest.main()
