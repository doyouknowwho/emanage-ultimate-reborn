from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HandshakeReply:
    model_code: str | None
    version_word: int | None
    raw_payload: bytes


@dataclass(frozen=True, slots=True)
class PollReply:
    status: int
    page: int | None = None
    start_subpage: int | None = None
    end_subpage: int | None = None
    requires_diagnostic: bool = False


@dataclass(frozen=True, slots=True)
class MapReadRequest:
    page: int
    subpage: int


@dataclass(frozen=True, slots=True)
class MapReadReply:
    page: int
    subpage: int
    data: bytes


@dataclass(frozen=True, slots=True)
class DiagnosticEntry:
    word0: int
    word1: int
    word2: int


@dataclass(frozen=True, slots=True)
class DiagnosticTable:
    declared_count: int
    entries: tuple[DiagnosticEntry, ...]


@dataclass(frozen=True, slots=True)
class LogSlot:
    slot_index: int
    channel_id: int
    raw_value: int
    scaled_value: int


@dataclass(frozen=True, slots=True)
class LogChunk:
    record_kind: int
    current_index: int
    total_index: int
    slots: tuple[LogSlot, ...]


@dataclass(frozen=True, slots=True)
class SessionOutcome:
    outbound_frames: tuple["EmuFrame", ...] = ()
    handshake: HandshakeReply | None = None
    poll_reply: PollReply | None = None
    map_read_reply: MapReadReply | None = None
    diagnostic_table: DiagnosticTable | None = None
    log_chunk: LogChunk | None = None
