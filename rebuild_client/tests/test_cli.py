# pyright: reportMissingImports=false

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import emu_client.cli as cli_module  # noqa: E402
from emu_client.cli import (  # noqa: E402
    _build_download_map_payload,
    _build_live_monitor_payload,
    _build_log_session_payload,
    _build_map_read_once_payload,
    _build_map_read_session_payload,
    _build_session_probe_payload,
    _build_transport_probe_payload,
    build_parser,
)
from emu_client.protocol import EmuFrame, build_log_read_frame, build_poll_frame  # noqa: E402
from emu_client.transport import MockTransport, UsbDeviceInfo, UsbEndpointInfo  # noqa: E402


class FakeProbeTransport:
    def __init__(self, frame_results: list[EmuFrame | Exception] | None = None, open_error: Exception | None = None) -> None:
        self._frame_results = list(frame_results or [])
        self._open_error = open_error
        self.open_calls = 0
        self.close_calls = 0

    def open(self) -> None:
        self.open_calls += 1
        if self._open_error is not None:
            raise self._open_error

    def close(self) -> None:
        self.close_calls += 1

    def describe(self) -> UsbDeviceInfo:
        return UsbDeviceInfo(
            vendor_id=0x0D89,
            product_id=0x0301,
            bus=1,
            address=3,
            manufacturer="GReddy",
            product="e-Manage2 USB Device",
            serial_number=None,
            configuration_value=1,
            interface_number=0,
            interface_class=0xFF,
            interface_subclass=0,
            interface_protocol=0,
            endpoints=[
                UsbEndpointInfo(address=0x01, direction="out", transfer_type="bulk", max_packet_size=64, interval=0),
                UsbEndpointInfo(address=0x81, direction="in", transfer_type="bulk", max_packet_size=64, interval=0),
            ],
        )

    def read_frame(self, timeout_ms: int | None = None) -> EmuFrame:
        _ = timeout_ms
        result = self._frame_results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class FakeInstrumentedSessionTransport:
    def __init__(
        self,
        responses: list[EmuFrame],
        interleaved_frames: list[EmuFrame] | None = None,
        drain_frames: list[EmuFrame | Exception] | None = None,
    ) -> None:
        self._responses = list(responses)
        self._interleaved_frames = list(interleaved_frames or [])
        self._drain_frames = list(drain_frames or [])
        self._writes: list[bytes] = []
        self.open_calls = 0
        self.close_calls = 0

    def open(self) -> None:
        self.open_calls += 1

    def close(self) -> None:
        self.close_calls += 1

    def describe(self) -> UsbDeviceInfo:
        return UsbDeviceInfo(
            vendor_id=0x0D89,
            product_id=0x0301,
            bus=1,
            address=3,
            manufacturer="GReddy",
            product="e-Manage2 USB Device",
            serial_number=None,
            configuration_value=1,
            interface_number=0,
            interface_class=0xFF,
            interface_subclass=0,
            interface_protocol=0,
            endpoints=[
                UsbEndpointInfo(address=0x01, direction="out", transfer_type="bulk", max_packet_size=64, interval=0),
                UsbEndpointInfo(address=0x81, direction="in", transfer_type="bulk", max_packet_size=64, interval=0),
            ],
        )

    def exchange(self, frame: EmuFrame, timeout_ms: int | None = None) -> EmuFrame:
        _ = timeout_ms
        self._writes.append(frame.to_bytes())
        return self._responses.pop(0)

    def read_frame(self, timeout_ms: int | None = None) -> EmuFrame:
        _ = timeout_ms
        if not self._drain_frames:
            raise TimeoutError("timed out")
        result = self._drain_frames.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    @property
    def write_count(self) -> int:
        return len(self._writes)

    @property
    def last_write(self) -> bytes | None:
        if not self._writes:
            return None
        return self._writes[-1]

    @property
    def interleaved_frames(self) -> tuple[EmuFrame, ...]:
        return tuple(self._interleaved_frames)

    @property
    def interleaved_cmd08_frames(self) -> tuple[EmuFrame, ...]:
        return tuple(frame for frame in self._interleaved_frames if frame.cmd0 == 0x08)


