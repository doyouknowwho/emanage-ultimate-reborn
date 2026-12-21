from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .models import SessionOutcome
from .protocol import (
    DEFAULT_CONNECT_ANGLE,
    DEFAULT_CONNECT_MODEL_CODE,
    DEFAULT_CONNECT_TIMEOUT_MS,
    SUPPORTED_RUNTIME_PAGES,
    EmuFrame,
    build_connect_frame,
    build_log_read_frame,
    build_map_read_frame,
    build_map_read_requests,
    build_poll_frame,
    parse_handshake_reply,
    parse_log_chunk,
    parse_map_read_reply,
    parse_poll_reply,
)


class SessionState(str, Enum):
    DISCONNECTED = "disconnected"
    WAIT_HANDSHAKE = "wait_handshake"
    READY = "ready"


@dataclass(slots=True)
class EmuSessionConfig:
    model_code: str = DEFAULT_CONNECT_MODEL_CODE
    connect_angle: int = DEFAULT_CONNECT_ANGLE
    connect_timeout_ms: int = DEFAULT_CONNECT_TIMEOUT_MS
    max_retries: int = 3
    runtime_pages: frozenset[int] = SUPPORTED_RUNTIME_PAGES


@dataclass(slots=True)
class EmuSession:
    config: EmuSessionConfig = field(default_factory=EmuSessionConfig)
    state: SessionState = SessionState.DISCONNECTED
    session_flags: int = 0
    expected_cmd0: int = 0
    ui_ready: bool = False
    extended_poll_enabled: bool = False
    extended_poll_selector: int = 0
    poll_in_flight: bool = False
    workflow_state: int = 0
    _retry_count: int = 0
    _last_outbound: EmuFrame | None = None

    def begin_handshake(self) -> EmuFrame:
        frame = build_connect_frame(
            self.config.model_code,
            angle=self.config.connect_angle,
            connect_timeout_ms=self.config.connect_timeout_ms,
        )
        self.state = SessionState.WAIT_HANDSHAKE
        self._remember_outbound(frame, expected_cmd0=0x01)
        return frame

    def enable_extended_poll(self, selector: int = 0x00) -> None:
        self.extended_poll_enabled = True
        self.extended_poll_selector = selector & 0xFF

    def disable_extended_poll(self) -> None:
        self.extended_poll_enabled = False
        self.extended_poll_selector = 0x00

    def build_next_poll(self) -> EmuFrame:
        if self.state is SessionState.DISCONNECTED:
            raise RuntimeError("session is not connected")
        frame = build_poll_frame(self.extended_poll_enabled, selector=self.extended_poll_selector)
        self.poll_in_flight = True
        self._remember_outbound(frame, expected_cmd0=0x06)
        return frame

    def build_log_read(self, request_kind: int, index: int) -> EmuFrame:
        frame = build_log_read_frame(request_kind, index)
        self._remember_outbound(frame, expected_cmd0=0x08)
        return frame

    def on_timeout(self) -> EmuFrame:
        if self._last_outbound is not None and self._retry_count < self.config.max_retries:
            self._retry_count += 1
            return self._last_outbound
        self.reset()
        return self.begin_handshake()

    def reset(self) -> None:
        self.state = SessionState.DISCONNECTED
        self.session_flags = 0
        self.expected_cmd0 = 0
        self.ui_ready = False
        self.poll_in_flight = False
        self.workflow_state = 0
        self._retry_count = 0
        self._last_outbound = None

    def handle_frame(self, frame: EmuFrame) -> SessionOutcome:
        if self.expected_cmd0 != 0 and frame.cmd0 != self.expected_cmd0:
            raise ValueError(
                f"unexpected response cmd0 0x{frame.cmd0:02x}; expected 0x{self.expected_cmd0:02x}"
            )
        self.expected_cmd0 = 0
        self._retry_count = 0

        if frame.cmd0 == 0x01:
            handshake = parse_handshake_reply(frame)
            self.state = SessionState.READY
            self.session_flags |= 0x01
            self.ui_ready = True
            return SessionOutcome(handshake=handshake)

        if frame.cmd0 == 0x06:
            poll_reply = parse_poll_reply(frame)
            self.poll_in_flight = False
            requests = build_map_read_requests(poll_reply, enabled_pages=self.config.runtime_pages)
            outbound_frames = tuple(build_map_read_frame(request.page, request.subpage) for request in requests)
            return SessionOutcome(outbound_frames=outbound_frames, poll_reply=poll_reply)

        if frame.cmd0 == 0x04:
            return SessionOutcome(map_read_reply=parse_map_read_reply(frame))

        if frame.cmd0 == 0x08:
            return SessionOutcome(log_chunk=parse_log_chunk(frame))

        raise ValueError(f"unsupported frame cmd0 0x{frame.cmd0:02x}")

    def _remember_outbound(self, frame: EmuFrame, *, expected_cmd0: int) -> None:
        self._last_outbound = frame
        self.expected_cmd0 = expected_cmd0
        self._retry_count = 0
