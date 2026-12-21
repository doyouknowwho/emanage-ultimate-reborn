from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from ..ai.config import ModelSelection, ProviderKind
from ..ai.presence import AssistantState
from ..sessions.context import (
    AgentRef,
    EvidenceLevel,
    ObservationMeta,
    PersonaRef,
    agent_ref_from_dict,
    agent_ref_to_dict,
    observation_meta_from_dict,
    observation_meta_to_dict,
    persona_ref_from_dict,
    persona_ref_to_dict,
)


class ConnectionStatus(StrEnum):
    UNKNOWN = "unknown"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"


class ValueOrigin(StrEnum):
    DIRECT = "direct"
    DECODED = "decoded"
    DERIVED = "derived"
    UNAVAILABLE = "unavailable"


class FrameDirection(StrEnum):
    TX = "tx"
    RX = "rx"


class ProtocolEventKind(StrEnum):
    HANDSHAKE = "handshake"
    POLL = "poll"
    RUNTIME_FRAME = "runtime-frame"
    MAP_READ = "map-read"
    DIAGNOSTIC_TABLE = "diagnostic-table"
    LOG_CHUNK = "log-chunk"


class LiveConstantAvailability(StrEnum):
    LIVE = "live"
    DOCUMENTED_ONLY = "documented-only"
    UNAVAILABLE = "unavailable"


class UiBlockingState(StrEnum):
    CLEAR = "clear"
    MODAL = "modal"
    AMBIGUOUS = "ambiguous"
    UNKNOWN = "unknown"


class ActionClass(StrEnum):
    OBSERVE = "observe"
    NAVIGATE = "navigate"
    PROPOSE_EDIT = "propose-edit"
    VALIDATED_EDIT = "validated-edit"
    HARDWARE_WRITE = "hardware-write"


class ActionLifecycleState(StrEnum):
    DRAFT = "draft"
    PREVIEW_READY = "preview-ready"
    AWAITING_APPROVAL = "awaiting-approval"
    ALLOWED_ONCE = "allowed-once"
    DENIED = "denied"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    EXPIRED = "expired"


_EVIDENCE_RANK = {
    EvidenceLevel.RAW: 0,
    EvidenceLevel.PARTIAL: 1,
    EvidenceLevel.RELIABLE: 2,
}


@dataclass(frozen=True, slots=True)
class ObservationConfidence:
    label: str | None = None
    score: float | None = None
    basis: tuple[str, ...] = ()
    missing_inputs: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "label": self.label,
            "score": self.score,
            "basis": list(self.basis),
            "missing_inputs": list(self.missing_inputs),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object] | None) -> ObservationConfidence | None:
        if raw is None:
            return None
        label = raw.get("label")
        score = raw.get("score")
        return cls(
            label=label if isinstance(label, str) else None,
            score=float(score) if isinstance(score, (int, float)) else None,
            basis=_string_tuple(raw.get("basis")),
            missing_inputs=_string_tuple(raw.get("missing_inputs")),
        )


@dataclass(frozen=True, slots=True)
class StateObservation:
    observation_id: str
    value: object
    meta: ObservationMeta
    confidence: ObservationConfidence | None = None


@dataclass(frozen=True, slots=True)
class TransportStatus:
    bridge_mode: str | None = None
    bridge_available: ConnectionStatus = ConnectionStatus.UNKNOWN
    device_connection: ConnectionStatus = ConnectionStatus.UNKNOWN
    original_software_connection: ConnectionStatus = ConnectionStatus.UNKNOWN
    session_phase: str | None = None
    selector: int | None = None
    message: str | None = None
    sample_count: int | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "bridge_mode": self.bridge_mode,
            "bridge_available": self.bridge_available.value,
            "device_connection": self.device_connection.value,
            "original_software_connection": self.original_software_connection.value,
            "session_phase": self.session_phase,
            "selector": self.selector,
            "message": self.message,
            "sample_count": self.sample_count,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> TransportStatus:
        return cls(
            bridge_mode=_optional_str(raw.get("bridge_mode")),
            bridge_available=_connection_status(raw.get("bridge_available")),
            device_connection=_connection_status(raw.get("device_connection")),
            original_software_connection=_connection_status(raw.get("original_software_connection")),
            session_phase=_optional_str(raw.get("session_phase")),
            selector=_optional_int(raw.get("selector")),
            message=_optional_str(raw.get("message")),
            sample_count=_optional_int(raw.get("sample_count")),
        )


