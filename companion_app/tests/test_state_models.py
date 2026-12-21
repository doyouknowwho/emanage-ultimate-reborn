# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import ModelSelection, ProviderKind  # noqa: E402
from emu_companion.ai.presence import AssistantState  # noqa: E402
from emu_companion.sessions.context import (  # noqa: E402
    AgentRef,
    EvidenceLevel,
    ObservationMeta,
    PersonaRef,
    SourceKind,
)
from emu_companion.state import (  # noqa: E402
    ActionClass,
    ActionLifecycleState,
    AdvisoryNextMode,
    AssistantDomain,
    ConversationDomain,
    MeasurementGap,
    MeasurementPriority,
    MeasurementStatus,
    ObservationConfidence,
    PendingActionRecord,
    PendingActionsDomain,
    RecommendationDomain,
    RecommendationKind,
    RecommendationNavigationTarget,
    RecommendationRecord,
    RecommendationRisk,
    RecommendationRiskSeverity,
    StateObservation,
    UnifiedCompanionState,
)


class StateModelsTests(unittest.TestCase):
    def test_unified_state_round_trip_preserves_metadata(self) -> None:
        state = UnifiedCompanionState(
            conversation=ConversationDomain(
                active_session_id="session-1",
                message_count=3,
                context_bundle_id="bundle-1",
                selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
                agent_ref=AgentRef("base-assistant"),
                persona_ref=PersonaRef("operator"),
                updated_at="2026-03-09T12:00:00+00:00",
            ),
            assistant=AssistantDomain(
                state=AssistantState.OBSERVING_ENGINE,
                updated_at="2026-03-09T12:00:01+00:00",
            ),
            recommendations=RecommendationDomain(
                records=(
                    RecommendationRecord(
                        recommendation_id="rec-1",
                        created_at="2026-03-09T12:00:02+00:00",
                        rationale="Observe AFR drift before changing injector scaling.",
                        kind=RecommendationKind.TUNING_ADVICE,
                        linked_observation_ids=("obs-1",),
                        certainty_label="[A MESURER / A VALIDER]",
                        confidence_label="medium",
                        confidence=ObservationConfidence(
                            label="medium",
                            score=0.6,
                            basis=("evidence-partial",),
                            missing_inputs=("wideband lambda",),
                        ),
                        guardrail_state="measurement-gated",
                        next_allowed_mode=AdvisoryNextMode.REQUEST_DATA,
                        measurement_gaps=(
                            MeasurementGap(
                                measurement_id="wideband_afr",
                                domain="afr",
                                priority=MeasurementPriority.BLOCKING,
                                status=MeasurementStatus.MISSING,
                                label="Wideband AFR or lambda tied to RPM and load",
                                why_needed="Fueling claims require measured mixture.",
                            ),
                        ),
                        navigation_targets=(
                            RecommendationNavigationTarget(
                                primitive_id="nav_focus_main_window",
                                key="focus-main-window",
                                label="Focus eManagerII main window",
                                reason="Re-establish stable observation context.",
                            ),
                        ),
                        risks=(
                            RecommendationRisk(
                                risk_id="risk_wideband",
                                domain="afr",
                                severity=RecommendationRiskSeverity.HIGH,
                                summary="No synchronized wideband capture is available.",
                                mitigation="Log wideband AFR with RPM and load.",
                                blocks_escalation=True,
                            ),
                        ),
                        missing_data_requests=("wideband lambda",),
                        suggested_next_steps=("collect idle log",),
                    ),
                )
            ),
            pending_actions=PendingActionsDomain(
                records=(
                    PendingActionRecord(
                        action_id="action-1",
                        action_class=ActionClass.NAVIGATE,
                        lifecycle_state=ActionLifecycleState.PREVIEW_READY,
                        created_at="2026-03-09T12:00:03+00:00",
                        preview_payload={"target": "map:airflow"},
                        justification="Need to inspect current panel before proposing edits.",
                        risk_label="low",
                    ),
                )
            ),
        )

        restored = UnifiedCompanionState.from_dict(state.to_dict())

        self.assertEqual(restored.conversation.active_session_id, "session-1")
        self.assertEqual(restored.assistant.state, AssistantState.OBSERVING_ENGINE)
        self.assertEqual(restored.recommendations.records[0].confidence_label, "medium")
        self.assertEqual(restored.recommendations.records[0].kind, RecommendationKind.TUNING_ADVICE)
        self.assertEqual(restored.recommendations.records[0].measurement_gaps[0].priority, MeasurementPriority.BLOCKING)
        self.assertEqual(restored.recommendations.records[0].navigation_targets[0].key, "focus-main-window")
        self.assertEqual(restored.pending_actions.records[0].lifecycle_state, ActionLifecycleState.PREVIEW_READY)

    def test_unified_state_from_dict_round_trip(self) -> None:
        observation = StateObservation(
            observation_id="obs-1",
            value="runtime interrupted",
            meta=ObservationMeta(
                source_kind=SourceKind.TRANSPORT,
                source_ref="rebuild_client.web_monitor.status.error",
                observed_at="2026-03-09T12:00:00+00:00",
                evidence_level=EvidenceLevel.RAW,
            ),
            confidence=ObservationConfidence(label="low", score=0.25, basis=("free-form-monitor-error",)),
        )
        original = UnifiedCompanionState(
            conversation=ConversationDomain(
                active_session_id="session-1",
                message_count=2,
                selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
                agent_ref=AgentRef("base-assistant"),
                persona_ref=PersonaRef("operator"),
            ),
            assistant=AssistantDomain(state=AssistantState.THINKING),
            pending_actions=PendingActionsDomain(),
        )

        payload = original.to_dict()
        payload["transport"]["anomalies"] = [
            {
                "observation_id": observation.observation_id,
                "value": observation.value,
                "meta": {
                    "source_kind": observation.meta.source_kind.value,
                    "source_ref": observation.meta.source_ref,
                    "observed_at": observation.meta.observed_at,
                    "freshness_ms": observation.meta.freshness_ms,
                    "evidence_level": observation.meta.evidence_level.value,
                    "corroborated_by": [],
                    "notes": observation.meta.notes,
                },
                "confidence": observation.confidence.to_dict(),
            }
        ]
        payload["pending_actions"] = {
            "records": [
                PendingActionRecord(
                    action_id="action-1",
                    action_class=ActionClass.NAVIGATE,
                    lifecycle_state=ActionLifecycleState.AWAITING_APPROVAL,
                    created_at="2026-03-09T12:00:03+00:00",
                    preview_payload={"target": "map:airflow"},
                    justification="Need to inspect current panel before proposing edits.",
                    risk_label="low",
                ).to_dict()
            ]
        }

        restored = UnifiedCompanionState.from_dict(payload)

        self.assertEqual(restored.conversation.active_session_id, "session-1")
        self.assertEqual(restored.conversation.selection.model, "mistral-small-latest")
        self.assertEqual(restored.assistant.state, AssistantState.THINKING)
        self.assertEqual(restored.transport.anomalies[0].meta.evidence_level, EvidenceLevel.RAW)
        self.assertEqual(restored.pending_actions.records[0].lifecycle_state, ActionLifecycleState.AWAITING_APPROVAL)