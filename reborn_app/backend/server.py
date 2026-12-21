"""Local HTTP server for the Reborn desktop app.

Serves the built Svelte frontend (prod) plus a small JSON API backed by RebornBackend.
Same pattern as rebuild_client/web_monitor.py (stdlib ThreadingHTTPServer). Loaded by
the pywebview shell. SSE / live endpoints and the hardware lifecycle arrive in later lots.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .core import RebornBackend

DEFAULT_PORT = 8910

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".ico": "image/x-icon",
    ".png": "image/png",
    ".woff2": "font/woff2",
}


class _Handler(BaseHTTPRequestHandler):
    backend: RebornBackend | None = None
    dist_dir: str | None = None

    def log_message(self, *args) -> None:  # keep the console quiet
        pass

    # --- helpers ---
    def _json(self, obj, status: int = 200) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, route: str) -> None:
        if not self.dist_dir or not os.path.isdir(self.dist_dir):
            return self._json({"error": "UI non compilée (npm run build)"}, 404)
        rel = route.lstrip("/") or "index.html"
        full = os.path.normpath(os.path.join(self.dist_dir, rel))
        if not full.startswith(os.path.normpath(self.dist_dir)) or not os.path.isfile(full):
            full = os.path.join(self.dist_dir, "index.html")  # SPA fallback
        try:
            with open(full, "rb") as f:
                body = f.read()
        except OSError:
            return self._json({"error": "introuvable"}, 404)
        ext = os.path.splitext(full)[1].lower()
        self.send_response(200)
        self.send_header("Content-Type", _CONTENT_TYPES.get(ext, "application/octet-stream"))
        self.send_header("Cache-Control", "no-store")  # always serve the current build
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve_sse(self, queue) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        last = time.monotonic()
        try:
            while True:
                sent = False
                while queue:
                    s = queue.popleft()
                    self.wfile.write(b"data: " + json.dumps(s).encode("utf-8") + b"\n\n")
                    sent = True
                if sent:
                    self.wfile.flush()
                    last = time.monotonic()
                elif time.monotonic() - last > 5:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    last = time.monotonic()
                else:
                    time.sleep(0.05)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.backend.telemetry.unsubscribe(queue)

    # --- routes ---
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        b = self.backend
        try:
            if route == "/api/status":
                return self._json(b.status())
            if route == "/api/maps":
                return self._json(b.maps_tree())
            if route == "/api/map":
                return self._json(b.get_map((qs.get("id") or [""])[0]))
            if route == "/api/settings":
                return self._json(b.get_settings())
            if route == "/api/samples":
                return self._json({"samples": b.list_samples()})
            if route == "/api/recent":
                return self._json({"recent": b.recent_list()})
            if route == "/api/pending":
                return self._json({"pending": b.approvals.list_pending()})
            if route == "/api/telemetry/catalog":
                return self._json({"channels": b.telemetry.catalog()})
            if route == "/api/telemetry/window":
                sec = float((qs.get("seconds") or ["5"])[0])
                return self._json(b.telemetry.get_window(sec))
            if route == "/api/telemetry/live":
                return self._serve_sse(b.telemetry.subscribe())
            if route == "/api/telemetry/replay/state":
                return self._json(b.telemetry.replay_state())
            if route == "/api/sampling/state":
                return self._json(b.sampling.state())
            if route == "/api/sampling/error":
                return self._json(b.error_grid((qs.get("target") or ["sw_lambda_target"])[0]))
            if route == "/api/sampling/snapshots":
                return self._json(b.sampling.list_snapshots())
            if route == "/api/sampling/snapshot":
                return self._json(b.sampling.get_snapshot((qs.get("id") or [""])[0]))
            if route == "/api/sampling/compare":
                return self._json(b.sampling.compare((qs.get("a") or [""])[0], (qs.get("b") or [""])[0]))
            if route == "/api/logs":
                return self._json({"logs": b.list_logs()})
            if route == "/api/log":
                return self._json(b.open_log((qs.get("path") or [""])[0]))
            return self._serve_static(route)
        except LookupError as e:
            return self._json({"error": str(e)}, 404)
        except Exception as e:  # noqa: BLE001 — surface backend errors as JSON
            return self._json({"error": str(e)}, 500)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length) if length else b""
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {}
        try:
            if parsed.path == "/api/open":
                path = payload.get("path")
                if not path or not os.path.exists(path):
                    return self._json({"error": "fichier introuvable"}, 400)
                return self._json(self.backend.open_file(path))
            if parsed.path == "/api/map/edit":
                return self._json(self.backend.edit_map(payload["id"], payload.get("changes", [])))
            if parsed.path == "/api/map/undo":
                return self._json(self.backend.undo(payload["id"]))
            if parsed.path == "/api/map/redo":
                return self._json(self.backend.redo(payload["id"]))
            if parsed.path == "/api/map/revert":
                return self._json(self.backend.revert(payload["id"]))
            if parsed.path == "/api/map/note":
                return self._json(self.backend.set_note(payload["id"], payload.get("text", "")))
            if parsed.path == "/api/save":
                return self._json(self.backend.save(payload.get("path")))
            if parsed.path == "/api/setting":
                return self._json(self.backend.set_setting(
                    payload["tab"], payload["label"], payload.get("value")))
            if parsed.path == "/api/settings/revert":
                return self._json(self.backend.revert_settings())
            if parsed.path == "/api/pref":
                return self._json(self.backend.set_pref(payload["key"], payload.get("value")))
            if parsed.path == "/api/propose":
                pid = self.backend.approvals.propose(
                    payload["kind"], payload["target"],
                    payload.get("changes", []), payload.get("rationale", ""))
                if payload.get("wait"):
                    outcome = self.backend.approvals.wait(pid, float(payload.get("timeout", 120)))
                    return self._json({"id": pid, **outcome})
                return self._json({"id": pid, "status": "pending"})
            if parsed.path == "/api/decide":
                return self._json(self.backend.approvals.decide(
                    payload["id"], payload["decision"], payload.get("changes")))
            if parsed.path == "/api/export-box":
                return self._json(self.backend.export_to_box())
            if parsed.path == "/api/box/connect":
                return self._json(self.backend.connect_box())
            if parsed.path == "/api/box/disconnect":
                return self._json(self.backend.disconnect_box())
            if parsed.path == "/api/box/import":
                return self._json(self.backend.import_from_box())
            if parsed.path == "/api/capture/start":
                return self._json(self.backend.telemetry.capture_start(payload.get("label")))
            if parsed.path == "/api/capture/stop":
                return self._json(self.backend.telemetry.capture_stop())
            if parsed.path == "/api/capture/save":
                return self._json(self.backend.save_pass(payload.get("label"), payload.get("path")))
            if parsed.path == "/api/telemetry/replay/load":
                return self._json(self.backend.replay_load_log(payload["path"]))
            if parsed.path == "/api/telemetry/replay/play":
                return self._json(self.backend.telemetry.replay_play())
            if parsed.path == "/api/telemetry/replay/pause":
                return self._json(self.backend.telemetry.replay_pause())
            if parsed.path == "/api/telemetry/replay/seek":
                return self._json(self.backend.telemetry.replay_seek(int(payload.get("idx", 0))))
            if parsed.path == "/api/telemetry/replay/clear":
                return self._json(self.backend.telemetry.replay_clear())
            if parsed.path == "/api/telemetry/demo":
                return self._json(self.backend.telemetry.set_demo(bool(payload.get("on"))))
            if parsed.path == "/api/sampling/start":
                return self._json(self.backend.sampling.start(payload.get("label")))
            if parsed.path == "/api/sampling/stop":
                return self._json(self.backend.sampling.stop())
            if parsed.path == "/api/sampling/clear":
                return self._json(self.backend.sampling.clear())
            if parsed.path == "/api/sampling/config":
                return self._json(self.backend.sampling.configure(**payload))
            if parsed.path == "/api/sampling/from-log":
                return self._json(self.backend.sample_from_log(
                    payload["path"], payload.get("label")))
            if parsed.path == "/api/sampling/snapshot":
                return self._json(self.backend.sampling.snapshot(payload.get("label")))
            if parsed.path == "/api/sampling/baseline":
                return self._json(self.backend.sampling.set_baseline()
                                  if payload.get("set", True)
                                  else self.backend.sampling.clear_baseline())
            if parsed.path == "/api/sampling/correct":
                return self._json(self.backend.generate_ij_corrections(
                    payload.get("map_id", "ij_adj_p"),
                    payload.get("target_id", "sw_lambda_target"),
                    float(payload.get("gain", 0.6)),
                    int(payload.get("min_count", 5)),
                    float(payload.get("max_step", 5.0))))
            if parsed.path == "/api/target/fill":
                return self._json(self.backend.fill_target_standard(
                    payload.get("map_id", "sw_lambda_target")))
            if parsed.path == "/api/auto-correct":
                return self._json(self.backend.auto_correct(
                    payload["map_id"],
                    float(payload.get("target", 0.9)),
                    float(payload.get("gain", 0.6))))
            return self._json({"error": "route inconnue"}, 404)
        except Exception as e:  # noqa: BLE001
            return self._json({"error": str(e)}, 500)


class RebornServer:
    def __init__(self, backend: RebornBackend, dist_dir: str,
                 host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> None:
        _Handler.backend = backend
        _Handler.dist_dir = dist_dir
        self.host = host
        self.port = port
        self.httpd = ThreadingHTTPServer((host, port), _Handler)

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.httpd.serve_forever, name="reborn-http", daemon=True)
        t.start()
        return t

    def stop(self) -> None:
        self.httpd.shutdown()