class CliTests(unittest.TestCase):
    def test_parser_accepts_live_monitor_command(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["live-monitor", "--selector", "1", "--max-frames", "8", "--idle-timeouts", "2"])
        self.assertEqual(args.command, "live-monitor")
        self.assertEqual(args.selector, 1)
        self.assertEqual(args.max_frames, 8)
        self.assertEqual(args.idle_timeouts, 2)

    def test_parser_accepts_log_session_command(self) -> None:
        parser = build_parser()
        args = parser.parse_args(
            [
                "log-session",
                "--request-kind",
                "0x01",
                "--start-index",
                "0x0000",
                "--end-index",
                "0x0004",
                "--max-reads",
                "4",
            ]
        )
        self.assertEqual(args.command, "log-session")
        self.assertEqual(args.request_kind, 0x01)
        self.assertEqual(args.start_index, 0x0000)
        self.assertEqual(args.end_index, 0x0004)
        self.assertEqual(args.max_reads, 4)

    def test_probe_payload_treats_timeout_as_nonfatal(self) -> None:
        transport = FakeProbeTransport(
            [
                TimeoutError("timed out"),
                TimeoutError("timed out"),
            ]
        )

        exit_code, payload = _build_transport_probe_payload(
            transport,
            timeout_ms=250,
            max_frames=8,
            idle_timeouts=2,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "rx-timeout")
        self.assertEqual(payload["idle_timeouts_observed"], 2)
        self.assertEqual(payload["frames"], [])
        self.assertEqual(payload["writes_attempted"], 0)
        self.assertTrue(payload["closed"])
        self.assertEqual(transport.open_calls, 1)
        self.assertEqual(transport.close_calls, 1)

    def test_probe_payload_collects_decoded_frames(self) -> None:
        transport = FakeProbeTransport(
            [
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame.from_hex("a10506802c"),
                TimeoutError("timed out"),
            ]
        )

        exit_code, payload = _build_transport_probe_payload(
            transport,
            timeout_ms=250,
            max_frames=8,
            idle_timeouts=1,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "rx-frames")
        self.assertEqual(len(payload["frames"]), 2)
        self.assertEqual(payload["frames"][0]["handshake_reply"].model_code, "0233")
        self.assertEqual(payload["frames"][1]["poll_reply"].status, 0x80)

    def test_probe_payload_reports_open_error(self) -> None:
        transport = FakeProbeTransport(open_error=RuntimeError("device not found"))

        exit_code, payload = _build_transport_probe_payload(
            transport,
            timeout_ms=250,
            max_frames=8,
            idle_timeouts=2,
        )

        self.assertEqual(exit_code, 1)
        self.assertEqual(payload["status"], "open-error")
        self.assertFalse(payload["closed"])

    def test_parser_accepts_probe_stream_arguments(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["probe", "--max-frames", "8", "--idle-timeouts", "3"])
        self.assertEqual(args.command, "probe")
        self.assertEqual(args.max_frames, 8)
        self.assertEqual(args.idle_timeouts, 3)

    def test_parser_accepts_probe_session_command(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["probe-session", "--extended", "--selector", "0"])
        self.assertEqual(args.command, "probe-session")
        self.assertTrue(args.extended)
        self.assertEqual(args.selector, 0)

    def test_parser_accepts_probe_session_drain_arguments(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["probe-session", "--no-poll", "--drain-frames", "8", "--idle-timeouts", "2"])
        self.assertEqual(args.command, "probe-session")
        self.assertTrue(args.no_poll)
        self.assertEqual(args.drain_frames, 8)
        self.assertEqual(args.idle_timeouts, 2)

    def test_session_probe_payload_reports_successful_connect_and_short_poll(self) -> None:
        transport = MockTransport(
            [
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame.from_hex("a10506802c"),
            ]
        )

        exit_code, payload = _build_session_probe_payload(
            transport,
            timeout_ms=1000,
            extended=False,
            selector=0,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["phase"], "done")
        self.assertEqual(payload["writes_attempted"], 2)
        self.assertEqual(payload["last_outbound_hex"], "a0050600ab")
        self.assertEqual(payload["connect"]["handshake"].model_code, "0233")
        self.assertEqual(payload["poll"]["poll_reply"].status, 0x80)

    def test_session_probe_payload_reports_poll_timeout_after_two_writes(self) -> None:
        transport = MockTransport([EmuFrame.from_hex("a11101003032333327ee00000000000090")])

        exit_code, payload = _build_session_probe_payload(
            transport,
            timeout_ms=1000,
            extended=False,
            selector=0,
        )

        self.assertEqual(exit_code, 1)
        self.assertEqual(payload["status"], "session-error")
        self.assertEqual(payload["phase"], "poll")
        self.assertEqual(payload["writes_attempted"], 2)
        self.assertEqual(payload["last_outbound_hex"], "a0050600ab")
        self.assertTrue(payload["closed"])

    def test_session_probe_payload_can_drain_passive_frames_after_connect(self) -> None:
        log_payload = (
            bytes.fromhex("1234000000020005")
            + bytes(range(8))
            + bytes(range(0x10, 0x18))
            + b"".join((100 + index).to_bytes(2, "big") for index in range(8))
        )
        transport = MockTransport(
            [
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame(0xA2, 0x08, 0x00, log_payload),
            ]
        )

        exit_code, payload = _build_session_probe_payload(
            transport,
            timeout_ms=1000,
            extended=False,
            selector=0,
            poll=False,
            drain_frames=1,
            idle_timeouts=1,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["phase"], "done")
        self.assertEqual(payload["writes_attempted"], 1)
        self.assertEqual(payload["last_outbound_hex"], "a01101004130323332a13200000000008d")
        self.assertEqual(len(payload["drain"]), 1)
        self.assertEqual(payload["drain"][0]["log_chunk"].record_kind, 0x1234)
        self.assertTrue(payload["closed"])

    def test_session_probe_payload_reports_interleaved_cmd08_frames(self) -> None:
        log_payload = (
            bytes.fromhex("1234000000020005")
            + bytes(range(8))
            + bytes(range(0x10, 0x18))
            + b"".join((100 + index).to_bytes(2, "big") for index in range(8))
        )
        transport = FakeInstrumentedSessionTransport(
            responses=[
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame.from_hex("a10506802c"),
            ],
            interleaved_frames=[EmuFrame(0xA2, 0x08, 0x00, log_payload)],
        )

        exit_code, payload = _build_session_probe_payload(
            transport,
            timeout_ms=1000,
            extended=False,
            selector=0,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["interleaved_frame_count"], 1)
        self.assertEqual(payload["interleaved_cmd08_count"], 1)
        self.assertEqual(payload["interleaved_non_cmd08_count"], 0)
        self.assertEqual(len(payload["interleaved_cmd08_frames"]), 1)
        self.assertEqual(payload["interleaved_cmd08_frames"][0]["log_chunk"].record_kind, 0x1234)

    def test_live_monitor_payload_collects_interleaved_and_drained_log_frames(self) -> None:
        interleaved_log_payload = (
            bytes.fromhex("1234000000020005")
            + bytes(range(8))
            + bytes(range(0x10, 0x18))
            + b"".join((100 + index).to_bytes(2, "big") for index in range(8))
        )
        drained_log_payload_1 = (
            bytes.fromhex("1235000000030005")
            + bytes(range(8, 16))
            + bytes(range(0x20, 0x28))
            + b"".join((200 + index).to_bytes(2, "big") for index in range(8))
        )
        drained_log_payload_2 = (
            bytes.fromhex("1236000000040005")
            + bytes(range(16, 24))
            + bytes(range(0x30, 0x38))
            + b"".join((300 + index).to_bytes(2, "big") for index in range(8))
        )
        transport = FakeInstrumentedSessionTransport(
            responses=[
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame.from_hex("a10506802c"),
            ],
            interleaved_frames=[EmuFrame(0xA2, 0x08, 0x00, interleaved_log_payload)],
            drain_frames=[
                EmuFrame(0xA2, 0x08, 0x00, drained_log_payload_1),
                EmuFrame(0xA2, 0x08, 0x00, drained_log_payload_2),
            ],
        )

        exit_code, payload = _build_live_monitor_payload(
            transport,
            timeout_ms=1000,
            selector=1,
            max_frames=2,
            idle_timeouts=1,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["phase"], "done")
        self.assertEqual(payload["interleaved_cmd08_count"], 1)
        self.assertEqual(payload["drain_frame_count"], 2)
        self.assertEqual(payload["drain_log_frame_count"], 2)
        self.assertEqual(payload["log_frame_count"], 3)
        self.assertEqual(payload["log_frame_summary"]["record_kind_first"], 0x1234)
        self.assertEqual(payload["log_frame_summary"]["record_kind_last"], 0x1236)
        self.assertEqual(payload["log_frame_summary"]["current_index_first"], 0x0002)
        self.assertEqual(payload["log_frame_summary"]["current_index_last"], 0x0004)
        self.assertEqual(payload["log_frame_summary"]["current_index_min"], 0x0002)
        self.assertEqual(payload["log_frame_summary"]["current_index_max"], 0x0004)
        self.assertEqual(payload["log_frame_summary"]["active_slot_indices"], list(range(8)))
        self.assertEqual(payload["writes_attempted"], 2)
        self.assertEqual(payload["last_outbound_hex"], build_poll_frame(extended=True, selector=1).to_bytes().hex())
        self.assertTrue(payload["closed"])

    def test_parser_accepts_map_read_session_max_reads(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["map-read-session", "--max-reads", "1"])
        self.assertEqual(args.command, "map-read-session")
        self.assertEqual(args.max_reads, 1)

    def test_map_read_session_payload_stops_after_first_read_when_bounded(self) -> None:
        transport = MockTransport(
            [
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame.from_hex("a10806801e030454"),
                EmuFrame.from_hex("a10a04001e03010203d6"),
            ]
        )

        exit_code, payload = _build_map_read_session_payload(
            transport,
            timeout_ms=1000,
            max_polls=4,
            max_reads=1,
            output=None,
            reference_em2=None,
            image_size=None,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["phase"], "done")
        self.assertEqual(payload["polls_done"], 1)
        self.assertEqual(payload["pages_read_count"], 1)
        self.assertEqual(len(payload["map_reads"]), 1)
        self.assertEqual(payload["writes_attempted"], 3)
        self.assertEqual(
            [frame.hex() for frame in transport.written_frames],
            [
                "a01101004130323332a13200000000008d",
                "a0050600ab",
                "a00704001e03cc",
            ],
        )
        self.assertTrue(payload["closed"])

    def test_parser_accepts_map_read_once_hex_arguments(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["map-read-once", "--page", "0x1e", "--subpage", "0x03"])
        self.assertEqual(args.command, "map-read-once")
        self.assertEqual(args.page, 0x1E)
        self.assertEqual(args.subpage, 0x03)

    def test_map_read_once_payload_reports_reply(self) -> None:
        transport = MockTransport(
            [
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame.from_hex("a10a04001e03010203d6"),
            ]
        )

        exit_code, payload = _build_map_read_once_payload(
            transport,
            timeout_ms=1000,
            page=0x1E,
            subpage=0x03,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["phase"], "done")
        self.assertEqual(payload["writes_attempted"], 2)
        self.assertEqual(payload["last_outbound_hex"], "a00704001e03cc")
        self.assertEqual(payload["map_read"]["map_read_reply"].page, 0x1E)
        self.assertEqual(payload["map_read"]["map_read_reply"].subpage, 0x03)
        self.assertEqual(payload["data_hex"], "010203")
        self.assertTrue(payload["closed"])

    def test_parser_accepts_download_map_command(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["download-map", "--timeout-ms", "1500"])
        self.assertEqual(args.command, "download-map")
        self.assertEqual(args.timeout_ms, 1500)

    def test_download_map_payload_reads_known_download_sequence(self) -> None:
        original_pairs = cli_module._DOWNLOAD_PAGE_SUBPAGES
        cli_module._DOWNLOAD_PAGE_SUBPAGES = ((0x00, range(1)), (0x01, range(2)))
        try:
            transport = MockTransport(
                [
                    EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                    EmuFrame(0xA1, 0x04, 0x00, bytes([0x00, 0x00, 0xAA])),
                    EmuFrame(0xA1, 0x04, 0x00, bytes([0x01, 0x00, 0xBB])),
                    EmuFrame(0xA1, 0x04, 0x00, bytes([0x01, 0x01, 0xCC])),
                ]
            )

            exit_code, payload = _build_download_map_payload(
                transport,
                timeout_ms=1000,
                output=None,
                reference_em2=None,
                image_size=None,
            )
        finally:
            cli_module._DOWNLOAD_PAGE_SUBPAGES = original_pairs

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["phase"], "done")
        self.assertEqual(payload["pages_read_count"], 3)
        self.assertEqual(len(payload["map_reads"]), 3)
        self.assertEqual(payload["writes_attempted"], 4)
        self.assertEqual(
            [frame.hex() for frame in transport.written_frames],
            [
                "a01101004130323332a13200000000008d",
                "a00704000000ab",
                "a00704000100ac",
                "a00704000101ad",
            ],
        )
        self.assertTrue(payload["closed"])

    def test_log_session_payload_follows_returned_current_index_then_falls_back(self) -> None:
        first_log_payload = (
            bytes.fromhex("1234000000020005")
            + bytes(range(8))
            + bytes(range(0x10, 0x18))
            + b"".join((100 + index).to_bytes(2, "big") for index in range(8))
        )
        second_log_payload = (
            bytes.fromhex("1234000000020005")
            + bytes(range(8, 16))
            + bytes(range(0x20, 0x28))
            + b"".join((200 + index).to_bytes(2, "big") for index in range(8))
        )
        transport = MockTransport(
            [
                EmuFrame.from_hex("a11101003032333327ee00000000000090"),
                EmuFrame(0xA2, 0x08, 0x00, first_log_payload),
                EmuFrame(0xA2, 0x08, 0x00, second_log_payload),
            ]
        )

        exit_code, payload = _build_log_session_payload(
            transport,
            timeout_ms=1000,
            request_kind=0x0001,
            start_index=0x0000,
            end_index=0x0004,
            max_reads=2,
        )

        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["phase"], "done")
        self.assertEqual(payload["reads_done"], 2)
        self.assertEqual(payload["followed_current_index_count"], 1)
        self.assertEqual(payload["fallback_increment_count"], 1)
        self.assertEqual(payload["final_requested_index"], 3)
        self.assertEqual(payload["writes_attempted"], 3)
        self.assertEqual(len(payload["log_reads"]), 2)
        self.assertEqual(payload["log_reads"][0]["requested_index"], 0)
        self.assertEqual(payload["log_reads"][0]["returned_current_index"], 2)
        self.assertEqual(payload["log_reads"][0]["next_index"], 2)
        self.assertEqual(payload["log_reads"][0]["next_index_source"], "returned-current-index")
        self.assertEqual(payload["log_reads"][1]["requested_index"], 2)
        self.assertEqual(payload["log_reads"][1]["returned_current_index"], 2)
        self.assertEqual(payload["log_reads"][1]["next_index"], 3)
        self.assertEqual(payload["log_reads"][1]["next_index_source"], "fallback-increment")
        self.assertEqual(
            [frame.hex() for frame in transport.written_frames],
            [
                "a01101004130323332a13200000000008d",
                build_log_read_frame(0x0001, 0x0000).to_bytes().hex(),
                build_log_read_frame(0x0001, 0x0002).to_bytes().hex(),
            ],
        )
        self.assertTrue(payload["closed"])


if __name__ == "__main__":
    unittest.main()