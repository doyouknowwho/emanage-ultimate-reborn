from __future__ import annotations

from ..ai.config import AiConfig, ModelSelection
from ..ai.presence import AssistantState
from ..customization.registry import CustomizationRegistry
from ..sessions.models import SessionResumeSnapshot
from ..state import UnifiedCompanionState, select_box_connection, select_pending_approval_actions
from ..ui_observer.models import UiObservationSnapshot
from .view_models import (
    ApprovalItemVm,
    ChatMessageVm,
    ChatVm,
    PresenceVm,
    RecommendationGapVm,
    RecommendationNavigationVm,
    RecommendationRiskVm,
    RecommendationVm,
    SelectorOptionVm,
    SelectorVm,
    SessionListItemVm,
    ShellVm,
    SoftwareContextVm,
    TelemetryConstantVm,
)


_PRESENCE_LABELS = {
    AssistantState.IDLE: ("Standby", "neutral"),
    AssistantState.THINKING: ("Thinking", "thinking"),
    AssistantState.OBSERVING_ENGINE: ("Observing Engine", "observing"),
    AssistantState.SPEAKING: ("Streaming Response", "speaking"),
    AssistantState.AWAITING_APPROVAL: ("Awaiting Approval", "approval"),
    AssistantState.ACTING: ("Acting", "acting"),
    AssistantState.ERROR: ("Error", "error"),
}


def build_shell_view_model(
    *,
    state: UnifiedCompanionState,
    sessions: tuple[SessionListItemVm, ...],
    session_snapshot: SessionResumeSnapshot | None,
    ai_config: AiConfig,
    customization_registry: CustomizationRegistry,
    ui_snapshot: UiObservationSnapshot | None = None,
) -> ShellVm:
    selection = _resolve_selection(state=state, session_snapshot=session_snapshot, ai_config=ai_config)
    agent_id, persona_id = _resolve_refs(state=state, session_snapshot=session_snapshot, registry=customization_registry)
    return ShellVm(
        presence=_build_presence_vm(state),
        selectors=_build_selector_vm(
            selection=selection,
            agent_id=agent_id,
            persona_id=persona_id,
            registry=customization_registry,
            ai_config=ai_config,
        ),
        sessions=sessions,
        chat=_build_chat_vm(session_snapshot),
        telemetry=_build_telemetry_vm(state),
        software_context=_build_software_context_vm(state, ui_snapshot),
        recommendations=tuple(
            RecommendationVm(
                recommendation_id=record.recommendation_id,
                kind=record.kind.value,
                rationale=record.rationale,
                certainty_label=record.certainty_label,
                confidence_label=record.confidence_label,
                evidence_floor=record.evidence_floor.value if record.evidence_floor is not None else None,
                guardrail_state=record.guardrail_state,
                next_allowed_mode=record.next_allowed_mode.value if record.next_allowed_mode is not None else None,
                measurement_gaps=tuple(
                    RecommendationGapVm(
                        measurement_id=gap.measurement_id,
                        domain=gap.domain,
                        priority=gap.priority.value,
                        status=gap.status.value,
                        label=gap.label,
                        why_needed=gap.why_needed,
                    )
                    for gap in record.measurement_gaps
                ),
                navigation_targets=tuple(
                    RecommendationNavigationVm(
                        primitive_id=target.primitive_id,
                        key=target.key,
                        label=target.label,
                        reason=target.reason,
                        available=target.available,
                    )
                    for target in record.navigation_targets
                ),
                risks=tuple(
                    RecommendationRiskVm(
                        risk_id=risk.risk_id,
                        domain=risk.domain,
                        severity=risk.severity.value,
                        summary=risk.summary,
                        mitigation=risk.mitigation,
                        blocks_escalation=risk.blocks_escalation,
                    )
                    for risk in record.risks
                ),
                missing_data_requests=record.missing_data_requests,
                suggested_next_steps=record.suggested_next_steps,
            )
            for record in state.recommendations.records
        ),
        approvals=tuple(
            ApprovalItemVm(
                action_id=record.action_id,
                action_class=record.action_class.value,
                lifecycle_state=record.lifecycle_state.value,
                session_id=record.session_id,
                source_kind=record.source_kind,
                source_ref=record.source_ref,
                risk_label=record.risk_label,
                justification=record.justification,
                executor_status=record.executor_status,
                requested_at=record.requested_at,
                decision_at=record.decision_at,
                decision_by=record.decision_by,
                decision_reason=record.decision_reason,
                can_request=record.lifecycle_state.value == "preview-ready",
                can_allow=record.lifecycle_state.value == "awaiting-approval",
                can_deny=record.lifecycle_state.value == "awaiting-approval",
                can_execute=(
                    record.lifecycle_state.value == "allowed-once"
                    and bool(record.preview_payload.get("executable"))
                    and record.executor_status == "ready"
                ),
                preview_payload=dict(record.preview_payload),
            )
            for record in select_pending_approval_actions(state)
        ),
    )


