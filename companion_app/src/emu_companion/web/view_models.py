from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class SelectorOptionVm:
    identifier: str
    label: str
    detail: str | None = None
    active: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "identifier": self.identifier,
            "label": self.label,
            "detail": self.detail,
            "active": self.active,
        }


@dataclass(frozen=True, slots=True)
class PresenceVm:
    state: str
    label: str
    detail: str | None = None
    tone: str = "neutral"

    def to_dict(self) -> dict[str, object]:
        return {
            "state": self.state,
            "label": self.label,
            "detail": self.detail,
            "tone": self.tone,
        }


@dataclass(frozen=True, slots=True)
class SessionListItemVm:
    session_id: str
    title: str
    updated_at: str
    active: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "session_id": self.session_id,
            "title": self.title,
            "updated_at": self.updated_at,
            "active": self.active,
        }


@dataclass(frozen=True, slots=True)
class ChatMessageVm:
    message_id: str
    role: str
    content: str
    state: str
    created_at: str
    provider: str | None = None
    model: str | None = None
    metadata: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "message_id": self.message_id,
            "role": self.role,
            "content": self.content,
            "state": self.state,
            "created_at": self.created_at,
            "provider": self.provider,
            "model": self.model,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class ChatVm:
    active_session_id: str | None
    session_title: str | None
    messages: tuple[ChatMessageVm, ...]
    rolling_summary: str | None = None
    handoff_synopsis: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "active_session_id": self.active_session_id,
            "session_title": self.session_title,
            "messages": [message.to_dict() for message in self.messages],
            "rolling_summary": self.rolling_summary,
            "handoff_synopsis": self.handoff_synopsis,
        }


@dataclass(frozen=True, slots=True)
class TelemetryConstantVm:
    constant_key: str
    label: str
    display_value: object
    display_unit: str | None
    origin: str
    evidence_level: str
    freshness_ms: int | None
    note: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "constant_key": self.constant_key,
            "label": self.label,
            "display_value": self.display_value,
            "display_unit": self.display_unit,
            "origin": self.origin,
            "evidence_level": self.evidence_level,
            "freshness_ms": self.freshness_ms,
            "note": self.note,
        }


@dataclass(frozen=True, slots=True)
class SoftwareContextVm:
    box_connection: str
    original_software_connection: str
    session_phase: str | None
    transport_message: str | None
    sample_count: int | None
    import_phase: str | None
    import_message: str | None
    import_running: bool | None
    active_page_key: str | None
    active_page_label: str | None
    modal_dialog: str | None
    blocking_state: str
    blocking_reason: str | None
    selected_panel: str | None
    navigation_primitives: tuple[dict[str, object], ...] = ()
    fragile_areas: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "box_connection": self.box_connection,
            "original_software_connection": self.original_software_connection,
            "session_phase": self.session_phase,
            "transport_message": self.transport_message,
            "sample_count": self.sample_count,
            "import_phase": self.import_phase,
            "import_message": self.import_message,
            "import_running": self.import_running,
            "active_page_key": self.active_page_key,
            "active_page_label": self.active_page_label,
            "modal_dialog": self.modal_dialog,
            "blocking_state": self.blocking_state,
            "blocking_reason": self.blocking_reason,
            "selected_panel": self.selected_panel,
            "navigation_primitives": [dict(item) for item in self.navigation_primitives],
            "fragile_areas": list(self.fragile_areas),
        }


@dataclass(frozen=True, slots=True)
class RecommendationGapVm:
    measurement_id: str
    domain: str
    priority: str
    status: str
    label: str
    why_needed: str

    def to_dict(self) -> dict[str, object]:
        return {
            "measurement_id": self.measurement_id,
            "domain": self.domain,
            "priority": self.priority,
            "status": self.status,
            "label": self.label,
            "why_needed": self.why_needed,
        }


@dataclass(frozen=True, slots=True)
class RecommendationNavigationVm:
    primitive_id: str
    key: str
    label: str
    reason: str
    available: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "primitive_id": self.primitive_id,
            "key": self.key,
            "label": self.label,
            "reason": self.reason,
            "available": self.available,
        }


