from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Protocol

from ..ai.config import ModelSelection
from ..ai.messages import TokenUsage
from ..approval.models import ApprovalAuditEvent
from .context import AgentRef, ContextBundle, PersonaRef
from .models import ConversationSession, MessageState, RollingSummary, SessionHandoff, SessionMessage, SessionResumeSnapshot


class ConversationStore(Protocol):
    def create_session(
        self,
        *,
        title: str | None = None,
        agent_ref: AgentRef | None = None,
        persona_ref: PersonaRef | None = None,
    ) -> ConversationSession: ...

    def get_session(self, session_id: str) -> ConversationSession: ...

    def list_sessions(self, *, limit: int = 50) -> Sequence[ConversationSession]: ...

    def update_session_refs(
        self,
        session_id: str,
        *,
        agent_ref: AgentRef | None = None,
        persona_ref: PersonaRef | None = None,
    ) -> ConversationSession: ...

    def append_user_message(
        self,
        session_id: str,
        *,
        content: str,
        context_bundle_id: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> SessionMessage: ...

    def create_assistant_message(
        self,
        session_id: str,
        *,
        selection: ModelSelection,
        context_bundle_id: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> SessionMessage: ...

    def checkpoint_assistant_message(self, message_id: str, *, content: str) -> SessionMessage: ...

    def finalize_assistant_message(
        self,
        message_id: str,
        *,
        content: str,
        state: MessageState,
        usage: TokenUsage | None = None,
        error_text: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> SessionMessage: ...

    def mark_abandoned_streams(self, session_id: str) -> int: ...

    def load_messages(self, session_id: str, *, limit: int | None = None) -> Sequence[SessionMessage]: ...

    def save_context_bundle(self, session_id: str, bundle: ContextBundle) -> ContextBundle: ...

    def latest_context_bundle(self, session_id: str) -> ContextBundle | None: ...

    def save_rolling_summary(self, summary: RollingSummary) -> RollingSummary: ...

    def latest_rolling_summary(self, session_id: str) -> RollingSummary | None: ...

    def save_handoff(self, handoff: SessionHandoff) -> SessionHandoff: ...

    def latest_handoff(self, session_id: str) -> SessionHandoff | None: ...

    def load_resume_snapshot(self, session_id: str) -> SessionResumeSnapshot: ...

    def save_approval_audit_event(self, event: ApprovalAuditEvent) -> ApprovalAuditEvent: ...

    def load_approval_audit_events(
        self,
        *,
        session_id: str | None = None,
        action_id: str | None = None,
        limit: int = 200,
    ) -> Sequence[ApprovalAuditEvent]: ...