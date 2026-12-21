from __future__ import annotations

import json
from dataclasses import replace
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from ..sessions.context import EvidenceLevel, ObservationMeta, SourceKind
from ..state import ConnectionStatus, StateObservation, TransportStatus, UnifiedCompanionState, adapt_import_snapshot, adapt_monitor_snapshot, confidence_from_evidence
from ..ui_observer import UiObserverService, apply_ui_snapshot
from ..ui_observer.models import UiObservationSnapshot


class RebuildClientMonitorSource:
    def __init__(self, *, base_url: str, timeout_s: float = 1.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s
        self._last_monitor_signature: tuple[object, ...] | None = None
        self._last_import_signature: tuple[object, ...] | None = None
        self._last_error_key: str | None = None

    def refresh(
        self,
        state: UnifiedCompanionState,
        ui_snapshot: UiObservationSnapshot | None,
    ) -> tuple[UnifiedCompanionState, UiObservationSnapshot | None]:
        try:
            monitor_snapshot = self._fetch_json("/state")
        except (HTTPError, URLError, OSError, TimeoutError, ValueError) as exc:
            return self._apply_unavailable(state, str(exc)), ui_snapshot

        next_state = state
        monitor_signature = self._monitor_signature(monitor_snapshot)
        if monitor_signature != self._last_monitor_signature:
            next_state = adapt_monitor_snapshot(
                next_state,
                monitor_snapshot,
                source_ref="rebuild_client.monitor_http",
            )
            self._last_monitor_signature = monitor_signature
        self._last_error_key = None

        try:
            import_snapshot = self._fetch_json("/import/state")
        except (HTTPError, URLError, OSError, TimeoutError, ValueError):
            import_snapshot = None

        if import_snapshot is not None:
            import_signature = self._import_signature(import_snapshot)
            if import_signature != self._last_import_signature:
                next_state = adapt_import_snapshot(
                    next_state,
                    import_snapshot,
                    source_ref="rebuild_client.monitor_http.import",
                )
                self._last_import_signature = import_signature
        return next_state, ui_snapshot

    def _fetch_json(self, path: str) -> dict[str, object]:
        request = Request(f"{self._base_url}{path}", headers={"Accept": "application/json"})
        with urlopen(request, timeout=self._timeout_s) as response:
            payload = response.read().decode("utf-8")
        parsed = json.loads(payload)
        if not isinstance(parsed, dict):
            raise ValueError(f"Expected a JSON object from {path}.")
        return parsed

    def _apply_unavailable(self, state: UnifiedCompanionState, error_text: str) -> UnifiedCompanionState:
        error_key = error_text.strip() or "monitor-http-unavailable"
        observed_at = _utc_now_iso()
        status = StateObservation(
            observation_id=f"transport_status_{uuid4().hex}",
            value=TransportStatus(
                bridge_mode="monitor-http-readonly",
                bridge_available=ConnectionStatus.DISCONNECTED,
                device_connection=ConnectionStatus.DISCONNECTED,
                original_software_connection=ConnectionStatus.UNKNOWN,
                session_phase="unavailable",
                message=f"Monitor endpoint unavailable at {self._base_url}",
            ),
            meta=ObservationMeta(
                source_kind=SourceKind.TRANSPORT,
                source_ref="rebuild_client.monitor_http.status",
                observed_at=observed_at,
                evidence_level=EvidenceLevel.PARTIAL,
                notes=error_text,
            ),
            confidence=confidence_from_evidence(EvidenceLevel.PARTIAL, basis=("monitor-http-unavailable",)),
        )
        transport = replace(state.transport, status=status)
        if self._last_error_key != error_key:
            anomaly = StateObservation(
                observation_id=f"transport_anomaly_{uuid4().hex}",
                value=error_text,
                meta=ObservationMeta(
                    source_kind=SourceKind.TRANSPORT,
                    source_ref="rebuild_client.monitor_http.status.error",
                    observed_at=observed_at,
                    evidence_level=EvidenceLevel.RAW,
                ),
                confidence=confidence_from_evidence(EvidenceLevel.RAW, basis=("monitor-http-unavailable",)),
            )
            transport = replace(transport, anomalies=_append_history(transport.anomalies, anomaly, limit=8))
            self._last_error_key = error_key
        return replace(state, transport=transport)

    def _monitor_signature(self, snapshot: dict[str, object]) -> tuple[object, ...]:
        status = snapshot.get("status") if isinstance(snapshot.get("status"), dict) else {}
        return (
            status.get("phase"),
            status.get("connected"),
            status.get("selector"),
            status.get("message"),
            status.get("error"),
            status.get("timestamp"),
            snapshot.get("sample_count"),
        )

    def _import_signature(self, snapshot: dict[str, object]) -> tuple[object, ...]:
        job = snapshot.get("job") if isinstance(snapshot.get("job"), dict) else {}
        result_meta = snapshot.get("last_result_meta") if isinstance(snapshot.get("last_result_meta"), dict) else {}
        return (
            job.get("running"),
            job.get("phase"),
            job.get("message"),
            job.get("error"),
            job.get("started_at"),
            job.get("finished_at"),
            job.get("result_id"),
            result_meta.get("status"),
        )


class LegacyUiObserverSource:
    def __init__(
        self,
        *,
        ui_observer_service: UiObserverService,
        target_pid: int | None = None,
        process_name: str | None = None,
    ) -> None:
        self._ui_observer_service = ui_observer_service
        self._target_pid = target_pid
        self._process_name = process_name
        self._last_signature: tuple[object, ...] | None = None

    def refresh(
        self,
        state: UnifiedCompanionState,
        ui_snapshot: UiObservationSnapshot | None,
    ) -> tuple[UnifiedCompanionState, UiObservationSnapshot | None]:
        snapshot = self._ui_observer_service.observe(
            target_pid=self._target_pid,
            process_name=self._process_name,
        )
        signature = (
            snapshot.source_ref,
            None if snapshot.main_window is None else snapshot.main_window.hwnd,
            snapshot.active_page_key,
            snapshot.active_page_label,
            snapshot.blocking_state.value,
            snapshot.blocking_reason,
            snapshot.selected_panel,
            tuple(
                (primitive.key, primitive.executable, primitive.blocked_reason, primitive.target_hwnd)
                for primitive in snapshot.navigation_primitives
            ),
        )
        if signature == self._last_signature and ui_snapshot is not None:
            return state, ui_snapshot
        self._last_signature = signature
        return apply_ui_snapshot(state, snapshot), snapshot


def _append_history(records: tuple[StateObservation, ...], observation: StateObservation, *, limit: int) -> tuple[StateObservation, ...]:
    next_records = records + (observation,)
    if len(next_records) <= limit:
        return next_records
    return next_records[-limit:]


def _utc_now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()