# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.web import create_demo_runtime  # noqa: E402


class WebBindingsTests(unittest.TestCase):
    def test_demo_runtime_snapshot_exposes_shell_panels(self) -> None:
        runtime = create_demo_runtime()
        self.addCleanup(runtime.close)

        shell = runtime.snapshot_payload()

        self.assertEqual(shell["presence"]["state"], "idle")
        self.assertTrue(shell["selectors"]["provider_options"])
        self.assertTrue(shell["selectors"]["agent_options"])
        self.assertIsNotNone(shell["chat"]["active_session_id"])
        self.assertTrue(shell["telemetry"])
        self.assertTrue(shell["software_context"]["navigation_primitives"])
        self.assertTrue(shell["recommendations"])
        self.assertIn("certainty_label", shell["recommendations"][0])
        self.assertIn("measurement_gaps", shell["recommendations"][0])
        self.assertIn("navigation_targets", shell["recommendations"][0])
        self.assertTrue(shell["approvals"])