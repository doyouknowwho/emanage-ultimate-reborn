from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.client import EmuClient  # noqa: E402
from emu_client.protocol import CAPTURED_CONNECT_REQUEST_HEX, EmuFrame  # noqa: E402
from emu_client.session import EmuSession, SessionState  # noqa: E402
from emu_client.transport import MockTransport  # noqa: E402


class SessionTests(unittest.TestCase):
    def test_begin_handshake_sets_wait_state(self) -> None:
        session = EmuSession()
        frame = session.begin_handshake()
        self.assertEqual(session.state, SessionState.WAIT_HANDSHAKE)
        self.assertEqual(session.expected_cmd0, 0x01)
        self.assertEqual(frame.to_bytes().hex(), CAPTURED_CONNECT_REQUEST_HEX)

    def test_handle_connect_reply_enters_ready_state(self) -> None:
        session = EmuSession()
        session.begin_handshake()
        outcome = session.handle_frame(EmuFrame.from_hex("a11101003032333327ee00000000000090"))
        self.assertEqual(session.state, SessionState.READY)
        self.assertTrue(session.ui_ready)
        self.assertEqual(outcome.handshake.model_code, "0233")

    def test_timeout_retries_then_reconnects(self) -> None:
        session = EmuSession()
        first_frame = session.begin_handshake()
        for _ in range(session.config.max_retries):
            self.assertEqual(session.on_timeout().to_bytes(), first_frame.to_bytes())
        reconnect_frame = session.on_timeout()
        self.assertEqual(session.state, SessionState.WAIT_HANDSHAKE)
        self.assertEqual(reconnect_frame.to_bytes(), first_frame.to_bytes())

    def test_extended_poll_generates_follow_up_reads(self) -> None:
        session = EmuSession()
        session.begin_handshake()
        session.handle_frame(EmuFrame.from_hex("a11101003032333327ee00000000000090"))
        session.enable_extended_poll(selector=0)
        session.build_next_poll()
        outcome = session.handle_frame(EmuFrame.from_hex("a10806801e030454"))
        self.assertEqual([frame.to_bytes().hex() for frame in outcome.outbound_frames], ["a00704001e03cc", "a00704001e04cd"])

    def test_client_uses_mock_transport(self) -> None:
        transport = MockTransport(
            [
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame.from_hex("a10806801e030454"),
            ]
        )
        client = EmuClient(transport)
        client.open()
        try:
            connect_outcome = client.connect()
            client.session.enable_extended_poll(selector=0)
            poll_outcome = client.poll_once()
        finally:
            client.close()
        self.assertEqual(connect_outcome.handshake.model_code, "0233")
        self.assertEqual(len(poll_outcome.outbound_frames), 2)
        self.assertEqual(transport.written_frames[0].hex(), CAPTURED_CONNECT_REQUEST_HEX)
        self.assertEqual(transport.written_frames[1].hex(), "a008060040640052")


if __name__ == "__main__":
    unittest.main()