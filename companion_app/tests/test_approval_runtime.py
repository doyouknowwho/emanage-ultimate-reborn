# pyright: reportMissingImports=false

from __future__ import annotations

from dataclasses import replace
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.sessions.models import utc_now_iso  # noqa: E402
from emu_companion.state import RecommendationKind, RecommendationNavigationTarget, RecommendationRecord  # noqa: E402
from emu_companion.web import create_demo_runtime  # noqa: E402


class ApprovalRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runtime = create_demo_runtime()
        self.navigation_recommendation_id = _install_available_navigation_recommendation(self.runtime)
        self.addCleanup(self.runtime.close)

    def test_navigation_preview_request_allow_and_execute_cycle(self) -> None:
        session_id = self._active_session_id()
        recommendation, target = self._navigation_recommendation()

        preview = self.runtime.preview_action(
            session_id=session_id,
            recommendation_id=recommendation["recommendation_id"],
            primitive_id=target["primitive_id"],
            actor="assistant",
        )
        action_id = preview["action"]["action_id"]

        requested = self.runtime.request_action_approval(action_id=action_id, actor="operator", note="reviewed")
        self.assertEqual(requested["action"]["lifecycle_state"], "awaiting-approval")
        self.assertEqual(self.runtime.snapshot_payload()["presence"]["state"], "awaiting-approval")

        allowed = self.runtime.decide_action(
            action_id=action_id,
            decision="allow_once",
            actor="operator",
            reason="reversible navigation",
        )
        self.assertEqual(allowed["action"]["lifecycle_state"], "allowed-once")

        executed = self.runtime.execute_action(action_id=action_id, actor="operator")

        self.assertEqual(executed["action"]["lifecycle_state"], "completed")
        self.assertEqual(executed["action"]["execution_result"]["status"], "completed")
        self.assertEqual(executed["action"]["execution_result"]["primitive_key"], target["key"])

        detail = self.runtime.action_detail(action_id)
        self.assertEqual(
            [event["event_type"] for event in detail["audit_events"]],
            [
                "preview_created",
                "approval_requested",
                "allowed_once",
                "execution_started",
                "execution_completed",
            ],
        )

    def test_non_navigation_execution_is_blocked_after_allow_once(self) -> None:
        session_id = self._active_session_id()

        preview = self.runtime.preview_action(
            session_id=session_id,
            proposal={
                "action_class": "validated-edit",
                "intent": "Stage airflow correction row",
                "target_ref": "map:airflow:r04c08",
                "justification": "Need approval before staging a validated edit preview.",
                "risk_label": "medium",
                "comparison_mode": "table-diff",
                "comparison_rows": [
                    {
                        "label": "Cell value",
                        "before": "0%",
                        "after": "+2%",
                        "change": "edit",
                    }
                ],
            },
            actor="assistant",
        )
        action_id = preview["action"]["action_id"]

        self.runtime.request_action_approval(action_id=action_id, actor="operator")
        self.runtime.decide_action(action_id=action_id, decision="allow_once", actor="operator")
        executed = self.runtime.execute_action(action_id=action_id, actor="operator")

        self.assertEqual(executed["action"]["lifecycle_state"], "failed")
        self.assertEqual(executed["action"]["execution_result"]["status"], "blocked")

    def test_stale_preview_expires_when_navigation_target_disappears(self) -> None:
        session_id = self._active_session_id()
        recommendation, target = self._navigation_recommendation()

        preview = self.runtime.preview_action(
            session_id=session_id,
            recommendation_id=recommendation["recommendation_id"],
            primitive_id=target["primitive_id"],
            actor="assistant",
        )
        action_id = preview["action"]["action_id"]

        self.runtime._ui_snapshot = self.runtime._ui_observer_service.observe(target_pid=999999)
        shell = self.runtime.snapshot_payload()
        approval_ids = {item["action_id"] for item in shell["approvals"]}
        detail = self.runtime.action_detail(action_id)

        self.assertNotIn(action_id, approval_ids)
        self.assertEqual(detail["action"]["lifecycle_state"], "expired")
        self.assertEqual(detail["action"]["execution_result"]["status"], "expired")
        self.assertIn("expired", [event["event_type"] for event in detail["audit_events"]])

    def _active_session_id(self) -> str:
        session_id = self.runtime._state.conversation.active_session_id
        self.assertIsNotNone(session_id)
        return str(session_id)

    def _navigation_recommendation(self) -> tuple[dict[str, object], dict[str, object]]:
        shell = self.runtime.snapshot_payload()
        for recommendation in shell["recommendations"]:
            if recommendation["recommendation_id"] != self.navigation_recommendation_id:
                continue
            return recommendation, recommendation["navigation_targets"][0]
        self.fail("Injected navigation recommendation was not present in the runtime snapshot.")


def _install_available_navigation_recommendation(runtime) -> str:
    primitive = next(
        primitive
        for primitive in runtime._ui_snapshot.navigation_primitives
        if primitive.key == "focus-main-window"
    )
    recommendation_id = "rec_lot09_focus_main_window"
    base_refresh = runtime._advisory_service.refresh_state

    def refresh_state(state, ui_snapshot=None):
        refreshed = base_refresh(state, ui_snapshot=ui_snapshot)
        if any(record.recommendation_id == recommendation_id for record in refreshed.recommendations.records):
            return refreshed
        record = RecommendationRecord(
            recommendation_id=recommendation_id,
            created_at=utc_now_iso(),
            rationale="Focus the main window before taking any further reversible action.",
            kind=RecommendationKind.OBSERVATION,
            certainty_label="[CERTIFIE]",
            confidence_label="high",
            navigation_targets=(
                RecommendationNavigationTarget(
                    primitive_id=primitive.primitive_id,
                    key=primitive.key,
                    label=primitive.label,
                    reason="Re-establish a stable UI observation context.",
                    available=True,
                ),
            ),
            suggested_next_steps=("re-check the focused legacy UI surface",),
        )
        return replace(
            refreshed,
            recommendations=replace(
                refreshed.recommendations,
                records=(record,) + refreshed.recommendations.records,
            ),
        )

    runtime._advisory_service.refresh_state = refresh_state
    return recommendation_id