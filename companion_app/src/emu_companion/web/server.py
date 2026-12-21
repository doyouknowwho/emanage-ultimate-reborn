from __future__ import annotations

import json
import queue
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .runtime import CompanionWebRuntime, create_demo_runtime


class CompanionWebRequestHandler(BaseHTTPRequestHandler):
    runtime: CompanionWebRuntime
    static_root: Path

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path
        if path in {"/", "/index.html"}:
            self._serve_file(self.static_root / "index.html", "text/html; charset=utf-8")
            return
        if path == "/app.css":
            self._serve_file(self.static_root / "app.css", "text/css; charset=utf-8")
            return
        if path == "/app.js":
            self._serve_file(self.static_root / "app.js", "application/javascript; charset=utf-8")
            return
        if path == "/api/bootstrap":
            self._serve_json(self.runtime.bootstrap_payload())
            return
        if path == "/api/state":
            session_id = _single_query_value(parsed.query, "session_id")
            if session_id is not None:
                self.runtime.update_selection(session_id=session_id)
            self._serve_json(self.runtime.snapshot_payload())
            return
        if path == "/api/sessions":
            self._serve_json(self.runtime.sessions_payload())
            return
        if path == "/api/action":
            action_id = _single_query_value(parsed.query, "action_id")
            if action_id is None:
                self._serve_json({"error": "action_id query parameter is required."}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                payload = self.runtime.action_detail(action_id)
            except ValueError as exc:
                self._serve_json({"error": str(exc)}, status=HTTPStatus.NOT_FOUND)
                return
            self._serve_json(payload)
            return
        if path == "/api/events":
            self._serve_events()
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlsplit(self.path)
        path = parsed.path
        body = self._read_json_body()
        if path == "/api/sessions":
            result = self.runtime.create_session(
                title=_optional_str(body.get("title")),
                agent_id=_optional_str(body.get("agent_id")),
                persona_id=_optional_str(body.get("persona_id")),
            )
            self._serve_json(result, status=HTTPStatus.CREATED)
            return
        if path == "/api/selection":
            result = self.runtime.update_selection(
                session_id=_optional_str(body.get("session_id")),
                provider=_optional_str(body.get("provider")),
                model=_optional_str(body.get("model")),
                agent_id=_optional_str(body.get("agent_id")),
                persona_id=_optional_str(body.get("persona_id")),
            )
            self._serve_json(result)
            return
        if path == "/api/chat":
            try:
                result = self.runtime.submit_chat(
                    session_id=_optional_str(body.get("session_id")),
                    text=str(body.get("text", "")),
                    provider=_optional_str(body.get("provider")),
                    model=_optional_str(body.get("model")),
                    agent_id=_optional_str(body.get("agent_id")),
                    persona_id=_optional_str(body.get("persona_id")),
                )
            except ValueError as exc:
                self._serve_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._serve_json(result, status=HTTPStatus.ACCEPTED)
            return
        if path == "/api/actions/preview":
            try:
                result = self.runtime.preview_action(
                    recommendation_id=_optional_str(body.get("recommendation_id")),
                    primitive_id=_optional_str(body.get("primitive_id")),
                    primitive_key=_optional_str(body.get("primitive_key")),
                    proposal=body.get("proposal") if isinstance(body.get("proposal"), dict) else None,
                    session_id=_optional_str(body.get("session_id")),
                    actor=_optional_str(body.get("actor")) or "assistant",
                )
            except ValueError as exc:
                self._serve_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._serve_json(result, status=HTTPStatus.CREATED)
            return
        if path == "/api/actions/request":
            try:
                result = self.runtime.request_action_approval(
                    action_id=str(body.get("action_id", "")),
                    actor=_optional_str(body.get("actor")) or "operator",
                    note=_optional_str(body.get("note")),
                )
            except ValueError as exc:
                self._serve_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._serve_json(result)
            return
        if path == "/api/actions/decide":
            try:
                result = self.runtime.decide_action(
                    action_id=str(body.get("action_id", "")),
                    decision=str(body.get("decision", "")),
                    actor=_optional_str(body.get("actor")) or "operator",
                    reason=_optional_str(body.get("reason")),
                )
            except ValueError as exc:
                self._serve_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._serve_json(result)
            return
        if path == "/api/actions/execute":
            try:
                result = self.runtime.execute_action(
                    action_id=str(body.get("action_id", "")),
                    actor=_optional_str(body.get("actor")) or "operator",
                )
            except ValueError as exc:
                self._serve_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)
                return
            self._serve_json(result)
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

    def _read_json_body(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        payload = self.rfile.read(length)
        if not payload:
            return {}
        return json.loads(payload.decode("utf-8"))

    def _serve_events(self) -> None:
        subscriber = self.runtime.event_hub.subscribe()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        try:
            self._write_sse("snapshot", self.runtime.event_hub.snapshot())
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
            self.runtime.event_hub.unsubscribe(subscriber)

    def _write_sse(self, event: str, payload: object) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.wfile.write(b"event: " + event.encode("ascii") + b"\n")
        self.wfile.write(b"data: " + raw + b"\n\n")
        self.wfile.flush()


class CompanionWebServer:
    def __init__(
        self,
        runtime: CompanionWebRuntime | None = None,
        *,
        host: str = "127.0.0.1",
        port: int = 8877,
    ) -> None:
        self.runtime = runtime or create_demo_runtime()
        handler_class = type(
            "BoundCompanionWebRequestHandler",
            (CompanionWebRequestHandler,),
            {
                "runtime": self.runtime,
                "static_root": Path(__file__).resolve().parent / "static",
            },
        )
        self._server = ThreadingHTTPServer((host, port), handler_class)
        self._thread: threading.Thread | None = None

    @property
    def address(self) -> tuple[str, int]:
        host, port = self._server.server_address
        return str(host), int(port)

    def serve_forever(self) -> None:
        self._server.serve_forever(poll_interval=0.5)

    def start_background(self) -> None:
        self._thread = threading.Thread(target=self.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self.runtime.close()
        if self._thread is not None:
            self._thread.join(timeout=2.0)


def _single_query_value(query: str, key: str) -> str | None:
    values = parse_qs(query).get(key)
    if not values:
        return None
    return values[0]


def _optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None