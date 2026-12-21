from __future__ import annotations

import argparse
from dataclasses import asdict, is_dataclass
from enum import Enum
import json
import queue
import tempfile
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .cli import _DOWNLOAD_PAGE_SUBPAGES, _build_download_map_payload
from .client import EmuClient
from .em2 import project_map_read_reply_to_em2
from .models import MapReadReply
from .protocol import EmuFrame, build_poll_frame
from .realtime import build_live_monitor_catalog, build_live_monitor_sample, is_live_runtime_frame
from .transport import PyUsbTransport


_LIVE_MONITOR_READ_TIMEOUT_MS = 50
_LIVE_MONITOR_KEEPALIVE_PERIOD_S = 0.10
_IMPORT_IMAGE_SIZE = 0x337C
_IMPORT_EXPECTED_BLOCK_COUNT = sum(len(subpages) for _, subpages in _DOWNLOAD_PAGE_SUBPAGES)


def _error_is_timeout(error: Exception) -> bool:
    errno = getattr(error, "errno", None)
    if errno in {60, 110}:
        return True
    message = str(error).lower()
    return "timed out" in message or "timeout" in message


def _json_default(value: object) -> object:
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, EmuFrame):
        return {
            "hex": value.to_bytes().hex(),
            "type_byte": value.type_byte,
            "cmd0": value.cmd0,
            "cmd1": value.cmd1,
            "payload_hex": value.payload.hex(),
        }
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return asdict(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def _json_clone(value: object) -> dict[str, object]:
    return json.loads(json.dumps(value, default=_json_default))


def _build_import_blocks(payload: dict[str, object]) -> list[dict[str, object]]:
    blocks: list[dict[str, object]] = []
    for entry in payload.get("map_reads", []):
        page = int(entry.get("page", 0))
        subpage = int(entry.get("subpage", 0))
        block = {
            "page": page,
            "subpage": subpage,
            "page_hex": f"0x{page:02X}",
            "subpage_hex": f"0x{subpage:02X}",
            "data_length": entry.get("data_length", 0),
            "data_hex": entry.get("data_hex"),
            "error": entry.get("error"),
            "status": "error" if entry.get("error") else "ok",
        }
        blocks.append(block)
    return blocks


def _build_import_projections(blocks: list[dict[str, object]]) -> list[dict[str, object]]:
    projections: list[dict[str, object]] = []
    for block in blocks:
        projection = {
            "page": block["page"],
            "subpage": block["subpage"],
            "page_hex": block["page_hex"],
            "subpage_hex": block["subpage_hex"],
        }
        if block.get("error") or not block.get("data_hex"):
            projection["error"] = block.get("error") or "no_data"
            projections.append(projection)
            continue
        try:
            reply = MapReadReply(
                page=int(block["page"]),
                subpage=int(block["subpage"]),
                data=bytes.fromhex(str(block["data_hex"])),
            )
            result = project_map_read_reply_to_em2(reply)
            projection.update(
                {
                    "serializer": result.serializer,
                    "region": result.region,
                    "expected_payload_length": result.expected_payload_length,
                    "trimmed_zero_tail_bytes": result.trimmed_zero_tail_bytes,
                }
            )
        except Exception as exc:
            projection["error"] = str(exc)
        projections.append(projection)
    return projections


def _build_import_result(
    payload: dict[str, object],
    *,
    result_id: str,
    duration_ms: int,
    em2_available: bool,
    live_resume_requested: bool,
) -> dict[str, object]:
    blocks = _build_import_blocks(payload)
    projections = _build_import_projections(blocks)
    projection_summary = payload.get("em2_projection") or {}
    summary = {
        "pages_expected": _IMPORT_EXPECTED_BLOCK_COUNT,
        "pages_read": int(payload.get("pages_read_count", 0)),
        "pages_failed": sum(1 for block in blocks if block["status"] == "error"),
        "writes_attempted": payload.get("writes_attempted", 0),
        "projection_applied": projection_summary.get("applied", 0),
        "projection_errors": len(projection_summary.get("errors", [])),
        "duration_ms": duration_ms,
        "image_size": projection_summary.get("image_size"),
        "live_resume_requested": live_resume_requested,
    }
    artifacts = {
        "result_json_url": f"/import/result?result_id={result_id}",
        "projected_em2_url": f"/import/result.em2?result_id={result_id}" if em2_available else None,
    }
    connect = payload.get("connect") or {}
    return {
        "result_id": result_id,
        "status": payload.get("status", "error"),
        "mode": "read-only-import",
        "error": payload.get("error") or payload.get("em2_projection_error"),
        "phase": payload.get("phase"),
        "device": payload.get("device"),
        "handshake": connect.get("handshake"),
        "summary": summary,
        "blocks": blocks,
        "projections": projections,
        "artifacts": artifacts,
    }


class ImportHub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._result_json: bytes | None = None
        self._result_em2: bytes | None = None
        self._state: dict[str, object] = {
            "job": {
                "running": False,
                "phase": "idle",
                "message": "ready to import current maps and parameters",
                "error": None,
                "started_at": None,
                "finished_at": None,
                "result_id": None,
                "pages_expected": _IMPORT_EXPECTED_BLOCK_COUNT,
            },
            "last_result_meta": None,
        }

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return _json_clone(self._state)

    def begin_job(self) -> bool:
        with self._lock:
            job = self._state["job"]
            if bool(job["running"]):
                return False
            started_at = time.time()
            self._state["job"] = {
                "running": True,
                "phase": "queued",
                "message": "import queued",
                "error": None,
                "started_at": started_at,
                "finished_at": None,
                "result_id": None,
                "pages_expected": _IMPORT_EXPECTED_BLOCK_COUNT,
            }
            return True

    def update_job(self, *, phase: str, message: str, error: str | None = None) -> None:
        with self._lock:
            job = dict(self._state["job"])
            job.update({
                "phase": phase,
                "message": message,
                "error": error,
            })
            self._state["job"] = job

    def finish_job(self, *, result: dict[str, object], result_json: bytes, result_em2: bytes | None) -> None:
        with self._lock:
            finished_at = time.time()
            self._result_json = bytes(result_json)
            self._result_em2 = None if result_em2 is None else bytes(result_em2)
            summary = result["summary"]
            self._state["job"] = {
                "running": False,
                "phase": "completed" if result.get("status") == "ok" else "error",
                "message": "import completed" if result.get("status") == "ok" else "import completed with errors",
                "error": result.get("error"),
                "started_at": self._state["job"].get("started_at"),
                "finished_at": finished_at,
                "result_id": result["result_id"],
                "pages_expected": summary["pages_expected"],
            }
            self._state["last_result_meta"] = {
                "result_id": result["result_id"],
                "status": result.get("status"),
                "error": result.get("error"),
                "device": result.get("device"),
                "handshake": result.get("handshake"),
                "summary": summary,
                "artifacts": result.get("artifacts"),
            }

    def fail_job(self, *, error: str) -> None:
        with self._lock:
            finished_at = time.time()
            self._state["job"] = {
                "running": False,
                "phase": "error",
                "message": "import failed",
                "error": error,
                "started_at": self._state["job"].get("started_at"),
                "finished_at": finished_at,
                "result_id": None,
                "pages_expected": self._state["job"].get("pages_expected", _IMPORT_EXPECTED_BLOCK_COUNT),
            }

    def result_json_bytes(self) -> bytes | None:
        with self._lock:
            return None if self._result_json is None else bytes(self._result_json)

    def result_em2_bytes(self) -> bytes | None:
        with self._lock:
            return None if self._result_em2 is None else bytes(self._result_em2)


class LiveMonitorService:
    def __init__(self, *, hub: MonitorHub, selector: int, timeout_ms: int, reconnect_delay_s: float = 1.0) -> None:
        self._hub = hub
        self._selector = selector
        self._timeout_ms = timeout_ms
        self._reconnect_delay_s = reconnect_delay_s
        self._lock = threading.Lock()
        self._worker: LiveMonitorWorker | None = None

    def start(self) -> None:
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                return
            worker = LiveMonitorWorker(
                hub=self._hub,
                selector=self._selector,
                timeout_ms=self._timeout_ms,
                reconnect_delay_s=self._reconnect_delay_s,
            )
            self._worker = worker
            worker.start()

    def stop(self) -> None:
        with self._lock:
            worker = self._worker
            self._worker = None
        if worker is None:
            return
        worker.stop()
        worker.join(timeout=max(2.0, self._reconnect_delay_s + 1.0))

    def pause_for_import(self) -> None:
        self.stop()
        self._hub.publish_status(
            phase="paused-for-import",
            connected=False,
            selector=self._selector,
            message="live monitor paused while importing maps and parameters",
        )

    def shutdown(self) -> None:
        self.stop()


class ImportManager:
    def __init__(
        self,
        *,
        hub: ImportHub,
        live_service: LiveMonitorService,
        timeout_ms: int,
        transport_factory: callable | None = None,
        payload_builder: callable | None = None,
    ) -> None:
        self._hub = hub
        self._live_service = live_service
        self._timeout_ms = timeout_ms
        self._transport_factory = transport_factory or (lambda: PyUsbTransport(timeout_ms=self._timeout_ms))
        self._payload_builder = payload_builder or _build_download_map_payload
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def start_import(self) -> bool:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            if not self._hub.begin_job():
                return False
            thread = threading.Thread(target=self._run_import_job, daemon=True)
            self._thread = thread
            thread.start()
            return True

    def _run_import_job(self) -> None:
        start_time = time.time()
        result_id = f"import-{int(start_time * 1000)}"
        result_json = None
        result_em2 = None
        result_payload = None

        try:
            self._hub.update_job(phase="pausing-live", message="pausing live monitor to acquire USB")
            self._live_service.pause_for_import()

            self._hub.update_job(phase="importing", message="reading current maps and parameters from the device")
            with tempfile.TemporaryDirectory(prefix="emu_html_import_") as temp_dir:
                output_path = Path(temp_dir) / "current_box_snapshot.em2"
                transport = self._transport_factory()
                exit_code, payload = self._payload_builder(
                    transport,
                    timeout_ms=self._timeout_ms,
                    output=str(output_path),
                    reference_em2=None,
                    image_size=_IMPORT_IMAGE_SIZE,
                )
                payload_json = _json_clone(payload)
                live_resume_requested = False
                self._hub.update_job(phase="resuming-live", message="restarting live monitor after import")
                self._live_service.start()
                live_resume_requested = True

                duration_ms = int((time.time() - start_time) * 1000)
                result_payload = _build_import_result(
                    payload_json,
                    result_id=result_id,
                    duration_ms=duration_ms,
                    em2_available=output_path.exists(),
                    live_resume_requested=live_resume_requested,
                )
                result_json = json.dumps(result_payload).encode("utf-8")
                result_em2 = output_path.read_bytes() if output_path.exists() else None

                if exit_code != 0 and result_payload.get("error") is None:
                    result_payload["error"] = "import returned a non-zero exit code"
                    result_json = json.dumps(result_payload).encode("utf-8")

        except Exception as exc:
            self._live_service.start()
            self._hub.fail_job(error=str(exc))
            return

        if result_payload is None or result_json is None:
            self._hub.fail_job(error="import finished without a result payload")
            return

        self._hub.finish_job(result=result_payload, result_json=result_json, result_em2=result_em2)


class MonitorHub:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[queue.Queue[dict[str, object]]] = set()
        self._state: dict[str, object] = {
            "status": {
                "phase": "idle",
                "connected": False,
                "selector": None,
                "message": "waiting to start",
            },
            "catalog": build_live_monitor_catalog(),
            "last_sample": None,
            "sample_count": 0,
        }

    def subscribe(self) -> queue.Queue[dict[str, object]]:
        subscriber: queue.Queue[dict[str, object]] = queue.Queue(maxsize=32)
        with self._lock:
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[dict[str, object]]) -> None:
        with self._lock:
            self._subscribers.discard(subscriber)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return json.loads(json.dumps(self._state))

    def publish_status(self, *, phase: str, connected: bool, selector: int | None, message: str, error: str | None = None) -> None:
        status = {
            "phase": phase,
            "connected": connected,
            "selector": selector,
            "message": message,
            "error": error,
            "timestamp": time.time(),
        }
        with self._lock:
            self._state["status"] = status
        self._broadcast({"event": "status", "data": status})

    def publish_sample(self, sample: dict[str, object]) -> None:
        with self._lock:
            sample_count = int(self._state["sample_count"]) + 1
            enriched = dict(sample)
            enriched["timestamp"] = time.time()
            enriched["sample_count"] = sample_count
            self._state["sample_count"] = sample_count
            self._state["last_sample"] = enriched
        self._broadcast({"event": "sample", "data": enriched})

    def _broadcast(self, message: dict[str, object]) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(message)
            except queue.Full:
                try:
                    subscriber.get_nowait()
                except queue.Empty:
                    pass
                try:
                    subscriber.put_nowait(message)
                except queue.Full:
                    pass


