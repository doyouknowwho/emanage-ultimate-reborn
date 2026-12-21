# pyright: reportMissingImports=false

from __future__ import annotations

import http.client
import json
import time
import unittest
from dataclasses import replace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.sessions.models import utc_now_iso  # noqa: E402
from emu_companion.state import RecommendationKind, RecommendationNavigationTarget, RecommendationRecord  # noqa: E402
from emu_companion.web import CompanionWebServer, create_demo_runtime  # noqa: E402


class WebServerTests(unittest.TestCase):
    def setUp(self) -> None:
        runtime = create_demo_runtime()
        self.server = CompanionWebServer(runtime, host="127.0.0.1", port=0)
        self.server.start_background()
        self.addCleanup(self.server.close)
        host, port = self.server.address
        self.host = host
        self.port = port

    def test_bootstrap_endpoint_returns_shell_payload(self) -> None:
        status, payload = self._request_json("GET", "/api/bootstrap")

        self.assertEqual(status, 200)
        self.assertIn("shell", payload)
        self.assertIn("meta", payload)
        self.assertTrue(payload["shell"]["sessions"])
        self.assertTrue(payload["shell"]["recommendations"])
        self.assertIn("certainty_label", payload["shell"]["recommendations"][0])

    def test_events_endpoint_emits_initial_snapshot(self) -> None:
        connection = http.client.HTTPConnection(self.host, self.port, timeout=2)
        self.addCleanup(connection.close)
        connection.request("GET", "/api/events")
        response = connection.getresponse()

        self.assertEqual(response.status, 200)
        event_line = response.readline().decode("utf-8").strip()
        data_line = response.readline().decode("utf-8").strip()
        response.readline()

        self.assertEqual(event_line, "event: snapshot")
        self.assertTrue(data_line.startswith("data: "))
        payload = json.loads(data_line[6:])
        self.assertIn("presence", payload)

    def test_session_selection_and_chat_endpoints_refresh_state(self) -> None:
        created_status, created_payload = self._request_json(
            "POST",
            "/api/sessions",
            {"title": "Lot 07 HTTP session"},
        )
        self.assertEqual(created_status, 201)
        session_id = created_payload["session_id"]

        selection_status, _ = self._request_json(
            "POST",
            "/api/selection",
            {"session_id": session_id, "agent_id": "fe3_rally_engine_specialist", "persona_id": "workshop_concise"},
        )
        self.assertEqual(selection_status, 200)

        chat_status, _ = self._request_json(
            "POST",
            "/api/chat",
            {"session_id": session_id, "text": "Give me the current safe next step."},
        )
        self.assertEqual(chat_status, 202)

        shell = self._wait_for_shell(session_id)

        self.assertEqual(shell["chat"]["active_session_id"], session_id)
        self.assertGreaterEqual(len(shell["chat"]["messages"]), 2)
        self.assertEqual(shell["selectors"]["current_agent_id"], "fe3_rally_engine_specialist")
        self.assertEqual(shell["selectors"]["current_persona_id"], "workshop_concise")
        self.assertTrue(shell["recommendations"])
        self.assertIn("measurement_gaps", shell["recommendations"][0])

    def test_action_preview_and_approval_endpoints_cycle_navigation_action(self) -> None:
        recommendation_id = _install_available_navigation_recommendation(self.server.runtime)
        bootstrap_status, bootstrap_payload = self._request_json("GET", "/api/bootstrap")

        self.assertEqual(bootstrap_status, 200)
        shell = bootstrap_payload["shell"]
        session_id = shell["chat"]["active_session_id"]
        recommendation = next(
            (candidate for candidate in shell["recommendations"] if candidate["recommendation_id"] == recommendation_id),
            None,
        )

        self.assertIsNotNone(recommendation)
        target = recommendation["navigation_targets"][0]

        preview_status, preview_payload = self._request_json(
            "POST",
            "/api/actions/preview",
            {
                "session_id": session_id,
                "recommendation_id": recommendation["recommendation_id"],
                "primitive_id": target["primitive_id"],
            },
        )
        self.assertEqual(preview_status, 201)
        action_id = preview_payload["action"]["action_id"]
        self.assertEqual(preview_payload["action"]["lifecycle_state"], "preview-ready")

        detail_status, detail_payload = self._request_json("GET", f"/api/action?action_id={action_id}")
        self.assertEqual(detail_status, 200)
        self.assertEqual(detail_payload["action"]["action_id"], action_id)

        request_status, request_payload = self._request_json(
            "POST",
            "/api/actions/request",
            {"action_id": action_id, "actor": "operator"},
        )
        self.assertEqual(request_status, 200)
        self.assertEqual(request_payload["action"]["lifecycle_state"], "awaiting-approval")

        decide_status, decide_payload = self._request_json(
            "POST",
            "/api/actions/decide",
            {"action_id": action_id, "decision": "allow_once", "actor": "operator"},
        )
        self.assertEqual(decide_status, 200)
        self.assertEqual(decide_payload["action"]["lifecycle_state"], "allowed-once")

        execute_status, execute_payload = self._request_json(
            "POST",
            "/api/actions/execute",
            {"action_id": action_id, "actor": "operator"},
        )
        self.assertEqual(execute_status, 200)
        self.assertEqual(execute_payload["action"]["lifecycle_state"], "completed")
        self.assertEqual(execute_payload["action"]["execution_result"]["status"], "completed")

    def _wait_for_shell(self, session_id: str) -> dict[str, object]:
        deadline = time.time() + 3.0
        while time.time() < deadline:
            status, payload = self._request_json("GET", f"/api/state?session_id={session_id}")
            self.assertEqual(status, 200)
            chat = payload["chat"]
            if len(chat["messages"]) >= 2 and chat["messages"][-1]["state"] == "complete":
                return payload
            time.sleep(0.05)
        self.fail("Timed out waiting for streamed chat completion.")

    def _request_json(
        self,
        method: str,
        path: str,
        payload: dict[str, object] | None = None,
    ) -> tuple[int, dict[str, object]]:
        body = None if payload is None else json.dumps(payload)
        headers = {"Content-Type": "application/json"} if body is not None else {}
        connection = http.client.HTTPConnection(self.host, self.port, timeout=3)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read()
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
            return response.status, parsed
        finally:
            connection.close()


