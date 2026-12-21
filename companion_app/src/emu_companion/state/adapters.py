from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

from ..sessions.context import EvidenceLevel, ObservationMeta, SourceKind
from .models import (
    ConnectionStatus,
    DecodedProtocolEvent,
    FrameDirection,
    LiveConstantAvailability,
    LiveConstantDefinition,
    LiveConstantValue,
    ProtocolDomain,
    ProtocolEventKind,
    RawTransportFrame,
    RuntimeDomain,
    StateObservation,
    TransportDomain,
    TransportOperation,
    TransportStatus,
    UnifiedCompanionState,
    ValueOrigin,
    confidence_from_evidence,
    constant_key_for_channel,
    infer_channel_evidence,
)


_FRAME_HISTORY_LIMIT = 16
_EVENT_HISTORY_LIMIT = 16
_OPERATION_HISTORY_LIMIT = 8
_ANOMALY_HISTORY_LIMIT = 8


def adapt_monitor_snapshot(
    state: UnifiedCompanionState,
    snapshot: Mapping[str, object],
    *,
    source_ref: str = "rebuild_client.web_monitor",
    source_kind: SourceKind = SourceKind.TRANSPORT,
) -> UnifiedCompanionState:
    status_raw = snapshot.get("status") if isinstance(snapshot.get("status"), Mapping) else None
    catalog_raw = snapshot.get("catalog") if isinstance(snapshot.get("catalog"), Mapping) else None
    sample_raw = snapshot.get("last_sample") if isinstance(snapshot.get("last_sample"), Mapping) else None
    sample_count = snapshot.get("sample_count")

    transport = state.transport
    runtime = state.runtime

    if status_raw is not None:
        observed_at = _timestamp_to_iso(status_raw.get("timestamp"))
        evidence = EvidenceLevel.RELIABLE
        status_observation = StateObservation(
            observation_id=_new_observation_id("transport_status"),
            value=TransportStatus(
                bridge_mode="standalone-rebuild-client",
                bridge_available=ConnectionStatus.UNKNOWN,
                device_connection=ConnectionStatus.CONNECTED if bool(status_raw.get("connected")) else ConnectionStatus.DISCONNECTED,
                original_software_connection=ConnectionStatus.UNKNOWN,
                session_phase=_as_str(status_raw.get("phase")),
                selector=_as_int(status_raw.get("selector")),
                message=_as_str(status_raw.get("message")),
                sample_count=sample_count if isinstance(sample_count, int) else None,
            ),
            meta=ObservationMeta(
                source_kind=source_kind,
                source_ref=f"{source_ref}.status",
                observed_at=observed_at,
                evidence_level=evidence,
            ),
            confidence=confidence_from_evidence(evidence, basis=("monitor-status",)),
        )
        anomalies = transport.anomalies
        error_text = _as_str(status_raw.get("error"))
        if error_text is not None:
            anomalies = _append_history(
                anomalies,
                StateObservation(
                    observation_id=_new_observation_id("transport_anomaly"),
                    value=error_text,
                    meta=ObservationMeta(
                        source_kind=source_kind,
                        source_ref=f"{source_ref}.status.error",
                        observed_at=observed_at,
                        evidence_level=EvidenceLevel.RAW,
                    ),
                    confidence=confidence_from_evidence(EvidenceLevel.RAW, basis=("free-form-monitor-error",)),
                ),
                limit=_ANOMALY_HISTORY_LIMIT,
            )
        transport = replace(transport, status=status_observation, anomalies=anomalies)

    live_catalog: list[StateObservation] = []
    live_definitions_by_index: dict[int, LiveConstantDefinition] = {}
    invalid_marker: int | None = None
    if catalog_raw is not None:
        invalid_marker = _as_int(catalog_raw.get("invalid_marker"))
        catalog_observed_at = (
            transport.status.meta.observed_at if transport.status is not None else _utc_now_iso()
        )
        live_channels = catalog_raw.get("live_channels")
        if isinstance(live_channels, Sequence) and not isinstance(live_channels, (str, bytes)):
            for item in live_channels:
                if not isinstance(item, Mapping):
                    continue
                channel_id = _as_int(item.get("channel_id"))
                record_index = _as_int(item.get("record_index"))
                label = _as_str(item.get("label"))
                if channel_id is None or record_index is None or label is None:
                    continue
                definition = LiveConstantDefinition(
                    constant_key=constant_key_for_channel(channel_id),
                    channel_id=channel_id,
                    label=label,
                    label_unit=_as_str(item.get("label_unit")),
                    display_unit=_as_str(item.get("display_unit")),
                    display_decimals=_as_int(item.get("display_decimals")),
                    scale_factor=_as_float(item.get("scale_factor")),
                    offset=_as_float(item.get("offset")),
                    record_index=record_index,
                    mapping_status=_as_str(item.get("mapping_status")),
                    scale_status=_as_str(item.get("scale_status")),
                    availability=LiveConstantAvailability.LIVE,
                    note=_as_str(item.get("note")) or "",
                )
                evidence = infer_channel_evidence(definition.mapping_status, definition.scale_status)
                live_catalog.append(
                    StateObservation(
                        observation_id=_new_observation_id(f"catalog_{channel_id}"),
                        value=definition,
                        meta=ObservationMeta(
                            source_kind=SourceKind.SYSTEM,
                            source_ref=f"{source_ref}.catalog.live.{channel_id}",
                            observed_at=catalog_observed_at,
                            evidence_level=evidence,
                            notes=definition.note or None,
                        ),
                        confidence=confidence_from_evidence(
                            evidence,
                            basis=tuple(
                                item
                                for item in (definition.mapping_status, definition.scale_status)
                                if item is not None
                            ),
                        ),
                    )
                )
                live_definitions_by_index[record_index] = definition

        documented_constants = catalog_raw.get("documented_non_live_constants")
        if isinstance(documented_constants, Sequence) and not isinstance(documented_constants, (str, bytes)):
            for item in documented_constants:
                if not isinstance(item, Mapping):
                    continue
                channel_id = _as_int(item.get("channel_id"))
                label = _as_str(item.get("label"))
                if channel_id is None or label is None:
                    continue
                definition = LiveConstantDefinition(
                    constant_key=constant_key_for_channel(channel_id),
                    channel_id=channel_id,
                    label=label,
                    label_unit=_as_str(item.get("label_unit")),
                    display_unit=None,
                    record_index=_as_int(item.get("live_record_index")),
                    availability=LiveConstantAvailability.DOCUMENTED_ONLY,
                    live_status=_as_str(item.get("live_status")),
                    note=_as_str(item.get("note")) or "",
                )
                live_catalog.append(
                    StateObservation(
                        observation_id=_new_observation_id(f"catalog_documented_{channel_id}"),
                        value=definition,
                        meta=ObservationMeta(
                            source_kind=SourceKind.SYSTEM,
                            source_ref=f"{source_ref}.catalog.documented.{channel_id}",
                            observed_at=catalog_observed_at,
                            evidence_level=EvidenceLevel.PARTIAL,
                            notes=definition.note or None,
                        ),
                        confidence=confidence_from_evidence(
                            EvidenceLevel.PARTIAL,
                            basis=(definition.live_status or "documented-only",),
                        ),
                    )
                )
        runtime = replace(runtime, catalog=tuple(live_catalog))

    if sample_raw is not None:
        sample_observed_at = _timestamp_to_iso(sample_raw.get("timestamp"))
        raw_channel_values = _int_list(sample_raw.get("channel_values"))
        raw_frame = StateObservation(
            observation_id=_new_observation_id("raw_runtime_frame"),
            value=RawTransportFrame(
                direction=FrameDirection.RX,
                summary="live runtime sample",
                raw_fields={
                    "record_prefix": _int_list(sample_raw.get("record_prefix")),
                    "live_channel_count": _as_int(sample_raw.get("live_channel_count")),
                    "channel_values": raw_channel_values,
                    "rpm": sample_raw.get("rpm"),
                    "channel_id": sample_raw.get("channel_id"),
                    "label": sample_raw.get("label"),
                    "unit": sample_raw.get("unit"),
                },
            ),
            meta=ObservationMeta(
                source_kind=source_kind,
                source_ref=f"{source_ref}.sample.raw",
                observed_at=sample_observed_at,
                evidence_level=EvidenceLevel.RAW,
            ),
            confidence=confidence_from_evidence(EvidenceLevel.RAW, basis=("runtime-frame",)),
        )
        transport = replace(
            transport,
            recent_frames=_append_history(transport.recent_frames, raw_frame, limit=_FRAME_HISTORY_LIMIT),
        )

        constant_observations: list[StateObservation] = []
        for index, raw_value in enumerate(raw_channel_values):
            definition = live_definitions_by_index.get(index)
            if definition is None:
                continue
            origin = ValueOrigin.DIRECT
            availability = LiveConstantAvailability.LIVE
            display_value: int | float | str | bool | None = raw_value
            if invalid_marker is not None and raw_value == invalid_marker:
                origin = ValueOrigin.UNAVAILABLE
                display_value = None
            elif definition.scale_factor is not None and definition.display_unit not in {None, "raw"}:
                display_value = raw_value * definition.scale_factor + (definition.offset or 0.0)
                if definition.display_decimals is not None:
                    display_value = round(float(display_value), definition.display_decimals)
            evidence = infer_channel_evidence(definition.mapping_status, definition.scale_status)
            constant_observations.append(
                StateObservation(
                    observation_id=_new_observation_id(f"runtime_constant_{definition.channel_id}"),
                    value=LiveConstantValue(
                        constant_key=definition.constant_key,
                        channel_id=definition.channel_id,
                        label=definition.label,
                        record_index=definition.record_index,
                        raw_value=raw_value,
                        display_value=display_value,
                        display_unit=definition.display_unit,
                        availability=availability,
                        origin=origin,
                        mapping_status=definition.mapping_status,
                        scale_status=definition.scale_status,
                        note=definition.note,
                    ),
                    meta=ObservationMeta(
                        source_kind=source_kind,
                        source_ref=f"{source_ref}.sample.channel.{definition.channel_id}",
                        observed_at=sample_observed_at,
                        evidence_level=evidence,
                        corroborated_by=(f"{source_ref}.catalog.live.{definition.channel_id}",),
                        notes=definition.note or None,
                    ),
                    confidence=confidence_from_evidence(
                        evidence,
                        basis=tuple(
                            item
                            for item in (definition.mapping_status, definition.scale_status)
                            if item is not None
                        ),
                    ),
                )
            )
        runtime = replace(runtime, constants=tuple(constant_observations))

    return replace(state, transport=transport, runtime=runtime)


