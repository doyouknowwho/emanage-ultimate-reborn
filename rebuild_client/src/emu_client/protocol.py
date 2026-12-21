from __future__ import annotations

from dataclasses import dataclass

from .models import (
    DiagnosticEntry,
    DiagnosticTable,
    HandshakeReply,
    LogChunk,
    LogSlot,
    MapReadReply,
    MapReadRequest,
    PollReply,
)

TX_TYPE_A0 = 0xA0
RX_TYPE_A1 = 0xA1
RX_TYPE_BYTES = frozenset({0xA1, 0xA2, 0xB1, 0xB2, 0xC1, 0xC2})

DEFAULT_CONNECT_MODEL_CODE = "0232"
DEFAULT_CONNECT_ANGLE = 0xA1
DEFAULT_CONNECT_TIMEOUT_MS = 1000
DEFAULT_EXTENDED_POLL_MARKER = 0x40
DEFAULT_EXTENDED_POLL_PERIOD = 0x64

CAPTURED_CONNECT_REQUEST_HEX = "a01101004130323332a13200000000008d"
CAPTURED_CONNECT_REPLY_HEX = "a11101003032333327ee00000000000090"

SUPPORTED_RUNTIME_PAGES = frozenset(
    [
        *range(0x00, 0x18),
        0x1A,
        0x1B,
        0x1C,
        0x1D,
        0x1E,
    ]
)


def _ensure_byte(name: str, value: int) -> int:
    if not 0 <= value <= 0xFF:
        raise ValueError(f"{name} must fit in one byte: {value}")
    return value


def _ensure_word(name: str, value: int) -> int:
    if not 0 <= value <= 0xFFFF:
        raise ValueError(f"{name} must fit in one word: {value}")
    return value


def compute_checksum(frame_without_checksum: bytes) -> int:
    return sum(frame_without_checksum) & 0xFF


def swap_u16(value: int) -> int:
    return int.from_bytes(_ensure_word("value", value).to_bytes(2, "little"), "big")


def printable_ascii(data: bytes) -> str | None:
    if not data:
        return None
    if any(byte < 0x20 or byte > 0x7E for byte in data):
        return None
    return data.decode("ascii")


@dataclass(frozen=True, slots=True)
class EmuFrame:
    type_byte: int
    cmd0: int
    cmd1: int
    payload: bytes = b""

    def __post_init__(self) -> None:
        payload = bytes(self.payload)
        object.__setattr__(self, "payload", payload)
        _ensure_byte("type_byte", self.type_byte)
        _ensure_byte("cmd0", self.cmd0)
        _ensure_byte("cmd1", self.cmd1)
        if self.total_length > 0xFF:
            raise ValueError(f"frame too large: {self.total_length} bytes")

    @property
    def total_length(self) -> int:
        return 5 + len(self.payload)

    @property
    def checksum(self) -> int:
        return compute_checksum(self._bytes_without_checksum())

    def _bytes_without_checksum(self) -> bytes:
        return bytes(
            [
                self.type_byte,
                self.total_length,
                self.cmd0,
                self.cmd1,
            ]
        ) + self.payload

    def to_bytes(self) -> bytes:
        return self._bytes_without_checksum() + bytes([self.checksum])

    @classmethod
    def from_bytes(cls, raw_frame: bytes | bytearray) -> "EmuFrame":
        frame = bytes(raw_frame)
        if len(frame) < 5:
            raise ValueError(f"frame too short: {frame.hex()}")
        declared_length = frame[1]
        if declared_length != len(frame):
            raise ValueError(
                f"length mismatch: declared={declared_length} actual={len(frame)} frame={frame.hex()}"
            )
        expected_checksum = compute_checksum(frame[:-1])
        if expected_checksum != frame[-1]:
            raise ValueError(
                f"checksum mismatch: expected=0x{expected_checksum:02x} got=0x{frame[-1]:02x}"
            )
        return cls(frame[0], frame[2], frame[3], frame[4:-1])

    @classmethod
    def from_hex(cls, frame_hex: str) -> "EmuFrame":
        cleaned = "".join(frame_hex.split())
        return cls.from_bytes(bytes.fromhex(cleaned))


