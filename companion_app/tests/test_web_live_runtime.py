# pyright: reportMissingImports=false

from __future__ import annotations

import json
import threading
import unittest
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ui_observer import FakeUiBackend, UiRect, UiWindow  # noqa: E402
from emu_companion.web import create_legacy_ui_runtime, create_monitor_runtime  # noqa: E402


class WebLiveRuntimeTests(unittest.TestCase):
    def test_monitor_runtime_reads_rebuild_client_http_state(self) -> None:
        server = _MonitorFixtureServer(
            state_payload={
                "status": {
                    "phase": "streaming",
                    "connected": True,
                    "selector": 1,
                    "message": "extended poll active",
                    "error": None,
                    "timestamp": 1710000100.0,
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
                            "note": "runtime anchor",
                        }
                    ],
                    "documented_non_live_constants": [],
                },
                "last_sample": {
                    "rpm": 3250,
                    "channel_id": 1101,
                    "label": "Engine Speed",
                    "unit": "rpm",
                    "record_prefix": [1, 2],
                    "live_channel_count": 1,
                    "channel_values": [3250],
                    "timestamp": 1710000101.0,
                    "sample_count": 9,
                },
                "sample_count": 9,
            },
            import_payload={
                "job": {
                    "running": False,
                    "phase": "completed",
                    "message": "import completed",
                    "error": None,
                    "started_at": 1710000102.0,
                    "finished_at": 1710000104.0,
                    "result_id": "import_001",
                    "pages_expected": 128,
                },
                "last_result_meta": {"status": "ok"},
            },
        )
        self.addCleanup(server.close)

        runtime = create_monitor_runtime(monitor_base_url=server.base_url, poll_interval_s=0)
        self.addCleanup(runtime.close)

        shell = runtime.snapshot_payload()
        bootstrap = runtime.bootstrap_payload()

        self.assertEqual(bootstrap["meta"]["mode"], "monitor")
        self.assertEqual(shell["software_context"]["box_connection"], "connected")
        self.assertEqual(shell["software_context"]["session_phase"], "streaming")
        self.assertEqual(shell["software_context"]["sample_count"], 9)
        self.assertEqual(shell["software_context"]["import_phase"], "completed")
        self.assertEqual(shell["software_context"]["import_message"], "import completed")
        self.assertTrue(shell["telemetry"])

        server.set_payloads(
            state_payload={
                "status": {
                    "phase": "streaming",
                    "connected": True,
                    "selector": 1,
                    "message": "extended poll active",
                    "error": None,
                    "timestamp": 1710000200.0,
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
                            "note": "runtime anchor",
                        }
                    ],
                    "documented_non_live_constants": [],
                },
                "last_sample": {
                    "rpm": 3410,
                    "channel_id": 1101,
                    "label": "Engine Speed",
                    "unit": "rpm",
                    "record_prefix": [1, 2],
                    "live_channel_count": 1,
                    "channel_values": [3410],
                    "timestamp": 1710000201.0,
                    "sample_count": 10,
                },
                "sample_count": 10,
            },
            import_payload={
                "job": {
                    "running": True,
                    "phase": "queued",
                    "message": "import queued",
                    "error": None,
                    "started_at": 1710000202.0,
                    "finished_at": None,
                    "result_id": None,
                    "pages_expected": 128,
                },
                "last_result_meta": {"status": "ok"},
            },
        )

        refreshed = runtime.snapshot_payload()
        self.assertEqual(refreshed["software_context"]["sample_count"], 10)
        self.assertEqual(refreshed["software_context"]["import_phase"], "queued")
        self.assertEqual(refreshed["telemetry"][0]["display_value"], 3410.0)

    def test_legacy_ui_runtime_observes_native_ui_contract(self) -> None:
        backend = FakeUiBackend(
            windows=(
                UiWindow(
                    hwnd=100,
                    pid=42,
                    process_name="eManagerII.exe",
                    class_name="CMap1View",
                    title="Airflow Adjustment Map",
                    rect=UiRect(10, 10, 810, 610),
                    children=(
                        UiWindow(
                            hwnd=101,
                            pid=42,
                            process_name="eManagerII.exe",
                            class_name="SysTreeView32",
                            title="Map Tree",
                            rect=UiRect(10, 10, 210, 600),
                        ),
                    ),
                ),
            )
        )
        runtime = create_legacy_ui_runtime(target_pid=42, process_name="eManagerII.exe", poll_interval_s=0, ui_backend=backend)
        self.addCleanup(runtime.close)

        shell = runtime.snapshot_payload()
        bootstrap = runtime.bootstrap_payload()

        self.assertEqual(bootstrap["meta"]["mode"], "legacy-ui")
        self.assertEqual(shell["software_context"]["original_software_connection"], "connected")
        self.assertEqual(shell["software_context"]["active_page_key"], "map:airflow")
        self.assertEqual(shell["software_context"]["selected_panel"], "Map Tree")
        self.assertTrue(shell["software_context"]["navigation_primitives"])


class _MonitorFixtureServer:
    def __init__(self, *, state_payload: dict[str, object], import_payload: dict[str, object]) -> None:
        self._lock = threading.Lock()
        self._state_payload = state_payload
        self._import_payload = import_payload
        handler_class = type(
            "_BoundMonitorFixtureHandler",
            (_MonitorFixtureHandler,),
            {"owner": self},
        )
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler_class)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def base_url(self) -> str:
        host, port = self._server.server_address
        return f"http://{host}:{port}"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=2.0)

    def set_payloads(
        self,
        *,
        state_payload: dict[str, object] | None = None,
        import_payload: dict[str, object] | None = None,
    ) -> None:
        with self._lock:
            if state_payload is not None:
                self._state_payload = state_payload
            if import_payload is not None:
                self._import_payload = import_payload

    def snapshot(self, path: str) -> dict[str, object]:
        with self._lock:
            if path == "/state":
                return json.loads(json.dumps(self._state_payload))
            if path == "/import/state":
                return json.loads(json.dumps(self._import_payload))
        raise KeyError(path)


class _MonitorFixtureHandler(BaseHTTPRequestHandler):
    owner: _MonitorFixtureServer

    def do_GET(self) -> None:
        try:
            payload = self.owner.snapshot(self.path)
        except KeyError:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format: str, *args: object) -> None:
        _ = format, args