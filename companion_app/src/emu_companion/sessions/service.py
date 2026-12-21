from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace

from ..approval.models import ApprovalAuditEvent
from ..ai.core import CompanionAiCore
from ..ai.events import AssistantCompleted, AssistantFailed, AssistantTextDelta
from ..ai.messages import ChatRequest
from ..customization.compose import InstructionComposer
from ..customization.registry import CustomizationRegistry
from .context import AgentRef, ContextBundle, PersonaRef
from .models import ConversationSession, ConversationStreamEvent, MessageState, SessionHandoff, SessionResumeSnapshot
from .reduction import TranscriptReducer
from .store import ConversationStore
from .summary import SummaryBuilder


class ConversationService:
    def __init__(
        self,
        *,
        ai_core: CompanionAiCore,
        store: ConversationStore,
        reducer: TranscriptReducer | None = None,
        summary_builder: SummaryBuilder | None = None,
        customization_registry: CustomizationRegistry | None = None,
        instruction_composer: InstructionComposer | None = None,
        checkpoint_chars: int = 512,
    ) -> None:
        self._ai_core = ai_core
        self._store = store
        self._reducer = reducer or TranscriptReducer()
        self._summary_builder = summary_builder or SummaryBuilder(ai_core)
        self._customization_registry = customization_registry
        self._instruction_composer = (
            instruction_composer
            if instruction_composer is not None
            else InstructionComposer(customization_registry) if customization_registry is not None else None
        )
        self._checkpoint_chars = checkpoint_chars

    def start_session(
        self,
        *,
        title: str | None = None,
        agent_ref: AgentRef | None = None,
        persona_ref: PersonaRef | None = None,
    ) -> ConversationSession:
        if self._customization_registry is not None:
            if agent_ref is None:
                agent_ref = self._customization_registry.default_agent_ref()
            if persona_ref is None:
                persona_ref = self._customization_registry.default_persona_ref_for(agent_ref.identifier)
        return self._store.create_session(title=title, agent_ref=agent_ref, persona_ref=persona_ref)

    def list_sessions(self, *, limit: int = 50) -> list[ConversationSession]:
        return list(self._store.list_sessions(limit=limit))

    def load_snapshot(self, session_id: str, *, mark_abandoned: bool = False) -> SessionResumeSnapshot:
        if mark_abandoned:
            self._store.mark_abandoned_streams(session_id)
        return self._store.load_resume_snapshot(session_id)

    def update_session_refs(
        self,
        session_id: str,
        *,
        agent_ref: AgentRef | None = None,
        persona_ref: PersonaRef | None = None,
    ) -> ConversationSession:
        return self._store.update_session_refs(session_id, agent_ref=agent_ref, persona_ref=persona_ref)

    def resume_session(self, session_id: str) -> SessionResumeSnapshot:
        return self.load_snapshot(session_id, mark_abandoned=True)

    def stream_reply(
        self,
        session_id: str,
        *,
        user_text: str,
        context_bundle: ContextBundle | None = None,
        selection=None,
        metadata: Mapping[str, str] | None = None,
        agent_ref: AgentRef | None = None,
        persona_ref: PersonaRef | None = None,
        task_ids: Sequence[str] | None = None,
        task_inputs: Mapping[str, str] | None = None,
    ) -> Iterator[ConversationStreamEvent]:
        session = self._store.get_session(session_id)
        resolved_customization = None
        composed_instructions = None
        active_agent_ref = agent_ref or session.agent_ref
        active_persona_ref = persona_ref or session.persona_ref
        if self._customization_registry is not None:
            if active_agent_ref is None:
                active_agent_ref = self._customization_registry.default_agent_ref()
            resolved_customization = self._customization_registry.resolve(
                agent_ref=active_agent_ref,
                persona_ref=active_persona_ref,
                task_ids=tuple(task_ids or ()),
            )
            active_agent_ref = AgentRef(
                identifier=resolved_customization.agent.identifier,
                display_name=resolved_customization.agent.display_name,
                version=resolved_customization.agent.version,
            )
            if resolved_customization.persona is not None:
                active_persona_ref = PersonaRef(
                    identifier=resolved_customization.persona.identifier,
                    display_name=resolved_customization.persona.display_name,
                )
        if active_agent_ref is not None or active_persona_ref is not None:
            self._store.update_session_refs(session_id, agent_ref=active_agent_ref, persona_ref=active_persona_ref)

        persisted_bundle = self._save_context_bundle(
            session_id,
            context_bundle=context_bundle,
            agent_ref=active_agent_ref,
            persona_ref=active_persona_ref,
        )
        snapshot = self._store.load_resume_snapshot(session_id)
        if resolved_customization is not None and self._instruction_composer is not None:
            composed_instructions = self._instruction_composer.compose(
                resolved=resolved_customization,
                context_bundle=persisted_bundle or snapshot.latest_context_bundle,
                task_inputs=task_inputs,
            )
        self._store.append_user_message(
            session_id,
            content=user_text,
            context_bundle_id=persisted_bundle.bundle_id if persisted_bundle is not None else None,
            metadata=self._build_user_message_metadata(
                resolved_customization=resolved_customization,
                composed_instructions=composed_instructions,
                persisted_bundle=persisted_bundle,
                task_ids=task_ids,
            ),
        )
        snapshot = self._store.load_resume_snapshot(session_id)
        reduction_plan = self._reducer.build(snapshot)
        request_messages = reduction_plan.prompt_messages
        if composed_instructions is not None:
            request_messages = (composed_instructions.system_message, *request_messages)
        resolved_selection = selection or self._ai_core.default_selection
        assistant_message = self._store.create_assistant_message(
            session_id,
            selection=resolved_selection,
            context_bundle_id=reduction_plan.context_bundle_id,
            metadata=self._build_assistant_message_metadata(
                resolved_customization=resolved_customization,
                composed_instructions=composed_instructions,
                persisted_bundle=persisted_bundle,
            ),
        )
        request = ChatRequest(
            messages=request_messages,
            selection=selection,
            metadata={
                "session_id": session_id,
                "context_bundle_id": reduction_plan.context_bundle_id or "",
                "agent_id": resolved_customization.agent.identifier if resolved_customization is not None else "",
                "persona_id": resolved_customization.persona.identifier if resolved_customization is not None and resolved_customization.persona is not None else "",
                "task_ids": ",".join(task_ids or ()),
                "specialization_id": resolved_customization.specialization.identifier if resolved_customization is not None and resolved_customization.specialization is not None else "",
                "guardrail_state": str(composed_instructions.metadata.get("guardrail_state", "")) if composed_instructions is not None else "",
                **dict(metadata or {}),
            },
        )

        buffered_text = ""
        checkpointed_length = 0
        completed_successfully = False

        for event in self._ai_core.stream(request):
            if isinstance(event, AssistantTextDelta):
                buffered_text += event.text
                if len(buffered_text) - checkpointed_length >= self._checkpoint_chars:
                    self._store.checkpoint_assistant_message(
                        assistant_message.message_id,
                        content=buffered_text,
                    )
                    checkpointed_length = len(buffered_text)
            elif isinstance(event, AssistantCompleted):
                final_text = event.response.text or buffered_text
                self._store.finalize_assistant_message(
                    assistant_message.message_id,
                    content=final_text,
                    state=MessageState.COMPLETE,
                    usage=event.response.usage,
                    metadata={"completion_status": "completed"},
                )
                completed_successfully = True
            elif isinstance(event, AssistantFailed):
                self._store.finalize_assistant_message(
                    assistant_message.message_id,
                    content=buffered_text,
                    state=MessageState.FAILED,
                    error_text=str(event.error),
                    metadata={"completion_status": "failed"},
                )

            yield ConversationStreamEvent(
                session_id=session_id,
                message_id=assistant_message.message_id,
                payload=event,
            )

        if not completed_successfully:
            return

        refreshed_snapshot = self._store.load_resume_snapshot(session_id)
        if self._summary_builder.should_refresh(refreshed_snapshot):
            summary = self._summary_builder.build_rolling_summary(refreshed_snapshot, selection=selection)
            self._store.save_rolling_summary(summary)
            refreshed_snapshot = self._store.load_resume_snapshot(session_id)
        handoff = self._summary_builder.build_handoff(refreshed_snapshot, selection=selection)
        self._store.save_handoff(handoff)

    def build_handoff(
        self,
        session_id: str,
        *,
        selection=None,
        refresh_summary: bool = False,
    ) -> SessionHandoff:
        snapshot = self._store.load_resume_snapshot(session_id)
        if refresh_summary and self._summary_builder.should_refresh(snapshot):
            summary = self._summary_builder.build_rolling_summary(snapshot, selection=selection)
            self._store.save_rolling_summary(summary)
            snapshot = self._store.load_resume_snapshot(session_id)
        handoff = self._summary_builder.build_handoff(snapshot, selection=selection)
        return self._store.save_handoff(handoff)

    def record_approval_audit_event(self, event: ApprovalAuditEvent) -> ApprovalAuditEvent:
        return self._store.save_approval_audit_event(event)

    def load_approval_audit_events(
        self,
        *,
        session_id: str | None = None,
        action_id: str | None = None,
        limit: int = 200,
    ) -> list[ApprovalAuditEvent]:
        return list(self._store.load_approval_audit_events(session_id=session_id, action_id=action_id, limit=limit))

    def _save_context_bundle(
        self,
        session_id: str,
        *,
        context_bundle: ContextBundle | None,
        agent_ref: AgentRef | None,
        persona_ref: PersonaRef | None,
    ) -> ContextBundle | None:
        if context_bundle is None:
            return None
        prepared_bundle = context_bundle
        if prepared_bundle.session_id != session_id:
            prepared_bundle = replace(prepared_bundle, session_id=session_id)
        if agent_ref is not None and prepared_bundle.agent_ref is None:
            prepared_bundle = replace(prepared_bundle, agent_ref=agent_ref)
        if persona_ref is not None and prepared_bundle.persona_ref is None:
            prepared_bundle = replace(prepared_bundle, persona_ref=persona_ref)
        return self._store.save_context_bundle(session_id, prepared_bundle)

    def _build_user_message_metadata(
        self,
        *,
        resolved_customization,
        composed_instructions,
        persisted_bundle: ContextBundle | None,
        task_ids: Sequence[str] | None,
    ) -> dict[str, object] | None:
        if resolved_customization is None:
            return None
        return {
            "active_agent_id": resolved_customization.agent.identifier,
            "active_persona_id": resolved_customization.persona.identifier if resolved_customization.persona is not None else None,
            "active_task_ids": list(task_ids or resolved_customization.active_task_ids),
            "specialization_id": resolved_customization.specialization.identifier if resolved_customization.specialization is not None else None,
            "context_bundle_id": persisted_bundle.bundle_id if persisted_bundle is not None else None,
            "guardrail_state": composed_instructions.metadata.get("guardrail_state") if composed_instructions is not None else None,
        }

    def _build_assistant_message_metadata(
        self,
        *,
        resolved_customization,
        composed_instructions,
        persisted_bundle: ContextBundle | None,
    ) -> dict[str, object] | None:
        if resolved_customization is None or composed_instructions is None:
            return None
        metadata = dict(composed_instructions.metadata)
        metadata["context_bundle_id"] = persisted_bundle.bundle_id if persisted_bundle is not None else None
        return metadata