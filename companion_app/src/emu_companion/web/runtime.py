from __future__ import annotations

import tempfile
import threading
from dataclasses import replace
from pathlib import Path

from ..advisory import Fe3AdvisoryService
from ..approval import ActionProposalPreview, ApprovalService
from ..ai.config import AiConfig, ModelSelection, ProviderKind
from ..ai.events import AssistantCompleted, AssistantFailed, AssistantStateChanged, AssistantTextDelta
from ..ai.messages import ChatRequest, ChatResponse, TokenUsage
from ..ai.presence import AssistantState
from ..customization import CustomizationRegistry
from ..sessions import SQLiteConversationStore
from ..sessions.context import AgentRef, PersonaRef
from ..sessions.models import SessionResumeSnapshot, utc_now_iso
from ..sessions.service import ConversationService
from ..state import (
    ActionClass,
    ActionLifecycleState,
    AssistantDomain,
    ConversationDomain,
    PendingActionRecord,
    PendingActionsDomain,
    UnifiedCompanionState,
)
from ..state.adapters import adapt_import_snapshot, adapt_monitor_snapshot
from ..ui_observer import FakeUiBackend, NativeWin32UiBackend, UiObserverService, UiRect, UiWindow, apply_ui_snapshot, navigation_preview_to_action
from .bindings import build_session_list_items, build_shell_view_model
from .live_sync import LegacyUiObserverSource, RebuildClientMonitorSource
from .sse_hub import CompanionEventHub