def adapt_import_snapshot(
    state: UnifiedCompanionState,
    snapshot: Mapping[str, object],
    *,
    source_ref: str = "rebuild_client.import_hub",
) -> UnifiedCompanionState:
    job = snapshot.get("job") if isinstance(snapshot.get("job"), Mapping) else None
    if job is None:
        return state
    observed_at = _timestamp_to_iso(job.get("finished_at") or job.get("started_at"))
    operation = StateObservation(
        observation_id=_new_observation_id("transport_operation_import"),
        value=TransportOperation(
            kind="import-current-box-snapshot",
            phase=_as_str(job.get("phase")) or "unknown",
            running=bool(job.get("running", False)),
            operation_id=_as_str(job.get("result_id")),
            message=_as_str(job.get("message")),
            error=_as_str(job.get("error")),
            details={
                "pages_expected": _as_int(job.get("pages_expected")),
                "started_at": job.get("started_at"),
                "finished_at": job.get("finished_at"),
                "last_result_meta": _mapping_copy(snapshot.get("last_result_meta")),
            },
        ),
        meta=ObservationMeta(
            source_kind=SourceKind.TRANSPORT,
            source_ref=f"{source_ref}.job",
            observed_at=observed_at,
            evidence_level=EvidenceLevel.RELIABLE,
        ),
        confidence=confidence_from_evidence(EvidenceLevel.RELIABLE, basis=("structured-import-job",)),
    )
    anomalies = state.transport.anomalies
    error_text = _as_str(job.get("error"))
    if error_text is not None:
        anomalies = _append_history(
            anomalies,
            StateObservation(
                observation_id=_new_observation_id("transport_import_error"),
                value=error_text,
                meta=ObservationMeta(
                    source_kind=SourceKind.TRANSPORT,
                    source_ref=f"{source_ref}.job.error",
                    observed_at=observed_at,
                    evidence_level=EvidenceLevel.RAW,
                ),
                confidence=confidence_from_evidence(EvidenceLevel.RAW, basis=("structured-import-error",)),
            ),
            limit=_ANOMALY_HISTORY_LIMIT,
        )
    transport = replace(
        state.transport,
        operations=_append_history(state.transport.operations, operation, limit=_OPERATION_HISTORY_LIMIT),
        anomalies=anomalies,
    )
    return replace(state, transport=transport)