class LiveMonitorWorker(threading.Thread):
    def __init__(self, *, hub: MonitorHub, selector: int, timeout_ms: int, reconnect_delay_s: float = 1.0) -> None:
        super().__init__(daemon=True)
        self._hub = hub
        self._selector = selector & 0xFF
        self._timeout_ms = timeout_ms
        self._reconnect_delay_s = reconnect_delay_s
        self._stop_event = threading.Event()

    def stop(self) -> None:
        self._stop_event.set()

    def run(self) -> None:
        while not self._stop_event.is_set():
            transport = PyUsbTransport(timeout_ms=self._timeout_ms)
            client = EmuClient(transport)
            try:
                self._hub.publish_status(
                    phase="connecting",
                    connected=False,
                    selector=self._selector,
                    message="opening USB session",
                )
                client.open()
                client.connect(timeout_ms=self._timeout_ms)
                next_keepalive_at = time.monotonic()
                next_keepalive_at = self._send_keepalive_poll(transport, next_keepalive_at)

                self._hub.publish_status(
                    phase="streaming",
                    connected=True,
                    selector=self._selector,
                    message="extended poll active; streaming runtime frames",
                )

                while not self._stop_event.is_set():
                    now = time.monotonic()
                    if now >= next_keepalive_at:
                        next_keepalive_at = self._send_keepalive_poll(transport, now)
                    try:
                        frame = transport.read_frame(timeout_ms=min(self._timeout_ms, _LIVE_MONITOR_READ_TIMEOUT_MS))
                    except Exception as exc:
                        if _error_is_timeout(exc):
                            continue
                        raise
                    if frame.cmd0 == 0x06:
                        continue
                    self._publish_if_runtime_frame(frame)
            except Exception as exc:
                self._hub.publish_status(
                    phase="error",
                    connected=False,
                    selector=self._selector,
                    message="runtime stream interrupted; retrying",
                    error=str(exc),
                )
                time.sleep(self._reconnect_delay_s)
            finally:
                try:
                    client.close()
                except Exception:
                    pass

        self._hub.publish_status(
            phase="stopped",
            connected=False,
            selector=self._selector,
            message="monitor stopped",
        )

    def _publish_if_runtime_frame(self, frame: object) -> None:
        if not isinstance(frame, EmuFrame):
            return
        if not is_live_runtime_frame(frame):
            return
        self._hub.publish_sample(build_live_monitor_sample(frame))

    def _send_keepalive_poll(self, transport: object, now: float) -> float:
        frame = build_poll_frame(True, selector=self._selector)
        transport.write(frame.to_bytes())
        return now + _LIVE_MONITOR_KEEPALIVE_PERIOD_S


