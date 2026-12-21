from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.protocol import (  # noqa: E402
    CAPTURED_CONNECT_REPLY_HEX,
    CAPTURED_CONNECT_REQUEST_HEX,
    EmuFrame,
    build_connect_frame,
    build_log_read_frame,
    build_map_read_frame,
    build_map_read_requests,
    build_poll_frame,
    parse_diagnostic_table,
    parse_handshake_reply,
    parse_log_chunk,
    parse_map_read_reply,
    parse_poll_reply,
)


class ProtocolTests(unittest.TestCase):
    def test_connect_builder_matches_captured_frame(self) -> None:
        self.assertEqual(build_connect_frame().to_bytes().hex(), CAPTURED_CONNECT_REQUEST_HEX)

    def test_handshake_reply_parser_uses_captured_reply(self) -> None:
        frame = EmuFrame.from_hex(CAPTURED_CONNECT_REPLY_HEX)
        handshake = parse_handshake_reply(frame)
        self.assertEqual(handshake.model_code, "0233")
        self.assertEqual(handshake.version_word, 0x27EE)

    def test_short_poll_builder_matches_capture(self) -> None:
        self.assertEqual(build_poll_frame().to_bytes().hex(), "a0050600ab")

    def test_extended_poll_builder_matches_capture(self) -> None:
        self.assertEqual(build_poll_frame(True, selector=0).to_bytes().hex(), "a008060040640052")

    def test_map_read_builder_is_stable(self) -> None:
        self.assertEqual(build_map_read_frame(0x1E, 0x03).to_bytes().hex(), "a00704001e03cc")

    def test_log_read_builder_uses_big_endian_words_and_reserved_zero(self) -> None:
        self.assertEqual(build_log_read_frame(1, 0x1234).to_bytes().hex(), "a00a08000001123400f9")

    def test_parse_extended_poll_reply_schedules_reads(self) -> None:
        frame = EmuFrame.from_hex("a10806801e030454")
        poll_reply = parse_poll_reply(frame)
        requests = build_map_read_requests(poll_reply)
        self.assertEqual([(request.page, request.subpage) for request in requests], [(0x1E, 0x03), (0x1E, 0x04)])

    def test_parse_map_read_reply(self) -> None:
        frame = EmuFrame(0xA1, 0x04, 0x00, bytes([0x06, 0x02, 0xAA, 0xBB]))
        reply = parse_map_read_reply(frame)
        self.assertEqual(reply.page, 0x06)
        self.assertEqual(reply.subpage, 0x02)
        self.assertEqual(reply.data, bytes([0xAA, 0xBB]))

    def test_parse_diagnostic_table(self) -> None:
        frame = EmuFrame(
            0xA1,
            0x10,
            0x00,
            bytes.fromhex("0002000100020003001000200030"),
        )
        table = parse_diagnostic_table(frame)
        self.assertEqual(table.declared_count, 2)
        self.assertEqual(table.entries[0].word0, 1)
        self.assertEqual(table.entries[1].word2, 0x30)

    def test_parse_log_chunk(self) -> None:
        payload = (
            bytes.fromhex("1234000000020005")
            + bytes(range(8))
            + bytes(range(0x10, 0x18))
            + b"".join((100 + index).to_bytes(2, "big") for index in range(8))
        )
        chunk = parse_log_chunk(EmuFrame(0xA1, 0x08, 0x00, payload))
        self.assertEqual(chunk.record_kind, 0x1234)
        self.assertEqual(chunk.current_index, 2)
        self.assertEqual(chunk.total_index, 5)
        self.assertEqual(chunk.slots[0].channel_id, 0)
        self.assertEqual(chunk.slots[7].scaled_value, 107)

    def test_frame_parser_rejects_bad_checksum(self) -> None:
        with self.assertRaises(ValueError):
            EmuFrame.from_hex("a0050600ac")


if __name__ == "__main__":
    unittest.main()

