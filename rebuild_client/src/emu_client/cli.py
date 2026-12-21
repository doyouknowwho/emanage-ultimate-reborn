from __future__ import annotations

import argparse
import json
from dataclasses import asdict, is_dataclass
from enum import Enum
from pathlib import Path

from .campaign import run_default_handshake_campaign
from .client import EmuClient
from .em2 import apply_projection, project_frame_to_em2, project_map_read_reply_to_em2
from .models import MapReadReply, SessionOutcome
from .protocol import (
    CAPTURED_CONNECT_REPLY_HEX,
    CAPTURED_CONNECT_REQUEST_HEX,
    EmuFrame,
    build_connect_frame,
    build_map_read_frame,
    parse_diagnostic_table,
    parse_handshake_reply,
    parse_log_chunk,
    parse_map_read_reply,
    parse_poll_reply,
)
from .session import EmuSession
from .snapshot import build_snapshot, compare_snapshot_image, load_map_read_aggregates
from .transport import PyUsbTransport


def _frame_to_dict(frame: EmuFrame) -> dict[str, object]:
    return {
        "hex": frame.to_bytes().hex(),
        "type_byte": frame.type_byte,
        "length": frame.total_length,
        "cmd0": frame.cmd0,
        "cmd1": frame.cmd1,
        "payload_hex": frame.payload.hex(),
        "checksum": frame.checksum,
    }


def _json_default(value: object) -> object:
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, EmuFrame):
        return _frame_to_dict(value)
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _outcome_to_dict(outcome: SessionOutcome) -> dict[str, object]:
    payload: dict[str, object] = {
        "outbound_frames": [_frame_to_dict(frame) for frame in outcome.outbound_frames],
    }
    if outcome.handshake is not None:
        payload["handshake"] = outcome.handshake
    if outcome.poll_reply is not None:
        payload["poll_reply"] = outcome.poll_reply
    if outcome.map_read_reply is not None:
        payload["map_read_reply"] = outcome.map_read_reply
    if outcome.diagnostic_table is not None:
        payload["diagnostic_table"] = outcome.diagnostic_table
    if outcome.log_chunk is not None:
        payload["log_chunk"] = outcome.log_chunk
    return payload


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("value must be >= 1")
    return parsed


def _byte_int(value: str) -> int:
    parsed = int(value, 0)
    if not 0 <= parsed <= 0xFF:
        raise argparse.ArgumentTypeError("value must fit in one byte")
    return parsed


def _word_int(value: str) -> int:
    parsed = int(value, 0)
    if not 0 <= parsed <= 0xFFFF:
        raise argparse.ArgumentTypeError("value must fit in one word")
    return parsed


def _error_is_timeout(error: Exception) -> bool:
    errno = getattr(error, "errno", None)
    if errno in {60, 110}:
        return True
    message = str(error).lower()
    return "timed out" in message or "timeout" in message


def _drain_decoded_frames(
    transport: object,
    *,
    timeout_ms: int,
    max_frames: int,
    idle_timeouts: int,
) -> tuple[list[dict[str, object]], int]:
    if max_frames < 1 or idle_timeouts < 1:
        return [], 0

    frames: list[dict[str, object]] = []
    idle_timeouts_observed = 0

    while len(frames) < max_frames and idle_timeouts_observed < idle_timeouts:
        try:
            frame = transport.read_frame(timeout_ms=timeout_ms)
        except Exception as exc:
            if _error_is_timeout(exc):
                idle_timeouts_observed += 1
                continue
            raise
        frames.append(_decode_frame(frame))

    return frames, idle_timeouts_observed


def _collect_interleaved_transport_debug(transport: object) -> dict[str, object]:
    interleaved_frames = getattr(transport, "interleaved_frames", None)
    interleaved_cmd08_frames = getattr(transport, "interleaved_cmd08_frames", None)
    if interleaved_frames is None and interleaved_cmd08_frames is None:
        return {}

    frames = tuple(interleaved_frames or ())
    cmd08_frames = tuple(interleaved_cmd08_frames or ())
    return {
        "interleaved_frame_count": len(frames),
        "interleaved_cmd08_count": len(cmd08_frames),
        "interleaved_non_cmd08_count": max(0, len(frames) - len(cmd08_frames)),
        "interleaved_cmd08_frames": [_decode_frame(frame) for frame in cmd08_frames],
    }


def _filter_log_frames(decoded_frames: list[dict[str, object]]) -> list[dict[str, object]]:
    return [frame for frame in decoded_frames if frame.get("frame", {}).get("cmd0") == 0x08 and "log_chunk" in frame]


def _summarize_log_frames(decoded_frames: list[dict[str, object]]) -> dict[str, object]:
    if not decoded_frames:
        return {"frame_count": 0, "active_slot_indices": []}

    record_kinds: list[int] = []
    current_indexes: list[int] = []
    active_slots: set[int] = set()

    for frame in decoded_frames:
        chunk = frame.get("log_chunk")
        if chunk is None:
            continue
        record_kinds.append(chunk.record_kind)
        current_indexes.append(chunk.current_index)
        for slot in chunk.slots:
            if slot.channel_id != 0 or slot.raw_value != 0 or slot.scaled_value != 0:
                active_slots.add(slot.slot_index)

    if not record_kinds:
        return {"frame_count": 0, "active_slot_indices": []}

    return {
        "frame_count": len(record_kinds),
        "record_kind_first": record_kinds[0],
        "record_kind_last": record_kinds[-1],
        "current_index_first": current_indexes[0],
        "current_index_last": current_indexes[-1],
        "current_index_min": min(current_indexes),
        "current_index_max": max(current_indexes),
        "active_slot_indices": sorted(active_slots),
    }


