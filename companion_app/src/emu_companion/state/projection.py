from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timezone
from uuid import uuid4

from ..sessions.context import ContextBundle, ContextPayload, EvidenceLevel, ObservationMeta, SourceKind
from .models import StateObservation, UnifiedCompanionState, merge_evidence_floor
from .selectors import select_available_live_constants


def project_context_bundle(
    state: UnifiedCompanionState,
    *,
    bundle_id: str | None = None,
    session_id: str | None = None,
    created_at: str | None = None,
) -> ContextBundle:
    created_value = created_at or _latest_known_timestamp(state) or _utc_now_iso()
    bridge_state = _project_bridge_payload(state)
    legacy_ui_state = _project_legacy_ui_payload(state)
    engine_observations = _project_engine_payload(state)
    extras = tuple(
        payload
        for payload in (
            _project_protocol_payload(state),
            _project_recommendations_payload(state),
            _project_pending_actions_payload(state),
        )
        if payload is not None
    )
    return ContextBundle(
        bundle_id=bundle_id or f"bundle_{uuid4().hex}",
        session_id=session_id or state.conversation.active_session_id,
        created_at=created_value,
        agent_ref=state.conversation.agent_ref,
        persona_ref=state.conversation.persona_ref,
        bridge_state=bridge_state,
        legacy_ui_state=legacy_ui_state,
        engine_observations=engine_observations,
        extras=extras,
    )


def _project_bridge_payload(state: UnifiedCompanionState) -> ContextPayload | None:
    if state.transport.status is None:
        return None
    status = state.transport.status.value
    return ContextPayload(
        domain="bridge",
        meta=state.transport.status.meta,
        data={
            "bridge_mode": status.bridge_mode,
            "bridge_available": status.bridge_available.value,
            "device_connection": status.device_connection.value,
            "device_connected": status.device_connection.value == "connected",
            "original_software_connection": status.original_software_connection.value,
            "original_software_connected": status.original_software_connection.value == "connected",
            "session_phase": status.session_phase,
            "selector": status.selector,
            "sample_count": status.sample_count,
        },
    )


def _project_legacy_ui_payload(state: UnifiedCompanionState) -> ContextPayload | None:
    if state.legacy_ui.snapshot is None:
        return None
    snapshot = state.legacy_ui.snapshot.value
    return ContextPayload(
        domain="legacy_ui",
        meta=state.legacy_ui.snapshot.meta,
        data={
            "main_window_presence": snapshot.main_window_presence.value,
            "active_page_key": snapshot.active_page_key,
            "active_page_label": snapshot.active_page_label,
            "modal_dialog": snapshot.modal_dialog,
            "selected_panel": snapshot.selected_panel,
            "blocking_state": snapshot.blocking_state.value,
            "blocking_reason": snapshot.blocking_reason,
        },
    )


def _project_engine_payload(state: UnifiedCompanionState) -> ContextPayload | None:
    observations = state.runtime.constants or state.runtime.catalog
    if not observations:
        return None
    meta = _aggregate_meta(observations, source_ref="emu_companion.state.project_context_bundle.engine")
    available_constants = [
        {
            "constant_key": observation.value.constant_key,
            "channel_id": observation.value.channel_id,
            "label": observation.value.label,
            "evidence_level": observation.meta.evidence_level.value,
        }
        for observation in select_available_live_constants(state)
    ]
    values = [
        {
            "constant_key": observation.value.constant_key,
            "channel_id": observation.value.channel_id,
            "label": observation.value.label,
            "raw_value": observation.value.raw_value,
            "display_value": observation.value.display_value,
            "display_unit": observation.value.display_unit,
            "origin": observation.value.origin.value,
            "availability": observation.value.availability.value,
            "evidence_level": observation.meta.evidence_level.value,
        }
        for observation in state.runtime.constants
    ]
    return ContextPayload(
        domain="engine",
        meta=meta,
        data={
            "available_constants": available_constants,
            "values": values,
        },
    )


def _project_protocol_payload(state: UnifiedCompanionState) -> ContextPayload | None:
    if not state.protocol.events:
        return None
    meta = _aggregate_meta(state.protocol.events, source_ref="emu_companion.state.project_context_bundle.protocol")
    events = [
        {
            "kind": observation.value.kind.value,
            "summary": observation.value.summary,
            "payload": dict(observation.value.payload),
            "evidence_level": observation.meta.evidence_level.value,
        }
        for observation in state.protocol.events
    ]
    return ContextPayload(domain="protocol", meta=meta, data={"events": events})


def _project_recommendations_payload(state: UnifiedCompanionState) -> ContextPayload | None:
    if not state.recommendations.records:
        return None
    observed_at = state.recommendations.records[-1].created_at
    return ContextPayload(
        domain="recommendations",
        meta=ObservationMeta(
            source_kind=SourceKind.ASSISTANT,
            source_ref="emu_companion.state.recommendations",
            observed_at=observed_at,
            evidence_level=EvidenceLevel.PARTIAL,
        ),
        data={"records": [record.to_dict() for record in state.recommendations.records]},
    )


def _project_pending_actions_payload(state: UnifiedCompanionState) -> ContextPayload | None:
    if not state.pending_actions.records:
        return None
    observed_at = state.pending_actions.records[-1].updated_at or state.pending_actions.records[-1].created_at
    return ContextPayload(
        domain="pending_actions",
        meta=ObservationMeta(
            source_kind=SourceKind.SYSTEM,
            source_ref="emu_companion.state.pending_actions",
            observed_at=observed_at,
            evidence_level=EvidenceLevel.RELIABLE,
        ),
        data={"records": [record.to_dict() for record in state.pending_actions.records]},
    )


def _aggregate_meta(observations: Iterable[StateObservation], *, source_ref: str) -> ObservationMeta:
    observations = tuple(observations)
    if len(observations) == 1:
        return observations[0].meta
    observed_at = max(observation.meta.observed_at for observation in observations)
    freshness_values = [observation.meta.freshness_ms for observation in observations if observation.meta.freshness_ms is not None]
    source_refs = tuple(dict.fromkeys(observation.meta.source_ref for observation in observations))
    return ObservationMeta(
        source_kind=SourceKind.SYSTEM,
        source_ref=source_ref,
        observed_at=observed_at,
        freshness_ms=max(freshness_values) if freshness_values else None,
        evidence_level=merge_evidence_floor([observation.meta.evidence_level for observation in observations]),
        corroborated_by=source_refs,
        notes=f"aggregated from {len(observations)} observations",
    )


def _latest_known_timestamp(state: UnifiedCompanionState) -> str | None:
    candidates: list[str] = []
    if state.transport.status is not None:
        candidates.append(state.transport.status.meta.observed_at)
    if state.legacy_ui.snapshot is not None:
        candidates.append(state.legacy_ui.snapshot.meta.observed_at)
    candidates.extend(observation.meta.observed_at for observation in state.runtime.constants)
    candidates.extend(observation.meta.observed_at for observation in state.runtime.catalog)
    candidates.extend(observation.meta.observed_at for observation in state.protocol.events)
    if state.conversation.updated_at is not None:
        candidates.append(state.conversation.updated_at)
    if state.assistant.updated_at is not None:
        candidates.append(state.assistant.updated_at)
    return max(candidates) if candidates else None


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()