def adapt_session_outcome(
    state: UnifiedCompanionState,
    outcome: object,
    *,
    source_ref: str = "rebuild_client.session_outcome",
    observed_at: str | None = None,
) -> UnifiedCompanionState:
    observed_value = observed_at or _utc_now_iso()
    transport = state.transport
    protocol = state.protocol

    outbound_frames = getattr(outcome, "outbound_frames", ())
    if isinstance(outbound_frames, Sequence):
        for frame in outbound_frames:
            encoded = _frame_bytes(frame)
            transport = replace(
                transport,
                recent_frames=_append_history(
                    transport.recent_frames,
                    StateObservation(
                        observation_id=_new_observation_id("tx_frame"),
                        value=RawTransportFrame(
                            direction=FrameDirection.TX,
                            summary=_frame_summary(frame),
                            hex_payload=encoded.hex() if encoded is not None else None,
                            raw_fields=_frame_fields(frame),
                        ),
                        meta=ObservationMeta(
                            source_kind=SourceKind.TRANSPORT,
                            source_ref=f"{source_ref}.tx",
                            observed_at=observed_value,
                            evidence_level=EvidenceLevel.RAW,
                        ),
                        confidence=confidence_from_evidence(EvidenceLevel.RAW, basis=("session-outbound-frame",)),
                    ),
                    limit=_FRAME_HISTORY_LIMIT,
                ),
            )

    protocol = _append_protocol_event(
        protocol,
        _protocol_event_from_handshake(getattr(outcome, "handshake", None), source_ref, observed_value),
    )
    protocol = _append_protocol_event(
        protocol,
        _protocol_event_from_poll(getattr(outcome, "poll_reply", None), source_ref, observed_value),
    )
    protocol = _append_protocol_event(
        protocol,
        _protocol_event_from_map_read(getattr(outcome, "map_read_reply", None), source_ref, observed_value),
    )
    protocol = _append_protocol_event(
        protocol,
        _protocol_event_from_diagnostic_table(getattr(outcome, "diagnostic_table", None), source_ref, observed_value),
    )
    protocol = _append_protocol_event(
        protocol,
        _protocol_event_from_log_chunk(getattr(outcome, "log_chunk", None), source_ref, observed_value),
    )
    return replace(state, transport=transport, protocol=protocol)