def _build_transport_probe_payload(
    transport: object,
    *,
    timeout_ms: int,
    max_frames: int,
    idle_timeouts: int,
) -> tuple[int, dict[str, object]]:
    payload: dict[str, object] = {
        "mode": "probe-transport",
        "safety_mode": "read-only",
        "writes_attempted": 0,
        "timeout_ms": timeout_ms,
        "max_frames": max_frames,
        "idle_timeouts": idle_timeouts,
    }
    exit_code = 0
    opened = False

    try:
        transport.open()
        opened = True
        payload["device"] = transport.describe()

        if hasattr(transport, "read_frame"):
            try:
                frames, idle_timeouts_observed = _drain_decoded_frames(
                    transport,
                    timeout_ms=timeout_ms,
                    max_frames=max_frames,
                    idle_timeouts=idle_timeouts,
                )
            except Exception as exc:
                payload["status"] = "read-error"
                payload["error"] = str(exc)
                exit_code = 1
            else:
                payload["frames"] = frames
                payload["idle_timeouts_observed"] = idle_timeouts_observed
                payload["status"] = "rx-frames" if frames else "rx-timeout"
        else:
            read_results = [transport.probe_read(timeout_ms=timeout_ms) for _ in range(max_frames)]
            payload["reads"] = read_results
            if any(result.status == "error" for result in read_results):
                payload["status"] = "read-error"
                exit_code = 1
            elif any(result.status == "data" for result in read_results):
                payload["status"] = "rx-data"
            else:
                payload["status"] = "rx-timeout"
    except Exception as exc:
        payload["status"] = "open-error" if not opened else "probe-error"
        payload["error"] = str(exc)
        exit_code = 1
    finally:
        if opened:
            try:
                transport.close()
                payload["closed"] = True
            except Exception as exc:
                payload["closed"] = False
                payload["close_error"] = str(exc)
                exit_code = 1
        else:
            payload["closed"] = False

    return exit_code, payload


def _build_session_probe_payload(
    transport: object,
    *,
    timeout_ms: int,
    extended: bool,
    selector: int,
    poll: bool = True,
    drain_frames: int = 0,
    idle_timeouts: int = 0,
) -> tuple[int, dict[str, object]]:
    payload: dict[str, object] = {
        "mode": "probe-session",
        "safety_mode": "guarded-write",
        "timeout_ms": timeout_ms,
        "extended": extended,
        "selector": selector & 0xFF,
        "poll": poll,
        "drain_frames": drain_frames,
        "idle_timeouts": idle_timeouts,
    }
    exit_code = 0
    opened = False
    phase = "init"
    client = EmuClient(transport)
    connect_outcome: SessionOutcome | None = None
    poll_outcome: SessionOutcome | None = None

    try:
        phase = "open"
        client.open()
        opened = True
        if hasattr(transport, "describe"):
            payload["device"] = transport.describe()

        phase = "connect"
        connect_outcome = client.connect(timeout_ms=timeout_ms)
        payload["connect"] = _outcome_to_dict(connect_outcome)

        if poll:
            if extended:
                client.session.enable_extended_poll(selector=selector)
            else:
                client.session.disable_extended_poll()

            phase = "poll"
            poll_outcome = client.poll_once(timeout_ms=timeout_ms)
            payload["poll"] = _outcome_to_dict(poll_outcome)

        if drain_frames > 0 and idle_timeouts > 0:
            phase = "drain"
            frames, idle_timeouts_observed = _drain_decoded_frames(
                transport,
                timeout_ms=timeout_ms,
                max_frames=drain_frames,
                idle_timeouts=idle_timeouts,
            )
            payload["drain"] = frames
            payload["idle_timeouts_observed"] = idle_timeouts_observed

        phase = "done"
        payload["status"] = "ok"
    except Exception as exc:
        payload["status"] = "session-error"
        payload["error"] = str(exc)
        exit_code = 1
    finally:
        payload["phase"] = phase
        payload.update(_collect_interleaved_transport_debug(transport))

        writes_attempted = getattr(transport, "write_count", None)
        if writes_attempted is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames is not None:
                writes_attempted = len(written_frames)
        if writes_attempted is not None:
            payload["writes_attempted"] = writes_attempted

        last_write = getattr(transport, "last_write", None)
        if last_write is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames:
                last_write = written_frames[-1]
        if isinstance(last_write, bytes):
            payload["last_outbound_hex"] = last_write.hex()

        if opened:
            try:
                client.close()
                payload["closed"] = True
            except Exception as exc:
                payload["closed"] = False
                payload["close_error"] = str(exc)
                exit_code = 1
        else:
            payload["closed"] = False

    return exit_code, payload


