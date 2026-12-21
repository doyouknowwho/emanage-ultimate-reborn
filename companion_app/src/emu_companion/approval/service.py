from __future__ import annotations

from dataclasses import replace

from ..ai.presence import AssistantState
from ..sessions.models import utc_now_iso
from ..state import ActionClass, ActionLifecycleState, AssistantDomain, PendingActionRecord, RecommendationRecord, UnifiedCompanionState
from ..ui_observer import UiObserverService, apply_ui_snapshot
from ..ui_observer.models import UiObservationSnapshot
from .models import ActionProposalPreview, ApprovalAuditEvent, ApprovalAuditEventType, new_audit_event
from .planner import build_navigation_preview_action, build_structured_proposal_action, resolve_navigation_primitive
from .selectors import append_action, find_action, find_active_by_dedupe, is_terminal, replace_action


class ApprovalService:
    def preview_from_recommendation(
        self,
        state: UnifiedCompanionState,
        *,
        session_id: str,
        recommendation_id: str,
        primitive_id: str | None,
        primitive_key: str | None,
        ui_snapshot: UiObservationSnapshot | None,
        actor: str,
    ) -> tuple[UnifiedCompanionState, PendingActionRecord, tuple[ApprovalAuditEvent, ...]]:
        if ui_snapshot is None:
            raise ValueError("No UI snapshot is available to build a navigation preview.")
        recommendation = _find_recommendation(state, recommendation_id)
        target = _find_navigation_target(recommendation, primitive_id=primitive_id, primitive_key=primitive_key)
        preview = build_navigation_preview_action(
            state=state,
            session_id=session_id,
            recommendation=recommendation,
            target=target,
            ui_snapshot=ui_snapshot,
            created_at=utc_now_iso(),
        )
        existing = find_active_by_dedupe(state, preview.dedupe_key)
        if existing is not None:
            return state, existing, ()
        next_state = append_action(state, preview)
        event = new_audit_event(
            action_id=preview.action_id,
            session_id=session_id,
            event_type=ApprovalAuditEventType.PREVIEW_CREATED,
            created_at=preview.created_at,
            actor=actor,
            note="Navigation preview created from recommendation.",
            details={
                "source_ref": preview.source_ref,
                "action_class": preview.action_class.value,
                "target_ref": preview.preview_payload.get("target_ref"),
            },
        )
        return next_state, preview, (event,)

    def preview_proposal(
        self,
        state: UnifiedCompanionState,
        *,
        session_id: str,
        proposal: ActionProposalPreview,
        actor: str,
    ) -> tuple[UnifiedCompanionState, PendingActionRecord, tuple[ApprovalAuditEvent, ...]]:
        preview = build_structured_proposal_action(session_id=session_id, proposal=proposal, created_at=utc_now_iso())
        existing = find_active_by_dedupe(state, preview.dedupe_key)
        if existing is not None:
            return state, existing, ()
        next_state = append_action(state, preview)
        event = new_audit_event(
            action_id=preview.action_id,
            session_id=session_id,
            event_type=ApprovalAuditEventType.PREVIEW_CREATED,
            created_at=preview.created_at,
            actor=actor,
            note="Structured proposal preview created.",
            details={
                "source_ref": preview.source_ref,
                "action_class": preview.action_class.value,
                "target_ref": preview.preview_payload.get("target_ref"),
            },
        )
        return next_state, preview, (event,)

    def request_approval(
        self,
        state: UnifiedCompanionState,
        *,
        action_id: str,
        actor: str,
        note: str | None = None,
    ) -> tuple[UnifiedCompanionState, PendingActionRecord, tuple[ApprovalAuditEvent, ...]]:
        action = _require_action(state, action_id)
        if action.lifecycle_state is not ActionLifecycleState.PREVIEW_READY:
            raise ValueError("Only preview-ready actions can be submitted for approval.")
        now = utc_now_iso()
        updated = replace(
            action,
            lifecycle_state=ActionLifecycleState.AWAITING_APPROVAL,
            requested_at=now,
            requested_by=actor,
            updated_at=now,
        )
        next_state = replace_action(state, updated)
        event = new_audit_event(
            action_id=updated.action_id,
            session_id=updated.session_id,
            event_type=ApprovalAuditEventType.APPROVAL_REQUESTED,
            created_at=now,
            actor=actor,
            note=note,
            details={"action_class": updated.action_class.value},
        )
        return _set_approval_presence(next_state), updated, (event,)

    def decide(
        self,
        state: UnifiedCompanionState,
        *,
        action_id: str,
        decision: str,
        actor: str,
        reason: str | None = None,
    ) -> tuple[UnifiedCompanionState, PendingActionRecord, tuple[ApprovalAuditEvent, ...]]:
        action = _require_action(state, action_id)
        if action.lifecycle_state is not ActionLifecycleState.AWAITING_APPROVAL:
            raise ValueError("Only awaiting-approval actions can be allowed or denied.")
        now = utc_now_iso()
        normalized = decision.strip().casefold()
        if normalized == "allow_once":
            lifecycle_state = ActionLifecycleState.ALLOWED_ONCE
            event_type = ApprovalAuditEventType.ALLOWED_ONCE
        elif normalized == "deny":
            lifecycle_state = ActionLifecycleState.DENIED
            event_type = ApprovalAuditEventType.DENIED
        else:
            raise ValueError("Unknown decision. Expected 'allow_once' or 'deny'.")
        updated = replace(
            action,
            lifecycle_state=lifecycle_state,
            decision_at=now,
            decision_by=actor,
            decision_reason=reason,
            updated_at=now,
        )
        next_state = replace_action(state, updated)
        event = new_audit_event(
            action_id=updated.action_id,
            session_id=updated.session_id,
            event_type=event_type,
            created_at=now,
            actor=actor,
            note=reason,
            details={"action_class": updated.action_class.value},
        )
        return _set_approval_presence(next_state), updated, (event,)

    def execute(
        self,
        state: UnifiedCompanionState,
        *,
        action_id: str,
        actor: str,
        ui_observer_service: UiObserverService | None,
        ui_snapshot: UiObservationSnapshot | None,
    ) -> tuple[UnifiedCompanionState, PendingActionRecord, tuple[ApprovalAuditEvent, ...], UiObservationSnapshot | None]:
        action = _require_action(state, action_id)
        if action.lifecycle_state is not ActionLifecycleState.ALLOWED_ONCE:
            raise ValueError("Only allow-once actions can be executed.")
        now = utc_now_iso()
        started = replace(action, lifecycle_state=ActionLifecycleState.EXECUTING, updated_at=now)
        events = [
            new_audit_event(
                action_id=started.action_id,
                session_id=started.session_id,
                event_type=ApprovalAuditEventType.EXECUTION_STARTED,
                created_at=now,
                actor=actor,
                details={"action_class": started.action_class.value},
            )
        ]
        state = replace_action(state, started)
        if started.action_class is not ActionClass.NAVIGATE:
            blocked = replace(
                started,
                lifecycle_state=ActionLifecycleState.FAILED,
                updated_at=utc_now_iso(),
                execution_result={
                    "status": "blocked",
                    "reason": "Execution is not available for this action class in lot 09.",
                },
            )
            state = replace_action(state, blocked)
            events.append(
                new_audit_event(
                    action_id=blocked.action_id,
                    session_id=blocked.session_id,
                    event_type=ApprovalAuditEventType.EXECUTION_FAILED,
                    created_at=blocked.updated_at or now,
                    actor=actor,
                    note="Execution path unavailable for this action class.",
                    details={"action_class": blocked.action_class.value},
                )
            )
            return _set_approval_presence(state), blocked, tuple(events), ui_snapshot

        if ui_observer_service is None or ui_snapshot is None:
            failed = replace(
                started,
                lifecycle_state=ActionLifecycleState.FAILED,
                updated_at=utc_now_iso(),
                execution_result={"status": "failed", "reason": "UI observer service is not available."},
            )
            state = replace_action(state, failed)
            events.append(
                new_audit_event(
                    action_id=failed.action_id,
                    session_id=failed.session_id,
                    event_type=ApprovalAuditEventType.EXECUTION_FAILED,
                    created_at=failed.updated_at or now,
                    actor=actor,
                    note="UI observer service unavailable.",
                    details={"action_class": failed.action_class.value},
                )
            )
            return _set_approval_presence(state), failed, tuple(events), ui_snapshot

        primitive = resolve_navigation_primitive(
            ui_snapshot,
            primitive_id=_optional_str(started.preview_payload.get("primitive_id")),
            primitive_key=_optional_str(started.preview_payload.get("primitive_key")),
        )
        if primitive is None:
            expired = replace(
                started,
                lifecycle_state=ActionLifecycleState.EXPIRED,
                updated_at=utc_now_iso(),
                execution_result={"status": "expired", "reason": "The UI primitive is no longer available."},
            )
            state = replace_action(state, expired)
            events.append(
                new_audit_event(
                    action_id=expired.action_id,
                    session_id=expired.session_id,
                    event_type=ApprovalAuditEventType.EXPIRED,
                    created_at=expired.updated_at or now,
                    actor=actor,
                    note="UI primitive disappeared before execution.",
                    details={"action_class": expired.action_class.value},
                )
            )
            return _set_approval_presence(state), expired, tuple(events), ui_snapshot

        success = ui_observer_service.execute_navigation(primitive.key, ui_snapshot)
        refreshed_snapshot = ui_observer_service.observe(
            target_pid=ui_snapshot.target_pid,
            process_name=ui_snapshot.process_name,
        )
        refreshed_state = apply_ui_snapshot(state, refreshed_snapshot)
        if success:
            completed = replace(
                started,
                lifecycle_state=ActionLifecycleState.COMPLETED,
                updated_at=utc_now_iso(),
                execution_result={"status": "completed", "primitive_key": primitive.key, "target_hwnd": primitive.target_hwnd},
            )
            refreshed_state = replace_action(refreshed_state, completed)
            events.append(
                new_audit_event(
                    action_id=completed.action_id,
                    session_id=completed.session_id,
                    event_type=ApprovalAuditEventType.EXECUTION_COMPLETED,
                    created_at=completed.updated_at or now,
                    actor=actor,
                    details={"action_class": completed.action_class.value, "primitive_key": primitive.key},
                )
            )
            return _set_approval_presence(refreshed_state), completed, tuple(events), refreshed_snapshot

        failed = replace(
            started,
            lifecycle_state=ActionLifecycleState.FAILED,
            updated_at=utc_now_iso(),
            execution_result={"status": "failed", "reason": "The navigation executor returned false."},
        )
        refreshed_state = replace_action(refreshed_state, failed)
        events.append(
            new_audit_event(
                action_id=failed.action_id,
                session_id=failed.session_id,
                event_type=ApprovalAuditEventType.EXECUTION_FAILED,
                created_at=failed.updated_at or now,
                actor=actor,
                note="Navigation executor returned false.",
                details={"action_class": failed.action_class.value, "primitive_key": primitive.key},
            )
        )
        return _set_approval_presence(refreshed_state), failed, tuple(events), refreshed_snapshot

    def expire_stale_actions(
        self,
        state: UnifiedCompanionState,
        *,
        ui_snapshot: UiObservationSnapshot | None,
        actor: str = "system",
    ) -> tuple[UnifiedCompanionState, tuple[ApprovalAuditEvent, ...]]:
        if ui_snapshot is None:
            return state, ()
        next_state = state
        events: list[ApprovalAuditEvent] = []
        for action in state.pending_actions.records:
            if is_terminal(action) or action.action_class is not ActionClass.NAVIGATE:
                continue
            primitive = resolve_navigation_primitive(
                ui_snapshot,
                primitive_id=_optional_str(action.preview_payload.get("primitive_id")),
                primitive_key=_optional_str(action.preview_payload.get("primitive_key")),
            )
            if primitive is None:
                expired = replace(
                    action,
                    lifecycle_state=ActionLifecycleState.EXPIRED,
                    updated_at=utc_now_iso(),
                    execution_result={"status": "expired", "reason": "The UI primitive is no longer available."},
                )
                next_state = replace_action(next_state, expired)
                events.append(
                    new_audit_event(
                        action_id=expired.action_id,
                        session_id=expired.session_id,
                        event_type=ApprovalAuditEventType.EXPIRED,
                        created_at=expired.updated_at or expired.created_at,
                        actor=actor,
                        note="Preview expired because the UI primitive disappeared.",
                        details={"action_class": expired.action_class.value},
                    )
                )
                continue
            previous_blocked = _optional_str(action.preview_payload.get("blocked_reason"))
            if previous_blocked != primitive.blocked_reason or bool(action.preview_payload.get("executable")) != primitive.executable:
                expired = replace(
                    action,
                    lifecycle_state=ActionLifecycleState.EXPIRED,
                    updated_at=utc_now_iso(),
                    execution_result={"status": "expired", "reason": "The UI context changed since the preview was created."},
                )
                next_state = replace_action(next_state, expired)
                events.append(
                    new_audit_event(
                        action_id=expired.action_id,
                        session_id=expired.session_id,
                        event_type=ApprovalAuditEventType.EXPIRED,
                        created_at=expired.updated_at or expired.created_at,
                        actor=actor,
                        note="Preview expired because executable status or blocking state changed.",
                        details={"action_class": expired.action_class.value},
                    )
                )
        return _set_approval_presence(next_state), tuple(events)