def _append_protocol_event(protocol: ProtocolDomain, event: StateObservation | None) -> ProtocolDomain:
    if event is None:
        return protocol
    return replace(protocol, events=_append_history(protocol.events, event, limit=_EVENT_HISTORY_LIMIT))


def _protocol_event_from_handshake(value: object, source_ref: str, observed_at: str) -> StateObservation | None:
    if value is None:
        return None
    raw_payload = getattr(value, "raw_payload", b"")
    payload = {
        "model_code": getattr(value, "model_code", None),
        "version_word": getattr(value, "version_word", None),
        "raw_payload_hex": raw_payload.hex() if isinstance(raw_payload, (bytes, bytearray)) else None,
    }
    return _protocol_observation(ProtocolEventKind.HANDSHAKE, payload, "handshake reply", source_ref, observed_at)


def _protocol_event_from_poll(value: object, source_ref: str, observed_at: str) -> StateObservation | None:
    if value is None:
        return None
    payload = {
        "status": getattr(value, "status", None),
        "page": getattr(value, "page", None),
        "start_subpage": getattr(value, "start_subpage", None),
        "end_subpage": getattr(value, "end_subpage", None),
        "requires_diagnostic": getattr(value, "requires_diagnostic", None),
    }
    return _protocol_observation(ProtocolEventKind.POLL, payload, "poll reply", source_ref, observed_at)


def _protocol_event_from_map_read(value: object, source_ref: str, observed_at: str) -> StateObservation | None:
    if value is None:
        return None
    data = getattr(value, "data", b"")
    payload = {
        "page": getattr(value, "page", None),
        "subpage": getattr(value, "subpage", None),
        "data_hex": data.hex() if isinstance(data, (bytes, bytearray)) else None,
    }
    return _protocol_observation(ProtocolEventKind.MAP_READ, payload, "map read reply", source_ref, observed_at)