class CompanionWebRuntime:
    def __init__(
        self,
        *,
        state: UnifiedCompanionState,
        session_service: ConversationService,
        ai_config: AiConfig,
        customization_registry: CustomizationRegistry,
        advisory_service: Fe3AdvisoryService | None = None,
        approval_service: ApprovalService | None = None,
        ui_observer_service: UiObserverService | None = None,
        ui_snapshot=None,
        mode: str = "demo",
        state_sync=None,
        state_sync_interval_s: float | None = None,
        cleanup_callback=None,
    ) -> None:
        self._lock = threading.RLock()
        self._state = state
        self._session_service = session_service
        self._ai_config = ai_config
        self._customization_registry = customization_registry
        self._advisory_service = advisory_service or Fe3AdvisoryService(customization_registry=customization_registry)
        self._approval_service = approval_service or ApprovalService()
        self._ui_observer_service = ui_observer_service
        self._ui_snapshot = ui_snapshot
        self._mode = mode
        self._state_sync = state_sync
        self._state_sync_interval_s = state_sync_interval_s if state_sync_interval_s is not None and state_sync_interval_s > 0 else None
        self._state_sync_stop = threading.Event()
        self._state_sync_thread: threading.Thread | None = None
        self._active_session_id = state.conversation.active_session_id
        self._hub = CompanionEventHub()
        self._cleanup_callback = cleanup_callback
        self._hub.publish_snapshot(self.snapshot_payload())
        if self._state_sync_interval_s is not None:
            self._state_sync_thread = threading.Thread(target=self._state_sync_loop, daemon=True)
            self._state_sync_thread.start()

    @property
    def event_hub(self) -> CompanionEventHub:
        return self._hub

    def close(self) -> None:
        self._state_sync_stop.set()
        if self._state_sync_thread is not None:
            self._state_sync_thread.join(timeout=max(2.0, self._state_sync_interval_s or 0.0))
        if self._cleanup_callback is not None:
            self._cleanup_callback()

    def bootstrap_payload(self) -> dict[str, object]:
        return {
            "shell": self.snapshot_payload(),
            "meta": {
                "app": "emu-ai-companion",
                "mode": self._mode,
                "generated_at": utc_now_iso(),
            },
        }

    def snapshot_payload(self, *, refresh_external: bool = True) -> dict[str, object]:
        with self._lock:
            if refresh_external:
                self._refresh_external_sources_locked()
            sessions = tuple(self._session_service.list_sessions(limit=20))
            session_snapshot = self._load_active_session_locked()
            self._sync_conversation_domain_locked(session_snapshot)
            self._expire_stale_actions_locked()
            self._refresh_recommendations_locked()
            session_items = build_session_list_items(sessions, active_session_id=self._active_session_id)
            shell = build_shell_view_model(
                state=self._state,
                sessions=session_items,
                session_snapshot=session_snapshot,
                ai_config=self._ai_config,
                customization_registry=self._customization_registry,
                ui_snapshot=self._ui_snapshot,
            )
            return shell.to_dict()

    def replace_state(self, state: UnifiedCompanionState, *, ui_snapshot=None) -> None:
        with self._lock:
            self._state = state
            if ui_snapshot is not None:
                self._ui_snapshot = ui_snapshot
            self._refresh_recommendations_locked()
            self._hub.publish_snapshot(self.snapshot_payload())

    def preview_action(
        self,
        *,
        recommendation_id: str | None = None,
        primitive_id: str | None = None,
        primitive_key: str | None = None,
        proposal: dict[str, object] | None = None,
        session_id: str | None = None,
        actor: str = "assistant",
    ) -> dict[str, object]:
        with self._lock:
            resolved_session_id = self._ensure_action_session_locked(session_id)
            if proposal is not None:
                action_proposal = ActionProposalPreview.from_dict(proposal)
                self._state, record, events = self._approval_service.preview_proposal(
                    self._state,
                    session_id=resolved_session_id,
                    proposal=action_proposal,
                    actor=actor,
                )
            elif recommendation_id is not None:
                self._state, record, events = self._approval_service.preview_from_recommendation(
                    self._state,
                    session_id=resolved_session_id,
                    recommendation_id=recommendation_id,
                    primitive_id=primitive_id,
                    primitive_key=primitive_key,
                    ui_snapshot=self._ui_snapshot,
                    actor=actor,
                )
            else:
                raise ValueError("Preview requests require either a recommendation target or a structured proposal.")
            self._record_audit_events_locked(events)
            snapshot = self.snapshot_payload()
        self._hub.publish("action_preview", {"action_id": record.action_id, "lifecycle_state": record.lifecycle_state.value})
        self._hub.publish_snapshot(snapshot)
        return self.action_detail(record.action_id)

    def request_action_approval(self, *, action_id: str, actor: str = "operator", note: str | None = None) -> dict[str, object]:
        with self._lock:
            self._state, record, events = self._approval_service.request_approval(
                self._state,
                action_id=action_id,
                actor=actor,
                note=note,
            )
            self._record_audit_events_locked(events)
            snapshot = self.snapshot_payload()
        self._hub.publish("action_decision", {"action_id": record.action_id, "lifecycle_state": record.lifecycle_state.value})
        self._hub.publish_snapshot(snapshot)
        return self.action_detail(action_id)

    def decide_action(
        self,
        *,
        action_id: str,
        decision: str,
        actor: str = "operator",
        reason: str | None = None,
    ) -> dict[str, object]:
        with self._lock:
            self._state, record, events = self._approval_service.decide(
                self._state,
                action_id=action_id,
                decision=decision,
                actor=actor,
                reason=reason,
            )
            self._record_audit_events_locked(events)
            snapshot = self.snapshot_payload()
        self._hub.publish("action_decision", {"action_id": record.action_id, "lifecycle_state": record.lifecycle_state.value})
        self._hub.publish_snapshot(snapshot)
        return self.action_detail(action_id)

    def execute_action(self, *, action_id: str, actor: str = "operator") -> dict[str, object]:
        with self._lock:
            self._state, record, events, refreshed_snapshot = self._approval_service.execute(
                self._state,
                action_id=action_id,
                actor=actor,
                ui_observer_service=self._ui_observer_service,
                ui_snapshot=self._ui_snapshot,
            )
            if refreshed_snapshot is not None:
                self._ui_snapshot = refreshed_snapshot
            self._record_audit_events_locked(events)
            snapshot = self.snapshot_payload()
        self._hub.publish("action_execution", {"action_id": record.action_id, "lifecycle_state": record.lifecycle_state.value})
        self._hub.publish_snapshot(snapshot)
        return self.action_detail(action_id)

    def action_detail(self, action_id: str) -> dict[str, object]:
        with self._lock:
            action = next((record for record in self._state.pending_actions.records if record.action_id == action_id), None)
            if action is None:
                raise ValueError(f"Action '{action_id}' was not found.")
            audit_events = self._session_service.load_approval_audit_events(
                session_id=action.session_id,
                action_id=action.action_id,
                limit=100,
            )
            return {
                "action": action.to_dict(),
                "audit_events": [event.to_dict() for event in audit_events],
            }

    def sessions_payload(self) -> dict[str, object]:
        with self._lock:
            sessions = tuple(self._session_service.list_sessions(limit=20))
            items = build_session_list_items(sessions, active_session_id=self._active_session_id)
            return {"sessions": [item.to_dict() for item in items]}

    def create_session(
        self,
        *,
        title: str | None = None,
        agent_id: str | None = None,
        persona_id: str | None = None,
    ) -> dict[str, object]:
        with self._lock:
            agent_ref = AgentRef(agent_id) if agent_id else None
            persona_ref = PersonaRef(persona_id) if persona_id else None
            session = self._session_service.start_session(title=title, agent_ref=agent_ref, persona_ref=persona_ref)
            self._active_session_id = session.session_id
            self._state = replace(
                self._state,
                conversation=replace(
                    self._state.conversation,
                    active_session_id=session.session_id,
                    agent_ref=session.agent_ref,
                    persona_ref=session.persona_ref,
                    updated_at=session.updated_at,
                ),
            )
            snapshot = self.snapshot_payload()
            self._hub.publish_snapshot(snapshot)
            return {"session_id": session.session_id, "title": session.title}

    def update_selection(
        self,
        *,
        session_id: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        agent_id: str | None = None,
        persona_id: str | None = None,
    ) -> dict[str, object]:
        with self._lock:
            if session_id is not None:
                self._active_session_id = session_id
            current_selection = self._state.conversation.selection or self._ai_config.default_selection
            resolved_provider = ProviderKind(provider) if provider is not None else current_selection.provider
            resolved_model = model or current_selection.model
            selection = ModelSelection(provider=resolved_provider, model=resolved_model)
            agent_ref = AgentRef(agent_id) if agent_id else self._state.conversation.agent_ref
            persona_ref = PersonaRef(persona_id) if persona_id else self._state.conversation.persona_ref
            if self._active_session_id is not None and (agent_id is not None or persona_id is not None):
                session = self._session_service.update_session_refs(
                    self._active_session_id,
                    agent_ref=agent_ref,
                    persona_ref=persona_ref,
                )
                agent_ref = session.agent_ref
                persona_ref = session.persona_ref
            self._state = replace(
                self._state,
                conversation=replace(
                    self._state.conversation,
                    active_session_id=self._active_session_id,
                    selection=selection,
                    agent_ref=agent_ref,
                    persona_ref=persona_ref,
                    updated_at=utc_now_iso(),
                ),
            )
            snapshot = self.snapshot_payload()
            self._hub.publish_snapshot(snapshot)
            return {"status": "ok", "active_session_id": self._active_session_id}

    def submit_chat(
        self,
        *,
        session_id: str | None,
        text: str,
        provider: str | None = None,
        model: str | None = None,
        agent_id: str | None = None,
        persona_id: str | None = None,
    ) -> dict[str, object]:
        if not text.strip():
            raise ValueError("Chat text must be non-empty.")
        with self._lock:
            if session_id is None:
                session_id = self._active_session_id
            if session_id is None:
                created = self.create_session()
                session_id = str(created["session_id"])
            current_selection = self._state.conversation.selection or self._ai_config.default_selection
            selection = ModelSelection(
                provider=ProviderKind(provider) if provider is not None else current_selection.provider,
                model=model or current_selection.model,
            )
            active_agent_ref = AgentRef(agent_id) if agent_id is not None else self._state.conversation.agent_ref
            active_persona_ref = PersonaRef(persona_id) if persona_id is not None else self._state.conversation.persona_ref
            self._state = replace(
                self._state,
                conversation=replace(
                    self._state.conversation,
                    active_session_id=session_id,
                    selection=selection,
                    agent_ref=active_agent_ref,
                    persona_ref=active_persona_ref,
                    updated_at=utc_now_iso(),
                ),
            )
            self._active_session_id = session_id
            worker = threading.Thread(
                target=self._run_chat,
                kwargs={
                    "session_id": session_id,
                    "text": text,
                    "selection": selection,
                    "agent_ref": active_agent_ref,
                    "persona_ref": active_persona_ref,
                },
                daemon=True,
            )
            worker.start()
            return {"status": "accepted", "session_id": session_id}

    def _run_chat(
        self,
        *,
        session_id: str,
        text: str,
        selection: ModelSelection,
        agent_ref: AgentRef | None,
        persona_ref: PersonaRef | None,
    ) -> None:
        for stream_event in self._session_service.stream_reply(
            session_id,
            user_text=text,
            selection=selection,
            agent_ref=agent_ref,
            persona_ref=persona_ref,
        ):
            payload = stream_event.payload
            if isinstance(payload, AssistantStateChanged):
                with self._lock:
                    self._state = replace(
                        self._state,
                        assistant=AssistantDomain(state=payload.state, updated_at=utc_now_iso()),
                    )
                    snapshot = self.snapshot_payload()
                self._hub.publish("assistant_state", {"state": payload.state.value, "detail": payload.detail})
                self._hub.publish_snapshot(snapshot)
            elif isinstance(payload, AssistantTextDelta):
                self._hub.publish(
                    "chat_delta",
                    {
                        "session_id": session_id,
                        "message_id": stream_event.message_id,
                        "text": payload.text,
                    },
                )
            elif isinstance(payload, AssistantCompleted):
                with self._lock:
                    snapshot = self.snapshot_payload()
                self._hub.publish(
                    "chat_completed",
                    {
                        "session_id": session_id,
                        "message_id": stream_event.message_id,
                        "text": payload.response.text,
                    },
                )
                self._hub.publish_snapshot(snapshot)
            elif isinstance(payload, AssistantFailed):
                with self._lock:
                    snapshot = self.snapshot_payload()
                self._hub.publish(
                    "chat_failed",
                    {
                        "session_id": session_id,
                        "message_id": stream_event.message_id,
                        "error": str(payload.error),
                    },
                )
                self._hub.publish_snapshot(snapshot)

    def _sync_conversation_domain_locked(self, session_snapshot: SessionResumeSnapshot | None) -> None:
        if session_snapshot is None:
            return
        selection = self._state.conversation.selection
        if selection is None:
            for message in reversed(session_snapshot.messages):
                if message.provider is not None and message.model is not None:
                    selection = ModelSelection(provider=ProviderKind(message.provider), model=message.model)
                    break
        self._state = replace(
            self._state,
            conversation=replace(
                self._state.conversation,
                active_session_id=session_snapshot.session.session_id,
                message_count=len(session_snapshot.messages),
                rolling_summary_id=(
                    session_snapshot.rolling_summary.summary_id if session_snapshot.rolling_summary is not None else None
                ),
                context_bundle_id=(
                    session_snapshot.latest_context_bundle.bundle_id if session_snapshot.latest_context_bundle is not None else None
                ),
                selection=selection,
                agent_ref=session_snapshot.session.agent_ref,
                persona_ref=session_snapshot.session.persona_ref,
                updated_at=session_snapshot.session.updated_at,
            ),
        )

    def _load_active_session_locked(self) -> SessionResumeSnapshot | None:
        if self._active_session_id is None:
            return None
        return self._session_service.load_snapshot(self._active_session_id)

    def _refresh_recommendations_locked(self) -> None:
        self._state = self._advisory_service.refresh_state(self._state, ui_snapshot=self._ui_snapshot)

    def _refresh_external_sources_locked(self) -> None:
        if self._state_sync is None:
            return
        self._state, self._ui_snapshot = self._state_sync(self._state, self._ui_snapshot)

    def _record_audit_events_locked(self, events) -> None:
        for event in events:
            self._session_service.record_approval_audit_event(event)

    def _expire_stale_actions_locked(self) -> None:
        self._state, events = self._approval_service.expire_stale_actions(
            self._state,
            ui_snapshot=self._ui_snapshot,
        )
        self._record_audit_events_locked(events)

    def _ensure_action_session_locked(self, session_id: str | None) -> str:
        if session_id is not None:
            self._active_session_id = session_id
            return session_id
        if self._active_session_id is not None:
            return self._active_session_id
        created = self.create_session()
        return str(created["session_id"])

    def _state_sync_loop(self) -> None:
        while not self._state_sync_stop.wait(self._state_sync_interval_s or 1.0):
            snapshot = self.snapshot_payload()
            self._hub.publish_snapshot(snapshot)


