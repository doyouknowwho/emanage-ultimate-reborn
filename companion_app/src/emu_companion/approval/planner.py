from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

from ..state import ActionClass, ActionLifecycleState, PendingActionRecord, RecommendationRecord, RecommendationNavigationTarget, UnifiedCompanionState
from ..ui_observer.models import UiNavigationPrimitive, UiObservationSnapshot
from ..ui_observer.state_adapter import navigation_preview_to_action
from .models import ActionProposalPreview


def build_navigation_preview_action(
    *,
    state: UnifiedCompanionState,
    session_id: str,
    recommendation: RecommendationRecord,
    target: RecommendationNavigationTarget,
    ui_snapshot: UiObservationSnapshot,
    created_at: str,
) -> PendingActionRecord:
    primitive = resolve_navigation_primitive(ui_snapshot, primitive_id=target.primitive_id, primitive_key=target.key)
    if primitive is None:
        raise ValueError("The selected navigation target is no longer available in the current UI snapshot.")
    if not target.available:
        raise ValueError("The selected navigation target is currently unavailable.")
    base = navigation_preview_to_action(primitive, created_at=created_at)
    current_page = state.legacy_ui.snapshot.value.active_page_label if state.legacy_ui.snapshot is not None else None
    target_ref = primitive.key
    preview_payload = {
        **base.preview_payload,
        "intent": primitive.label,
        "target_ref": target_ref,
        "current_context": _current_context_payload(state, ui_snapshot),
        "comparison_mode": "state-comparison",
        "comparison_rows": [
            {
                "label": "Legacy page",
                "before": current_page or "unknown",
                "after": target.label,
                "change": "navigate",
            },
            {
                "label": "Blocking state",
                "before": ui_snapshot.blocking_state.value,
                "after": ui_snapshot.blocking_state.value,
                "change": "observe",
            },
        ],
        "delta_summary": target.reason,
        "known_unknowns": list(ui_snapshot.fragile_areas),
        "source_recommendation_id": recommendation.recommendation_id,
        "source_navigation_target_id": target.primitive_id,
    }
    executor_status = "ready" if primitive.executable else "preview-only"
    return replace(
        base,
        session_id=session_id,
        source_kind="recommendation_navigation",
        source_ref=recommendation.recommendation_id,
        preview_payload=preview_payload,
        justification=recommendation.rationale,
        risk_label=base.risk_label,
        executor_status=executor_status,
        dedupe_key=f"nav:{session_id}:{recommendation.recommendation_id}:{primitive.primitive_id}",
    )


def build_structured_proposal_action(
    *,
    session_id: str,
    proposal: ActionProposalPreview,
    created_at: str,
) -> PendingActionRecord:
    if proposal.action_class is ActionClass.OBSERVE:
        raise ValueError("Observe actions do not enter the approval workflow.")
    action_id = f"action_{uuid4().hex}"
    executor_status = _proposal_executor_status(proposal.action_class)
    preview_payload = {
        "intent": proposal.intent,
        "target_ref": proposal.target_ref,
        "current_context": dict(proposal.current_context),
        "comparison_mode": proposal.comparison_mode,
        "comparison_rows": [dict(row) for row in proposal.comparison_rows],
        "known_unknowns": list(proposal.known_unknowns),
        "delta_summary": proposal.justification,
        "executable": False,
    }
    return PendingActionRecord(
        action_id=action_id,
        action_class=proposal.action_class,
        lifecycle_state=ActionLifecycleState.PREVIEW_READY,
        created_at=created_at,
        session_id=session_id,
        source_kind="structured_proposal",
        source_ref=proposal.source_ref,
        preview_payload=preview_payload,
        justification=proposal.justification,
        risk_label=proposal.risk_label,
        executor_status=executor_status,
        dedupe_key=f"proposal:{session_id}:{proposal.action_class.value}:{proposal.source_ref or proposal.target_ref}:{proposal.intent}",
    )


def resolve_navigation_primitive(
    ui_snapshot: UiObservationSnapshot,
    *,
    primitive_id: str | None = None,
    primitive_key: str | None = None,
) -> UiNavigationPrimitive | None:
    for primitive in ui_snapshot.navigation_primitives:
        if primitive_id is not None and primitive.primitive_id == primitive_id:
            return primitive
        if primitive_key is not None and primitive.key == primitive_key:
            return primitive
    return None


def _current_context_payload(state: UnifiedCompanionState, ui_snapshot: UiObservationSnapshot) -> dict[str, object]:
    legacy = state.legacy_ui.snapshot.value if state.legacy_ui.snapshot is not None else None
    return {
        "active_page_key": legacy.active_page_key if legacy is not None else ui_snapshot.active_page_key,
        "active_page_label": legacy.active_page_label if legacy is not None else ui_snapshot.active_page_label,
        "blocking_state": ui_snapshot.blocking_state.value,
        "blocking_reason": ui_snapshot.blocking_reason,
        "modal_dialog": legacy.modal_dialog if legacy is not None else None,
        "selected_panel": legacy.selected_panel if legacy is not None else ui_snapshot.selected_panel,
    }


def _proposal_executor_status(action_class: ActionClass) -> str:
    if action_class is ActionClass.HARDWARE_WRITE:
        return "disabled"
    if action_class in {ActionClass.PROPOSE_EDIT, ActionClass.VALIDATED_EDIT}:
        return "unavailable"
    if action_class is ActionClass.NAVIGATE:
        return "preview-only"
    return "unavailable"