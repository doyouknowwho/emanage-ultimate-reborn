# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.messages import ChatRole  # noqa: E402
from emu_companion.sessions.context import (  # noqa: E402
    AgentRef,
    ContextBundle,
    ContextPayload,
    EvidenceLevel,
    ObservationMeta,
    PersonaRef,
    SourceKind,
)
from emu_companion.sessions.models import (  # noqa: E402
    ConversationSession,
    MessageState,
    SessionMessage,
    SessionResumeSnapshot,
)
from emu_companion.sessions.reduction import TranscriptReducer  # noqa: E402
from emu_companion.sessions.models import utc_now_iso  # noqa: E402


class SessionsReductionTests(unittest.TestCase):
    def test_reducer_keeps_recent_messages_and_injects_context_bundle(self) -> None:
        now = utc_now_iso()
        session = ConversationSession(
            session_id="session-1",
            title="Test",
            created_at=now,
            updated_at=now,
            agent_ref=AgentRef("base-assistant"),
            persona_ref=PersonaRef("operator"),
        )
        messages = tuple(
            SessionMessage(
                message_id=f"message-{index}",
                session_id=session.session_id,
                sequence_no=index,
                role=ChatRole.USER if index % 2 else ChatRole.ASSISTANT,
                content=f"message {index}",
                state=MessageState.COMPLETE,
                created_at=now,
                updated_at=now,
            )
            for index in range(1, 5)
        )
        bundle = ContextBundle(
            bundle_id="bundle-1",
            session_id=session.session_id,
            created_at=now,
            agent_ref=AgentRef("base-assistant"),
            persona_ref=PersonaRef("operator"),
            bridge_state=ContextPayload(
                domain="bridge",
                meta=ObservationMeta(
                    source_kind=SourceKind.BRIDGE,
                    source_ref="bridge-hub",
                    observed_at=now,
                    evidence_level=EvidenceLevel.RELIABLE,
                ),
                data={"device_connected": True},
            ),
        )
        snapshot = SessionResumeSnapshot(
            session=session,
            messages=messages,
            latest_context_bundle=bundle,
        )

        reducer = TranscriptReducer(verbatim_message_count=2)
        plan = reducer.build(snapshot)

        self.assertEqual(plan.kept_message_ids, ("message-3", "message-4"))
        self.assertEqual(plan.dropped_message_ids, ("message-1", "message-2"))
        self.assertEqual(plan.context_bundle_id, "bundle-1")
        self.assertEqual(plan.prompt_messages[0].role, ChatRole.SYSTEM)
        self.assertIn("Conversation recap before the recent verbatim window", plan.prompt_messages[0].content)
        self.assertIn("active_agent: base-assistant", plan.prompt_messages[1].content)
        self.assertEqual([message.content for message in plan.prompt_messages[-2:]], ["message 3", "message 4"])