def _install_available_navigation_recommendation(runtime) -> str:
    primitive = next(
        primitive
        for primitive in runtime._ui_snapshot.navigation_primitives
        if primitive.key == "focus-main-window"
    )
    recommendation_id = "rec_lot09_focus_main_window"
    base_refresh = runtime._advisory_service.refresh_state

    def refresh_state(state, ui_snapshot=None):
        refreshed = base_refresh(state, ui_snapshot=ui_snapshot)
        if any(record.recommendation_id == recommendation_id for record in refreshed.recommendations.records):
            return refreshed
        record = RecommendationRecord(
            recommendation_id=recommendation_id,
            created_at=utc_now_iso(),
            rationale="Focus the main window before taking any further reversible action.",
            kind=RecommendationKind.OBSERVATION,
            certainty_label="[CERTIFIE]",
            confidence_label="high",
            navigation_targets=(
                RecommendationNavigationTarget(
                    primitive_id=primitive.primitive_id,
                    key=primitive.key,
                    label=primitive.label,
                    reason="Re-establish a stable UI observation context.",
                    available=True,
                ),
            ),
            suggested_next_steps=("re-check the focused legacy UI surface",),
        )
        return replace(
            refreshed,
            recommendations=replace(
                refreshed.recommendations,
                records=(record,) + refreshed.recommendations.records,
            ),
        )

    runtime._advisory_service.refresh_state = refresh_state
    return recommendation_id