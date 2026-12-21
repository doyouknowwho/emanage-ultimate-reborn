# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.sessions.context import EvidenceLevel  # noqa: E402
from emu_companion.ui_observer import (  # noqa: E402
    UiWindow,
    build_default_catalog,
    match_dialog_patterns,
    match_page_patterns,
    pick_active_page,
)


class UiObserverCatalogTests(unittest.TestCase):
    def test_matches_parameter_setting_page_reliably(self) -> None:
        window = UiWindow(
            hwnd=100,
            pid=42,
            process_name="eManagerII.exe",
            class_name="CParamSetDlgPage3",
            title="Parameter Setting",
            children=(
                UiWindow(
                    hwnd=101,
                    pid=42,
                    process_name="eManagerII.exe",
                    class_name="SysTreeView32",
                    title="Map Tree",
                ),
            ),
        )

        matches = match_page_patterns(window, build_default_catalog())
        active_page = pick_active_page(matches)

        self.assertIsNotNone(active_page)
        self.assertEqual(active_page.key, "page:parameter-setting")
        self.assertEqual(active_page.evidence_level, EvidenceLevel.RELIABLE)

    def test_matches_airflow_map_and_save_confirmation_dialog(self) -> None:
        main_window = UiWindow(
            hwnd=100,
            pid=42,
            process_name="eManagerII.exe",
            class_name="CMap1View",
            title="Airflow Adjustment Map",
            children=(
                UiWindow(
                    hwnd=101,
                    pid=42,
                    process_name="eManagerII.exe",
                    class_name="SysTreeView32",
                    title="Map Tree",
                ),
            ),
        )
        dialog_window = UiWindow(
            hwnd=200,
            pid=42,
            process_name="eManagerII.exe",
            class_name="#32770",
            title="Save confirmation",
            is_dialog=True,
        )

        matches = match_page_patterns(main_window, build_default_catalog())
        active_page = pick_active_page(matches)
        dialog = match_dialog_patterns((dialog_window,), build_default_catalog())

        self.assertEqual(active_page.key, "map:airflow")
        self.assertEqual(active_page.evidence_level, EvidenceLevel.RELIABLE)
        self.assertEqual(dialog.kind, "save-confirmation")
        self.assertEqual(dialog.evidence_level, EvidenceLevel.RELIABLE)