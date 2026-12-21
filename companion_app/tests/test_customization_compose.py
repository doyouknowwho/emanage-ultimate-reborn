# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.customization import FE3_SPECIALIZATION_ID, CustomizationRegistry, InstructionComposer  # noqa: E402
from emu_companion.sessions.context import (  # noqa: E402
    AgentRef,
    ContextBundle,
    ContextPayload,
    EvidenceLevel,
    ObservationMeta,
    PersonaRef,
    SourceKind,
)
from emu_companion.sessions.models import new_identifier, utc_now_iso  # noqa: E402


class CustomizationComposeTests(unittest.TestCase):
    def test_instruction_composer_orders_layers_and_carries_guardrail_metadata(self) -> None:
        registry = CustomizationRegistry.build_default()
        resolved = registry.resolve(
            agent_ref=AgentRef(identifier=FE3_SPECIALIZATION_ID),
            persona_ref=PersonaRef(identifier="workshop_teaching"),
            task_ids=("fe3_measurement_gate",),
        )
        composer = InstructionComposer(registry)
        bundle = ContextBundle(
            bundle_id=new_identifier("bundle"),
            session_id="session-1",
            created_at=utc_now_iso(),
            bridge_state=ContextPayload(
                domain="bridge",
                meta=ObservationMeta(
                    source_kind=SourceKind.BRIDGE,
                    source_ref="bridge-hub",
                    observed_at=utc_now_iso(),
                    evidence_level=EvidenceLevel.PARTIAL,
                ),
                data={"connected": True},
            ),
        )

        composed = composer.compose(
            resolved=resolved,
            context_bundle=bundle,
            task_inputs={"focus_topic": "idle knock diagnosis"},
        )

        content = composed.system_message.content
        self.assertLess(content.index("external EMU AI companion"), content.index("FE3 workshop style"))
        self.assertLess(content.index("FE3 workshop style"), content.index("Act as FE3 Rally Engine Specialist"))
        self.assertLess(content.index("Act as FE3 Rally Engine Specialist"), content.index("Explain reasoning briefly"))
        self.assertLess(content.index("Explain reasoning briefly"), content.index("Before concluding on idle knock diagnosis"))
        self.assertIn("Runtime boundary profile:", content)
        self.assertEqual(composed.metadata["guardrail_state"], "measurement-gated")
        self.assertEqual(composed.metadata["execution_mode"], "emulated")
        self.assertEqual(composed.metadata["consumed_evidence_levels"], ["partial"])