def _build_live_monitor_payload(
    transport: object,
    *,
    timeout_ms: int,
    selector: int,
    max_frames: int,
    idle_timeouts: int,
) -> tuple[int, dict[str, object]]:
    payload: dict[str, object] = {
        "mode": "live-monitor",
        "safety_mode": "guarded-write",
        "timeout_ms": timeout_ms,
        "selector": selector & 0xFF,
        "max_frames": max_frames,
        "idle_timeouts": idle_timeouts,
    }
    exit_code = 0
    opened = False
    phase = "init"
    client = EmuClient(transport)

    try:
        phase = "open"
        client.open()
        opened = True
        if hasattr(transport, "describe"):
            payload["device"] = transport.describe()

        phase = "connect"
        connect_outcome = client.connect(timeout_ms=timeout_ms)
        payload["connect"] = _outcome_to_dict(connect_outcome)

        client.session.enable_extended_poll(selector=selector)

        phase = "poll"
        poll_outcome = client.poll_once(timeout_ms=timeout_ms)
        payload["poll"] = _outcome_to_dict(poll_outcome)

        phase = "drain"
        drained_frames, idle_timeouts_observed = _drain_decoded_frames(
            transport,
            timeout_ms=timeout_ms,
            max_frames=max_frames,
            idle_timeouts=idle_timeouts,
        )
        drain_log_frames = _filter_log_frames(drained_frames)
        payload["drain"] = drain_log_frames
        payload["drain_frame_count"] = len(drained_frames)
        payload["drain_log_frame_count"] = len(drain_log_frames)
        payload["idle_timeouts_observed"] = idle_timeouts_observed

        phase = "done"
        payload["status"] = "ok"
    except Exception as exc:
        payload["status"] = "session-error"
        payload["error"] = str(exc)
        exit_code = 1
    finally:
        payload["phase"] = phase
        payload.update(_collect_interleaved_transport_debug(transport))

        interleaved_log_frames = list(payload.get("interleaved_cmd08_frames", []))
        drained_log_frames = list(payload.get("drain", []))
        all_log_frames = interleaved_log_frames + drained_log_frames
        payload["log_frame_count"] = len(all_log_frames)
        payload["log_frame_summary"] = _summarize_log_frames(all_log_frames)

        writes_attempted = getattr(transport, "write_count", None)
        if writes_attempted is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames is not None:
                writes_attempted = len(written_frames)
        if writes_attempted is not None:
            payload["writes_attempted"] = writes_attempted

        last_write = getattr(transport, "last_write", None)
        if last_write is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames:
                last_write = written_frames[-1]
        if isinstance(last_write, bytes):
            payload["last_outbound_hex"] = last_write.hex()

        if opened:
            try:
                client.close()
                payload["closed"] = True
            except Exception as exc:
                payload["closed"] = False
                payload["close_error"] = str(exc)
                exit_code = 1
        else:
            payload["closed"] = False

    return exit_code, payload


def _build_map_read_session_payload(
    transport: object,
    *,
    timeout_ms: int,
    max_polls: int,
    max_reads: int | None,
    output: str | None,
    reference_em2: str | None,
    image_size: int | None,
) -> tuple[int, dict[str, object]]:
    payload: dict[str, object] = {
        "mode": "map-read-session",
        "safety_mode": "guarded-write",
        "timeout_ms": timeout_ms,
        "max_polls": max_polls,
        "max_reads": max_reads,
    }
    exit_code = 0
    opened = False
    phase = "init"
    client = EmuClient(transport)
    map_reads: list[dict[str, object]] = []
    pages_collected: dict[tuple[int, int], bytes] = {}
    polls_done = 0

    try:
        phase = "open"
        client.open()
        opened = True
        if hasattr(transport, "describe"):
            payload["device"] = transport.describe()

        phase = "connect"
        connect_outcome = client.connect(timeout_ms=timeout_ms)
        payload["connect"] = _outcome_to_dict(connect_outcome)

        # Use short polls: the device decides on its own when to send extended replies
        # (with page data). The original software always sent short polls too.
        client.session.disable_extended_poll()

        phase = "poll_loop"
        for poll_index in range(max_polls):
            polls_done += 1
            poll_outcome = client.poll_once(timeout_ms=timeout_ms)
            pr = poll_outcome.poll_reply

            # Short poll reply = device has no page to report right now; keep polling
            if pr is not None and pr.page is None:
                continue

            newly_read = 0
            for map_frame in poll_outcome.outbound_frames:
                page = map_frame.payload[0]
                subpage = map_frame.payload[1]
                key = (page, subpage)
                if key in pages_collected:
                    continue
                map_outcome = client.send(map_frame, timeout_ms=timeout_ms)
                if map_outcome.map_read_reply is not None:
                    mr = map_outcome.map_read_reply
                    pages_collected[key] = mr.data
                    map_reads.append(
                        {
                            "poll_index": poll_index,
                            "page": mr.page,
                            "subpage": mr.subpage,
                            "data_hex": mr.data.hex(),
                            "data_length": len(mr.data),
                        }
                    )
                    newly_read += 1
                    if max_reads is not None and len(map_reads) >= max_reads:
                        break

            if max_reads is not None and len(map_reads) >= max_reads:
                break

            # All proposed subpages already collected: full cycle detected
            if newly_read == 0 and poll_outcome.outbound_frames:
                break

        phase = "done"
        payload["status"] = "ok"
    except Exception as exc:
        payload["status"] = "error"
        payload["error"] = str(exc)
        exit_code = 1
    finally:
        payload["phase"] = phase
        payload["polls_done"] = polls_done
        payload["pages_read_count"] = len(pages_collected)
        payload["map_reads"] = map_reads
        payload.update(_collect_interleaved_transport_debug(transport))

        writes_attempted = getattr(transport, "write_count", None)
        if writes_attempted is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames is not None:
                writes_attempted = len(written_frames)
        if writes_attempted is not None:
            payload["writes_attempted"] = writes_attempted

        if opened:
            try:
                client.close()
                payload["closed"] = True
            except Exception as exc:
                payload["closed"] = False
                payload["close_error"] = str(exc)
                exit_code = 1
        else:
            payload["closed"] = False

    # EM2 projection (best-effort, after transport closed)
    if pages_collected and output is not None:
        try:
            if reference_em2 is not None:
                em2_image = bytearray(Path(reference_em2).read_bytes())
            else:
                em2_size = image_size if image_size is not None else 0x2500
                em2_image = bytearray(em2_size)
            proj_applied = 0
            proj_errors: list[str] = []
            for (pg, sp), data in pages_collected.items():
                try:
                    mr = MapReadReply(page=pg, subpage=sp, data=data)
                    proj = project_map_read_reply_to_em2(mr)
                    apply_projection(em2_image, proj)
                    proj_applied += 1
                except Exception as proj_exc:
                    proj_errors.append(f"p{pg:02x}s{sp:02x}: {proj_exc}")
            Path(output).write_bytes(bytes(em2_image))
            payload["em2_projection"] = {
                "applied": proj_applied,
                "errors": proj_errors,
                "output": output,
                "image_size": len(em2_image),
            }
        except Exception as em2_exc:
            payload["em2_projection_error"] = str(em2_exc)

    return exit_code, payload


