# pyright: reportMissingImports=false

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.protocol import EmuFrame  # noqa: E402
from emu_client.realtime import (  # noqa: E402
    ENGINE_SPEED_CHANNEL_ID,
    LIVE_RECORD_BYTES,
    build_live_monitor_catalog,
    build_live_monitor_sample,
    is_live_runtime_frame,
    parse_live_runtime_sample,
)


class RealtimeTests(unittest.TestCase):
    def test_parse_live_runtime_sample_extracts_engine_speed(self) -> None:
        payload = bytes.fromhex(
            "6ad26ad2"
            "037d0000000000d7001200d80021001800160010"
            + "0000" * 96
        )
        frame = EmuFrame(0xA2, 0x08, 0x00, payload[: 4 + LIVE_RECORD_BYTES])

        self.assertTrue(is_live_runtime_frame(frame))
        sample = parse_live_runtime_sample(frame)
        self.assertEqual(sample.sequence_word0, 0x6AD2)
        self.assertEqual(sample.sequence_word1, 0x6AD2)
        self.assertEqual(sample.engine_speed_channel_id, ENGINE_SPEED_CHANNEL_ID)
        self.assertEqual(sample.engine_speed_rpm, 893)
        self.assertEqual(sample.channel_values[3], 215)
        self.assertEqual(len(sample.channel_values), 106)

    def test_build_live_monitor_sample_uses_engine_speed_channel(self) -> None:
        payload = bytes.fromhex(
            "27512751"
            "037b0000000000e2001200e20022001900160010"
            + "0000" * 96
        )
        frame = EmuFrame(0xA2, 0x08, 0x00, payload[: 4 + LIVE_RECORD_BYTES])

        snapshot = build_live_monitor_sample(frame)

        self.assertEqual(snapshot["rpm"], 891)
        self.assertEqual(snapshot["channel_id"], 1101)
        self.assertEqual(snapshot["label"], "Engine Speed")
        self.assertEqual(snapshot["mapping_status"], "provisional-lg2-aligned")
        self.assertEqual(snapshot["live_channel_count"], 106)
        self.assertEqual(len(snapshot["channel_values"]), 106)

    def test_build_live_monitor_catalog_reports_live_and_documented_counts(self) -> None:
        catalog = build_live_monitor_catalog()

        self.assertEqual(catalog["engine_speed_channel_id"], ENGINE_SPEED_CHANNEL_ID)
        self.assertEqual(catalog["live_channel_count"], 106)
        self.assertEqual(catalog["documented_constant_count"], 121)
        self.assertEqual(catalog["documented_non_live_count"], 15)
        self.assertEqual(catalog["live_channels"][40]["channel_id"], 1141)
        self.assertIn(1219, {entry["channel_id"] for entry in catalog["documented_non_live_constants"]})

    def test_short_log_frame_is_not_live_runtime_frame(self) -> None:
        short_payload = bytes.fromhex("1234000000020005") + bytes(range(8)) + bytes(range(0x10, 0x18)) + b"\x00\x64" * 8
        frame = EmuFrame(0xA2, 0x08, 0x00, short_payload)

        self.assertFalse(is_live_runtime_frame(frame))
        with self.assertRaisesRegex(ValueError, "long-form live runtime"):
            parse_live_runtime_sample(frame)