# pyright: reportMissingImports=false

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import ModelSelection, ProviderKind  # noqa: E402
from emu_companion.ai.messages import ChatResponse, TokenUsage  # noqa: E402
from emu_companion.sessions.models import MessageState  # noqa: E402
from emu_companion.sessions.service import ConversationService  # noqa: E402
from emu_companion.sessions.sqlite_store import SQLiteConversationStore  # noqa: E402
from emu_companion.sessions.summary import SummaryPayload  # noqa: E402


class FallbackAiCore:
    def __init__(self) -> None:
        self.default_selection = ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest")

    def stream(self, request):
        _ = request
        return iter(())

    def complete(self, request):
        _ = request
        raise RuntimeError("summary backend unavailable")


class SessionsHandoffTests(unittest.TestCase):
    def test_build_handoff_uses_deterministic_fallback_when_summary_fails(self) -> None:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        store = SQLiteConversationStore(Path(temp_dir.name) / "sessions.sqlite3")
        self.addCleanup(store.close)
        service = ConversationService(ai_core=FallbackAiCore(), store=store)
        session = service.start_session(title="Fallback handoff")
        store.append_user_message(session.session_id, content="Check idle behavior before any write.")
        assistant = store.create_assistant_message(
            session.session_id,
            selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
        )
        store.finalize_assistant_message(
            assistant.message_id,
            content="The current session is read-only.",
            state=MessageState.COMPLETE,
            usage=TokenUsage(input_tokens=9, output_tokens=6, total_tokens=15),
        )

        handoff = service.build_handoff(session.session_id)

        self.assertEqual(handoff.session_id, session.session_id)
        self.assertTrue(handoff.synopsis)
        self.assertTrue(isinstance(handoff.stable_facts, tuple))