@dataclass(frozen=True, slots=True)
class RecommendationRiskVm:
    risk_id: str
    domain: str
    severity: str
    summary: str
    mitigation: str | None
    blocks_escalation: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "risk_id": self.risk_id,
            "domain": self.domain,
            "severity": self.severity,
            "summary": self.summary,
            "mitigation": self.mitigation,
            "blocks_escalation": self.blocks_escalation,
        }


@dataclass(frozen=True, slots=True)
class RecommendationVm:
    recommendation_id: str
    kind: str
    rationale: str
    certainty_label: str | None
    confidence_label: str | None
    evidence_floor: str | None
    guardrail_state: str | None
    next_allowed_mode: str | None
    measurement_gaps: tuple[RecommendationGapVm, ...]
    navigation_targets: tuple[RecommendationNavigationVm, ...]
    risks: tuple[RecommendationRiskVm, ...]
    missing_data_requests: tuple[str, ...]
    suggested_next_steps: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "recommendation_id": self.recommendation_id,
            "kind": self.kind,
            "rationale": self.rationale,
            "certainty_label": self.certainty_label,
            "confidence_label": self.confidence_label,
            "evidence_floor": self.evidence_floor,
            "guardrail_state": self.guardrail_state,
            "next_allowed_mode": self.next_allowed_mode,
            "measurement_gaps": [gap.to_dict() for gap in self.measurement_gaps],
            "navigation_targets": [target.to_dict() for target in self.navigation_targets],
            "risks": [risk.to_dict() for risk in self.risks],
            "missing_data_requests": list(self.missing_data_requests),
            "suggested_next_steps": list(self.suggested_next_steps),
        }


@dataclass(frozen=True, slots=True)
class ApprovalItemVm:
    action_id: str
    action_class: str
    lifecycle_state: str
    session_id: str | None
    source_kind: str | None
    source_ref: str | None
    risk_label: str | None
    justification: str | None
    executor_status: str | None
    requested_at: str | None
    decision_at: str | None
    decision_by: str | None
    decision_reason: str | None
    can_request: bool
    can_allow: bool
    can_deny: bool
    can_execute: bool
    preview_payload: dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "action_id": self.action_id,
            "action_class": self.action_class,
            "lifecycle_state": self.lifecycle_state,
            "session_id": self.session_id,
            "source_kind": self.source_kind,
            "source_ref": self.source_ref,
            "risk_label": self.risk_label,
            "justification": self.justification,
            "executor_status": self.executor_status,
            "requested_at": self.requested_at,
            "decision_at": self.decision_at,
            "decision_by": self.decision_by,
            "decision_reason": self.decision_reason,
            "can_request": self.can_request,
            "can_allow": self.can_allow,
            "can_deny": self.can_deny,
            "can_execute": self.can_execute,
            "preview_payload": dict(self.preview_payload),
        }


@dataclass(frozen=True, slots=True)
class SelectorVm:
    provider_options: tuple[SelectorOptionVm, ...]
    agent_options: tuple[SelectorOptionVm, ...]
    persona_options: tuple[SelectorOptionVm, ...]
    current_provider: str | None
    current_model: str | None
    current_agent_id: str | None
    current_persona_id: str | None

    def to_dict(self) -> dict[str, object]:
        return {
            "provider_options": [option.to_dict() for option in self.provider_options],
            "agent_options": [option.to_dict() for option in self.agent_options],
            "persona_options": [option.to_dict() for option in self.persona_options],
            "current_provider": self.current_provider,
            "current_model": self.current_model,
            "current_agent_id": self.current_agent_id,
            "current_persona_id": self.current_persona_id,
        }


@dataclass(frozen=True, slots=True)
class ShellVm:
    presence: PresenceVm
    selectors: SelectorVm
    sessions: tuple[SessionListItemVm, ...]
    chat: ChatVm
    telemetry: tuple[TelemetryConstantVm, ...]
    software_context: SoftwareContextVm
    recommendations: tuple[RecommendationVm, ...]
    approvals: tuple[ApprovalItemVm, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "presence": self.presence.to_dict(),
            "selectors": self.selectors.to_dict(),
            "sessions": [session.to_dict() for session in self.sessions],
            "chat": self.chat.to_dict(),
            "telemetry": [constant.to_dict() for constant in self.telemetry],
            "software_context": self.software_context.to_dict(),
            "recommendations": [recommendation.to_dict() for recommendation in self.recommendations],
            "approvals": [approval.to_dict() for approval in self.approvals],
        }