# All page/subpage pairs read in the download phase (before any writes),
# derived from analysis of emu_usb_exchanges.csv rows 161–888.
_DOWNLOAD_PAGE_SUBPAGES: tuple[tuple[int, range], ...] = (
    (0x00, range(1)),
    (0x01, range(10)),
    (0x02, range(18)),
    (0x03, range(18)),
    (0x04, range(1)),
    (0x05, range(1)),
    (0x06, range(18)),
    (0x07, range(18)),
    (0x08, range(19)),
    (0x09, range(9)),
    (0x0A, range(18)),
    (0x0B, range(18)),
    (0x0C, range(1)),
    (0x0D, range(1)),
    (0x0E, range(2)),
    (0x0F, range(18)),
    (0x10, range(18)),
    (0x11, range(18)),
    (0x12, range(19)),
    (0x13, range(7)),
    (0x14, range(3)),
    (0x15, range(3)),
    (0x16, range(1)),
    (0x17, range(1)),
    (0x1A, range(1)),
    (0x1B, range(1)),
    (0x1C, range(1)),
    (0x1D, range(1)),
    (0x1E, range(19)),
)


def _build_download_map_payload(
    transport: object,
    *,
    timeout_ms: int,
    output: str | None,
    reference_em2: str | None,
    image_size: int | None,
) -> tuple[int, dict[str, object]]:
    payload: dict[str, object] = {
        "mode": "download-map",
        "safety_mode": "guarded-write",
        "timeout_ms": timeout_ms,
    }
    exit_code = 0
    opened = False
    phase = "init"
    client = EmuClient(transport)
    map_reads: list[dict[str, object]] = []
    pages_collected: dict[tuple[int, int], bytes] = {}

    try:
        phase = "open"
        client.open()
        opened = True
        if hasattr(transport, "describe"):
            payload["device"] = transport.describe()

        phase = "connect"
        connect_outcome = client.connect(timeout_ms=timeout_ms)
        payload["connect"] = _outcome_to_dict(connect_outcome)

        phase = "download"
        for page, subpages in _DOWNLOAD_PAGE_SUBPAGES:
            for subpage in subpages:
                outcome = client.send(build_map_read_frame(page, subpage), timeout_ms=timeout_ms)
                if outcome.map_read_reply is not None:
                    mr = outcome.map_read_reply
                    pages_collected[(mr.page, mr.subpage)] = mr.data
                    map_reads.append({
                        "page": mr.page,
                        "subpage": mr.subpage,
                        "data_hex": mr.data.hex(),
                        "data_length": len(mr.data),
                    })
                else:
                    map_reads.append({
                        "page": page,
                        "subpage": subpage,
                        "error": "no_map_read_reply",
                    })

        phase = "done"
        payload["status"] = "ok"
    except Exception as exc:
        payload["status"] = "error"
        payload["error"] = str(exc)
        exit_code = 1
    finally:
        payload["phase"] = phase
        payload["pages_read_count"] = len(pages_collected)
        payload["map_reads"] = map_reads
        payload.update(_collect_interleaved_transport_debug(transport))

        writes_attempted = getattr(transport, "write_count", None)
        if writes_attempted is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames is not None:
                writes_attempted = len(written_frames)
        if writes_attempted is not None:
            payload["writes_attempted"] = writes_attempted

        if opened:
            try:
                client.close()
                payload["closed"] = True
            except Exception as exc:
                payload["closed"] = False
                payload["close_error"] = str(exc)
                exit_code = 1
        else:
            payload["closed"] = False

    # EM2 projection (best-effort, after transport closed)
    if pages_collected and output is not None:
        try:
            if reference_em2 is not None:
                em2_image = bytearray(Path(reference_em2).read_bytes())
            else:
                em2_size = image_size if image_size is not None else 0x2500
                em2_image = bytearray(em2_size)
            proj_applied = 0
            proj_errors: list[str] = []
            for (pg, sp), data in pages_collected.items():
                try:
                    mr = MapReadReply(page=pg, subpage=sp, data=data)
                    proj = project_map_read_reply_to_em2(mr)
                    apply_projection(em2_image, proj)
                    proj_applied += 1
                except Exception as proj_exc:
                    proj_errors.append(f"p{pg:02x}s{sp:02x}: {proj_exc}")
            Path(output).write_bytes(bytes(em2_image))
            payload["em2_projection"] = {
                "applied": proj_applied,
                "errors": proj_errors,
                "output": output,
                "image_size": len(em2_image),
            }
        except Exception as em2_exc:
            payload["em2_projection_error"] = str(em2_exc)

    return exit_code, payload


