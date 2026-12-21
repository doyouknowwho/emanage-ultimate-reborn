# pyright: reportMissingImports=false

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.ai_telemetry import (  # noqa: E402
    AFR_CALIBRATION_PRESETS,
    DEFAULT_AFR_CALIBRATION,
    FUEL_STOICH,
    ChannelSpec,
    build_snapshot,
    channel_specs_from_live_catalog,
)


def _spec(record_index, channel_id, label, unit, scale, offset=0.0):
    return ChannelSpec(record_index, channel_id, label, unit, scale, offset, "confirmed")


class AfrCalibrationTests(unittest.TestCase):
    def test_emu_lambda_x10_spans_bosch_range(self):
        cal = AFR_CALIBRATION_PRESETS["emu_lambda_x10"]
        self.assertAlmostEqual(cal.volts_to_lambda(0.0), 0.68)
        self.assertAlmostEqual(cal.volts_to_lambda(5.0), 1.36)
        self.assertAlmostEqual(cal.volts_to_lambda(2.5), 1.02)

    def test_volts_clamped_outside_range(self):
        cal = DEFAULT_AFR_CALIBRATION
        self.assertAlmostEqual(cal.volts_to_lambda(-1.0), cal.lambda_min)
        self.assertAlmostEqual(cal.volts_to_lambda(9.0), cal.lambda_max)

    def test_innovate_preset_converted_to_lambda(self):
        cal = AFR_CALIBRATION_PRESETS["innovate"]
        self.assertAlmostEqual(cal.lambda_min, 7.35 / 14.7, places=4)
        self.assertAlmostEqual(cal.lambda_max, 22.39 / 14.7, places=4)


class SnapshotTests(unittest.TestCase):
    def _specs(self):
        # record_index aligns with the position used in sample rows below.
        return [
            _spec(0, 1101, "Engine Speed", "rpm", 1.0),
            _spec(1, 1103, "Throttle Position", "%", 0.1),
            _spec(2, 1141, "A/F Meter", "V", 0.001),
            _spec(3, 1137, "Water Intake Temp", "C", 1.0),
        ]

    def test_lambda_and_e85_afr(self):
        specs = self._specs()
        # Two samples: idle (1.0 V, light throttle) and WOT (4.0 V, full throttle).
        # 1.0 V -> lambda 0.816; 4.0 V -> lambda 1.224 under emu_lambda_x10.
        samples = [
            [3000, 100, 1000, 85],   # throttle 10%, 1.0 V
            [6500, 950, 4000, 92],   # throttle 95% (WOT), 4.0 V
        ]
        snap = build_snapshot(specs, samples, source={"mode": "test"}, cycle_ms=20.0, fuel="e85")
        afr = snap.afr
        self.assertTrue(afr["signal_detected"])
        self.assertEqual(afr["fuel"], "e85")
        self.assertAlmostEqual(afr["stoich"], FUEL_STOICH["e85"])
        # leanest lambda is the 4.0 V sample.
        self.assertAlmostEqual(afr["leanest_lambda"], 1.224, places=3)
        self.assertAlmostEqual(afr["richest_lambda"], 0.816, places=3)
        # E85 AFR = lambda * 9.765.
        self.assertAlmostEqual(afr["leanest_afr"], 1.224 * FUEL_STOICH["e85"], places=2)
        # WOT window only contains the 95% throttle sample.
        self.assertEqual(afr["wot_samples"], 1)
        self.assertAlmostEqual(afr["wot_mean_lambda"], 1.224, places=3)
        # lean-under-load flag (lambda 1.224 >= 0.90) must trip.
        self.assertTrue(snap.flags["lambda_lean_under_load"])

    def test_key_metrics_scaled(self):
        specs = self._specs()
        samples = [[3000, 500, 0, 90], [4000, 600, 0, 110]]
        snap = build_snapshot(specs, samples, source={"mode": "test"}, fuel="e85")
        self.assertEqual(snap.key_metrics["rpm"]["max"], 4000)
        self.assertAlmostEqual(snap.key_metrics["throttle_pct"]["max"], 60.0)
        # coolant max 110 C trips the FE3 thermal flag.
        self.assertTrue(snap.flags["coolant_over_105c"])

    def test_flat_zero_afr_reports_no_signal(self):
        specs = self._specs()
        samples = [[3000, 100, 0, 85], [3200, 120, 0, 86]]
        snap = build_snapshot(specs, samples, source={"mode": "test"}, fuel="e85")
        self.assertTrue(snap.afr["present"])
        self.assertFalse(snap.afr["signal_detected"])
        self.assertFalse(snap.flags["afr_signal_present"])

    def test_specs_from_live_catalog(self):
        catalog = {
            "live_channels": [
                {
                    "record_index": 0,
                    "channel_id": 1101,
                    "label": "Engine Speed",
                    "display_unit": "rpm",
                    "scale_factor": 1.0,
                    "offset": 0.0,
                    "scale_status": "confirmed",
                }
            ]
        }
        specs = channel_specs_from_live_catalog(catalog)
        self.assertEqual(len(specs), 1)
        self.assertEqual(specs[0].channel_id, 1101)


if __name__ == "__main__":
    unittest.main()
