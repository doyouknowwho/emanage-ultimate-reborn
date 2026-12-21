# pyright: reportMissingImports=false

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.approval import ApprovalAuditEvent, ApprovalAuditEventType  # noqa: E402
from emu_companion.ai.config import ModelSelection, ProviderKind  # noqa: E402
from emu_companion.ai.messages import TokenUsage  # noqa: E402
from emu_companion.sessions.context import (  # noqa: E402
    AgentRef,
    ContextBundle,
    ContextPayload,
    EvidenceLevel,
    ObservationMeta,
    PersonaRef,
    SourceKind,
)
from emu_companion.sessions.models import MessageState, new_identifier, utc_now_iso  # noqa: E402
from emu_companion.sessions.sqlite_store import SQLiteConversationStore  # noqa: E402


class SessionsStoreTests(unittest.TestCase):
    def test_round_trip_resume_snapshot_and_bundle_deduplication(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = SQLiteConversationStore(Path(temp_dir) / "sessions.sqlite3")
            session = store.create_session(
                title="Workshop session",
                agent_ref=AgentRef("base-assistant"),
                persona_ref=PersonaRef("operator"),
            )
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
                    data={"device_connected": True},
                ),
            )

            persisted_bundle = store.save_context_bundle(session.session_id, bundle)
            duplicate_bundle = store.save_context_bundle(session.session_id, bundle)
            user_message = store.append_user_message(
                session.session_id,
                content="Read the current setup before we touch anything.",
                context_bundle_id=persisted_bundle.bundle_id,
            )
            assistant_message = store.create_assistant_message(
                session.session_id,
                selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
                context_bundle_id=persisted_bundle.bundle_id,
            )
            store.checkpoint_assistant_message(assistant_message.message_id, content="Working")
            store.finalize_assistant_message(
                assistant_message.message_id,
                content="Working on it.",
                state=MessageState.COMPLETE,
                usage=TokenUsage(input_tokens=10, output_tokens=4, total_tokens=14),
            )

            snapshot = store.load_resume_snapshot(session.session_id)
            store.close()

        self.assertEqual(persisted_bundle.bundle_id, duplicate_bundle.bundle_id)
        self.assertEqual(snapshot.session.title, "Workshop session")
        self.assertEqual(snapshot.latest_context_bundle.bundle_id, persisted_bundle.bundle_id)
        self.assertEqual(len(snapshot.messages), 2)
        self.assertEqual(snapshot.messages[0].message_id, user_message.message_id)
        self.assertEqual(snapshot.messages[1].content, "Working on it.")
        self.assertEqual(snapshot.messages[1].usage.total_tokens, 14)

    def test_mark_abandoned_streams_updates_incomplete_assistant_message(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = SQLiteConversationStore(Path(temp_dir) / "sessions.sqlite3")
            session = store.create_session(title="Interruption case")
            assistant_message = store.create_assistant_message(
                session.session_id,
                selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
            )

            updated_count = store.mark_abandoned_streams(session.session_id)
            resumed_snapshot = store.load_resume_snapshot(session.session_id)
            store.close()

        self.assertEqual(updated_count, 1)
        self.assertEqual(resumed_snapshot.messages[0].message_id, assistant_message.message_id)
        self.assertEqual(resumed_snapshot.messages[0].state, MessageState.ABANDONED)

    def test_save_and_load_approval_audit_events(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            store = SQLiteConversationStore(Path(temp_dir) / "sessions.sqlite3")
            session = store.create_session(title="Approval audit session")
            event = ApprovalAuditEvent(
                event_id="audit-1",
                action_id="action-1",
                session_id=session.session_id,
                event_type=ApprovalAuditEventType.ALLOWED_ONCE,
                created_at=utc_now_iso(),
                actor="operator",
                note="single-use approval",
                details={"action_class": "navigate"},
            )

            store.save_approval_audit_event(event)
            loaded = store.load_approval_audit_events(session_id=session.session_id, action_id="action-1")
            store.close()

        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].event_type, ApprovalAuditEventType.ALLOWED_ONCE)
        self.assertEqual(loaded[0].actor, "operator")
        self.assertEqual(loaded[0].details["action_class"], "navigate")