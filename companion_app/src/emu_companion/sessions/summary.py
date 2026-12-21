from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from ..ai.core import CompanionAiCore
from ..ai.messages import ChatMessage, ChatRequest, ChatResponse, ChatRole
from ..ai.structured import StructuredOutputSpec
from .context import AgentRef, ContextBundle, PersonaRef, bundle_domains
from .errors import SessionSummaryError
from .models import MessageState, RollingSummary, SessionHandoff, SessionMessage, SessionResumeSnapshot, new_identifier, utc_now_iso


@dataclass(frozen=True)
class SummaryPayload:
    synopsis: str
    stable_facts: tuple[str, ...]
    open_threads: tuple[str, ...]


class SummaryBuilder:
    def __init__(
        self,
        ai_core: CompanionAiCore,
        *,
        verbatim_message_count: int = 8,
        refresh_message_stride: int = 4,
        max_transcript_chars: int = 4000,
    ) -> None:
        self._ai_core = ai_core
        self._verbatim_message_count = verbatim_message_count
        self._refresh_message_stride = refresh_message_stride
        self._max_transcript_chars = max_transcript_chars

    def should_refresh(self, snapshot: SessionResumeSnapshot) -> bool:
        complete_messages = _complete_messages(snapshot.messages)
        older_messages = complete_messages[:-self._verbatim_message_count]
        if not older_messages:
            return False
        current_summary_upto = snapshot.rolling_summary.up_to_sequence if snapshot.rolling_summary is not None else 0
        unsummarized = [message for message in older_messages if message.sequence_no > current_summary_upto]
        if snapshot.rolling_summary is None:
            return True
        return len(unsummarized) >= self._refresh_message_stride

    def build_rolling_summary(
        self,
        snapshot: SessionResumeSnapshot,
        *,
        selection=None,
    ) -> RollingSummary:
        complete_messages = _complete_messages(snapshot.messages)
        older_messages = complete_messages[:-self._verbatim_message_count]
        if not older_messages:
            payload = self._build_fallback_payload(snapshot, complete_messages)
            up_to_sequence = complete_messages[-1].sequence_no if complete_messages else 0
        else:
            payload = self._build_summary_payload(snapshot, older_messages, selection=selection)
            up_to_sequence = older_messages[-1].sequence_no
        return RollingSummary(
            summary_id=new_identifier("summary"),
            session_id=snapshot.session.session_id,
            created_at=utc_now_iso(),
            schema_version=1,
            up_to_sequence=up_to_sequence,
            synopsis=payload.synopsis,
            stable_facts=payload.stable_facts,
            open_threads=payload.open_threads,
            context_bundle_id=(
                snapshot.latest_context_bundle.bundle_id if snapshot.latest_context_bundle is not None else None
            ),
        )

    def build_handoff(
        self,
        snapshot: SessionResumeSnapshot,
        *,
        selection=None,
    ) -> SessionHandoff:
        if snapshot.rolling_summary is not None:
            payload = SummaryPayload(
                synopsis=snapshot.rolling_summary.synopsis,
                stable_facts=snapshot.rolling_summary.stable_facts,
                open_threads=self._resolve_open_threads(snapshot, snapshot.rolling_summary.open_threads),
            )
        else:
            payload = self._build_summary_payload(snapshot, _complete_messages(snapshot.messages), selection=selection)

        last_message_sequence = snapshot.messages[-1].sequence_no if snapshot.messages else 0
        agent_ref, persona_ref = _resolve_identity_refs(snapshot)
        return SessionHandoff(
            handoff_id=new_identifier("handoff"),
            session_id=snapshot.session.session_id,
            created_at=utc_now_iso(),
            schema_version=1,
            synopsis=payload.synopsis,
            stable_facts=payload.stable_facts,
            open_threads=payload.open_threads,
            context_bundle_id=(
                snapshot.latest_context_bundle.bundle_id if snapshot.latest_context_bundle is not None else None
            ),
            agent_ref=agent_ref,
            persona_ref=persona_ref,
            last_message_sequence=last_message_sequence,
        )

    def _build_summary_payload(
        self,
        snapshot: SessionResumeSnapshot,
        target_messages: Sequence[SessionMessage],
        *,
        selection=None,
    ) -> SummaryPayload:
        if not target_messages:
            return self._build_fallback_payload(snapshot, target_messages)
        try:
            return self._build_ai_summary(snapshot, target_messages, selection=selection)
        except Exception:
            return self._build_fallback_payload(snapshot, target_messages)

    def _build_ai_summary(
        self,
        snapshot: SessionResumeSnapshot,
        target_messages: Sequence[SessionMessage],
        *,
        selection=None,
    ) -> SummaryPayload:
        request = ChatRequest(
            messages=[
                ChatMessage(
                    role=ChatRole.SYSTEM,
                    content=(
                        "Summarize this EMU companion conversation for continuation. "
                        "Return a JSON object with synopsis, stable_facts, and open_threads. "
                        "Keep it compact, factual, and suitable for session resume."
                    ),
                ),
                ChatMessage(
                    role=ChatRole.USER,
                    content=self._build_summary_input(snapshot, target_messages),
                ),
            ],
            selection=selection,
            structured_output=StructuredOutputSpec(
                name="session_summary",
                decoder=_decode_summary_payload,
            ),
            metadata={"purpose": "session_summary", "session_id": snapshot.session.session_id},
        )
        response = self._ai_core.complete(request)
        if not isinstance(response.structured, SummaryPayload):
            raise SessionSummaryError("AI summary response did not provide a structured summary payload.")
        return SummaryPayload(
            synopsis=response.structured.synopsis,
            stable_facts=response.structured.stable_facts,
            open_threads=self._resolve_open_threads(snapshot, response.structured.open_threads),
        )

    def _build_summary_input(
        self,
        snapshot: SessionResumeSnapshot,
        target_messages: Sequence[SessionMessage],
    ) -> str:
        lines = [f"Session title: {snapshot.session.title}"]
        if snapshot.rolling_summary is not None:
            lines.append(f"Previous summary synopsis: {snapshot.rolling_summary.synopsis}")
        if snapshot.latest_context_bundle is not None:
            lines.append(
                f"Latest context domains: {', '.join(bundle_domains(snapshot.latest_context_bundle)) or 'none'}"
            )
        lines.append("Transcript excerpt:")
        transcript = _transcript_excerpt(target_messages, max_chars=self._max_transcript_chars)
        lines.append(transcript)
        return "\n".join(lines)

    def _build_fallback_payload(
        self,
        snapshot: SessionResumeSnapshot,
        target_messages: Sequence[SessionMessage],
    ) -> SummaryPayload:
        previous_facts = snapshot.rolling_summary.stable_facts if snapshot.rolling_summary is not None else ()
        stable_facts = _dedupe_preserve_order(
            [*previous_facts, *_stable_facts_from_bundle(snapshot.latest_context_bundle)]
        )
        synopsis_source = target_messages[-4:] if target_messages else _complete_messages(snapshot.messages)[-4:]
        if synopsis_source:
            synopsis = " | ".join(
                f"{message.role.value}: {_truncate(message.content, 120)}" for message in synopsis_source
            )
        else:
            synopsis = "Empty conversation session."
        return SummaryPayload(
            synopsis=synopsis,
            stable_facts=tuple(stable_facts[:6]),
            open_threads=self._resolve_open_threads(
                snapshot,
                snapshot.rolling_summary.open_threads if snapshot.rolling_summary is not None else (),
            ),
        )

    def _resolve_open_threads(
        self,
        snapshot: SessionResumeSnapshot,
        current_threads: Sequence[str],
    ) -> tuple[str, ...]:
        complete_messages = _complete_messages(snapshot.messages)
        if complete_messages and complete_messages[-1].role == ChatRole.USER:
            return (_truncate(complete_messages[-1].content, 140),)
        return tuple(current_threads[:3])


