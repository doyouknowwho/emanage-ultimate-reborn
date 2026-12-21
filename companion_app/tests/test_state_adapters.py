# pyright: reportMissingImports=false

from __future__ import annotations

from dataclasses import dataclass
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.sessions.context import EvidenceLevel  # noqa: E402
from emu_companion.state import (  # noqa: E402
    ConnectionStatus,
    ProtocolEventKind,
    UnifiedCompanionState,
    adapt_import_snapshot,
    adapt_monitor_snapshot,
    adapt_session_outcome,
    select_available_live_constants,
    select_box_connection,
    select_original_software_connection,
    select_runtime_value,
)


@dataclass(frozen=True)
class FakeFrame:
    type_byte: int
    cmd0: int
    cmd1: int
    payload: bytes = b""

    def to_bytes(self) -> bytes:
        return bytes([self.type_byte, len(self.payload) + 5, self.cmd0, self.cmd1]) + self.payload + b"\x00"


@dataclass(frozen=True)
class FakeHandshakeReply:
    model_code: str | None
    version_word: int | None
    raw_payload: bytes


@dataclass(frozen=True)
class FakePollReply:
    status: int
    page: int | None = None
    start_subpage: int | None = None
    end_subpage: int | None = None
    requires_diagnostic: bool = False


@dataclass(frozen=True)
class FakeMapReadReply:
    page: int
    subpage: int
    data: bytes


@dataclass(frozen=True)
class FakeSessionOutcome:
    outbound_frames: tuple[FakeFrame, ...] = ()
    handshake: FakeHandshakeReply | None = None
    poll_reply: FakePollReply | None = None
    map_read_reply: FakeMapReadReply | None = None


class StateAdaptersTests(unittest.TestCase):
    def test_monitor_snapshot_adapter_separates_transport_and_runtime(self) -> None:
        snapshot = {
            "status": {
                "phase": "streaming",
                "connected": True,
                "selector": 1,
                "message": "extended poll active",
                "error": None,
                "timestamp": 1710000000.0,
            },
            "catalog": {
                "invalid_marker": -32768,
                "live_channels": [
                    {
                        "record_index": 0,
                        "channel_id": 1101,
                        "label": "Engine Speed",
                        "label_unit": "rpm",
                        "display_unit": "rpm",
                        "scale_factor": 1.0,
                        "offset": 0.0,
                        "display_decimals": 0,
                        "mapping_status": "confirmed",
                        "scale_status": "confirmed",
                        "note": "Anchor from live stats and logger resources.",
                    },
                    {
                        "record_index": 1,
                        "channel_id": 1110,
                        "label": "Battery Voltage",
                        "label_unit": "V",
                        "display_unit": "V",
                        "scale_factor": 0.001,
                        "offset": 0.0,
                        "display_decimals": 3,
                        "mapping_status": "correlation-partial",
                        "scale_status": "correlation-partial",
                        "note": "Voltage channels share a 1/1000 display factor.",
                    },
                ],
                "documented_non_live_constants": [
                    {
                        "channel_id": 1219,
                        "label": "Injector Duty Estimate",
                        "label_unit": "%",
                        "live_record_index": None,
                        "live_status": "documented-outside-live-106-slot",
                        "note": "Documented UI constant outside live frame.",
                    }
                ],
            },
            "last_sample": {
                "rpm": 3500,
                "channel_id": 1101,
                "label": "Engine Speed",
                "unit": "rpm",
                "record_prefix": [10, 11],
                "live_channel_count": 2,
                "channel_values": [3500, 13990],
                "timestamp": 1710000001.0,
                "sample_count": 7,
            },
            "sample_count": 7,
        }

        state = adapt_monitor_snapshot(UnifiedCompanionState(), snapshot)

        self.assertEqual(select_box_connection(state), ConnectionStatus.CONNECTED)
        self.assertEqual(select_original_software_connection(state), ConnectionStatus.UNKNOWN)
        self.assertEqual(len(state.transport.recent_frames), 1)
        self.assertEqual(len(state.protocol.events), 0)
        self.assertEqual(len(select_available_live_constants(state)), 2)
        engine_speed = select_runtime_value(state, "channel:1101")
        battery_voltage = select_runtime_value(state, "channel:1110")
        self.assertIsNotNone(engine_speed)
        self.assertIsNotNone(battery_voltage)
        self.assertEqual(engine_speed.value.display_value, 3500.0)
        self.assertEqual(engine_speed.meta.evidence_level, EvidenceLevel.RELIABLE)
        self.assertEqual(battery_voltage.value.display_value, 13.99)
        self.assertEqual(battery_voltage.meta.evidence_level, EvidenceLevel.PARTIAL)

    def test_import_snapshot_stays_in_transport_operations(self) -> None:
        snapshot = {
            "job": {
                "running": True,
                "phase": "queued",
                "message": "import queued",
                "error": None,
                "started_at": 1710000002.0,
                "finished_at": None,
                "result_id": None,
                "pages_expected": 128,
            },
            "last_result_meta": None,
        }

        state = adapt_import_snapshot(UnifiedCompanionState(), snapshot)

        self.assertEqual(len(state.transport.operations), 1)
        self.assertEqual(state.transport.operations[0].value.kind, "import-current-box-snapshot")
        self.assertEqual(len(state.pending_actions.records), 0)

    def test_session_outcome_adapter_splits_raw_frames_and_protocol_events(self) -> None:
        outcome = FakeSessionOutcome(
            outbound_frames=(FakeFrame(0x01, 0x10, 0x20, b"\xaa\xbb"),),
            handshake=FakeHandshakeReply("eMUS", 0x0102, b"\x65\x4d\x55\x53"),
            poll_reply=FakePollReply(status=6, page=4, start_subpage=0, end_subpage=3, requires_diagnostic=False),
            map_read_reply=FakeMapReadReply(page=4, subpage=2, data=b"\x01\x02\x03"),
        )

        state = adapt_session_outcome(UnifiedCompanionState(), outcome, observed_at="2026-03-09T12:00:00+00:00")

        self.assertEqual(len(state.transport.recent_frames), 1)
        self.assertEqual(state.transport.recent_frames[0].value.direction.value, "tx")
        self.assertEqual(len(state.protocol.events), 3)
        self.assertEqual(state.protocol.events[0].value.kind, ProtocolEventKind.HANDSHAKE)
        self.assertEqual(state.protocol.events[1].value.kind, ProtocolEventKind.POLL)
        self.assertEqual(state.protocol.events[2].value.kind, ProtocolEventKind.MAP_READ)