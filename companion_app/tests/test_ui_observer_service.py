# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.state.models import UiBlockingState  # noqa: E402
from emu_companion.ui_observer import FakeUiBackend, UiObserverService, UiRect, UiWindow  # noqa: E402


class UiObserverServiceTests(unittest.TestCase):
    def test_observe_clear_map_page_and_focus_main_window(self) -> None:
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
                        UiWindow(
                            hwnd=102,
                            pid=42,
                            process_name="eManagerII.exe",
                            class_name="STATIC",
                            title="Map Trace",
                            rect=UiRect(220, 10, 780, 80),
                        ),
                    ),
                ),
            )
        )
        service = UiObserverService(backend)

        snapshot = service.observe(target_pid=42)

        self.assertEqual(snapshot.active_page_key, "map:airflow")
        self.assertEqual(snapshot.selected_panel, "Map Tree")
        self.assertEqual(snapshot.blocking_state, UiBlockingState.CLEAR)
        focus = next(primitive for primitive in snapshot.navigation_primitives if primitive.key == "focus-main-window")
        self.assertTrue(focus.executable)
        self.assertTrue(service.execute_navigation("focus-main-window", snapshot))
        self.assertEqual(backend.focused_hwnds, [100])

    def test_modal_dialog_blocks_navigation_execution(self) -> None:
        backend = FakeUiBackend(
            windows=(
                UiWindow(
                    hwnd=100,
                    pid=42,
                    process_name="eManagerII.exe",
                    class_name="CMap1View",
                    title="Airflow Adjustment Map",
                    rect=UiRect(10, 10, 810, 610),
                ),
                UiWindow(
                    hwnd=200,
                    pid=42,
                    process_name="eManagerII.exe",
                    class_name="#32770",
                    title="Save confirmation",
                    is_dialog=True,
                    rect=UiRect(100, 100, 500, 300),
                ),
            )
        )
        service = UiObserverService(backend)

        snapshot = service.observe(target_pid=42)

        self.assertEqual(snapshot.blocking_state, UiBlockingState.MODAL)
        self.assertEqual(snapshot.modal_dialog.kind, "save-confirmation")
        focus = next(primitive for primitive in snapshot.navigation_primitives if primitive.key == "focus-main-window")
        self.assertFalse(focus.executable)
        self.assertFalse(service.execute_navigation("focus-main-window", snapshot))