def _find_recommendation(state: UnifiedCompanionState, recommendation_id: str) -> RecommendationRecord:
    for recommendation in state.recommendations.records:
        if recommendation.recommendation_id == recommendation_id:
            return recommendation
    raise ValueError(f"Recommendation '{recommendation_id}' was not found.")


def _find_navigation_target(
    recommendation: RecommendationRecord,
    *,
    primitive_id: str | None,
    primitive_key: str | None,
) -> object:
    for target in recommendation.navigation_targets:
        if primitive_id is not None and target.primitive_id == primitive_id:
            return target
        if primitive_key is not None and target.key == primitive_key:
            return target
    raise ValueError("The requested navigation target was not found on the recommendation.")


def _require_action(state: UnifiedCompanionState, action_id: str) -> PendingActionRecord:
    action = find_action(state, action_id)
    if action is None:
        raise ValueError(f"Action '{action_id}' was not found.")
    return action


def _set_approval_presence(state: UnifiedCompanionState) -> UnifiedCompanionState:
    needs_approval = any(
        record.lifecycle_state in {ActionLifecycleState.AWAITING_APPROVAL, ActionLifecycleState.ALLOWED_ONCE}
        for record in state.pending_actions.records
    )
    if needs_approval:
        return replace(state, assistant=AssistantDomain(state=AssistantState.AWAITING_APPROVAL, updated_at=utc_now_iso()))
    if state.assistant.state is AssistantState.AWAITING_APPROVAL:
        return replace(state, assistant=AssistantDomain(state=AssistantState.IDLE, updated_at=utc_now_iso()))
    return state


def _optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None