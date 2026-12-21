from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4

from ..ai.messages import ChatRole, TokenUsage
from .context import AgentRef, ContextBundle, PersonaRef


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_identifier(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


class MessageState(StrEnum):
    COMPLETE = "complete"
    STREAMING = "streaming"
    FAILED = "failed"
    ABANDONED = "abandoned"


@dataclass(frozen=True)
class ConversationSession:
    session_id: str
    title: str
    created_at: str
    updated_at: str
    agent_ref: AgentRef | None = None
    persona_ref: PersonaRef | None = None


@dataclass(frozen=True)
class SessionMessage:
    message_id: str
    session_id: str
    sequence_no: int
    role: ChatRole
    content: str
    state: MessageState
    created_at: str
    updated_at: str
    provider: str | None = None
    model: str | None = None
    usage: TokenUsage | None = None
    context_bundle_id: str | None = None
    error_text: str | None = None
    metadata: Mapping[str, object] | None = None


@dataclass(frozen=True)
class RollingSummary:
    summary_id: str
    session_id: str
    created_at: str
    schema_version: int
    up_to_sequence: int
    synopsis: str
    stable_facts: tuple[str, ...] = field(default_factory=tuple)
    open_threads: tuple[str, ...] = field(default_factory=tuple)
    context_bundle_id: str | None = None


@dataclass(frozen=True)
class SessionHandoff:
    handoff_id: str
    session_id: str
    created_at: str
    schema_version: int
    synopsis: str
    stable_facts: tuple[str, ...] = field(default_factory=tuple)
    open_threads: tuple[str, ...] = field(default_factory=tuple)
    context_bundle_id: str | None = None
    agent_ref: AgentRef | None = None
    persona_ref: PersonaRef | None = None
    last_message_sequence: int = 0


@dataclass(frozen=True)
class SessionResumeSnapshot:
    session: ConversationSession
    messages: tuple[SessionMessage, ...]
    latest_context_bundle: ContextBundle | None = None
    rolling_summary: RollingSummary | None = None
    latest_handoff: SessionHandoff | None = None


@dataclass(frozen=True)
class ConversationStreamEvent:
    session_id: str
    message_id: str
    payload: object