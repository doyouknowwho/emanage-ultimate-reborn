# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.advisory import Fe3AdvisoryService  # noqa: E402
from emu_companion.customization import CustomizationRegistry  # noqa: E402
from emu_companion.sessions.context import AgentRef  # noqa: E402
from emu_companion.state import AssistantDomain, ConversationDomain, UnifiedCompanionState  # noqa: E402
from emu_companion.state.adapters import adapt_monitor_snapshot  # noqa: E402
from emu_companion.ui_observer import FakeUiBackend, UiObserverService, UiRect, UiWindow, apply_ui_snapshot  # noqa: E402


def _build_state(*, coolant_raw: int = 860, intake_raw: int = 340) -> tuple[UnifiedCompanionState, object]:
    state = UnifiedCompanionState(
        conversation=ConversationDomain(agent_ref=AgentRef("fe3_rally_engine_specialist")),
        assistant=AssistantDomain(),
    )
    state = adapt_monitor_snapshot(
        state,
        {
            "status": {
                "phase": "streaming",
                "connected": True,
                "selector": 1,
                "message": "bridge mirror healthy",
                "error": None,
                "timestamp": 1710000100.0,
            },
            "catalog": {
                "invalid_marker": -32768,
                "live_channels": [
                    {
                        "record_index": 0,
                        "channel_id": 1101,
                        "label": "Engine Speed",
                        "label_unit": "rpm",
                        "display_unit": "rpm",
                        "scale_factor": 1.0,
                        "offset": 0.0,
                        "display_decimals": 0,
                        "mapping_status": "confirmed",
                        "scale_status": "confirmed",
                    },
                    {
                        "record_index": 1,
                        "channel_id": 1201,
                        "label": "Coolant Temp",
                        "label_unit": "C",
                        "display_unit": "C",
                        "scale_factor": 0.1,
                        "offset": 0.0,
                        "display_decimals": 1,
                        "mapping_status": "confirmed",
                        "scale_status": "confirmed",
                    },
                    {
                        "record_index": 2,
                        "channel_id": 1202,
                        "label": "Intake Air Temp",
                        "label_unit": "C",
                        "display_unit": "C",
                        "scale_factor": 0.1,
                        "offset": 0.0,
                        "display_decimals": 1,
                        "mapping_status": "confirmed",
                        "scale_status": "confirmed",
                    },
                ],
                "documented_non_live_constants": [],
            },
            "last_sample": {
                "rpm": 3120,
                "channel_id": 1101,
                "label": "Engine Speed",
                "unit": "rpm",
                "record_prefix": [1, 2],
                "live_channel_count": 3,
                "channel_values": [3120, coolant_raw, intake_raw],
                "timestamp": 1710000101.0,
                "sample_count": 6,
            },
            "sample_count": 6,
        },
    )
    backend = FakeUiBackend(
        windows=(
            UiWindow(
                hwnd=100,
                pid=4242,
                process_name="eManagerII.exe",
                class_name="CMap1View",
                title="Airflow Adjustment Map",
                rect=UiRect(20, 20, 980, 720),
                children=(
                    UiWindow(
                        hwnd=101,
                        pid=4242,
                        process_name="eManagerII.exe",
                        class_name="SysTreeView32",
                        title="Map Tree",
                    ),
                ),
            ),
        )
    )
    ui_snapshot = UiObserverService(backend).observe(target_pid=4242)
    state = apply_ui_snapshot(state, ui_snapshot)
    return state, ui_snapshot


class Fe3AdvisoryTests(unittest.TestCase):
    def test_service_builds_measurement_gated_recommendation(self) -> None:
        state, ui_snapshot = _build_state()
        service = Fe3AdvisoryService(customization_registry=CustomizationRegistry.build_default())

        recommendations = service.recommend(state, ui_snapshot=ui_snapshot)

        gate = next(record for record in recommendations if record.recommendation_id == "fe3_measurement_gate")
        self.assertEqual(gate.source_agent_id, "fe3_rally_engine_specialist")
        self.assertEqual(gate.certainty_label, "[A MESURER / A VALIDER]")
        self.assertTrue(any(gap.measurement_id == "wideband_afr" for gap in gate.measurement_gaps))
        self.assertTrue(any(target.key.startswith("select-page:") for target in gate.navigation_targets))
        self.assertTrue(any(risk.blocks_escalation for risk in gate.risks))

    def test_service_flags_thermal_warning_when_coolant_is_hot(self) -> None:
        state, ui_snapshot = _build_state(coolant_raw=1080, intake_raw=620)
        service = Fe3AdvisoryService(customization_registry=CustomizationRegistry.build_default())

        recommendations = service.recommend(state, ui_snapshot=ui_snapshot)

        thermal = next(record for record in recommendations if record.recommendation_id == "fe3_thermal_risk_coolant")
        self.assertEqual(thermal.certainty_label, "[CERTIFIE]")
        self.assertEqual(thermal.next_allowed_mode.value, "conservative_advice_only")
        self.assertEqual(thermal.risks[0].severity.value, "high")