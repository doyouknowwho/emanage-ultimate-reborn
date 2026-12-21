from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone

from ..sessions.context import EvidenceLevel
from ..state.models import UiBlockingState
from .backends.base import UiObserverBackend
from .catalog import UiCatalog, build_default_catalog, match_dialog_patterns, match_page_patterns, pick_active_page
from .models import UiObservationSnapshot, UiWindow, iter_window_tree
from .navigation import build_navigation_primitives


_INTERESTING_CONTROL_CLASSES = {
    "CXTTreeCtrl",
    "CXTTreeView",
    "SysTreeView32",
    "CXTPMenuBar",
    "CXTPTabClientWnd",
    "#32770",
}


class UiObserverService:
    def __init__(
        self,
        backend: UiObserverBackend,
        *,
        catalog: UiCatalog | None = None,
        default_process_name: str = "eManagerII.exe",
        freshness_ms: int = 1500,
    ) -> None:
        self._backend = backend
        self._catalog = catalog or build_default_catalog()
        self._default_process_name = default_process_name
        self._freshness_ms = freshness_ms

    def observe(self, *, target_pid: int | None = None, process_name: str | None = None) -> UiObservationSnapshot:
        resolved_process_name = process_name or self._default_process_name
        windows = self._backend.list_windows(target_pid=target_pid, process_name=resolved_process_name)
        main_window = _select_main_window(windows)
        dialog_windows = tuple(window for window in windows if main_window is None or window.hwnd != main_window.hwnd)
        modal_dialog = match_dialog_patterns(dialog_windows, self._catalog)
        relevant_controls = _extract_relevant_controls(main_window)
        page_matches = match_page_patterns(main_window, self._catalog)
        active_page = pick_active_page(page_matches)
        selected_panel = _select_panel(relevant_controls)
        blocking_state, blocking_reason = _derive_blocking_state(
            main_window=main_window,
            modal_dialog=modal_dialog,
            active_page=active_page,
            page_matches=page_matches,
        )
        evidence_level = _derive_evidence_level(
            main_window=main_window,
            modal_dialog=modal_dialog,
            active_page=active_page,
            blocking_state=blocking_state,
        )
        snapshot = UiObservationSnapshot(
            observed_at=_utc_now_iso(),
            backend_name=self._backend.backend_name,
            source_ref=_build_source_ref(self._backend.backend_name, main_window, target_pid),
            target_pid=target_pid if target_pid is not None else (main_window.pid if main_window is not None else None),
            process_name=resolved_process_name,
            windows=windows,
            main_window=main_window,
            modal_dialog=modal_dialog,
            relevant_controls=relevant_controls,
            page_matches=page_matches,
            active_page_key=None if active_page is None else active_page.key,
            active_page_label=None if active_page is None else active_page.label,
            selected_panel=selected_panel,
            blocking_state=blocking_state,
            blocking_reason=blocking_reason,
            freshness_ms=self._freshness_ms,
            evidence_level=evidence_level,
            notes=_build_notes(main_window, modal_dialog, active_page, page_matches),
            fragile_areas=_build_fragile_areas(main_window, active_page, selected_panel),
        )
        return replace(snapshot, navigation_primitives=build_navigation_primitives(snapshot))

    def execute_navigation(self, primitive_key: str, snapshot: UiObservationSnapshot) -> bool:
        for primitive in snapshot.navigation_primitives:
            if primitive.key != primitive_key:
                continue
            if not primitive.executable or primitive.target_hwnd is None:
                return False
            if primitive.key == "focus-main-window":
                return self._backend.focus_window(primitive.target_hwnd)
            return False
        return False


def _select_main_window(windows: tuple[UiWindow, ...]) -> UiWindow | None:
    candidates = [window for window in windows if window.visible and not window.is_dialog]
    if not candidates:
        return None
    return max(candidates, key=_window_area)


