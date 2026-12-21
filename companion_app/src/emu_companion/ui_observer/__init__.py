from __future__ import annotations

from .backends import FakeUiBackend, NativeWin32UiBackend, UiObserverBackend
from .catalog import UiCatalog, UiDialogPattern, UiPagePattern, build_default_catalog, match_dialog_patterns, match_page_patterns, pick_active_page
from .models import UiDialogMatch, UiNavigationPrimitive, UiObservationSnapshot, UiPageMatch, UiRect, UiWindow, find_window_by_hwnd, iter_window_tree
from .navigation import build_navigation_primitives
from .service import UiObserverService
from .state_adapter import adapt_ui_snapshot, apply_ui_snapshot, navigation_preview_to_action

__all__ = [
    "adapt_ui_snapshot",
    "apply_ui_snapshot",
    "build_default_catalog",
    "build_navigation_primitives",
    "FakeUiBackend",
    "find_window_by_hwnd",
    "iter_window_tree",
    "match_dialog_patterns",
    "match_page_patterns",
    "NativeWin32UiBackend",
    "navigation_preview_to_action",
    "pick_active_page",
    "UiCatalog",
    "UiDialogMatch",
    "UiDialogPattern",
    "UiNavigationPrimitive",
    "UiObservationSnapshot",
    "UiObserverBackend",
    "UiObserverService",
    "UiPageMatch",
    "UiPagePattern",
    "UiRect",
    "UiWindow",
]