def build_session_list_items(
    sessions: tuple[object, ...],
    *,
    active_session_id: str | None,
) -> tuple[SessionListItemVm, ...]:
    return tuple(
        SessionListItemVm(
            session_id=session.session_id,
            title=session.title,
            updated_at=session.updated_at,
            active=session.session_id == active_session_id,
        )
        for session in sessions
    )


def _build_presence_vm(state: UnifiedCompanionState) -> PresenceVm:
    label, tone = _PRESENCE_LABELS[state.assistant.state]
    detail = None
    if state.transport.status is not None:
        detail = state.transport.status.value.message
    return PresenceVm(state=state.assistant.state.value, label=label, detail=detail, tone=tone)


def _build_selector_vm(
    *,
    selection: ModelSelection,
    agent_id: str,
    persona_id: str | None,
    registry: CustomizationRegistry,
    ai_config: AiConfig,
) -> SelectorVm:
    providers = tuple(
        SelectorOptionVm(
            identifier=kind.value,
            label=kind.value.capitalize(),
            detail=ai_config.provider_config(kind).base_url,
            active=kind == selection.provider,
        )
        for kind in ai_config.providers
    )
    agents = tuple(
        SelectorOptionVm(
            identifier=agent.identifier,
            label=agent.display_name,
            detail=agent.description,
            active=agent.identifier == agent_id,
        )
        for agent in registry.list_agents()
    )
    personas = tuple(
        SelectorOptionVm(
            identifier=persona.identifier,
            label=persona.display_name,
            detail=persona.description,
            active=persona.identifier == persona_id,
        )
        for persona in registry.list_personas(agent_identifier=agent_id)
    )
    return SelectorVm(
        provider_options=providers,
        agent_options=agents,
        persona_options=personas,
        current_provider=selection.provider.value,
        current_model=selection.model,
        current_agent_id=agent_id,
        current_persona_id=persona_id,
    )


def _build_chat_vm(snapshot: SessionResumeSnapshot | None) -> ChatVm:
    if snapshot is None:
        return ChatVm(active_session_id=None, session_title=None, messages=())
    return ChatVm(
        active_session_id=snapshot.session.session_id,
        session_title=snapshot.session.title,
        messages=tuple(
            ChatMessageVm(
                message_id=message.message_id,
                role=message.role.value,
                content=message.content,
                state=message.state.value,
                created_at=message.created_at,
                provider=message.provider,
                model=message.model,
                metadata=dict(message.metadata or {}),
            )
            for message in snapshot.messages
        ),
        rolling_summary=snapshot.rolling_summary.synopsis if snapshot.rolling_summary is not None else None,
        handoff_synopsis=snapshot.latest_handoff.synopsis if snapshot.latest_handoff is not None else None,
    )


