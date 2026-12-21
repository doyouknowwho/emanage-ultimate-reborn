# pyright: reportMissingImports=false

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import ModelSelection, ProviderKind  # noqa: E402
from emu_companion.ai.events import AssistantCompleted, AssistantStateChanged, AssistantTextDelta  # noqa: E402
from emu_companion.ai.messages import ChatMessage, ChatRequest, ChatResponse, ChatRole, TokenUsage  # noqa: E402
from emu_companion.ai.presence import AssistantState  # noqa: E402
from emu_companion.sessions.context import (  # noqa: E402
    AgentRef,
    ContextBundle,
    ContextPayload,
    EvidenceLevel,
    ObservationMeta,
    PersonaRef,
    SourceKind,
)
from emu_companion.sessions.service import ConversationService  # noqa: E402
from emu_companion.sessions.sqlite_store import SQLiteConversationStore  # noqa: E402
from emu_companion.sessions.summary import SummaryPayload  # noqa: E402
from emu_companion.sessions.models import utc_now_iso, new_identifier  # noqa: E402


class FakeAiCore:
    def __init__(self) -> None:
        self.default_selection = ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest")
        self.stream_requests: list[ChatRequest[object]] = []
        self.complete_requests: list[ChatRequest[object]] = []

    def stream(self, request: ChatRequest[object]):
        self.stream_requests.append(request)
        yield AssistantStateChanged(state=AssistantState.THINKING)
        yield AssistantStateChanged(state=AssistantState.SPEAKING)
        yield AssistantTextDelta("Hel")
        yield AssistantTextDelta("lo")
        yield AssistantCompleted(
            ChatResponse(
                provider=ProviderKind.MISTRAL,
                model="mistral-small-latest",
                text="Hello",
                finish_reason="stop",
                usage=TokenUsage(input_tokens=12, output_tokens=5, total_tokens=17),
            )
        )
        yield AssistantStateChanged(state=AssistantState.IDLE)

    def complete(self, request: ChatRequest[object]) -> ChatResponse[object]:
        self.complete_requests.append(request)
        return ChatResponse(
            provider=ProviderKind.MISTRAL,
            model="mistral-small-latest",
            text="summary",
            structured=SummaryPayload(
                synopsis="Operator asked for a safe read-only review.",
                stable_facts=("Latest context bundle covers: bridge.",),
                open_threads=(),
            ),
        )


class SessionsServiceTests(unittest.TestCase):
    def test_stream_reply_persists_messages_and_builds_handoff(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = SQLiteConversationStore(Path(temp_dir) / "sessions.sqlite3")
            ai_core = FakeAiCore()
            service = ConversationService(ai_core=ai_core, store=store, checkpoint_chars=2)
            session = service.start_session(title="Workshop")
            bundle = ContextBundle(
                bundle_id=new_identifier("bundle"),
                session_id=session.session_id,
                created_at=utc_now_iso(),
                agent_ref=AgentRef("base-assistant"),
                persona_ref=PersonaRef("operator"),
                bridge_state=ContextPayload(
                    domain="bridge",
                    meta=ObservationMeta(
                        source_kind=SourceKind.BRIDGE,
                        source_ref="bridge-hub",
                        observed_at=utc_now_iso(),
                        evidence_level=EvidenceLevel.RELIABLE,
                    ),
                    data={"connected": True},
                ),
            )

            events = list(
                service.stream_reply(
                    session.session_id,
                    user_text="Read the current setup.",
                    context_bundle=bundle,
                )
            )
            snapshot = service.resume_session(session.session_id)
            store.close()

        self.assertTrue(events)
        self.assertEqual(len(snapshot.messages), 2)
        self.assertEqual(snapshot.messages[0].content, "Read the current setup.")
        self.assertEqual(snapshot.messages[1].content, "Hello")
        self.assertEqual(snapshot.messages[1].usage.total_tokens, 17)
        self.assertIsNotNone(snapshot.latest_handoff)
        self.assertEqual(snapshot.latest_handoff.synopsis, "Operator asked for a safe read-only review.")
        self.assertTrue(ai_core.stream_requests)
        self.assertEqual(ai_core.stream_requests[0].messages[-1], ChatMessage(role=ChatRole.USER, content="Read the current setup."))
        self.assertIn("Conversation context bundle", ai_core.stream_requests[0].messages[0].content)