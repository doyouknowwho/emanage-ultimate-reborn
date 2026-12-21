# pyright: reportMissingImports=false

from __future__ import annotations

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.protocol import EmuFrame, build_poll_frame  # noqa: E402
from emu_client.web_monitor import ImportHub, ImportManager, LiveMonitorWorker, MonitorHub  # noqa: E402


class WebMonitorTests(unittest.TestCase):
    def test_publish_if_runtime_frame_updates_hub_state(self) -> None:
        hub = MonitorHub()
        worker = LiveMonitorWorker(hub=hub, selector=1, timeout_ms=1000)
        payload = bytes.fromhex(
            "6ad26ad2"
            "037d0000000000d7001200d80021001800160010"
            + "0000" * 96
        )
        frame = EmuFrame(0xA2, 0x08, 0x00, payload[: 4 + 106 * 2])

        worker._publish_if_runtime_frame(frame)

        state = hub.snapshot()
        self.assertEqual(state["sample_count"], 1)
        self.assertIsNotNone(state["last_sample"])
        self.assertEqual(state["last_sample"]["rpm"], 893)
        self.assertEqual(state["last_sample"]["channel_id"], 1101)
        self.assertEqual(len(state["last_sample"]["channel_values"]), 106)
        self.assertEqual(state["catalog"]["live_channel_count"], 106)
        self.assertEqual(state["catalog"]["documented_non_live_count"], 15)

    def test_send_keepalive_poll_writes_extended_poll_frame(self) -> None:
        hub = MonitorHub()
        worker = LiveMonitorWorker(hub=hub, selector=1, timeout_ms=1000)

        class FakeTransport:
            def __init__(self) -> None:
                self.writes: list[bytes] = []

            def write(self, data: bytes) -> None:
                self.writes.append(bytes(data))

        transport = FakeTransport()

        next_deadline = worker._send_keepalive_poll(transport, 10.0)

        self.assertEqual(transport.writes, [build_poll_frame(True, selector=1).to_bytes()])
        self.assertGreater(next_deadline, 10.0)

    def test_import_hub_rejects_second_job_while_running(self) -> None:
        hub = ImportHub()

        self.assertTrue(hub.begin_job())
        self.assertFalse(hub.begin_job())

    def test_import_manager_runs_read_only_import_and_starts_live_again(self) -> None:
        hub = ImportHub()

        class FakeLiveService:
            def __init__(self) -> None:
                self.calls: list[str] = []

            def pause_for_import(self) -> None:
                self.calls.append("pause")

            def start(self) -> None:
                self.calls.append("start")

        def fake_payload_builder(
            transport: object,
            *,
            timeout_ms: int,
            output: str,
            reference_em2: str | None,
            image_size: int | None,
        ) -> tuple[int, dict[str, object]]:
            _ = transport, timeout_ms, reference_em2
            Path(output).write_bytes(b"EMU2")
            return (
                0,
                {
                    "status": "ok",
                    "phase": "done",
                    "device": {"product": "e-Manage2 USB Device"},
                    "connect": {"handshake": {"model_code": "0233", "version_word": 0x27EE}},
                    "pages_read_count": 1,
                    "writes_attempted": 2,
                    "map_reads": [
                        {
                            "page": 0x00,
                            "subpage": 0x00,
                            "data_hex": "000102030405060708090a0b0c0d0e0f10111213",
                            "data_length": 20,
                        }
                    ],
                    "em2_projection": {
                        "applied": 1,
                        "errors": [],
                        "output": output,
                        "image_size": image_size,
                    },
                },
            )

        live_service = FakeLiveService()
        manager = ImportManager(
            hub=hub,
            live_service=live_service,
            timeout_ms=1000,
            transport_factory=lambda: object(),
            payload_builder=fake_payload_builder,
        )

        self.assertTrue(manager.start_import())

        deadline = time.time() + 2.0
        while hub.snapshot()["job"]["running"] and time.time() < deadline:
            time.sleep(0.01)

        state = hub.snapshot()
        self.assertEqual(live_service.calls, ["pause", "start"])
        self.assertEqual(state["job"]["phase"], "completed")
        self.assertEqual(state["last_result_meta"]["summary"]["pages_read"], 1)
        self.assertEqual(state["last_result_meta"]["summary"]["projection_applied"], 1)
        self.assertEqual(state["last_result_meta"]["device"]["product"], "e-Manage2 USB Device")
        result_json = hub.result_json_bytes()
        self.assertIsNotNone(result_json)
        result_payload = json.loads(result_json.decode("utf-8"))
        self.assertEqual(result_payload["status"], "ok")
        self.assertEqual(result_payload["summary"]["pages_read"], 1)
        self.assertEqual(result_payload["summary"]["live_resume_requested"], True)
        self.assertEqual(result_payload["blocks"][0]["page_hex"], "0x00")
        self.assertEqual(hub.result_em2_bytes(), b"EMU2")