# pyright: reportMissingImports=false

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import ModelSelection, ProviderKind  # noqa: E402
from emu_companion.ai.events import AssistantCompleted, AssistantStateChanged, AssistantTextDelta  # noqa: E402
from emu_companion.ai.messages import ChatRequest, ChatResponse, TokenUsage  # noqa: E402
from emu_companion.ai.presence import AssistantState  # noqa: E402
from emu_companion.customization import CustomizationRegistry  # noqa: E402
from emu_companion.sessions.context import AgentRef, PersonaRef  # noqa: E402
from emu_companion.sessions.service import ConversationService  # noqa: E402
from emu_companion.sessions.sqlite_store import SQLiteConversationStore  # noqa: E402
from emu_companion.sessions.summary import SummaryPayload  # noqa: E402


class FakeAiCore:
    def __init__(self) -> None:
        self.default_selection = ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest")
        self.stream_requests: list[ChatRequest[object]] = []

    def stream(self, request: ChatRequest[object]):
        self.stream_requests.append(request)
        yield AssistantStateChanged(state=AssistantState.THINKING)
        yield AssistantStateChanged(state=AssistantState.SPEAKING)
        yield AssistantTextDelta("Ok")
        yield AssistantCompleted(
            ChatResponse(
                provider=ProviderKind.MISTRAL,
                model="mistral-small-latest",
                text="Ok",
                usage=TokenUsage(input_tokens=5, output_tokens=2, total_tokens=7),
            )
        )
        yield AssistantStateChanged(state=AssistantState.IDLE)

    def complete(self, request: ChatRequest[object]):
        _ = request
        return ChatResponse(
            provider=ProviderKind.MISTRAL,
            model="mistral-small-latest",
            text="summary",
            structured=SummaryPayload(
                synopsis="Short handoff.",
                stable_facts=(),
                open_threads=(),
            ),
        )


class SessionsCustomizationIntegrationTests(unittest.TestCase):
    def test_conversation_service_prepends_customization_system_message_and_persists_refs(self) -> None:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        store = SQLiteConversationStore(Path(temp_dir.name) / "sessions.sqlite3")
        self.addCleanup(store.close)
        registry = CustomizationRegistry.build_default()
        ai_core = FakeAiCore()
        service = ConversationService(
            ai_core=ai_core,
            store=store,
            customization_registry=registry,
        )
        session = service.start_session(
            title="Customization",
            agent_ref=AgentRef(identifier="fe3_rally_engine_specialist"),
            persona_ref=PersonaRef(identifier="workshop_concise"),
        )

        list(
            service.stream_reply(
                session.session_id,
                user_text="Diagnose the idle knock path.",
                task_ids=("fe3_measurement_gate",),
                task_inputs={"focus_topic": "idle knock"},
            )
        )
        snapshot = service.resume_session(session.session_id)

        self.assertTrue(ai_core.stream_requests)
        first_message = ai_core.stream_requests[0].messages[0]
        self.assertEqual(first_message.role.value, "system")
        self.assertIn("FE3 Rally Engine Specialist", first_message.content)
        self.assertEqual(snapshot.session.agent_ref.identifier, "fe3_rally_engine_specialist")
        self.assertEqual(snapshot.session.persona_ref.identifier, "workshop_concise")
        self.assertEqual(snapshot.messages[1].metadata["specialization_id"], "fe3_rally_engine_specialist")