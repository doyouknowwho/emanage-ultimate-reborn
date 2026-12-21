from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Mapping
from pathlib import Path

from ..approval.models import ApprovalAuditEvent, ApprovalAuditEventType
from ..ai.config import ModelSelection
from ..ai.messages import ChatRole, TokenUsage
from .context import (
    AgentRef,
    ContextBundle,
    PersonaRef,
    agent_ref_from_dict,
    agent_ref_to_dict,
    bundle_fingerprint,
    context_bundle_from_dict,
    persona_ref_from_dict,
    persona_ref_to_dict,
)
from .errors import SessionNotFoundError, SessionStoreError
from .models import (
    ConversationSession,
    MessageState,
    RollingSummary,
    SessionHandoff,
    SessionMessage,
    SessionResumeSnapshot,
    new_identifier,
    utc_now_iso,
)
from .store import ConversationStore


class SQLiteConversationStore(ConversationStore):
    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(self._db_path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA busy_timeout=5000")
        self._initialize_schema()

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def create_session(
        self,
        *,
        title: str | None = None,
        agent_ref: AgentRef | None = None,
        persona_ref: PersonaRef | None = None,
    ) -> ConversationSession:
        with self._lock:
            created_at = utc_now_iso()
            session = ConversationSession(
                session_id=new_identifier("session"),
                title=title or f"Session {created_at}",
                created_at=created_at,
                updated_at=created_at,
                agent_ref=agent_ref,
                persona_ref=persona_ref,
            )
            with self._connection:
                self._connection.execute(
                    """
                    INSERT INTO sessions (
                        session_id, title, created_at, updated_at,
                        agent_ref_json, persona_ref_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session.session_id,
                        session.title,
                        session.created_at,
                        session.updated_at,
                        _json_dumps(agent_ref_to_dict(session.agent_ref)),
                        _json_dumps(persona_ref_to_dict(session.persona_ref)),
                    ),
                )
            return session

    def get_session(self, session_id: str) -> ConversationSession:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if row is None:
                raise SessionNotFoundError(f"Session '{session_id}' was not found.")
            return self._row_to_session(row)

    def list_sessions(self, *, limit: int = 50) -> list[ConversationSession]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_session(row) for row in rows]

    def update_session_refs(
        self,
        session_id: str,
        *,
        agent_ref: AgentRef | None = None,
        persona_ref: PersonaRef | None = None,
    ) -> ConversationSession:
        with self._lock:
            session = self.get_session(session_id)
            updated = ConversationSession(
                session_id=session.session_id,
                title=session.title,
                created_at=session.created_at,
                updated_at=utc_now_iso(),
                agent_ref=agent_ref if agent_ref is not None else session.agent_ref,
                persona_ref=persona_ref if persona_ref is not None else session.persona_ref,
            )
            with self._connection:
                self._connection.execute(
                    """
                    UPDATE sessions
                    SET updated_at = ?, agent_ref_json = ?, persona_ref_json = ?
                    WHERE session_id = ?
                    """,
                    (
                        updated.updated_at,
                        _json_dumps(agent_ref_to_dict(updated.agent_ref)),
                        _json_dumps(persona_ref_to_dict(updated.persona_ref)),
                        updated.session_id,
                    ),
                )
            return updated

    def append_user_message(
        self,
        session_id: str,
        *,
        content: str,
        context_bundle_id: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> SessionMessage:
        return self._append_message(
            session_id=session_id,
            role=ChatRole.USER,
            content=content,
            state=MessageState.COMPLETE,
            context_bundle_id=context_bundle_id,
            metadata=metadata,
        )

    def create_assistant_message(
        self,
        session_id: str,
        *,
        selection: ModelSelection,
        context_bundle_id: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> SessionMessage:
        return self._append_message(
            session_id=session_id,
            role=ChatRole.ASSISTANT,
            content="",
            state=MessageState.STREAMING,
            provider=selection.provider.value,
            model=selection.model,
            context_bundle_id=context_bundle_id,
            metadata=metadata,
        )

    def checkpoint_assistant_message(self, message_id: str, *, content: str) -> SessionMessage:
        with self._lock:
            now = utc_now_iso()
            with self._connection:
                self._connection.execute(
                    "UPDATE messages SET content = ?, updated_at = ? WHERE message_id = ?",
                    (content, now, message_id),
                )
            return self._get_message(message_id)

    def finalize_assistant_message(
        self,
        message_id: str,
        *,
        content: str,
        state: MessageState,
        usage: TokenUsage | None = None,
        error_text: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> SessionMessage:
        with self._lock:
            now = utc_now_iso()
            message = self._get_message(message_id)
            merged_metadata = _merge_metadata(message.metadata, metadata)
            with self._connection:
                self._connection.execute(
                    """
                    UPDATE messages
                    SET content = ?, state = ?, usage_json = ?, error_text = ?, metadata_json = ?, updated_at = ?
                    WHERE message_id = ?
                    """,
                    (
                        content,
                        state.value,
                        _json_dumps(_usage_to_dict(usage)),
                        error_text,
                        _json_dumps(dict(merged_metadata) if merged_metadata is not None else None),
                        now,
                        message_id,
                    ),
                )
                self._touch_session(message.session_id, now)
            return self._get_message(message_id)

    def mark_abandoned_streams(self, session_id: str) -> int:
        with self._lock:
            self.get_session(session_id)
            now = utc_now_iso()
            with self._connection:
                cursor = self._connection.execute(
                    """
                    UPDATE messages
                    SET state = ?, updated_at = ?, error_text = COALESCE(error_text, ?)
                    WHERE session_id = ? AND state = ?
                    """,
                    (
                        MessageState.ABANDONED.value,
                        now,
                        "Assistant stream was interrupted before completion.",
                        session_id,
                        MessageState.STREAMING.value,
                    ),
                )
                if cursor.rowcount:
                    self._touch_session(session_id, now)
            return int(cursor.rowcount)

    def load_messages(self, session_id: str, *, limit: int | None = None) -> list[SessionMessage]:
        with self._lock:
            self.get_session(session_id)
            if limit is None:
                rows = self._connection.execute(
                    "SELECT * FROM messages WHERE session_id = ? ORDER BY sequence_no ASC",
                    (session_id,),
                ).fetchall()
            else:
                rows = self._connection.execute(
                    """
                    SELECT * FROM (
                        SELECT * FROM messages WHERE session_id = ? ORDER BY sequence_no DESC LIMIT ?
                    ) ORDER BY sequence_no ASC
                    """,
                    (session_id, limit),
                ).fetchall()
            return [self._row_to_message(row) for row in rows]

    def save_context_bundle(self, session_id: str, bundle: ContextBundle) -> ContextBundle:
        with self._lock:
            self.get_session(session_id)
            fingerprint = bundle_fingerprint(bundle)
            existing_row = self._connection.execute(
                """
                SELECT payload_json FROM context_bundles
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            if existing_row is not None:
                existing_bundle = context_bundle_from_dict(_json_loads(existing_row["payload_json"]))
                if bundle_fingerprint(existing_bundle) == fingerprint:
                    if bundle.agent_ref is not None or bundle.persona_ref is not None:
                        self.update_session_refs(
                            session_id,
                            agent_ref=bundle.agent_ref,
                            persona_ref=bundle.persona_ref,
                        )
                    return existing_bundle

            effective_bundle = ContextBundle(
                bundle_id=bundle.bundle_id,
                session_id=session_id,
                created_at=bundle.created_at,
                schema_version=bundle.schema_version,
                agent_ref=bundle.agent_ref,
                persona_ref=bundle.persona_ref,
                bridge_state=bundle.bridge_state,
                legacy_ui_state=bundle.legacy_ui_state,
                engine_observations=bundle.engine_observations,
                extras=bundle.extras,
            )
            with self._connection:
                self._connection.execute(
                    """
                    INSERT INTO context_bundles (
                        bundle_id, session_id, created_at, schema_version, fingerprint, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        effective_bundle.bundle_id,
                        session_id,
                        effective_bundle.created_at,
                        effective_bundle.schema_version,
                        fingerprint,
                        _json_dumps(_context_bundle_to_stored_dict(effective_bundle)),
                    ),
                )
                self._touch_session(session_id, utc_now_iso())
            if effective_bundle.agent_ref is not None or effective_bundle.persona_ref is not None:
                self.update_session_refs(
                    session_id,
                    agent_ref=effective_bundle.agent_ref,
                    persona_ref=effective_bundle.persona_ref,
                )
            return effective_bundle

    def latest_context_bundle(self, session_id: str) -> ContextBundle | None:
        with self._lock:
            self.get_session(session_id)
            row = self._connection.execute(
                """
                SELECT payload_json FROM context_bundles
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            return context_bundle_from_dict(_json_loads(row["payload_json"]))

    def save_rolling_summary(self, summary: RollingSummary) -> RollingSummary:
        with self._lock:
            self.get_session(summary.session_id)
            with self._connection:
                self._connection.execute(
                    """
                    INSERT INTO rolling_summaries (
                        summary_id, session_id, created_at, schema_version,
                        up_to_sequence, synopsis, stable_facts_json,
                        open_threads_json, context_bundle_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        summary.summary_id,
                        summary.session_id,
                        summary.created_at,
                        summary.schema_version,
                        summary.up_to_sequence,
                        summary.synopsis,
                        _json_dumps(list(summary.stable_facts)),
                        _json_dumps(list(summary.open_threads)),
                        summary.context_bundle_id,
                    ),
                )
                self._touch_session(summary.session_id, utc_now_iso())
            return summary

    def latest_rolling_summary(self, session_id: str) -> RollingSummary | None:
        with self._lock:
            self.get_session(session_id)
            row = self._connection.execute(
                """
                SELECT * FROM rolling_summaries
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_summary(row)

    def save_handoff(self, handoff: SessionHandoff) -> SessionHandoff:
        with self._lock:
            self.get_session(handoff.session_id)
            with self._connection:
                self._connection.execute(
                    """
                    INSERT INTO handoffs (
                        handoff_id, session_id, created_at, schema_version, synopsis,
                        stable_facts_json, open_threads_json, context_bundle_id,
                        agent_ref_json, persona_ref_json, last_message_sequence
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        handoff.handoff_id,
                        handoff.session_id,
                        handoff.created_at,
                        handoff.schema_version,
                        handoff.synopsis,
                        _json_dumps(list(handoff.stable_facts)),
                        _json_dumps(list(handoff.open_threads)),
                        handoff.context_bundle_id,
                        _json_dumps(agent_ref_to_dict(handoff.agent_ref)),
                        _json_dumps(persona_ref_to_dict(handoff.persona_ref)),
                        handoff.last_message_sequence,
                    ),
                )
                self._touch_session(handoff.session_id, utc_now_iso())
            return handoff

    def latest_handoff(self, session_id: str) -> SessionHandoff | None:
        with self._lock:
            self.get_session(session_id)
            row = self._connection.execute(
                """
                SELECT * FROM handoffs
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (session_id,),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_handoff(row)

    def load_resume_snapshot(self, session_id: str) -> SessionResumeSnapshot:
        with self._lock:
            session = self.get_session(session_id)
            return SessionResumeSnapshot(
                session=session,
                messages=tuple(self.load_messages(session_id)),
                latest_context_bundle=self.latest_context_bundle(session_id),
                rolling_summary=self.latest_rolling_summary(session_id),
                latest_handoff=self.latest_handoff(session_id),
            )

    def save_approval_audit_event(self, event: ApprovalAuditEvent) -> ApprovalAuditEvent:
        with self._lock:
            if event.session_id is not None:
                self.get_session(event.session_id)
            with self._connection:
                self._connection.execute(
                    """
                    INSERT INTO approval_audit_events (
                        event_id, session_id, action_id, event_type, created_at, actor, note, details_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.event_id,
                        event.session_id,
                        event.action_id,
                        event.event_type.value,
                        event.created_at,
                        event.actor,
                        event.note,
                        _json_dumps(dict(event.details)),
                    ),
                )
                if event.session_id is not None:
                    self._touch_session(event.session_id, event.created_at)
            return event

    def load_approval_audit_events(
        self,
        *,
        session_id: str | None = None,
        action_id: str | None = None,
        limit: int = 200,
    ) -> list[ApprovalAuditEvent]:
        with self._lock:
            if session_id is not None:
                self.get_session(session_id)
            clauses: list[str] = []
            params: list[object] = []
            if session_id is not None:
                clauses.append("session_id = ?")
                params.append(session_id)
            if action_id is not None:
                clauses.append("action_id = ?")
                params.append(action_id)
            query = "SELECT * FROM approval_audit_events"
            if clauses:
                query += " WHERE " + " AND ".join(clauses)
            query += " ORDER BY created_at ASC LIMIT ?"
            params.append(limit)
            rows = self._connection.execute(query, tuple(params)).fetchall()
            return [self._row_to_approval_audit_event(row) for row in rows]

    def _initialize_schema(self) -> None:
        with self._lock:
            with self._connection:
                self._connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS sessions (
                        session_id TEXT PRIMARY KEY,
                        title TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        agent_ref_json TEXT,
                        persona_ref_json TEXT
                    );

                    CREATE TABLE IF NOT EXISTS messages (
                        message_id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        sequence_no INTEGER NOT NULL,
                        role TEXT NOT NULL,
                        content TEXT NOT NULL,
                        state TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        provider TEXT,
                        model TEXT,
                        usage_json TEXT,
                        metadata_json TEXT,
                        context_bundle_id TEXT,
                        error_text TEXT,
                        FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                    );

                    CREATE INDEX IF NOT EXISTS idx_messages_session_sequence
                        ON messages(session_id, sequence_no);

                    CREATE TABLE IF NOT EXISTS context_bundles (
                        bundle_id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        schema_version INTEGER NOT NULL,
                        fingerprint TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                    );

                    CREATE INDEX IF NOT EXISTS idx_context_bundles_session_created
                        ON context_bundles(session_id, created_at);

                    CREATE TABLE IF NOT EXISTS rolling_summaries (
                        summary_id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        schema_version INTEGER NOT NULL,
                        up_to_sequence INTEGER NOT NULL,
                        synopsis TEXT NOT NULL,
                        stable_facts_json TEXT NOT NULL,
                        open_threads_json TEXT NOT NULL,
                        context_bundle_id TEXT,
                        FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                    );

                    CREATE INDEX IF NOT EXISTS idx_rolling_summaries_session_created
                        ON rolling_summaries(session_id, created_at);

                    CREATE TABLE IF NOT EXISTS handoffs (
                        handoff_id TEXT PRIMARY KEY,
                        session_id TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        schema_version INTEGER NOT NULL,
                        synopsis TEXT NOT NULL,
                        stable_facts_json TEXT NOT NULL,
                        open_threads_json TEXT NOT NULL,
                        context_bundle_id TEXT,
                        agent_ref_json TEXT,
                        persona_ref_json TEXT,
                        last_message_sequence INTEGER NOT NULL,
                        FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                    );

                    CREATE INDEX IF NOT EXISTS idx_handoffs_session_created
                        ON handoffs(session_id, created_at);

                    CREATE TABLE IF NOT EXISTS approval_audit_events (
                        event_id TEXT PRIMARY KEY,
                        session_id TEXT,
                        action_id TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        note TEXT,
                        details_json TEXT,
                        FOREIGN KEY(session_id) REFERENCES sessions(session_id)
                    );

                    CREATE INDEX IF NOT EXISTS idx_approval_audit_session_created
                        ON approval_audit_events(session_id, created_at);

                    CREATE INDEX IF NOT EXISTS idx_approval_audit_action_created
                        ON approval_audit_events(action_id, created_at);
                    """
                )
            self._ensure_column("messages", "metadata_json", "TEXT")

    def _append_message(
        self,
        *,
        session_id: str,
        role: ChatRole,
        content: str,
        state: MessageState,
        provider: str | None = None,
        model: str | None = None,
        context_bundle_id: str | None = None,
        metadata: Mapping[str, object] | None = None,
    ) -> SessionMessage:
        with self._lock:
            self.get_session(session_id)
            created_at = utc_now_iso()
            message = SessionMessage(
                message_id=new_identifier("message"),
                session_id=session_id,
                sequence_no=self._next_sequence_no(session_id),
                role=role,
                content=content,
                state=state,
                created_at=created_at,
                updated_at=created_at,
                provider=provider,
                model=model,
                context_bundle_id=context_bundle_id,
                metadata=dict(metadata) if metadata is not None else None,
            )
            with self._connection:
                self._connection.execute(
                    """
                    INSERT INTO messages (
                        message_id, session_id, sequence_no, role, content,
                        state, created_at, updated_at, provider, model,
                        usage_json, metadata_json, context_bundle_id, error_text
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        message.message_id,
                        message.session_id,
                        message.sequence_no,
                        message.role.value,
                        message.content,
                        message.state.value,
                        message.created_at,
                        message.updated_at,
                        message.provider,
                        message.model,
                        _json_dumps(_usage_to_dict(message.usage)),
                        _json_dumps(dict(message.metadata) if message.metadata is not None else None),
                        message.context_bundle_id,
                        message.error_text,
                    ),
                )
                self._touch_session(session_id, created_at)
            return message

    def _get_message(self, message_id: str) -> SessionMessage:
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM messages WHERE message_id = ?",
                (message_id,),
            ).fetchone()
            if row is None:
                raise SessionStoreError(f"Message '{message_id}' was not found.")
            return self._row_to_message(row)

    def _next_sequence_no(self, session_id: str) -> int:
        with self._lock:
            row = self._connection.execute(
                "SELECT COALESCE(MAX(sequence_no), 0) AS max_sequence FROM messages WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            return int(row["max_sequence"]) + 1

    def _touch_session(self, session_id: str, updated_at: str) -> None:
        with self._lock:
            self._connection.execute(
                "UPDATE sessions SET updated_at = ? WHERE session_id = ?",
                (updated_at, session_id),
            )

    def _ensure_column(self, table_name: str, column_name: str, column_type: str) -> None:
        with self._lock:
            rows = self._connection.execute(f"PRAGMA table_info({table_name})").fetchall()
            existing_columns = {row[1] for row in rows}
            if column_name in existing_columns:
                return
            with self._connection:
                self._connection.execute(
                    f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}"
                )

    def _row_to_session(self, row: sqlite3.Row) -> ConversationSession:
        return ConversationSession(
            session_id=row["session_id"],
            title=row["title"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            agent_ref=agent_ref_from_dict(_json_loads(row["agent_ref_json"])) if row["agent_ref_json"] else None,
            persona_ref=persona_ref_from_dict(_json_loads(row["persona_ref_json"])) if row["persona_ref_json"] else None,
        )

    def _row_to_message(self, row: sqlite3.Row) -> SessionMessage:
        return SessionMessage(
            message_id=row["message_id"],
            session_id=row["session_id"],
            sequence_no=int(row["sequence_no"]),
            role=ChatRole(row["role"]),
            content=row["content"],
            state=MessageState(row["state"]),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            provider=row["provider"],
            model=row["model"],
            usage=_usage_from_dict(_json_loads(row["usage_json"])) if row["usage_json"] else None,
            context_bundle_id=row["context_bundle_id"],
            error_text=row["error_text"],
            metadata=_metadata_from_json(row["metadata_json"]),
        )

    def _row_to_summary(self, row: sqlite3.Row) -> RollingSummary:
        return RollingSummary(
            summary_id=row["summary_id"],
            session_id=row["session_id"],
            created_at=row["created_at"],
            schema_version=int(row["schema_version"]),
            up_to_sequence=int(row["up_to_sequence"]),
            synopsis=row["synopsis"],
            stable_facts=tuple(_json_loads(row["stable_facts_json"])),
            open_threads=tuple(_json_loads(row["open_threads_json"])),
            context_bundle_id=row["context_bundle_id"],
        )

    def _row_to_handoff(self, row: sqlite3.Row) -> SessionHandoff:
        return SessionHandoff(
            handoff_id=row["handoff_id"],
            session_id=row["session_id"],
            created_at=row["created_at"],
            schema_version=int(row["schema_version"]),
            synopsis=row["synopsis"],
            stable_facts=tuple(_json_loads(row["stable_facts_json"])),
            open_threads=tuple(_json_loads(row["open_threads_json"])),
            context_bundle_id=row["context_bundle_id"],
            agent_ref=agent_ref_from_dict(_json_loads(row["agent_ref_json"])) if row["agent_ref_json"] else None,
            persona_ref=persona_ref_from_dict(_json_loads(row["persona_ref_json"])) if row["persona_ref_json"] else None,
            last_message_sequence=int(row["last_message_sequence"]),
        )

    def _row_to_approval_audit_event(self, row: sqlite3.Row) -> ApprovalAuditEvent:
        details = _json_loads(row["details_json"]) if row["details_json"] else {}
        return ApprovalAuditEvent(
            event_id=row["event_id"],
            session_id=row["session_id"],
            action_id=row["action_id"],
            event_type=ApprovalAuditEventType(row["event_type"]),
            created_at=row["created_at"],
            actor=row["actor"],
            note=row["note"],
            details=details if isinstance(details, dict) else {},
        )


def _usage_to_dict(usage: TokenUsage | None) -> dict[str, int | None] | None:
    if usage is None:
        return None
    return {
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "total_tokens": usage.total_tokens,
    }


def _usage_from_dict(raw: dict[str, object] | None) -> TokenUsage | None:
    if raw is None:
        return None
    return TokenUsage(
        input_tokens=raw.get("input_tokens") if isinstance(raw.get("input_tokens"), int) else None,
        output_tokens=raw.get("output_tokens") if isinstance(raw.get("output_tokens"), int) else None,
        total_tokens=raw.get("total_tokens") if isinstance(raw.get("total_tokens"), int) else None,
    )


def _context_bundle_to_stored_dict(bundle: ContextBundle) -> dict[str, object]:
    from .context import context_bundle_to_dict

    return context_bundle_to_dict(bundle)


def _json_dumps(payload: object) -> str | None:
    if payload is None:
        return None
    return json.dumps(payload, sort_keys=True)


def _json_loads(payload: str) -> dict[str, object] | list[object]:
    try:
        decoded = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise SessionStoreError("Stored JSON payload is invalid.") from exc
    if isinstance(decoded, (dict, list)):
        return decoded
    raise SessionStoreError("Stored JSON payload has an unsupported type.")


def _metadata_from_json(payload: str | None) -> dict[str, object] | None:
    if not payload:
        return None
    decoded = _json_loads(payload)
    if isinstance(decoded, dict):
        return decoded
    raise SessionStoreError("Stored message metadata must be a JSON object.")


def _merge_metadata(
    existing: Mapping[str, object] | None,
    incoming: Mapping[str, object] | None,
) -> dict[str, object] | None:
    if existing is None and incoming is None:
        return None
    merged: dict[str, object] = {}
    if existing is not None:
        merged.update(existing)
    if incoming is not None:
        merged.update(incoming)
    return merged