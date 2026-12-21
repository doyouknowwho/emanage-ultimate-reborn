# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.customization import (  # noqa: E402
    DEFAULT_AGENT_ID,
    FE3_SPECIALIZATION_ID,
    CapabilityFlag,
    CustomizationRegistry,
)
from emu_companion.sessions.context import AgentRef, PersonaRef  # noqa: E402


class CustomizationRegistryTests(unittest.TestCase):
    def test_default_registry_resolves_base_agent_and_default_persona(self) -> None:
        registry = CustomizationRegistry.build_default()

        resolved = registry.resolve()

        self.assertEqual(resolved.agent.identifier, DEFAULT_AGENT_ID)
        self.assertEqual(resolved.persona.identifier, "workshop_concise")
        self.assertIn(CapabilityFlag.CONVERSATION, resolved.effective_boundary.capabilities)

    def test_default_registry_resolves_fe3_specialization(self) -> None:
        registry = CustomizationRegistry.build_default()

        resolved = registry.resolve(
            agent_ref=AgentRef(identifier=FE3_SPECIALIZATION_ID),
            persona_ref=PersonaRef(identifier="workshop_concise"),
            task_ids=("fe3_measurement_gate",),
        )

        self.assertEqual(resolved.agent.identifier, FE3_SPECIALIZATION_ID)
        self.assertIsNotNone(resolved.specialization)
        self.assertEqual(resolved.specialization.identifier, FE3_SPECIALIZATION_ID)
        self.assertIn(CapabilityFlag.REQUEST_MEASUREMENTS, resolved.effective_boundary.capabilities)
        self.assertEqual(resolved.active_task_ids, ("fe3_measurement_gate",))