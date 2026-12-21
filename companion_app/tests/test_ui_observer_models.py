# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.sessions.context import EvidenceLevel  # noqa: E402
from emu_companion.state import ActionClass  # noqa: E402
from emu_companion.state.models import UiBlockingState  # noqa: E402
from emu_companion.ui_observer import (  # noqa: E402
    UiDialogMatch,
    UiNavigationPrimitive,
    UiObservationSnapshot,
    UiPageMatch,
    UiRect,
    UiWindow,
)


class UiObserverModelsTests(unittest.TestCase):
    def test_snapshot_round_trip_preserves_navigation_and_dialog(self) -> None:
        snapshot = UiObservationSnapshot(
            observed_at="2026-03-12T10:00:00+00:00",
            backend_name="fake",
            source_ref="ui_observer:fake:pid=42:hwnd=0x00000064:class=CMap1View",
            target_pid=42,
            process_name="eManagerII.exe",
            windows=(
                UiWindow(
                    hwnd=100,
                    pid=42,
                    process_name="eManagerII.exe",
                    class_name="CMap1View",
                    title="Airflow Adjustment Map",
                    rect=UiRect(10, 10, 510, 410),
                    children=(
                        UiWindow(
                            hwnd=101,
                            pid=42,
                            process_name="eManagerII.exe",
                            class_name="SysTreeView32",
                            title="Map Tree",
                            rect=UiRect(10, 10, 210, 400),
                        ),
                    ),
                ),
            ),
            main_window=UiWindow(
                hwnd=100,
                pid=42,
                process_name="eManagerII.exe",
                class_name="CMap1View",
                title="Airflow Adjustment Map",
            ),
            modal_dialog=UiDialogMatch(
                kind="save-confirmation",
                label="Save confirmation",
                hwnd=300,
                evidence_level=EvidenceLevel.RELIABLE,
                cues=("class:#32770", "title:Save confirmation"),
            ),
            page_matches=(
                UiPageMatch(
                    key="map:airflow",
                    label="Airflow Adjustment Map",
                    evidence_level=EvidenceLevel.RELIABLE,
                    score=6,
                    cues=("class-prefix:CMap1View", "title:Airflow Adjustment Map"),
                ),
            ),
            active_page_key="map:airflow",
            active_page_label="Airflow Adjustment Map",
            selected_panel="Map Tree",
            blocking_state=UiBlockingState.MODAL,
            blocking_reason="modal:Save confirmation",
            freshness_ms=1500,
            evidence_level=EvidenceLevel.RELIABLE,
            navigation_primitives=(
                UiNavigationPrimitive(
                    primitive_id="nav_focus_main_window",
                    key="focus-main-window",
                    label="Focus eManagerII main window",
                    action_class=ActionClass.NAVIGATE,
                    executable=False,
                    target_hwnd=100,
                    preview_payload={"target_hwnd": 100},
                    blocked_reason="modal:Save confirmation",
                ),
            ),
            notes=("Visible modal dialog blocks all navigation beyond observation.",),
            fragile_areas=("Owner-drawn map grids and trace overlays remain external blind spots.",),
        )

        restored = UiObservationSnapshot.from_dict(snapshot.to_dict())

        self.assertEqual(restored.backend_name, "fake")
        self.assertEqual(restored.main_window.class_name, "CMap1View")
        self.assertEqual(restored.modal_dialog.kind, "save-confirmation")
        self.assertEqual(restored.page_matches[0].key, "map:airflow")
        self.assertEqual(restored.navigation_primitives[0].action_class, ActionClass.NAVIGATE)
        self.assertEqual(restored.blocking_state, UiBlockingState.MODAL)