def _build_map_read_once_payload(
    transport: object,
    *,
    timeout_ms: int,
    page: int,
    subpage: int,
) -> tuple[int, dict[str, object]]:
    payload: dict[str, object] = {
        "mode": "map-read-once",
        "safety_mode": "guarded-write",
        "timeout_ms": timeout_ms,
        "page": page,
        "subpage": subpage,
    }
    exit_code = 0
    opened = False
    phase = "init"
    client = EmuClient(transport)

    try:
        phase = "open"
        client.open()
        opened = True
        if hasattr(transport, "describe"):
            payload["device"] = transport.describe()

        phase = "connect"
        connect_outcome = client.connect(timeout_ms=timeout_ms)
        payload["connect"] = _outcome_to_dict(connect_outcome)

        phase = "map-read"
        map_read_outcome = client.send(build_map_read_frame(page, subpage), timeout_ms=timeout_ms)
        payload["map_read"] = _outcome_to_dict(map_read_outcome)
        if map_read_outcome.map_read_reply is not None:
            payload["data_hex"] = map_read_outcome.map_read_reply.data.hex()
            payload["data_length"] = len(map_read_outcome.map_read_reply.data)

        phase = "done"
        payload["status"] = "ok"
    except Exception as exc:
        payload["status"] = "error"
        payload["error"] = str(exc)
        exit_code = 1
    finally:
        payload["phase"] = phase
        payload.update(_collect_interleaved_transport_debug(transport))

        writes_attempted = getattr(transport, "write_count", None)
        if writes_attempted is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames is not None:
                writes_attempted = len(written_frames)
        if writes_attempted is not None:
            payload["writes_attempted"] = writes_attempted

        last_write = getattr(transport, "last_write", None)
        if last_write is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames:
                last_write = written_frames[-1]
        if isinstance(last_write, bytes):
            payload["last_outbound_hex"] = last_write.hex()

        if opened:
            try:
                client.close()
                payload["closed"] = True
            except Exception as exc:
                payload["closed"] = False
                payload["close_error"] = str(exc)
                exit_code = 1
        else:
            payload["closed"] = False

    return exit_code, payload