class _DemoAiCore:
    def __init__(self) -> None:
        self.default_selection = ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest")

    def stream(self, request: ChatRequest[object]):
        _ = request
        yield AssistantStateChanged(state=AssistantState.THINKING, detail="reviewing current session context")
        yield AssistantStateChanged(state=AssistantState.SPEAKING, detail="streaming response")
        yield AssistantTextDelta("Telemetry looks stable. ")
        yield AssistantTextDelta("Map page is visible and no modal dialog is blocking navigation.")
        yield AssistantCompleted(
            ChatResponse(
                provider=ProviderKind.MISTRAL,
                model="mistral-small-latest",
                text="Telemetry looks stable. Map page is visible and no modal dialog is blocking navigation.",
                usage=TokenUsage(input_tokens=12, output_tokens=11, total_tokens=23),
            )
        )
        yield AssistantStateChanged(state=AssistantState.IDLE)

    def complete(self, request: ChatRequest[object]):
        _ = request
        return ChatResponse(
            provider=ProviderKind.MISTRAL,
            model="mistral-small-latest",
            text="Summary unavailable in demo mode.",
        )


class _LiveModeAiCore:
    def __init__(self, mode: str) -> None:
        self.default_selection = ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest")
        self._mode = mode

    def stream(self, request: ChatRequest[object]):
        _ = request
        text = self._response_text()
        midpoint = max(1, len(text) // 2)
        yield AssistantStateChanged(state=AssistantState.THINKING, detail="reviewing current read-only live context")
        yield AssistantStateChanged(state=AssistantState.SPEAKING, detail="streaming safe mode summary")
        yield AssistantTextDelta(text[:midpoint])
        yield AssistantTextDelta(text[midpoint:])
        yield AssistantCompleted(
            ChatResponse(
                provider=ProviderKind.MISTRAL,
                model="mistral-small-latest",
                text=text,
                usage=TokenUsage(input_tokens=14, output_tokens=18, total_tokens=32),
            )
        )
        yield AssistantStateChanged(state=AssistantState.IDLE)

    def complete(self, request: ChatRequest[object]):
        _ = request
        return ChatResponse(
            provider=ProviderKind.MISTRAL,
            model="mistral-small-latest",
            text=self._response_text(),
        )

    def _response_text(self) -> str:
        if self._mode == "monitor":
            return "Read-only monitor mode is active. The companion mirrors rebuild_client telemetry and import state without opening USB."
        return "Legacy UI mode is active. The companion observes eManagerII.exe via Win32 and only allows approved main-window focus."


def create_monitor_runtime(
    *,
    monitor_base_url: str = "http://127.0.0.1:8765",
    poll_interval_s: float = 1.0,
    timeout_s: float = 1.0,
) -> CompanionWebRuntime:
    source = RebuildClientMonitorSource(base_url=monitor_base_url, timeout_s=timeout_s)
    return _create_live_runtime(
        mode="monitor",
        session_title="Monitor read-only session",
        ai_core=_LiveModeAiCore("monitor"),
        state_sync=source.refresh,
        state_sync_interval_s=poll_interval_s,
    )


def create_legacy_ui_runtime(
    *,
    target_pid: int | None = None,
    process_name: str = "eManagerII.exe",
    poll_interval_s: float = 1.0,
    ui_backend=None,
) -> CompanionWebRuntime:
    backend = ui_backend or NativeWin32UiBackend()
    ui_service = UiObserverService(backend)
    source = LegacyUiObserverSource(
        ui_observer_service=ui_service,
        target_pid=target_pid,
        process_name=process_name,
    )
    return _create_live_runtime(
        mode="legacy-ui",
        session_title="Legacy UI observation session",
        ai_core=_LiveModeAiCore("legacy-ui"),
        state_sync=source.refresh,
        state_sync_interval_s=poll_interval_s,
        ui_observer_service=ui_service,
    )


def create_demo_runtime() -> CompanionWebRuntime:
    temp_dir = tempfile.TemporaryDirectory()
    store = SQLiteConversationStore(Path(temp_dir.name) / "sessions.sqlite3")
    registry = CustomizationRegistry.build_default()
    ai_config = AiConfig.default()
    service = ConversationService(
        ai_core=_DemoAiCore(),
        store=store,
        customization_registry=registry,
    )
    state = UnifiedCompanionState(
        conversation=ConversationDomain(selection=ai_config.default_selection),
        assistant=AssistantDomain(state=AssistantState.IDLE, updated_at=utc_now_iso()),
    )
    state = adapt_monitor_snapshot(
        state,
        {
            "status": {
                "phase": "streaming",
                "connected": True,
                "selector": 1,
                "message": "bridge mirror healthy",
                "error": None,
                "timestamp": 1710000000.0,
            },
            "catalog": {
                "invalid_marker": -32768,
                "live_channels": [
                    {
                        "record_index": 0,
                        "channel_id": 1101,
                        "label": "Engine Speed",
                        "label_unit": "rpm",
                        "display_unit": "rpm",
                        "scale_factor": 1.0,
                        "offset": 0.0,
                        "display_decimals": 0,
                        "mapping_status": "confirmed",
                        "scale_status": "confirmed",
                        "note": "Anchor from live stats and logger resources.",
                    },
                    {
                        "record_index": 1,
                        "channel_id": 1110,
                        "label": "Battery Voltage",
                        "label_unit": "V",
                        "display_unit": "V",
                        "scale_factor": 0.001,
                        "offset": 0.0,
                        "display_decimals": 3,
                        "mapping_status": "correlation-partial",
                        "scale_status": "correlation-partial",
                        "note": "Voltage channels share a 1/1000 display factor.",
                    },
                    {
                        "record_index": 2,
                        "channel_id": 1201,
                        "label": "Coolant Temp",
                        "label_unit": "C",
                        "display_unit": "C",
                        "scale_factor": 0.1,
                        "offset": 0.0,
                        "display_decimals": 1,
                        "mapping_status": "confirmed",
                        "scale_status": "confirmed",
                        "note": "Thermal context for safe timing review.",
                    },
                    {
                        "record_index": 3,
                        "channel_id": 1202,
                        "label": "Intake Air Temp",
                        "label_unit": "C",
                        "display_unit": "C",
                        "scale_factor": 0.1,
                        "offset": 0.0,
                        "display_decimals": 1,
                        "mapping_status": "confirmed",
                        "scale_status": "confirmed",
                        "note": "Charge temperature observation for FE3 gating.",
                    },
                ],
                "documented_non_live_constants": [],
            },
            "last_sample": {
                "rpm": 3120,
                "channel_id": 1101,
                "label": "Engine Speed",
                "unit": "rpm",
                "record_prefix": [1, 2],
                "live_channel_count": 4,
                "channel_values": [3120, 13880, 860, 340],
                "timestamp": 1710000001.0,
                "sample_count": 6,
            },
            "sample_count": 6,
        },
    )
    state = adapt_import_snapshot(
        state,
        {
            "job": {
                "running": False,
                "phase": "completed",
                "message": "import completed",
                "error": None,
                "started_at": 1710000002.0,
                "finished_at": 1710000004.0,
                "result_id": "import_demo",
                "pages_expected": 128,
            },
            "last_result_meta": {"status": "ok"},
        },
    )
    backend = FakeUiBackend(
        windows=(
            UiWindow(
                hwnd=100,
                pid=4242,
                process_name="eManagerII.exe",
                class_name="CMap1View",
                title="Airflow Adjustment Map",
                rect=UiRect(20, 20, 980, 720),
                children=(
                    UiWindow(
                        hwnd=101,
                        pid=4242,
                        process_name="eManagerII.exe",
                        class_name="SysTreeView32",
                        title="Map Tree",
                    ),
                    UiWindow(
                        hwnd=102,
                        pid=4242,
                        process_name="eManagerII.exe",
                        class_name="STATIC",
                        title="Map Trace",
                    ),
                ),
            ),
        )
    )
    ui_service = UiObserverService(backend)
    ui_snapshot = ui_service.observe(target_pid=4242)
    state = apply_ui_snapshot(state, ui_snapshot)
    state = replace(state, pending_actions=PendingActionsDomain(records=()))
    preview_action = navigation_preview_to_action(
        ui_snapshot.navigation_primitives[1],
        created_at=utc_now_iso(),
    ) if len(ui_snapshot.navigation_primitives) > 1 else PendingActionRecord(
        action_id="action_demo_1",
        action_class=ActionClass.NAVIGATE,
        lifecycle_state=ActionLifecycleState.PREVIEW_READY,
        created_at=utc_now_iso(),
        preview_payload={"primitive_key": "focus-main-window"},
        justification="Reversible navigation preview.",
        risk_label="low",
    )
    state = replace(state, pending_actions=PendingActionsDomain(records=(preview_action,)))

    session = service.start_session(title="Workshop telemetry", agent_ref=registry.default_agent_ref())
    for _ in service.stream_reply(session.session_id, user_text="Summarize the current telemetry state."):
        pass
    state = replace(
        state,
        conversation=replace(
            state.conversation,
            active_session_id=session.session_id,
            agent_ref=session.agent_ref,
            persona_ref=session.persona_ref,
            updated_at=session.updated_at,
        ),
    )

    def cleanup() -> None:
        store.close()
        temp_dir.cleanup()

    return CompanionWebRuntime(
        state=state,
        session_service=service,
        ai_config=ai_config,
        customization_registry=registry,
        advisory_service=Fe3AdvisoryService(customization_registry=registry),
        approval_service=ApprovalService(),
        ui_observer_service=ui_service,
        ui_snapshot=ui_snapshot,
        mode="demo",
        cleanup_callback=cleanup,
    )


def _create_live_runtime(
    *,
    mode: str,
    session_title: str,
    ai_core,
    state_sync,
    state_sync_interval_s: float,
    ui_observer_service: UiObserverService | None = None,
) -> CompanionWebRuntime:
    temp_dir = tempfile.TemporaryDirectory()
    store = SQLiteConversationStore(Path(temp_dir.name) / "sessions.sqlite3")
    registry = CustomizationRegistry.build_default()
    ai_config = AiConfig.default()
    service = ConversationService(
        ai_core=ai_core,
        store=store,
        customization_registry=registry,
    )
    state = UnifiedCompanionState(
        conversation=ConversationDomain(selection=ai_config.default_selection),
        assistant=AssistantDomain(state=AssistantState.IDLE, updated_at=utc_now_iso()),
        pending_actions=PendingActionsDomain(records=()),
    )
    session = service.start_session(title=session_title, agent_ref=registry.default_agent_ref())
    state = replace(
        state,
        conversation=replace(
            state.conversation,
            active_session_id=session.session_id,
            agent_ref=session.agent_ref,
            persona_ref=session.persona_ref,
            updated_at=session.updated_at,
        ),
    )

    def cleanup() -> None:
        store.close()
        temp_dir.cleanup()

    return CompanionWebRuntime(
        state=state,
        session_service=service,
        ai_config=ai_config,
        customization_registry=registry,
        advisory_service=Fe3AdvisoryService(customization_registry=registry),
        approval_service=ApprovalService(),
        ui_observer_service=ui_observer_service,
        ui_snapshot=None,
        mode=mode,
        state_sync=state_sync,
        state_sync_interval_s=state_sync_interval_s,
        cleanup_callback=cleanup,
    )