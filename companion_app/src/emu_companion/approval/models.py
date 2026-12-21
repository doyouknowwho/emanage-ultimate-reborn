from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import uuid4

from ..state import ActionClass


class ApprovalAuditEventType(StrEnum):
    PREVIEW_CREATED = "preview_created"
    APPROVAL_REQUESTED = "approval_requested"
    ALLOWED_ONCE = "allowed_once"
    DENIED = "denied"
    EXECUTION_STARTED = "execution_started"
    EXECUTION_COMPLETED = "execution_completed"
    EXECUTION_FAILED = "execution_failed"
    EXPIRED = "expired"
    PROPOSAL_REJECTED = "proposal_rejected"


@dataclass(frozen=True, slots=True)
class ApprovalAuditEvent:
    event_id: str
    action_id: str
    session_id: str | None
    event_type: ApprovalAuditEventType
    created_at: str
    actor: str
    note: str | None = None
    details: Mapping[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "event_id": self.event_id,
            "action_id": self.action_id,
            "session_id": self.session_id,
            "event_type": self.event_type.value,
            "created_at": self.created_at,
            "actor": self.actor,
            "note": self.note,
            "details": dict(self.details),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> "ApprovalAuditEvent":
        return cls(
            event_id=str(raw["event_id"]),
            action_id=str(raw["action_id"]),
            session_id=_optional_str(raw.get("session_id")),
            event_type=ApprovalAuditEventType(str(raw.get("event_type", ApprovalAuditEventType.PREVIEW_CREATED.value))),
            created_at=str(raw["created_at"]),
            actor=str(raw.get("actor", "system")),
            note=_optional_str(raw.get("note")),
            details=_mapping_copy(raw.get("details")),
        )


@dataclass(frozen=True, slots=True)
class ActionProposalPreview:
    action_class: ActionClass
    intent: str
    target_ref: str
    justification: str
    risk_label: str
    comparison_mode: str | None = None
    comparison_rows: tuple[Mapping[str, object], ...] = ()
    known_unknowns: tuple[str, ...] = ()
    source_ref: str | None = None
    current_context: Mapping[str, object] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> "ActionProposalPreview":
        return cls(
            action_class=ActionClass(str(raw.get("action_class", ActionClass.PROPOSE_EDIT.value))),
            intent=str(raw["intent"]),
            target_ref=str(raw["target_ref"]),
            justification=str(raw["justification"]),
            risk_label=str(raw.get("risk_label", "medium")),
            comparison_mode=_optional_str(raw.get("comparison_mode")),
            comparison_rows=_mapping_sequence(raw.get("comparison_rows")),
            known_unknowns=_string_tuple(raw.get("known_unknowns")),
            source_ref=_optional_str(raw.get("source_ref")),
            current_context=_mapping_copy(raw.get("current_context")),
        )


def new_audit_event(
    *,
    action_id: str,
    session_id: str | None,
    event_type: ApprovalAuditEventType,
    created_at: str,
    actor: str,
    note: str | None = None,
    details: Mapping[str, object] | None = None,
) -> ApprovalAuditEvent:
    return ApprovalAuditEvent(
        event_id=f"audit_{uuid4().hex}",
        action_id=action_id,
        session_id=session_id,
        event_type=event_type,
        created_at=created_at,
        actor=actor,
        note=note,
        details=dict(details or {}),
    )


def _mapping_copy(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): item for key, item in value.items()}


def _mapping_sequence(value: object) -> tuple[Mapping[str, object], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    rows: list[Mapping[str, object]] = []
    for item in value:
        if isinstance(item, Mapping):
            rows.append(item)
    return tuple(rows)


def _optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _string_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    return tuple(item for item in value if isinstance(item, str))