@dataclass(frozen=True, slots=True)
class RawTransportFrame:
    direction: FrameDirection
    summary: str
    hex_payload: str | None = None
    raw_fields: Mapping[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "direction": self.direction.value,
            "summary": self.summary,
            "hex_payload": self.hex_payload,
            "raw_fields": dict(self.raw_fields),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> RawTransportFrame:
        return cls(
            direction=FrameDirection(str(raw.get("direction", FrameDirection.RX.value))),
            summary=str(raw.get("summary", "transport-frame")),
            hex_payload=_optional_str(raw.get("hex_payload")),
            raw_fields=_mapping_copy(raw.get("raw_fields")),
        )


@dataclass(frozen=True, slots=True)
class TransportOperation:
    kind: str
    phase: str
    running: bool
    operation_id: str | None = None
    message: str | None = None
    error: str | None = None
    details: Mapping[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "phase": self.phase,
            "running": self.running,
            "operation_id": self.operation_id,
            "message": self.message,
            "error": self.error,
            "details": dict(self.details),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> TransportOperation:
        return cls(
            kind=str(raw.get("kind", "transport-operation")),
            phase=str(raw.get("phase", "unknown")),
            running=bool(raw.get("running", False)),
            operation_id=_optional_str(raw.get("operation_id")),
            message=_optional_str(raw.get("message")),
            error=_optional_str(raw.get("error")),
            details=_mapping_copy(raw.get("details")),
        )


@dataclass(frozen=True, slots=True)
class DecodedProtocolEvent:
    kind: ProtocolEventKind
    payload: Mapping[str, object] = field(default_factory=dict)
    summary: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind.value,
            "payload": dict(self.payload),
            "summary": self.summary,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> DecodedProtocolEvent:
        return cls(
            kind=ProtocolEventKind(str(raw.get("kind", ProtocolEventKind.RUNTIME_FRAME.value))),
            payload=_mapping_copy(raw.get("payload")),
            summary=_optional_str(raw.get("summary")),
        )


@dataclass(frozen=True, slots=True)
class LiveConstantDefinition:
    constant_key: str
    channel_id: int
    label: str
    label_unit: str | None = None
    display_unit: str | None = None
    display_decimals: int | None = None
    scale_factor: float | None = None
    offset: float | None = None
    record_index: int | None = None
    mapping_status: str | None = None
    scale_status: str | None = None
    availability: LiveConstantAvailability = LiveConstantAvailability.UNAVAILABLE
    live_status: str | None = None
    note: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "constant_key": self.constant_key,
            "channel_id": self.channel_id,
            "label": self.label,
            "label_unit": self.label_unit,
            "display_unit": self.display_unit,
            "display_decimals": self.display_decimals,
            "scale_factor": self.scale_factor,
            "offset": self.offset,
            "record_index": self.record_index,
            "mapping_status": self.mapping_status,
            "scale_status": self.scale_status,
            "availability": self.availability.value,
            "live_status": self.live_status,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> LiveConstantDefinition:
        return cls(
            constant_key=str(raw["constant_key"]),
            channel_id=int(raw["channel_id"]),
            label=str(raw["label"]),
            label_unit=_optional_str(raw.get("label_unit")),
            display_unit=_optional_str(raw.get("display_unit")),
            display_decimals=_optional_int(raw.get("display_decimals")),
            scale_factor=_optional_float(raw.get("scale_factor")),
            offset=_optional_float(raw.get("offset")),
            record_index=_optional_int(raw.get("record_index")),
            mapping_status=_optional_str(raw.get("mapping_status")),
            scale_status=_optional_str(raw.get("scale_status")),
            availability=LiveConstantAvailability(str(raw.get("availability", LiveConstantAvailability.UNAVAILABLE.value))),
            live_status=_optional_str(raw.get("live_status")),
            note=str(raw.get("note", "")),
        )


@dataclass(frozen=True, slots=True)
class LiveConstantValue:
    constant_key: str
    channel_id: int
    label: str
    record_index: int | None
    raw_value: int | float | str | bool | None
    display_value: int | float | str | bool | None
    display_unit: str | None
    availability: LiveConstantAvailability
    origin: ValueOrigin
    mapping_status: str | None = None
    scale_status: str | None = None
    note: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "constant_key": self.constant_key,
            "channel_id": self.channel_id,
            "label": self.label,
            "record_index": self.record_index,
            "raw_value": self.raw_value,
            "display_value": self.display_value,
            "display_unit": self.display_unit,
            "availability": self.availability.value,
            "origin": self.origin.value,
            "mapping_status": self.mapping_status,
            "scale_status": self.scale_status,
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> LiveConstantValue:
        return cls(
            constant_key=str(raw["constant_key"]),
            channel_id=int(raw["channel_id"]),
            label=str(raw["label"]),
            record_index=_optional_int(raw.get("record_index")),
            raw_value=raw.get("raw_value"),
            display_value=raw.get("display_value"),
            display_unit=_optional_str(raw.get("display_unit")),
            availability=LiveConstantAvailability(str(raw.get("availability", LiveConstantAvailability.UNAVAILABLE.value))),
            origin=ValueOrigin(str(raw.get("origin", ValueOrigin.UNAVAILABLE.value))),
            mapping_status=_optional_str(raw.get("mapping_status")),
            scale_status=_optional_str(raw.get("scale_status")),
            note=str(raw.get("note", "")),
        )


@dataclass(frozen=True, slots=True)
class LegacyUiSnapshot:
    main_window_presence: ConnectionStatus = ConnectionStatus.UNKNOWN
    active_page_key: str | None = None
    active_page_label: str | None = None
    modal_dialog: str | None = None
    selected_panel: str | None = None
    blocking_state: UiBlockingState = UiBlockingState.UNKNOWN
    blocking_reason: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "main_window_presence": self.main_window_presence.value,
            "active_page_key": self.active_page_key,
            "active_page_label": self.active_page_label,
            "modal_dialog": self.modal_dialog,
            "selected_panel": self.selected_panel,
            "blocking_state": self.blocking_state.value,
            "blocking_reason": self.blocking_reason,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> LegacyUiSnapshot:
        return cls(
            main_window_presence=_connection_status(raw.get("main_window_presence")),
            active_page_key=_optional_str(raw.get("active_page_key")),
            active_page_label=_optional_str(raw.get("active_page_label")),
            modal_dialog=_optional_str(raw.get("modal_dialog")),
            selected_panel=_optional_str(raw.get("selected_panel")),
            blocking_state=UiBlockingState(str(raw.get("blocking_state", UiBlockingState.UNKNOWN.value))),
            blocking_reason=_optional_str(raw.get("blocking_reason")),
        )


@dataclass(frozen=True, slots=True)
class ConversationDomain:
    active_session_id: str | None = None
    message_count: int = 0
    rolling_summary_id: str | None = None
    context_bundle_id: str | None = None
    selection: ModelSelection | None = None
    agent_ref: AgentRef | None = None
    persona_ref: PersonaRef | None = None
    updated_at: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "active_session_id": self.active_session_id,
            "message_count": self.message_count,
            "rolling_summary_id": self.rolling_summary_id,
            "context_bundle_id": self.context_bundle_id,
            "selection": _selection_to_dict(self.selection),
            "agent_ref": agent_ref_to_dict(self.agent_ref),
            "persona_ref": persona_ref_to_dict(self.persona_ref),
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> ConversationDomain:
        return cls(
            active_session_id=_optional_str(raw.get("active_session_id")),
            message_count=int(raw.get("message_count", 0)),
            rolling_summary_id=_optional_str(raw.get("rolling_summary_id")),
            context_bundle_id=_optional_str(raw.get("context_bundle_id")),
            selection=_selection_from_dict(raw.get("selection")),
            agent_ref=agent_ref_from_dict(raw.get("agent_ref") if isinstance(raw.get("agent_ref"), Mapping) else None),
            persona_ref=persona_ref_from_dict(
                raw.get("persona_ref") if isinstance(raw.get("persona_ref"), Mapping) else None
            ),
            updated_at=_optional_str(raw.get("updated_at")),
        )


@dataclass(frozen=True, slots=True)
class AssistantDomain:
    state: AssistantState = AssistantState.IDLE
    updated_at: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "state": self.state.value,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> AssistantDomain:
        return cls(
            state=AssistantState(str(raw.get("state", AssistantState.IDLE.value))),
            updated_at=_optional_str(raw.get("updated_at")),
        )


class RecommendationKind(StrEnum):
    OBSERVATION = "observation"
    DIAGNOSIS = "diagnosis"
    TUNING_ADVICE = "tuning_advice"
    RELIABILITY_WARNING = "reliability_warning"
    REFUSAL = "refusal"


class AdvisoryNextMode(StrEnum):
    OBSERVE_ONLY = "observe_only"
    REQUEST_DATA = "request_data"
    CONSERVATIVE_ADVICE_ONLY = "conservative_advice_only"
    STRONGER_CLAIM_ALLOWED = "stronger_claim_allowed"


class MeasurementPriority(StrEnum):
    BLOCKING = "blocking"
    IMPORTANT = "important"
    SUPPORTING = "supporting"


class MeasurementStatus(StrEnum):
    MISSING = "missing"
    STALE = "stale"
    UNAVAILABLE_LIVE = "unavailable_live"
    OPERATOR_INPUT_REQUIRED = "operator_input_required"
    PRESENT = "present"


class RecommendationRiskSeverity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


@dataclass(frozen=True, slots=True)
class MeasurementGap:
    measurement_id: str
    domain: str
    priority: MeasurementPriority
    status: MeasurementStatus
    label: str
    why_needed: str
    required_for: tuple[str, ...] = ()
    suggested_source: str | None = None
    related_constant_keys: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "measurement_id": self.measurement_id,
            "domain": self.domain,
            "priority": self.priority.value,
            "status": self.status.value,
            "label": self.label,
            "why_needed": self.why_needed,
            "required_for": list(self.required_for),
            "suggested_source": self.suggested_source,
            "related_constant_keys": list(self.related_constant_keys),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> "MeasurementGap":
        return cls(
            measurement_id=str(raw["measurement_id"]),
            domain=str(raw.get("domain", "unknown")),
            priority=MeasurementPriority(str(raw.get("priority", MeasurementPriority.IMPORTANT.value))),
            status=MeasurementStatus(str(raw.get("status", MeasurementStatus.MISSING.value))),
            label=str(raw.get("label", raw["measurement_id"])),
            why_needed=str(raw.get("why_needed", "Measurement requirement not specified.")),
            required_for=_string_tuple(raw.get("required_for")),
            suggested_source=_optional_str(raw.get("suggested_source")),
            related_constant_keys=_string_tuple(raw.get("related_constant_keys")),
        )


@dataclass(frozen=True, slots=True)
class RecommendationNavigationTarget:
    primitive_id: str
    key: str
    label: str
    reason: str
    available: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "primitive_id": self.primitive_id,
            "key": self.key,
            "label": self.label,
            "reason": self.reason,
            "available": self.available,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> "RecommendationNavigationTarget":
        return cls(
            primitive_id=str(raw["primitive_id"]),
            key=str(raw.get("key", raw["primitive_id"])),
            label=str(raw.get("label", raw.get("key", raw["primitive_id"]))),
            reason=str(raw.get("reason", "Operator navigation target.")),
            available=bool(raw.get("available", True)),
        )


@dataclass(frozen=True, slots=True)
class RecommendationRisk:
    risk_id: str
    domain: str
    severity: RecommendationRiskSeverity
    summary: str
    mitigation: str | None = None
    blocks_escalation: bool = False
    triggered_by_observation_ids: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "risk_id": self.risk_id,
            "domain": self.domain,
            "severity": self.severity.value,
            "summary": self.summary,
            "mitigation": self.mitigation,
            "blocks_escalation": self.blocks_escalation,
            "triggered_by_observation_ids": list(self.triggered_by_observation_ids),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> "RecommendationRisk":
        return cls(
            risk_id=str(raw["risk_id"]),
            domain=str(raw.get("domain", "unknown")),
            severity=RecommendationRiskSeverity(
                str(raw.get("severity", RecommendationRiskSeverity.MEDIUM.value))
            ),
            summary=str(raw.get("summary", "Unspecified risk.")),
            mitigation=_optional_str(raw.get("mitigation")),
            blocks_escalation=bool(raw.get("blocks_escalation", False)),
            triggered_by_observation_ids=_string_tuple(raw.get("triggered_by_observation_ids")),
        )


@dataclass(frozen=True, slots=True)
class RecommendationRecord:
    recommendation_id: str
    created_at: str
    rationale: str
    kind: RecommendationKind = RecommendationKind.OBSERVATION
    source_agent_id: str | None = None
    source_persona_id: str | None = None
    linked_observation_ids: tuple[str, ...] = ()
    certainty_label: str | None = None
    confidence_label: str | None = None
    confidence: ObservationConfidence | None = None
    evidence_floor: EvidenceLevel | None = None
    guardrail_state: str | None = None
    next_allowed_mode: AdvisoryNextMode | None = None
    measurement_gaps: tuple[MeasurementGap, ...] = ()
    navigation_targets: tuple[RecommendationNavigationTarget, ...] = ()
    risks: tuple[RecommendationRisk, ...] = ()
    missing_data_requests: tuple[str, ...] = ()
    suggested_next_steps: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "recommendation_id": self.recommendation_id,
            "created_at": self.created_at,
            "rationale": self.rationale,
            "kind": self.kind.value,
            "source_agent_id": self.source_agent_id,
            "source_persona_id": self.source_persona_id,
            "linked_observation_ids": list(self.linked_observation_ids),
            "certainty_label": self.certainty_label,
            "confidence_label": self.confidence_label,
            "confidence": None if self.confidence is None else self.confidence.to_dict(),
            "evidence_floor": None if self.evidence_floor is None else self.evidence_floor.value,
            "guardrail_state": self.guardrail_state,
            "next_allowed_mode": None if self.next_allowed_mode is None else self.next_allowed_mode.value,
            "measurement_gaps": [gap.to_dict() for gap in self.measurement_gaps],
            "navigation_targets": [target.to_dict() for target in self.navigation_targets],
            "risks": [risk.to_dict() for risk in self.risks],
            "missing_data_requests": list(self.missing_data_requests),
            "suggested_next_steps": list(self.suggested_next_steps),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> RecommendationRecord:
        return cls(
            recommendation_id=str(raw["recommendation_id"]),
            created_at=str(raw["created_at"]),
            rationale=str(raw["rationale"]),
            kind=RecommendationKind(str(raw.get("kind", RecommendationKind.OBSERVATION.value))),
            source_agent_id=_optional_str(raw.get("source_agent_id")),
            source_persona_id=_optional_str(raw.get("source_persona_id")),
            linked_observation_ids=_string_tuple(raw.get("linked_observation_ids")),
            certainty_label=_optional_str(raw.get("certainty_label")),
            confidence_label=_optional_str(raw.get("confidence_label")),
            confidence=ObservationConfidence.from_dict(
                raw.get("confidence") if isinstance(raw.get("confidence"), Mapping) else None
            ),
            evidence_floor=(
                EvidenceLevel(str(raw.get("evidence_floor")))
                if isinstance(raw.get("evidence_floor"), str)
                else None
            ),
            guardrail_state=_optional_str(raw.get("guardrail_state")),
            next_allowed_mode=(
                AdvisoryNextMode(str(raw.get("next_allowed_mode")))
                if isinstance(raw.get("next_allowed_mode"), str)
                else None
            ),
            measurement_gaps=tuple(
                MeasurementGap.from_dict(item) for item in _mapping_sequence(raw.get("measurement_gaps"))
            ),
            navigation_targets=tuple(
                RecommendationNavigationTarget.from_dict(item)
                for item in _mapping_sequence(raw.get("navigation_targets"))
            ),
            risks=tuple(RecommendationRisk.from_dict(item) for item in _mapping_sequence(raw.get("risks"))),
            missing_data_requests=_string_tuple(raw.get("missing_data_requests")),
            suggested_next_steps=_string_tuple(raw.get("suggested_next_steps")),
        )


@dataclass(frozen=True, slots=True)
class PendingActionRecord:
    action_id: str
    action_class: ActionClass
    lifecycle_state: ActionLifecycleState
    created_at: str
    session_id: str | None = None
    source_kind: str | None = None
    source_ref: str | None = None
    preview_payload: Mapping[str, object] = field(default_factory=dict)
    justification: str | None = None
    risk_label: str | None = None
    requested_at: str | None = None
    requested_by: str | None = None
    decision_at: str | None = None
    decision_by: str | None = None
    decision_reason: str | None = None
    executor_status: str | None = None
    dedupe_key: str | None = None
    updated_at: str | None = None
    execution_result: Mapping[str, object] | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "action_id": self.action_id,
            "action_class": self.action_class.value,
            "lifecycle_state": self.lifecycle_state.value,
            "created_at": self.created_at,
            "session_id": self.session_id,
            "source_kind": self.source_kind,
            "source_ref": self.source_ref,
            "preview_payload": dict(self.preview_payload),
            "justification": self.justification,
            "risk_label": self.risk_label,
            "requested_at": self.requested_at,
            "requested_by": self.requested_by,
            "decision_at": self.decision_at,
            "decision_by": self.decision_by,
            "decision_reason": self.decision_reason,
            "executor_status": self.executor_status,
            "dedupe_key": self.dedupe_key,
            "updated_at": self.updated_at,
            "execution_result": None if self.execution_result is None else dict(self.execution_result),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> PendingActionRecord:
        execution_result = raw.get("execution_result")
        return cls(
            action_id=str(raw["action_id"]),
            action_class=ActionClass(str(raw.get("action_class", ActionClass.OBSERVE.value))),
            lifecycle_state=ActionLifecycleState(
                str(raw.get("lifecycle_state", ActionLifecycleState.DRAFT.value))
            ),
            created_at=str(raw["created_at"]),
            session_id=_optional_str(raw.get("session_id")),
            source_kind=_optional_str(raw.get("source_kind")),
            source_ref=_optional_str(raw.get("source_ref")),
            preview_payload=_mapping_copy(raw.get("preview_payload")),
            justification=_optional_str(raw.get("justification")),
            risk_label=_optional_str(raw.get("risk_label")),
            requested_at=_optional_str(raw.get("requested_at")),
            requested_by=_optional_str(raw.get("requested_by")),
            decision_at=_optional_str(raw.get("decision_at")),
            decision_by=_optional_str(raw.get("decision_by")),
            decision_reason=_optional_str(raw.get("decision_reason")),
            executor_status=_optional_str(raw.get("executor_status")),
            dedupe_key=_optional_str(raw.get("dedupe_key")),
            updated_at=_optional_str(raw.get("updated_at")),
            execution_result=_mapping_copy(execution_result) if isinstance(execution_result, Mapping) else None,
        )


@dataclass(frozen=True, slots=True)
class TransportDomain:
    status: StateObservation | None = None
    recent_frames: tuple[StateObservation, ...] = ()
    anomalies: tuple[StateObservation, ...] = ()
    operations: tuple[StateObservation, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "status": state_observation_to_dict(self.status, lambda value: _expect_type(value, TransportStatus).to_dict()),
            "recent_frames": [
                state_observation_to_dict(observation, lambda value: _expect_type(value, RawTransportFrame).to_dict())
                for observation in self.recent_frames
            ],
            "anomalies": [state_observation_to_dict(observation, str) for observation in self.anomalies],
            "operations": [
                state_observation_to_dict(observation, lambda value: _expect_type(value, TransportOperation).to_dict())
                for observation in self.operations
            ],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> TransportDomain:
        return cls(
            status=state_observation_from_dict(
                raw.get("status"),
                lambda value: TransportStatus.from_dict(_require_mapping(value, "transport.status.value")),
            ),
            recent_frames=tuple(
                state_observation_from_dict(
                    item,
                    lambda value: RawTransportFrame.from_dict(_require_mapping(value, "transport.recent_frames.value")),
                )
                for item in _mapping_sequence(raw.get("recent_frames"))
            ),
            anomalies=tuple(
                state_observation_from_dict(item, lambda value: str(value)) for item in _mapping_sequence(raw.get("anomalies"))
            ),
            operations=tuple(
                state_observation_from_dict(
                    item,
                    lambda value: TransportOperation.from_dict(_require_mapping(value, "transport.operations.value")),
                )
                for item in _mapping_sequence(raw.get("operations"))
            ),
        )


@dataclass(frozen=True, slots=True)
class ProtocolDomain:
    events: tuple[StateObservation, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "events": [
                state_observation_to_dict(observation, lambda value: _expect_type(value, DecodedProtocolEvent).to_dict())
                for observation in self.events
            ]
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> ProtocolDomain:
        return cls(
            events=tuple(
                state_observation_from_dict(
                    item,
                    lambda value: DecodedProtocolEvent.from_dict(_require_mapping(value, "protocol.events.value")),
                )
                for item in _mapping_sequence(raw.get("events"))
            )
        )


@dataclass(frozen=True, slots=True)
class RuntimeDomain:
    catalog: tuple[StateObservation, ...] = ()
    constants: tuple[StateObservation, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "catalog": [
                state_observation_to_dict(observation, lambda value: _expect_type(value, LiveConstantDefinition).to_dict())
                for observation in self.catalog
            ],
            "constants": [
                state_observation_to_dict(observation, lambda value: _expect_type(value, LiveConstantValue).to_dict())
                for observation in self.constants
            ],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> RuntimeDomain:
        return cls(
            catalog=tuple(
                state_observation_from_dict(
                    item,
                    lambda value: LiveConstantDefinition.from_dict(_require_mapping(value, "runtime.catalog.value")),
                )
                for item in _mapping_sequence(raw.get("catalog"))
            ),
            constants=tuple(
                state_observation_from_dict(
                    item,
                    lambda value: LiveConstantValue.from_dict(_require_mapping(value, "runtime.constants.value")),
                )
                for item in _mapping_sequence(raw.get("constants"))
            ),
        )


@dataclass(frozen=True, slots=True)
class LegacyUiDomain:
    snapshot: StateObservation | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "snapshot": state_observation_to_dict(
                self.snapshot,
                lambda value: _expect_type(value, LegacyUiSnapshot).to_dict(),
            )
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> LegacyUiDomain:
        return cls(
            snapshot=state_observation_from_dict(
                raw.get("snapshot"),
                lambda value: LegacyUiSnapshot.from_dict(_require_mapping(value, "legacy_ui.snapshot.value")),
            )
        )


@dataclass(frozen=True, slots=True)
class RecommendationDomain:
    records: tuple[RecommendationRecord, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {"records": [record.to_dict() for record in self.records]}

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> RecommendationDomain:
        return cls(
            records=tuple(
                RecommendationRecord.from_dict(item) for item in _mapping_sequence(raw.get("records"))
            )
        )


@dataclass(frozen=True, slots=True)
class PendingActionsDomain:
    records: tuple[PendingActionRecord, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {"records": [record.to_dict() for record in self.records]}

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> PendingActionsDomain:
        return cls(
            records=tuple(PendingActionRecord.from_dict(item) for item in _mapping_sequence(raw.get("records")))
        )


@dataclass(frozen=True, slots=True)
class UnifiedCompanionState:
    schema_version: int = 1
    conversation: ConversationDomain = field(default_factory=ConversationDomain)
    assistant: AssistantDomain = field(default_factory=AssistantDomain)
    transport: TransportDomain = field(default_factory=TransportDomain)
    protocol: ProtocolDomain = field(default_factory=ProtocolDomain)
    runtime: RuntimeDomain = field(default_factory=RuntimeDomain)
    legacy_ui: LegacyUiDomain = field(default_factory=LegacyUiDomain)
    recommendations: RecommendationDomain = field(default_factory=RecommendationDomain)
    pending_actions: PendingActionsDomain = field(default_factory=PendingActionsDomain)

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "conversation": self.conversation.to_dict(),
            "assistant": self.assistant.to_dict(),
            "transport": self.transport.to_dict(),
            "protocol": self.protocol.to_dict(),
            "runtime": self.runtime.to_dict(),
            "legacy_ui": self.legacy_ui.to_dict(),
            "recommendations": self.recommendations.to_dict(),
            "pending_actions": self.pending_actions.to_dict(),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> UnifiedCompanionState:
        return cls(
            schema_version=int(raw.get("schema_version", 1)),
            conversation=ConversationDomain.from_dict(_require_mapping(raw.get("conversation", {}), "conversation")),
            assistant=AssistantDomain.from_dict(_require_mapping(raw.get("assistant", {}), "assistant")),
            transport=TransportDomain.from_dict(_require_mapping(raw.get("transport", {}), "transport")),
            protocol=ProtocolDomain.from_dict(_require_mapping(raw.get("protocol", {}), "protocol")),
            runtime=RuntimeDomain.from_dict(_require_mapping(raw.get("runtime", {}), "runtime")),
            legacy_ui=LegacyUiDomain.from_dict(_require_mapping(raw.get("legacy_ui", {}), "legacy_ui")),
            recommendations=RecommendationDomain.from_dict(
                _require_mapping(raw.get("recommendations", {}), "recommendations")
            ),
            pending_actions=PendingActionsDomain.from_dict(
                _require_mapping(raw.get("pending_actions", {}), "pending_actions")
            ),
        )


def state_observation_to_dict(
    observation: StateObservation | None,
    encode_value: Callable[[object], object],
) -> dict[str, object] | None:
    if observation is None:
        return None
    return {
        "observation_id": observation.observation_id,
        "value": encode_value(observation.value),
        "meta": observation_meta_to_dict(observation.meta),
        "confidence": None if observation.confidence is None else observation.confidence.to_dict(),
    }


def state_observation_from_dict(
    raw: object,
    decode_value: Callable[[object], object],
) -> StateObservation | None:
    if not isinstance(raw, Mapping):
        return None
    meta_raw = raw.get("meta")
    if not isinstance(meta_raw, Mapping):
        return None
    observation_id = raw.get("observation_id")
    if not isinstance(observation_id, str) or not observation_id:
        return None
    return StateObservation(
        observation_id=observation_id,
        value=decode_value(raw.get("value")),
        meta=observation_meta_from_dict(meta_raw),
        confidence=ObservationConfidence.from_dict(raw.get("confidence") if isinstance(raw.get("confidence"), Mapping) else None),
    )


def merge_evidence_floor(levels: Sequence[EvidenceLevel]) -> EvidenceLevel:
    if not levels:
        return EvidenceLevel.RAW
    return min(levels, key=lambda level: _EVIDENCE_RANK[level])


def infer_channel_evidence(mapping_status: str | None, scale_status: str | None) -> EvidenceLevel:
    if scale_status == "raw":
        return EvidenceLevel.RAW
    if mapping_status == "confirmed" and scale_status == "confirmed":
        return EvidenceLevel.RELIABLE
    if mapping_status == "correlation-partial" or scale_status == "correlation-partial":
        return EvidenceLevel.PARTIAL
    if mapping_status == "confirmed" or scale_status == "confirmed":
        return EvidenceLevel.PARTIAL
    return EvidenceLevel.RAW


def confidence_from_evidence(
    evidence_level: EvidenceLevel,
    *,
    basis: Sequence[str] = (),
    missing_inputs: Sequence[str] = (),
) -> ObservationConfidence:
    mapping = {
        EvidenceLevel.RELIABLE: ("high", 0.9),
        EvidenceLevel.PARTIAL: ("medium", 0.6),
        EvidenceLevel.RAW: ("low", 0.25),
    }
    label, score = mapping[evidence_level]
    return ObservationConfidence(
        label=label,
        score=score,
        basis=tuple(item for item in basis if item),
        missing_inputs=tuple(item for item in missing_inputs if item),
    )


def constant_key_for_channel(channel_id: int) -> str:
    return f"channel:{channel_id}"


def _selection_to_dict(selection: ModelSelection | None) -> dict[str, object] | None:
    if selection is None:
        return None
    return {
        "provider": selection.provider.value,
        "model": selection.model,
    }


def _selection_from_dict(raw: object) -> ModelSelection | None:
    if not isinstance(raw, Mapping):
        return None
    provider = raw.get("provider")
    model = raw.get("model")
    if not isinstance(provider, str) or not isinstance(model, str) or not model.strip():
        return None
    return ModelSelection(provider=ProviderKind(provider), model=model)


def _connection_status(value: object) -> ConnectionStatus:
    if isinstance(value, bool):
        return ConnectionStatus.CONNECTED if value else ConnectionStatus.DISCONNECTED
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {status.value for status in ConnectionStatus}:
            return ConnectionStatus(normalized)
    return ConnectionStatus.UNKNOWN


def _expect_type(value: object, expected_type: type[object]) -> object:
    if not isinstance(value, expected_type):
        raise TypeError(f"Expected value of type {expected_type.__name__}, got {type(value).__name__}.")
    return value


def _mapping_copy(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): item for key, item in value.items()}


def _mapping_sequence(value: object) -> tuple[Mapping[str, object], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    result: list[Mapping[str, object]] = []
    for item in value:
        if isinstance(item, Mapping):
            result.append(item)
    return tuple(result)


def _optional_float(value: object) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    return None


def _optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _require_mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be a mapping.")
    return value


def _string_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    return tuple(item for item in value if isinstance(item, str))