def _build_telemetry_vm(state: UnifiedCompanionState) -> tuple[TelemetryConstantVm, ...]:
    return tuple(
        TelemetryConstantVm(
            constant_key=observation.value.constant_key,
            label=observation.value.label,
            display_value=observation.value.display_value,
            display_unit=observation.value.display_unit,
            origin=observation.value.origin.value,
            evidence_level=observation.meta.evidence_level.value,
            freshness_ms=observation.meta.freshness_ms,
            note=observation.value.note or None,
        )
        for observation in state.runtime.constants
    )


def _build_software_context_vm(
    state: UnifiedCompanionState,
    ui_snapshot: UiObservationSnapshot | None,
) -> SoftwareContextVm:
    legacy = state.legacy_ui.snapshot.value if state.legacy_ui.snapshot is not None else None
    transport_status = state.transport.status.value if state.transport.status is not None else None
    import_operation = None
    for observation in reversed(state.transport.operations):
        if observation.value.kind == "import-current-box-snapshot":
            import_operation = observation.value
            break
    return SoftwareContextVm(
        box_connection=select_box_connection(state).value,
        original_software_connection=(legacy.main_window_presence.value if legacy is not None else "unknown"),
        session_phase=transport_status.session_phase if transport_status is not None else None,
        transport_message=transport_status.message if transport_status is not None else None,
        sample_count=transport_status.sample_count if transport_status is not None else None,
        import_phase=import_operation.phase if import_operation is not None else None,
        import_message=import_operation.message if import_operation is not None else None,
        import_running=import_operation.running if import_operation is not None else None,
        active_page_key=legacy.active_page_key if legacy is not None else None,
        active_page_label=legacy.active_page_label if legacy is not None else None,
        modal_dialog=legacy.modal_dialog if legacy is not None else None,
        blocking_state=legacy.blocking_state.value if legacy is not None else "unknown",
        blocking_reason=legacy.blocking_reason if legacy is not None else None,
        selected_panel=legacy.selected_panel if legacy is not None else None,
        navigation_primitives=tuple(
            primitive.to_dict() for primitive in (ui_snapshot.navigation_primitives if ui_snapshot is not None else ())
        ),
        fragile_areas=ui_snapshot.fragile_areas if ui_snapshot is not None else (),
    )


def _resolve_selection(
    *,
    state: UnifiedCompanionState,
    session_snapshot: SessionResumeSnapshot | None,
    ai_config: AiConfig,
) -> ModelSelection:
    if state.conversation.selection is not None:
        return state.conversation.selection
    if session_snapshot is not None:
        for message in reversed(session_snapshot.messages):
            if message.provider is not None and message.model is not None:
                return ModelSelection(provider=ai_config.default_selection.provider.__class__(message.provider), model=message.model)
    return ai_config.default_selection


def _resolve_refs(
    *,
    state: UnifiedCompanionState,
    session_snapshot: SessionResumeSnapshot | None,
    registry: CustomizationRegistry,
) -> tuple[str, str | None]:
    if state.conversation.agent_ref is not None:
        agent_id = state.conversation.agent_ref.identifier
        persona_id = state.conversation.persona_ref.identifier if state.conversation.persona_ref is not None else None
        return agent_id, persona_id
    if session_snapshot is not None:
        agent_id = session_snapshot.session.agent_ref.identifier if session_snapshot.session.agent_ref is not None else registry.default_agent_id
        persona_id = session_snapshot.session.persona_ref.identifier if session_snapshot.session.persona_ref is not None else None
        if persona_id is None:
            default_persona = registry.default_persona_ref_for(agent_id)
            persona_id = default_persona.identifier if default_persona is not None else None
        return agent_id, persona_id
    default_agent = registry.default_agent_ref()
    default_persona = registry.default_persona_ref_for(default_agent.identifier)
    return default_agent.identifier, default_persona.identifier if default_persona is not None else None