def _protocol_event_from_diagnostic_table(value: object, source_ref: str, observed_at: str) -> StateObservation | None:
    if value is None:
        return None
    entries = []
    raw_entries = getattr(value, "entries", ())
    if isinstance(raw_entries, Sequence):
        for entry in raw_entries:
            entries.append(
                {
                    "word0": getattr(entry, "word0", None),
                    "word1": getattr(entry, "word1", None),
                    "word2": getattr(entry, "word2", None),
                }
            )
    payload = {
        "declared_count": getattr(value, "declared_count", None),
        "entries": entries,
    }
    return _protocol_observation(
        ProtocolEventKind.DIAGNOSTIC_TABLE,
        payload,
        "diagnostic table",
        source_ref,
        observed_at,
    )


def _protocol_event_from_log_chunk(value: object, source_ref: str, observed_at: str) -> StateObservation | None:
    if value is None:
        return None
    slots = []
    raw_slots = getattr(value, "slots", ())
    if isinstance(raw_slots, Sequence):
        for slot in raw_slots:
            slots.append(
                {
                    "slot_index": getattr(slot, "slot_index", None),
                    "channel_id": getattr(slot, "channel_id", None),
                    "raw_value": getattr(slot, "raw_value", None),
                    "scaled_value": getattr(slot, "scaled_value", None),
                }
            )
    payload = {
        "record_kind": getattr(value, "record_kind", None),
        "current_index": getattr(value, "current_index", None),
        "total_index": getattr(value, "total_index", None),
        "slots": slots,
    }
    return _protocol_observation(ProtocolEventKind.LOG_CHUNK, payload, "log chunk", source_ref, observed_at)


def _protocol_observation(
    kind: ProtocolEventKind,
    payload: Mapping[str, object],
    summary: str,
    source_ref: str,
    observed_at: str,
) -> StateObservation:
    evidence = EvidenceLevel.PARTIAL
    return StateObservation(
        observation_id=_new_observation_id(f"protocol_{kind.value}"),
        value=DecodedProtocolEvent(kind=kind, payload=dict(payload), summary=summary),
        meta=ObservationMeta(
            source_kind=SourceKind.TRANSPORT,
            source_ref=f"{source_ref}.{kind.value}",
            observed_at=observed_at,
            evidence_level=evidence,
        ),
        confidence=confidence_from_evidence(evidence, basis=(kind.value,)),
    )


def _append_history(history: tuple[StateObservation, ...], item: StateObservation, *, limit: int) -> tuple[StateObservation, ...]:
    return tuple((*history, item)[-limit:])


def _frame_bytes(frame: object) -> bytes | None:
    to_bytes = getattr(frame, "to_bytes", None)
    if callable(to_bytes):
        try:
            encoded = to_bytes()
        except Exception:
            return None
        if isinstance(encoded, (bytes, bytearray)):
            return bytes(encoded)
    payload = getattr(frame, "payload", None)
    if isinstance(payload, (bytes, bytearray)):
        return bytes(payload)
    return None


def _frame_fields(frame: object) -> Mapping[str, object]:
    result: dict[str, object] = {}
    for field_name in ("type_byte", "cmd0", "cmd1"):
        value = getattr(frame, field_name, None)
        if isinstance(value, int):
            result[field_name] = value
    return result


def _frame_summary(frame: object) -> str:
    cmd0 = getattr(frame, "cmd0", None)
    cmd1 = getattr(frame, "cmd1", None)
    if isinstance(cmd0, int) and isinstance(cmd1, int):
        return f"frame cmd0=0x{cmd0:02x} cmd1=0x{cmd1:02x}"
    return "transport frame"


def _int_list(value: object) -> list[int]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []
    return [item for item in value if isinstance(item, int)]


def _mapping_copy(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): item for key, item in value.items()}


def _new_observation_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def _timestamp_to_iso(value: object) -> str:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), timezone.utc).isoformat()
    return _utc_now_iso()


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _as_float(value: object) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _as_int(value: object) -> int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    return None


def _as_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None