# pyright: reportMissingImports=false

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.protocol import build_connect_frame  # noqa: E402
from emu_client.transport import PyUsbTransport  # noqa: E402


class _FakeBulkIn:
    def __init__(self, chunks: list[bytes]) -> None:
        self._chunks = list(chunks)

    def read(self, max_packet_size: int, timeout: int) -> bytes:
        _ = max_packet_size
        _ = timeout
        if not self._chunks:
            raise TimeoutError("no inbound data queued")
        return self._chunks.pop(0)


class _FakeBulkOut:
    def __init__(self) -> None:
        self.writes: list[bytes] = []

    def write(self, payload: bytes, timeout: int) -> None:
        _ = timeout
        self.writes.append(bytes(payload))


class TransportTests(unittest.TestCase):
    def test_read_frame_resynchronizes_after_invalid_candidate(self) -> None:
        transport = PyUsbTransport(timeout_ms=1000)
        transport.max_packet_size = 64
        transport._ep_in = _FakeBulkIn(
            [bytes.fromhex("00a1070600000000a11101003032333327ee00000000000090")]
        )

        frame = transport._read_frame(1000)

        self.assertEqual(frame.to_bytes().hex(), "a11101003032333327ee00000000000090")

    def test_exchange_skips_unsolicited_frame_before_expected_reply(self) -> None:
        transport = PyUsbTransport(timeout_ms=1000)
        transport.max_packet_size = 64
        transport._ep_out = _FakeBulkOut()
        transport._ep_in = _FakeBulkIn(
            [bytes.fromhex("a2050800afa11101003032333327ee00000000000090")]
        )

        reply = transport.exchange(build_connect_frame(), timeout_ms=1000)

        self.assertEqual(reply.to_bytes().hex(), "a11101003032333327ee00000000000090")
        self.assertEqual(transport._ep_out.writes, [bytes.fromhex("a01101004130323332a13200000000008d")])
        self.assertEqual(len(transport.interleaved_frames), 1)
        self.assertEqual(len(transport.interleaved_cmd08_frames), 1)
        self.assertEqual(transport.interleaved_cmd08_frames[0].to_bytes().hex(), "a2050800af")


if __name__ == "__main__":
    unittest.main()