def _build_log_session_payload(
    transport: object,
    *,
    timeout_ms: int,
    request_kind: int,
    start_index: int,
    end_index: int,
    max_reads: int,
) -> tuple[int, dict[str, object]]:
    if start_index > end_index:
        raise ValueError("start_index must be <= end_index")

    payload: dict[str, object] = {
        "mode": "log-session",
        "safety_mode": "guarded-write",
        "timeout_ms": timeout_ms,
        "request_kind": request_kind,
        "start_index": start_index,
        "end_index": end_index,
        "max_reads": max_reads,
        "re_correlation": {
            "request_kind_default": 1,
            "advance_rule": "follow returned current_index when it strictly increases; otherwise fallback to requested_index + 1",
            "reason": "Rx:log reissues Tx: log read(current_index) in legacy workflow notes",
        },
    }
    exit_code = 0
    opened = False
    phase = "init"
    client = EmuClient(transport)
    log_reads: list[dict[str, object]] = []
    requested_index = start_index
    reads_done = 0
    followed_current_index_count = 0
    fallback_increment_count = 0

    try:
        phase = "open"
        client.open()
        opened = True
        if hasattr(transport, "describe"):
            payload["device"] = transport.describe()

        phase = "connect"
        connect_outcome = client.connect(timeout_ms=timeout_ms)
        payload["connect"] = _outcome_to_dict(connect_outcome)

        phase = "log-loop"
        while reads_done < max_reads and requested_index <= end_index:
            outcome = client.send(client.session.build_log_read(request_kind, requested_index), timeout_ms=timeout_ms)
            if outcome.log_chunk is None:
                raise RuntimeError(f"log read at index {requested_index} returned no log_chunk")

            chunk = outcome.log_chunk
            next_index = requested_index + 1
            next_index_source = "fallback-increment"
            if chunk.current_index > requested_index:
                next_index = chunk.current_index
                next_index_source = "returned-current-index"
                followed_current_index_count += 1
            else:
                fallback_increment_count += 1

            log_reads.append(
                {
                    "requested_index": requested_index,
                    "record_kind": chunk.record_kind,
                    "returned_current_index": chunk.current_index,
                    "returned_total_index": chunk.total_index,
                    "next_index": next_index,
                    "next_index_source": next_index_source,
                    "log_chunk": chunk,
                }
            )
            reads_done += 1
            requested_index = next_index

        phase = "done"
        payload["status"] = "ok"
    except Exception as exc:
        payload["status"] = "error"
        payload["error"] = str(exc)
        exit_code = 1
    finally:
        payload["phase"] = phase
        payload["reads_done"] = reads_done
        payload["followed_current_index_count"] = followed_current_index_count
        payload["fallback_increment_count"] = fallback_increment_count
        payload["final_requested_index"] = requested_index
        payload["log_reads"] = log_reads
        payload.update(_collect_interleaved_transport_debug(transport))

        writes_attempted = getattr(transport, "write_count", None)
        if writes_attempted is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames is not None:
                writes_attempted = len(written_frames)
        if writes_attempted is not None:
            payload["writes_attempted"] = writes_attempted

        last_write = getattr(transport, "last_write", None)
        if last_write is None:
            written_frames = getattr(transport, "written_frames", None)
            if written_frames:
                last_write = written_frames[-1]
        if isinstance(last_write, bytes):
            payload["last_outbound_hex"] = last_write.hex()

        if opened:
            try:
                client.close()
                payload["closed"] = True
            except Exception as exc:
                payload["closed"] = False
                payload["close_error"] = str(exc)
                exit_code = 1
        else:
            payload["closed"] = False

    return exit_code, payload


def _decode_frame(frame: EmuFrame) -> dict[str, object]:
    result: dict[str, object] = {"frame": _frame_to_dict(frame)}
    if frame.cmd0 == 0x01:
        result["handshake_reply"] = parse_handshake_reply(frame)
    elif frame.cmd0 == 0x04:
        result["map_read_reply"] = parse_map_read_reply(frame)
    elif frame.cmd0 == 0x06:
        result["poll_reply"] = parse_poll_reply(frame)
    elif frame.cmd0 == 0x08:
        result["log_chunk"] = parse_log_chunk(frame)
    else:
        try:
            result["diagnostic_table"] = parse_diagnostic_table(frame)
        except ValueError:
            pass
    return result


def _command_decode(args: argparse.Namespace) -> int:
    frame = EmuFrame.from_hex(args.frame_hex)
    print(json.dumps(_decode_frame(frame), indent=2, default=_json_default))
    return 0


def _command_demo_session(args: argparse.Namespace) -> int:
    _ = args
    session = EmuSession()
    connect_request = session.begin_handshake()
    connect_reply = EmuFrame.from_hex(CAPTURED_CONNECT_REPLY_HEX)
    handshake_outcome = session.handle_frame(connect_reply)

    session.enable_extended_poll(selector=0)
    poll_request = session.build_next_poll()
    poll_reply = EmuFrame.from_hex("a10806801e030454")
    poll_outcome = session.handle_frame(poll_reply)

    demo = {
        "connect_request_matches_capture": connect_request.to_bytes().hex() == CAPTURED_CONNECT_REQUEST_HEX,
        "connect_request": _frame_to_dict(connect_request),
        "handshake": _outcome_to_dict(handshake_outcome),
        "poll_request": _frame_to_dict(poll_request),
        "poll": _outcome_to_dict(poll_outcome),
    }
    print(json.dumps(demo, indent=2, default=_json_default))
    return 0


def _command_probe(args: argparse.Namespace) -> int:
    transport = PyUsbTransport(timeout_ms=args.timeout_ms)
    exit_code, payload = _build_transport_probe_payload(
        transport,
        timeout_ms=args.timeout_ms,
        max_frames=args.max_frames,
        idle_timeouts=args.idle_timeouts,
    )
    print(json.dumps(payload, indent=2, default=_json_default))
    return exit_code


def _command_probe_session(args: argparse.Namespace) -> int:
    transport = PyUsbTransport(timeout_ms=args.timeout_ms)
    exit_code, payload = _build_session_probe_payload(
        transport,
        timeout_ms=args.timeout_ms,
        extended=args.extended,
        selector=args.selector,
        poll=not args.no_poll,
        drain_frames=args.drain_frames,
        idle_timeouts=args.idle_timeouts,
    )
    print(json.dumps(payload, indent=2, default=_json_default))
    return exit_code


def _command_live_monitor(args: argparse.Namespace) -> int:
    transport = PyUsbTransport(timeout_ms=args.timeout_ms)
    exit_code, payload = _build_live_monitor_payload(
        transport,
        timeout_ms=args.timeout_ms,
        selector=args.selector,
        max_frames=args.max_frames,
        idle_timeouts=args.idle_timeouts,
    )
    print(json.dumps(payload, indent=2, default=_json_default))
    return exit_code


