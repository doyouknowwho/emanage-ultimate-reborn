# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.sessions.context import SourceKind  # noqa: E402
from emu_companion.state import (  # noqa: E402
    ActionClass,
    ActionLifecycleState,
    UnifiedCompanionState,
    select_active_page,
    select_original_software_connection,
)
from emu_companion.state.models import ConnectionStatus  # noqa: E402
from emu_companion.ui_observer import (  # noqa: E402
    FakeUiBackend,
    UiObserverService,
    UiRect,
    UiWindow,
    adapt_ui_snapshot,
    apply_ui_snapshot,
    navigation_preview_to_action,
)


class UiObserverStateAdapterTests(unittest.TestCase):
    def test_adapts_ui_snapshot_into_legacy_ui_state_and_navigation_preview(self) -> None:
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
                        ),
                    ),
                ),
            )
        )
        service = UiObserverService(backend)
        snapshot = service.observe(target_pid=42)

        observation = adapt_ui_snapshot(snapshot)
        state = apply_ui_snapshot(UnifiedCompanionState(), snapshot)
        page_navigation = next(
            primitive for primitive in snapshot.navigation_primitives if primitive.key == "select-page:map:airflow"
        )
        preview = navigation_preview_to_action(page_navigation, created_at="2026-03-12T10:00:00+00:00")

        self.assertEqual(observation.meta.source_kind, SourceKind.UI_OBSERVER)
        self.assertEqual(observation.value.active_page_key, "map:airflow")
        self.assertEqual(select_active_page(state), "map:airflow")
        self.assertEqual(select_original_software_connection(state), ConnectionStatus.CONNECTED)
        self.assertEqual(preview.action_class, ActionClass.NAVIGATE)
        self.assertEqual(preview.lifecycle_state, ActionLifecycleState.PREVIEW_READY)
        self.assertEqual(preview.preview_payload["primitive_key"], "select-page:map:airflow")