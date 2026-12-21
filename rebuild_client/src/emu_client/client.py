from __future__ import annotations

from dataclasses import dataclass, field

from .models import SessionOutcome
from .protocol import EmuFrame
from .session import EmuSession
from .transport import EmuTransport


@dataclass(slots=True)
class EmuClient:
    transport: EmuTransport
    session: EmuSession = field(default_factory=EmuSession)

    def open(self) -> None:
        self.transport.open()

    def close(self) -> None:
        self.transport.close()

    def connect(self, timeout_ms: int | None = None) -> SessionOutcome:
        reply = self.transport.exchange(self.session.begin_handshake(), timeout_ms=timeout_ms)
        return self.session.handle_frame(reply)

    def poll_once(self, timeout_ms: int | None = None) -> SessionOutcome:
        reply = self.transport.exchange(self.session.build_next_poll(), timeout_ms=timeout_ms)
        return self.session.handle_frame(reply)

    def send(self, frame: EmuFrame, timeout_ms: int | None = None) -> SessionOutcome:
        reply = self.transport.exchange(frame, timeout_ms=timeout_ms)
        return self.session.handle_frame(reply)