def _command_map_read_session(args: argparse.Namespace) -> int:
    transport = PyUsbTransport(timeout_ms=args.timeout_ms)
    exit_code, payload = _build_map_read_session_payload(
        transport,
        timeout_ms=args.timeout_ms,
        max_polls=args.max_polls,
        max_reads=args.max_reads,
        output=args.output,
        reference_em2=args.reference_em2,
        image_size=args.image_size,
    )
    print(json.dumps(payload, indent=2, default=_json_default))
    return exit_code


def _command_map_read_once(args: argparse.Namespace) -> int:
    transport = PyUsbTransport(timeout_ms=args.timeout_ms)
    exit_code, payload = _build_map_read_once_payload(
        transport,
        timeout_ms=args.timeout_ms,
        page=args.page,
        subpage=args.subpage,
    )
    print(json.dumps(payload, indent=2, default=_json_default))
    return exit_code


def _command_download_map(args: argparse.Namespace) -> int:
    transport = PyUsbTransport(timeout_ms=args.timeout_ms)
    exit_code, payload = _build_download_map_payload(
        transport,
        timeout_ms=args.timeout_ms,
        output=args.output,
        reference_em2=args.reference_em2,
        image_size=args.image_size,
    )
    print(json.dumps(payload, indent=2, default=_json_default))
    return exit_code


def _command_log_session(args: argparse.Namespace) -> int:
    transport = PyUsbTransport(timeout_ms=args.timeout_ms)
    exit_code, payload = _build_log_session_payload(
        transport,
        timeout_ms=args.timeout_ms,
        request_kind=args.request_kind,
        start_index=args.start_index,
        end_index=args.end_index,
        max_reads=args.max_reads,
    )
    print(json.dumps(payload, indent=2, default=_json_default))
    return exit_code


def _command_project_read(args: argparse.Namespace) -> int:
    frame = EmuFrame.from_hex(args.frame_hex)
    projection = project_frame_to_em2(frame)
    payload = {
        "page": projection.page,
        "subpage": projection.subpage,
        "serializer": projection.serializer,
        "region": projection.region,
        "expected_payload_length": projection.expected_payload_length,
        "trimmed_zero_tail_bytes": projection.trimmed_zero_tail_bytes,
        "patches": [
            {"offset": patch.offset, "length": len(patch.data), "data_hex": patch.data.hex()}
            for patch in projection.patches
        ],
    }
    print(json.dumps(payload, indent=2, default=_json_default))
    return 0


def _command_campaign_handshake(args: argparse.Namespace) -> int:
    exit_code, payload = run_default_handshake_campaign(stop_on_success=not args.keep_going)
    print(json.dumps(payload, indent=2, default=_json_default))
    return exit_code


