# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import ModelSelection, ProviderKind  # noqa: E402
from emu_companion.ai.presence import AssistantState  # noqa: E402
from emu_companion.sessions.context import ContextBundle, EvidenceLevel  # noqa: E402
from emu_companion.state import (  # noqa: E402
    AssistantDomain,
    ConnectionStatus,
    ConversationDomain,
    LegacyUiDomain,
    LegacyUiSnapshot,
    StateObservation,
    TransportStatus,
    UnifiedCompanionState,
    adapt_monitor_snapshot,
    project_context_bundle,
    select_active_page,
)
from emu_companion.sessions.context import ObservationMeta, SourceKind  # noqa: E402


class StateProjectionTests(unittest.TestCase):
    def test_project_context_bundle_reuses_existing_context_types(self) -> None:
        base_state = UnifiedCompanionState(
            conversation=ConversationDomain(
                active_session_id="session-42",
                selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
                updated_at="2026-03-09T12:00:00+00:00",
            ),
            assistant=AssistantDomain(
                state=AssistantState.OBSERVING_ENGINE,
                updated_at="2026-03-09T12:00:01+00:00",
            ),
            legacy_ui=LegacyUiDomain(
                snapshot=StateObservation(
                    observation_id="ui-1",
                    value=LegacyUiSnapshot(
                        main_window_presence=ConnectionStatus.CONNECTED,
                        active_page_key="map:airflow",
                        active_page_label="Airflow Map",
                    ),
                    meta=ObservationMeta(
                        source_kind=SourceKind.UI_OBSERVER,
                        source_ref="ui-probe",
                        observed_at="2026-03-09T12:00:02+00:00",
                        evidence_level=EvidenceLevel.PARTIAL,
                    ),
                )
            ),
        )
        state = adapt_monitor_snapshot(
            base_state,
            {
                "status": {
                    "phase": "streaming",
                    "connected": True,
                    "selector": 1,
                    "message": "extended poll active",
                    "error": None,
                    "timestamp": 1710000000.0,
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
                            "note": "Anchor from live stats and logger resources.",
                        }
                    ],
                    "documented_non_live_constants": [],
                },
                "last_sample": {
                    "rpm": 3200,
                    "channel_id": 1101,
                    "label": "Engine Speed",
                    "unit": "rpm",
                    "record_prefix": [1, 2],
                    "live_channel_count": 1,
                    "channel_values": [3200],
                    "timestamp": 1710000001.0,
                    "sample_count": 5,
                },
                "sample_count": 5,
            },
        )

        bundle = project_context_bundle(state, bundle_id="bundle-42")

        self.assertIsInstance(bundle, ContextBundle)
        self.assertEqual(bundle.bundle_id, "bundle-42")
        self.assertEqual(bundle.session_id, "session-42")
        self.assertIsNotNone(bundle.bridge_state)
        self.assertIsNotNone(bundle.legacy_ui_state)
        self.assertIsNotNone(bundle.engine_observations)
        self.assertEqual(bundle.bridge_state.data["device_connected"], True)
        self.assertEqual(bundle.legacy_ui_state.data["active_page_key"], "map:airflow")
        self.assertEqual(bundle.engine_observations.meta.evidence_level, EvidenceLevel.RELIABLE)

    def test_active_page_selector_returns_none_when_ui_observer_missing(self) -> None:
        state = adapt_monitor_snapshot(
            UnifiedCompanionState(),
            {
                "status": {
                    "phase": "streaming",
                    "connected": True,
                    "selector": 1,
                    "message": "extended poll active",
                    "error": None,
                    "timestamp": 1710000000.0,
                }
            },
        )

        self.assertIsNone(select_active_page(state))