def _extract_relevant_controls(main_window: UiWindow | None) -> tuple[UiWindow, ...]:
    if main_window is None:
        return ()
    controls: list[UiWindow] = []
    for window in iter_window_tree(main_window)[1:]:
        if not window.visible:
            continue
        title = (window.title or "").strip()
        if title or window.class_name in _INTERESTING_CONTROL_CLASSES:
            controls.append(window)
    return tuple(controls)


def _select_panel(controls: tuple[UiWindow, ...]) -> str | None:
    preferred_titles = ("Map Tree", "Map Trace", "Parameter Setting")
    normalized_controls = {(control.title or "").casefold(): control.title for control in controls if control.title}
    for title in preferred_titles:
        if title.casefold() in normalized_controls:
            return title
    return None


def _derive_blocking_state(
    *,
    main_window: UiWindow | None,
    modal_dialog: object | None,
    active_page: object | None,
    page_matches: tuple[object, ...],
) -> tuple[UiBlockingState, str | None]:
    if modal_dialog is not None:
        label = getattr(modal_dialog, "label", None) or getattr(modal_dialog, "kind", "dialog")
        return UiBlockingState.MODAL, f"modal:{label}"
    if main_window is None:
        return UiBlockingState.UNKNOWN, None
    if active_page is None and len(page_matches) > 1:
        return UiBlockingState.AMBIGUOUS, "ambiguous:multiple-page-matches"
    if active_page is None and any(window.class_name.startswith("CMap") for window in iter_window_tree(main_window)):
        return UiBlockingState.AMBIGUOUS, "ambiguous:map-view-without-unique-page-label"
    return UiBlockingState.CLEAR, None


def _derive_evidence_level(
    *,
    main_window: UiWindow | None,
    modal_dialog: object | None,
    active_page: object | None,
    blocking_state: UiBlockingState,
) -> EvidenceLevel:
    if main_window is None:
        return EvidenceLevel.RELIABLE
    if modal_dialog is not None:
        return getattr(modal_dialog, "evidence_level", EvidenceLevel.PARTIAL)
    if active_page is not None:
        return getattr(active_page, "evidence_level", EvidenceLevel.PARTIAL)
    if blocking_state is UiBlockingState.AMBIGUOUS:
        return EvidenceLevel.PARTIAL
    return EvidenceLevel.RAW


def _build_source_ref(backend_name: str, main_window: UiWindow | None, target_pid: int | None) -> str:
    pid = target_pid if target_pid is not None else (main_window.pid if main_window is not None else None)
    hwnd_text = f"0x{main_window.hwnd:08x}" if main_window is not None else "none"
    class_name = main_window.class_name if main_window is not None else "none"
    pid_text = str(pid) if pid is not None else "none"
    return f"ui_observer:{backend_name}:pid={pid_text}:hwnd={hwnd_text}:class={class_name}"


def _build_notes(
    main_window: UiWindow | None,
    modal_dialog: object | None,
    active_page: object | None,
    page_matches: tuple[object, ...],
) -> tuple[str, ...]:
    notes: list[str] = []
    if main_window is None:
        notes.append("No visible eManagerII main window detected.")
    if modal_dialog is not None:
        notes.append("Visible modal dialog blocks all navigation beyond observation.")
    if active_page is None and page_matches:
        notes.append("Observed UI cues do not resolve to a single stable page.")
    return tuple(notes)


def _build_fragile_areas(main_window: UiWindow | None, active_page: object | None, selected_panel: str | None) -> tuple[str, ...]:
    fragile_areas: list[str] = []
    if main_window is not None and any(window.class_name.startswith("CMap") for window in iter_window_tree(main_window)):
        fragile_areas.append("Owner-drawn map grids and trace overlays remain external blind spots.")
    if selected_panel == "Map Tree":
        fragile_areas.append("Tree item selection is not yet proven as a reliable external fact.")
    if active_page is None and main_window is not None:
        fragile_areas.append("Active page stays partial when only generic view classes are visible.")
    return tuple(dict.fromkeys(fragile_areas))


def _window_area(window: UiWindow) -> int:
    if window.rect is None:
        return 0
    return window.rect.width * window.rect.height


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()