def _command_build_snapshot(args: argparse.Namespace) -> int:
    aggregates = load_map_read_aggregates(args.pairs)
    base_image = None
    reference_image = None
    if args.reference_em2:
        reference_image = Path(args.reference_em2).read_bytes()
        base_image = reference_image
    snapshot = build_snapshot(aggregates, base_image=base_image, image_size=args.image_size)
    if args.output:
        Path(args.output).write_bytes(snapshot.image)
    payload = {
        "aggregate_count": len(aggregates),
        "applied_count": len(snapshot.applied_aggregates),
        "conflict_count": len(snapshot.conflicts),
        "skipped_count": len(snapshot.skipped),
        "coverage_ranges": [
            {"start": start, "end": end, "length": end - start} for start, end in snapshot.coverage_ranges
        ],
        "conflicts": [
            {
                "page": conflict.page,
                "subpage": conflict.subpage,
                "reason": conflict.reason,
                "variant_counts": [variant.count for variant in conflict.variants],
            }
            for conflict in snapshot.conflicts
        ],
        "output": args.output,
    }
    if reference_image is not None:
        comparison = compare_snapshot_image(snapshot.image, reference_image)
        payload["reference_diff"] = {
            "differing_bytes": comparison.differing_bytes,
            "differing_ranges": [
                {"start": diff_range.start, "end": diff_range.end, "length": diff_range.end - diff_range.start}
                for diff_range in comparison.differing_ranges
            ],
        }
    print(json.dumps(payload, indent=2, default=_json_default))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="e-Manage Ultimate rebuild client harness")
    subparsers = parser.add_subparsers(dest="command", required=True)

    decode_parser = subparsers.add_parser("decode", help="decode one raw EMU frame")
    decode_parser.add_argument("frame_hex", help="frame bytes in hex")
    decode_parser.set_defaults(func=_command_decode)

    demo_parser = subparsers.add_parser("demo-session", help="run an offline connect + poll demo")
    demo_parser.set_defaults(func=_command_demo_session)

    probe_parser = subparsers.add_parser("probe", help="run a read-only transport probe and decode passive RX frames")
    probe_parser.add_argument("--timeout-ms", type=_positive_int, default=250)
    probe_parser.add_argument("--max-frames", type=_positive_int, default=16)
    probe_parser.add_argument("--idle-timeouts", type=_positive_int, default=4)
    probe_parser.set_defaults(func=_command_probe)

    probe_session_parser = subparsers.add_parser("probe-session", help="connect to a live device over PyUSB")
    probe_session_parser.add_argument("--timeout-ms", type=_positive_int, default=1000)
    probe_session_parser.add_argument("--extended", action="store_true", help="use extended poll after connect")
    probe_session_parser.add_argument("--selector", type=int, default=0)
    probe_session_parser.add_argument("--no-poll", action="store_true", help="stop after connect and optional passive drain")
    probe_session_parser.add_argument("--drain-frames", type=_positive_int, default=0, help="number of passive RX frames to collect after connect/poll")
    probe_session_parser.add_argument("--idle-timeouts", type=_positive_int, default=4, help="number of idle read timeouts before ending passive drain")
    probe_session_parser.set_defaults(func=_command_probe_session)

    live_monitor_parser = subparsers.add_parser(
        "live-monitor",
        help="connect, enable extended poll, and collect live cmd0=0x08 runtime frames",
    )
    live_monitor_parser.add_argument("--timeout-ms", type=_positive_int, default=1000)
    live_monitor_parser.add_argument("--selector", type=_byte_int, default=0)
    live_monitor_parser.add_argument("--max-frames", type=_positive_int, default=16)
    live_monitor_parser.add_argument("--idle-timeouts", type=_positive_int, default=4)
    live_monitor_parser.set_defaults(func=_command_live_monitor)

    map_read_parser = subparsers.add_parser(
        "map-read-session",
        help="connect, short-poll loop, collect scheduled map reads and optionally project to EM2",
    )
    map_read_parser.add_argument("--timeout-ms", type=_positive_int, default=2000)
    map_read_parser.add_argument("--max-polls", type=_positive_int, default=64)
    map_read_parser.add_argument("--max-reads", type=_positive_int, default=None)
    map_read_parser.add_argument("--output", help="optional output path for projected EM2 image")
    map_read_parser.add_argument("--reference-em2", help="optional EM2 seed image to patch instead of zero-filling")
    map_read_parser.add_argument("--image-size", type=int, default=None, help="EM2 image size when no reference provided")
    map_read_parser.set_defaults(func=_command_map_read_session)

    map_read_once_parser = subparsers.add_parser(
        "map-read-once",
        help="connect, send one explicit A0 07 04 request, and print the first reply",
    )
    map_read_once_parser.add_argument("--timeout-ms", type=_positive_int, default=2000)
    map_read_once_parser.add_argument("--page", type=_byte_int, required=True)
    map_read_once_parser.add_argument("--subpage", type=_byte_int, required=True)
    map_read_once_parser.set_defaults(func=_command_map_read_once)

    download_map_parser = subparsers.add_parser(
        "download-map",
        help="connect and proactively read the full known download map set, optionally projecting to EM2",
    )
    download_map_parser.add_argument("--timeout-ms", type=_positive_int, default=2000)
    download_map_parser.add_argument("--output", help="optional output path for projected EM2 image")
    download_map_parser.add_argument("--reference-em2", help="optional EM2 seed image to patch instead of zero-filling")
    download_map_parser.add_argument("--image-size", type=int, default=None, help="EM2 image size when no reference provided")
    download_map_parser.set_defaults(func=_command_download_map)

    log_session_parser = subparsers.add_parser(
        "log-session",
        help="connect and drive bounded explicit A0 08 log reads",
    )
    log_session_parser.add_argument("--timeout-ms", type=_positive_int, default=1000)
    log_session_parser.add_argument("--request-kind", type=_byte_int, default=1)
    log_session_parser.add_argument("--start-index", type=_word_int, default=0)
    log_session_parser.add_argument("--end-index", type=_word_int, default=4)
    log_session_parser.add_argument("--max-reads", type=_positive_int, default=4)
    log_session_parser.set_defaults(func=_command_log_session)

    campaign_parser = subparsers.add_parser(
        "campaign-handshake",
        help="run the bounded serial handshake campaign on live hardware",
    )
    campaign_parser.add_argument(
        "--keep-going",
        action="store_true",
        help="continue running remaining variants even after the first valid frame",
    )
    campaign_parser.set_defaults(func=_command_campaign_handshake)

    project_parser = subparsers.add_parser("project-read", help="project one A1 xx 04 frame back into EM2 patches")
    project_parser.add_argument("frame_hex", help="raw A1 xx 04 frame in hex")
    project_parser.set_defaults(func=_command_project_read)

    snapshot_parser = subparsers.add_parser("build-snapshot", help="reconstruct an EM2-like snapshot from aggregated A0 07 04 pairs")
    snapshot_parser.add_argument(
        "--pairs",
        default=str(Path("../../notes/archive/usb_analysis_raw/emu_usb_unique_pairs.csv")),
        help="path to the aggregated request/response CSV",
    )
    snapshot_parser.add_argument("--reference-em2", help="optional EM2 seed image to patch instead of zero-filling")
    snapshot_parser.add_argument("--output", help="optional output file for the rebuilt image")
    snapshot_parser.add_argument("--image-size", type=int, default=None, help="output size when no reference image is provided")
    snapshot_parser.set_defaults(func=_command_build_snapshot)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