def _decode_summary_payload(payload: object) -> SummaryPayload:
    if not isinstance(payload, dict):
        raise SessionSummaryError("Summary payload must be a JSON object.")
    synopsis = payload.get("synopsis")
    stable_facts = payload.get("stable_facts")
    open_threads = payload.get("open_threads")
    if not isinstance(synopsis, str) or not synopsis.strip():
        raise SessionSummaryError("Summary payload is missing a non-empty synopsis.")
    if not isinstance(stable_facts, list) or not all(isinstance(item, str) for item in stable_facts):
        raise SessionSummaryError("Summary payload stable_facts must be a list of strings.")
    if not isinstance(open_threads, list) or not all(isinstance(item, str) for item in open_threads):
        raise SessionSummaryError("Summary payload open_threads must be a list of strings.")
    return SummaryPayload(
        synopsis=synopsis.strip(),
        stable_facts=tuple(item.strip() for item in stable_facts if item.strip()),
        open_threads=tuple(item.strip() for item in open_threads if item.strip()),
    )


def _complete_messages(messages: Sequence[SessionMessage]) -> list[SessionMessage]:
    return [message for message in messages if message.state == MessageState.COMPLETE]


def _stable_facts_from_bundle(bundle: ContextBundle | None) -> list[str]:
    if bundle is None:
        return []
    facts: list[str] = []
    domains = bundle_domains(bundle)
    if domains:
        facts.append(f"Latest context bundle covers: {', '.join(domains)}.")
    if bundle.agent_ref is not None:
        facts.append(f"Active agent ref: {bundle.agent_ref.identifier}.")
    if bundle.persona_ref is not None:
        facts.append(f"Active persona ref: {bundle.persona_ref.identifier}.")
    return facts


def _transcript_excerpt(messages: Sequence[SessionMessage], *, max_chars: int) -> str:
    lines: list[str] = []
    running_chars = 0
    for message in reversed(messages):
        line = f"{message.role.value}: {message.content}"
        if running_chars + len(line) > max_chars and lines:
            break
        lines.append(line)
        running_chars += len(line)
    return "\n".join(reversed(lines))


def _truncate(value: str, max_chars: int) -> str:
    if len(value) <= max_chars:
        return value
    return f"{value[: max_chars - 3]}..."


def _dedupe_preserve_order(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen and item:
            seen.add(item)
            result.append(item)
    return result


def _resolve_identity_refs(snapshot: SessionResumeSnapshot) -> tuple[AgentRef | None, PersonaRef | None]:
    if snapshot.latest_context_bundle is not None:
        return snapshot.latest_context_bundle.agent_ref or snapshot.session.agent_ref, snapshot.latest_context_bundle.persona_ref or snapshot.session.persona_ref
    return snapshot.session.agent_ref, snapshot.session.persona_ref