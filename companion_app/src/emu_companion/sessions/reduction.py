from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from ..ai.messages import ChatMessage, ChatRole
from .context import ContextBundle, format_context_bundle_for_prompt
from .models import ConversationSession, MessageState, RollingSummary, SessionMessage, SessionResumeSnapshot


@dataclass(frozen=True)
class ReductionPlan:
    prompt_messages: tuple[ChatMessage, ...]
    kept_message_ids: tuple[str, ...]
    dropped_message_ids: tuple[str, ...]
    summary_id: str | None = None
    context_bundle_id: str | None = None


class ConversationPromptAugmenter(Protocol):
    def augment(
        self,
        *,
        session: ConversationSession,
        messages: Sequence[ChatMessage],
        latest_context_bundle: ContextBundle | None,
    ) -> Sequence[ChatMessage]: ...


class NoopConversationPromptAugmenter:
    def augment(
        self,
        *,
        session: ConversationSession,
        messages: Sequence[ChatMessage],
        latest_context_bundle: ContextBundle | None,
    ) -> Sequence[ChatMessage]:
        _ = session, latest_context_bundle
        return tuple(messages)


class TranscriptReducer:
    def __init__(
        self,
        *,
        verbatim_message_count: int = 8,
        max_context_chars: int = 600,
        augmenter: ConversationPromptAugmenter | None = None,
    ) -> None:
        self._verbatim_message_count = verbatim_message_count
        self._max_context_chars = max_context_chars
        self._augmenter = augmenter or NoopConversationPromptAugmenter()

    def build(self, snapshot: SessionResumeSnapshot) -> ReductionPlan:
        complete_messages = [message for message in snapshot.messages if message.state == MessageState.COMPLETE]
        recent_messages = complete_messages[-self._verbatim_message_count :]
        older_messages = complete_messages[: max(0, len(complete_messages) - len(recent_messages))]

        prompt_messages: list[ChatMessage] = []
        summary_id: str | None = None
        dropped_message_ids: list[str] = []

        if older_messages:
            if snapshot.rolling_summary is not None:
                covered_messages, uncovered_messages = self._split_by_summary(older_messages, snapshot.rolling_summary)
                if covered_messages:
                    prompt_messages.append(
                        ChatMessage(
                            role=ChatRole.SYSTEM,
                            content=self._render_rolling_summary(snapshot.rolling_summary),
                        )
                    )
                    summary_id = snapshot.rolling_summary.summary_id
                    dropped_message_ids.extend(message.message_id for message in covered_messages)
                if uncovered_messages:
                    prompt_messages.append(
                        ChatMessage(
                            role=ChatRole.SYSTEM,
                            content=self._render_inline_summary(uncovered_messages),
                        )
                    )
                    dropped_message_ids.extend(message.message_id for message in uncovered_messages)
            else:
                prompt_messages.append(
                    ChatMessage(
                        role=ChatRole.SYSTEM,
                        content=self._render_inline_summary(older_messages),
                    )
                )
                dropped_message_ids.extend(message.message_id for message in older_messages)

        if snapshot.latest_context_bundle is not None:
            prompt_messages.append(
                ChatMessage(
                    role=ChatRole.SYSTEM,
                    content=format_context_bundle_for_prompt(
                        snapshot.latest_context_bundle,
                        max_payload_chars=self._max_context_chars,
                    ),
                )
            )
        elif snapshot.session.agent_ref is not None or snapshot.session.persona_ref is not None:
            prompt_messages.append(
                ChatMessage(
                    role=ChatRole.SYSTEM,
                    content=self._render_identity_context(snapshot.session),
                )
            )

        prompt_messages.extend(self._session_messages_to_chat(recent_messages))
        augmented_messages = tuple(
            self._augmenter.augment(
                session=snapshot.session,
                messages=tuple(prompt_messages),
                latest_context_bundle=snapshot.latest_context_bundle,
            )
        )
        return ReductionPlan(
            prompt_messages=augmented_messages,
            kept_message_ids=tuple(message.message_id for message in recent_messages),
            dropped_message_ids=tuple(dropped_message_ids),
            summary_id=summary_id,
            context_bundle_id=(
                snapshot.latest_context_bundle.bundle_id if snapshot.latest_context_bundle is not None else None
            ),
        )

    def _split_by_summary(
        self,
        older_messages: Sequence[SessionMessage],
        summary: RollingSummary,
    ) -> tuple[list[SessionMessage], list[SessionMessage]]:
        covered: list[SessionMessage] = []
        uncovered: list[SessionMessage] = []
        for message in older_messages:
            if message.sequence_no <= summary.up_to_sequence:
                covered.append(message)
            else:
                uncovered.append(message)
        return covered, uncovered

    def _render_rolling_summary(self, summary: RollingSummary) -> str:
        lines = ["Rolling conversation summary:", f"Synopsis: {summary.synopsis}"]
        if summary.stable_facts:
            lines.append("Stable facts:")
            lines.extend(f"- {fact}" for fact in summary.stable_facts)
        if summary.open_threads:
            lines.append("Open threads:")
            lines.extend(f"- {thread}" for thread in summary.open_threads)
        return "\n".join(lines)

    def _render_inline_summary(self, messages: Sequence[SessionMessage]) -> str:
        lines = ["Conversation recap before the recent verbatim window:"]
        for message in messages[-4:]:
            lines.append(f"- {message.role.value}: {_truncate(message.content, 140)}")
        return "\n".join(lines)

    def _render_identity_context(self, session: ConversationSession) -> str:
        lines = ["Conversation identity context:"]
        if session.agent_ref is not None:
            lines.append(f"- active_agent: {session.agent_ref.identifier}")
        if session.persona_ref is not None:
            lines.append(f"- active_persona: {session.persona_ref.identifier}")
        return "\n".join(lines)

    def _session_messages_to_chat(self, messages: Sequence[SessionMessage]) -> list[ChatMessage]:
        return [ChatMessage(role=message.role, content=message.content) for message in messages]


def _truncate(value: str, max_chars: int) -> str:
    if len(value) <= max_chars:
        return value
    return f"{value[: max_chars - 3]}..."