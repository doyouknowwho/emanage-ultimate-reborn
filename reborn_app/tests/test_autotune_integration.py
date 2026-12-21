r"""Integration tests for the auto-tune chain on a real loaded calibration — Lots 3 & 4.

Exercises the software-only λ target map, the error grid, and the "generate I/J corrections"
proposal flow against `ij_adj_p` with axis-aligned binning. Skips cleanly if no sample .EM2 is
available in original_software*. Uses a temp sidecar so it never touches the user's sw_maps.json.

Run from the workspace root:
    & .\.venv\Scripts\python.exe -m unittest discover -s reborn_app/tests -t reborn_app
"""
from __future__ import annotations

import os
import tempfile
import unittest

from backend.core import RebornBackend
from backend.sampling import LAMBDA_ID, LOAD_ID, RPM_ID


def _window(rpm, load, lam, n=40):
    return {
        "sample_count": n, "engine_state": ["cruise"] * n,
        "timestamps_ms": [i * 50.0 for i in range(n)],
        "channels": [
            {"channel_id": RPM_ID, "values": [rpm] * n},
            {"channel_id": LOAD_ID, "values": [load] * n},
            {"channel_id": LAMBDA_ID, "values": [lam] * n},
        ],
    }


class AutotuneIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = RebornBackend()
        if not cls.b.autoload_default():
            raise unittest.SkipTest("aucun .EM2 d'exemple disponible")
        # redirect the sw-map sidecar to a temp file (don't touch the user's real one)
        fd, cls.tmp = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        cls.b._sw_path = lambda: cls.tmp  # type: ignore[method-assign]
        cls.b._sw_cells = {}
        cls.b._inject_sw_maps()

    @classmethod
    def tearDownClass(cls):
        try:
            os.remove(cls.tmp)
        except OSError:
            pass

    def setUp(self):
        self.b.sampling.clear()
        self.b.revert("sw_lambda_target")
        self.b.revert("ij_adj_p")   # isolate from other tests' applied corrections

    def test_sampler_axes_align_with_ij(self):
        ij = self.b.get_map("ij_adj_p")
        st = self.b.sampling.state()
        self.assertEqual(st["colAxis"], ij["colAxis"])
        self.assertEqual(st["rowAxis"], ij["rowAxis"])

    def test_fill_target_gradient(self):
        v = self.b.fill_target_standard()
        self.assertEqual(v["filledCount"], v["rows"] * v["cols"])
        # richer (lower λ) at the top airflow row than the bottom
        self.assertLess(v["cells"][v["rows"] - 1][0], v["cells"][0][0])

    def test_error_grid_sign(self):
        self.b.fill_target_standard()
        ij = self.b.get_map("ij_adj_p")
        rpm, v = ij["colAxis"][6], ij["rowAxis"][9]
        self.b.sampling.replay_window(_window(rpm, v, 1.20))   # lean vs any sane target
        eg = self.b.error_grid()
        self.assertGreater(eg["cells"][9][6], 0)               # measured − target > 0 = lean

    def test_generate_corrections_proposes_and_applies(self):
        self.b.fill_target_standard()
        ij = self.b.get_map("ij_adj_p")
        # pick a cell that actually has a base value to correct
        rc = next(((r, c) for r in range(ij["rows"]) for c in range(ij["cols"])
                   if ij["cells"][r][c] is not None), None)
        self.assertIsNotNone(rc)
        r, c = rc
        rpm, v = ij["colAxis"][c], ij["rowAxis"][r]
        old = ij["cells"][r][c]
        self.b.sampling.replay_window(_window(rpm, v, 0.78))   # rich -> expect less fuel
        res = self.b.generate_ij_corrections(min_count=5, gain=0.6, max_step=5.0)
        self.assertEqual(res["status"], "proposed")
        self.assertGreaterEqual(res["change_count"], 1)
        out = self.b.approvals.decide(res["proposal_id"], "accept")
        self.assertTrue(out["applied"])
        new = self.b.get_map("ij_adj_p")["cells"][r][c]
        self.assertLess(new, old)                              # too rich -> duty reduced
        self.assertGreaterEqual(new, old - 5.0 - 1e-6)         # step clamp respected

    def test_corrections_noop_without_samples(self):
        self.b.fill_target_standard()
        res = self.b.generate_ij_corrections(min_count=5)
        self.assertEqual(res["status"], "noop")

    def test_target_excluded_from_export(self):
        self.b.fill_target_standard()                          # makes sw map dirty
        self.assertFalse(self.b.status()["dirty"])             # sw maps don't count as dirty
        self.assertNotIn("sw_lambda_target", self.b.status()["dirty_maps"])


if __name__ == "__main__":
    unittest.main()
