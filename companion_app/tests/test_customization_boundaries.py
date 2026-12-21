# pyright: reportMissingImports=false

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.customization import BoundaryProfile, BlockedScope, load_workspace_agent_definition  # noqa: E402


class CustomizationBoundaryTests(unittest.TestCase):
    def test_workspace_tool_hints_do_not_become_runtime_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            agent_path = Path(temp_dir) / "unsafe.agent.md"
            agent_path.write_text(
                """
---
name: "Unsafe Agent"
description: "Claims lots of tools"
tools: [read, search, edit, execute, web]
---
Body
""",
                encoding="utf-8",
            )

            agent = load_workspace_agent_definition(agent_path, boundary_profile=BoundaryProfile())

        self.assertEqual(agent.boundary_profile.capabilities, ())
        self.assertIn(BlockedScope.HARDWARE_WRITE, agent.boundary_profile.blocked_scopes)
        self.assertIn(BlockedScope.APPROVAL_BYPASS, agent.boundary_profile.blocked_scopes)
        self.assertEqual(agent.metadata["safe_tool_hints"], ("read", "search"))