def build_connect_frame(
    model_code: str = DEFAULT_CONNECT_MODEL_CODE,
    *,
    logger_debug: bool = False,
    angle: int = DEFAULT_CONNECT_ANGLE,
    connect_timeout_ms: int = DEFAULT_CONNECT_TIMEOUT_MS,
) -> EmuFrame:
    if len(model_code) != 4:
        raise ValueError("model_code must be exactly 4 ASCII characters")
    model_bytes = model_code.encode("ascii")
    if any(byte < 0x20 or byte > 0x7E for byte in model_bytes):
        raise ValueError("model_code must be printable ASCII")
    debug_flag = 0x2A if logger_debug else 0x00
    timeout_ticks = min(max(connect_timeout_ms // 0x14, 0), 0xFF)
    payload = b"A" + model_bytes + bytes(
        [
            _ensure_byte("angle", angle),
            timeout_ticks,
            0x00,
            0x00,
            0x00,
            0x00,
            0x00,
        ]
    )
    return EmuFrame(TX_TYPE_A0, 0x01, debug_flag, payload)


def build_poll_frame(
    extended: bool = False,
    *,
    marker: int = DEFAULT_EXTENDED_POLL_MARKER,
    period: int = DEFAULT_EXTENDED_POLL_PERIOD,
    selector: int = 0x00,
) -> EmuFrame:
    if not extended:
        return EmuFrame(TX_TYPE_A0, 0x06, 0x00)
    payload = bytes(
        [
            _ensure_byte("marker", marker),
            _ensure_byte("period", period),
            _ensure_byte("selector", selector),
        ]
    )
    return EmuFrame(TX_TYPE_A0, 0x06, 0x00, payload)


def build_map_read_frame(page: int, subpage: int) -> EmuFrame:
    payload = bytes([_ensure_byte("page", page), _ensure_byte("subpage", subpage)])
    return EmuFrame(TX_TYPE_A0, 0x04, 0x00, payload)


def build_log_read_frame(request_kind: int, index: int, *, reserved: int = 0x00) -> EmuFrame:
    payload = (
        _ensure_word("request_kind", request_kind).to_bytes(2, "big")
        + _ensure_word("index", index).to_bytes(2, "big")
        + bytes([_ensure_byte("reserved", reserved)])
    )
    return EmuFrame(TX_TYPE_A0, 0x08, 0x00, payload)


def parse_handshake_reply(frame: EmuFrame) -> HandshakeReply:
    if frame.type_byte not in RX_TYPE_BYTES or frame.cmd0 != 0x01:
        raise ValueError("frame is not a handshake reply")
    version_word = None
    if len(frame.payload) >= 6:
        version_word = int.from_bytes(frame.payload[4:6], "big")
    return HandshakeReply(
        model_code=printable_ascii(frame.payload[:4]),
        version_word=version_word,
        raw_payload=frame.payload,
    )


def parse_poll_reply(frame: EmuFrame) -> PollReply:
    if frame.type_byte not in RX_TYPE_BYTES or frame.cmd0 != 0x06:
        raise ValueError("frame is not a poll reply")
    if not frame.payload:
        return PollReply(status=frame.cmd1)
    if len(frame.payload) < 3:
        raise ValueError(f"extended poll payload too short: {frame.payload.hex()}")
    page = frame.payload[0]
    start_subpage = frame.payload[1]
    end_subpage = frame.payload[2]
    return PollReply(
        status=frame.cmd1,
        page=page,
        start_subpage=start_subpage,
        end_subpage=end_subpage,
        requires_diagnostic=page in {0x80, 0x81, 0x82},
    )


def build_map_read_requests(
    poll_reply: PollReply,
    *,
    enabled_pages: frozenset[int] = SUPPORTED_RUNTIME_PAGES,
) -> tuple[MapReadRequest, ...]:
    if poll_reply.page is None:
        return ()
    if poll_reply.requires_diagnostic:
        return ()
    if poll_reply.page not in enabled_pages:
        return ()
    if poll_reply.start_subpage is None or poll_reply.end_subpage is None:
        return ()
    if poll_reply.start_subpage > poll_reply.end_subpage:
        return ()
    return tuple(
        MapReadRequest(page=poll_reply.page, subpage=subpage)
        for subpage in range(poll_reply.start_subpage, poll_reply.end_subpage + 1)
    )


def parse_map_read_reply(frame: EmuFrame) -> MapReadReply:
    if frame.type_byte not in RX_TYPE_BYTES or frame.cmd0 != 0x04:
        raise ValueError("frame is not a map-read reply")
    if len(frame.payload) < 2:
        raise ValueError(f"map-read payload too short: {frame.payload.hex()}")
    return MapReadReply(page=frame.payload[0], subpage=frame.payload[1], data=frame.payload[2:])


def parse_diagnostic_table(frame: EmuFrame) -> DiagnosticTable:
    payload = frame.payload
    if len(payload) < 2:
        raise ValueError(f"diagnostic payload too short: {payload.hex()}")
    declared_count = int.from_bytes(payload[:2], "big")
    available_count = min((len(payload) - 2) // 6, 0x10)
    count = min(declared_count, available_count)
    entries: list[DiagnosticEntry] = []
    for index in range(count):
        base = 2 + index * 6
        entries.append(
            DiagnosticEntry(
                word0=int.from_bytes(payload[base : base + 2], "big"),
                word1=int.from_bytes(payload[base + 2 : base + 4], "big"),
                word2=int.from_bytes(payload[base + 4 : base + 6], "big"),
            )
        )
    return DiagnosticTable(declared_count=declared_count, entries=tuple(entries))


def parse_log_chunk(frame: EmuFrame) -> LogChunk:
    payload = frame.payload
    if len(payload) < 0x28:
        raise ValueError(f"log payload too short: {payload.hex()}")
    slots: list[LogSlot] = []
    channel_ids = payload[8:16]
    raw_values = payload[16:24]
    scaled_values_offset = 24
    for index in range(8):
        scaled_offset = scaled_values_offset + index * 2
        if scaled_offset + 2 > len(payload):
            break
        slots.append(
            LogSlot(
                slot_index=index,
                channel_id=channel_ids[index],
                raw_value=raw_values[index],
                scaled_value=int.from_bytes(payload[scaled_offset : scaled_offset + 2], "big"),
            )
        )
    return LogChunk(
        record_kind=int.from_bytes(payload[0:2], "big"),
        current_index=int.from_bytes(payload[4:6], "big"),
        total_index=int.from_bytes(payload[6:8], "big"),
        slots=tuple(slots),
    )