class MonitorRequestHandler(BaseHTTPRequestHandler):
    hub: MonitorHub
    import_hub: ImportHub
    import_manager: ImportManager
    static_root: Path

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path in {"/", "/index.html"}:
            self._serve_file(self.static_root / "live_monitor.html", "text/html; charset=utf-8")
            return
        if path == "/app.js":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if path == "/state":
            self._serve_json(self.hub.snapshot())
            return
        if path == "/events":
            self._serve_events()
            return
        if path == "/import/state":
            self._serve_json(self.import_hub.snapshot())
            return
        if path == "/import/result":
            payload = self.import_hub.result_json_bytes()
            if payload is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._serve_bytes(payload, "application/json; charset=utf-8")
            return
        if path == "/import/result.em2":
            payload = self.import_hub.result_em2_bytes()
            if payload is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._serve_bytes(payload, "application/octet-stream", filename="current_box_snapshot.em2")
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == "/import/start":
            started = self.import_manager.start_import()
            if not started:
                self._serve_json(self.import_hub.snapshot(), status=HTTPStatus.CONFLICT)
                return
            self._serve_json(self.import_hub.snapshot(), status=HTTPStatus.ACCEPTED)
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def log_message(self, format: str, *args: object) -> None:
        _ = format, args

    def _serve_file(self, path: Path, content_type: str) -> None:
        payload = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _serve_json(self, payload: dict[str, object], *, status: HTTPStatus = HTTPStatus.OK) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _serve_bytes(self, payload: bytes, content_type: str, *, filename: str | None = None) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        if filename is not None:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(payload)

    def _serve_events(self) -> None:
        subscriber = self.hub.subscribe()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        try:
            self._write_sse("snapshot", self.hub.snapshot())
            while True:
                try:
                    message = subscriber.get(timeout=5.0)
                except queue.Empty:
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    continue
                self._write_sse(str(message["event"]), message["data"])
        except (BrokenPipeError, ConnectionResetError):
            return
        finally:
            self.hub.unsubscribe(subscriber)

    def _write_sse(self, event: str, payload: object) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.wfile.write(b"event: " + event.encode("ascii") + b"\n")
        self.wfile.write(b"data: " + raw + b"\n\n")
        self.wfile.flush()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Serve a live HTML engine logger and read-only import monitor for the e-Manage Ultimate")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--selector", type=int, default=1)
    parser.add_argument("--timeout-ms", type=int, default=1000)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    hub = MonitorHub()
    import_hub = ImportHub()
    live_service = LiveMonitorService(hub=hub, selector=args.selector, timeout_ms=args.timeout_ms)
    import_manager = ImportManager(hub=import_hub, live_service=live_service, timeout_ms=args.timeout_ms)
    handler_class = type(
        "BoundMonitorRequestHandler",
        (MonitorRequestHandler,),
        {
            "hub": hub,
            "import_hub": import_hub,
            "import_manager": import_manager,
            "static_root": Path(__file__).resolve().parent / "static",
        },
    )
    server = ThreadingHTTPServer((args.host, args.port), handler_class)

    live_service.start()
    print(f"Live engine logger monitor available at http://{args.host}:{args.port}/")
    print(f"Selector={args.selector} timeout_ms={args.timeout_ms}")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
        live_service.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())