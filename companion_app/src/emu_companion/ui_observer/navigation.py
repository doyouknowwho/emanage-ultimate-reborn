from __future__ import annotations

from .models import UiNavigationPrimitive, UiObservationSnapshot


def build_navigation_primitives(snapshot: UiObservationSnapshot) -> tuple[UiNavigationPrimitive, ...]:
    primitives: list[UiNavigationPrimitive] = []

    if snapshot.main_window is not None:
        focus_executable = snapshot.modal_dialog is None and snapshot.blocking_state.value != "ambiguous"
        primitives.append(
            UiNavigationPrimitive(
                primitive_id="nav_focus_main_window",
                key="focus-main-window",
                label="Focus eManagerII main window",
                executable=focus_executable,
                target_hwnd=snapshot.main_window.hwnd,
                preview_payload={
                    "target_hwnd": snapshot.main_window.hwnd,
                    "target_class": snapshot.main_window.class_name,
                    "target_title": snapshot.main_window.title,
                },
                blocked_reason=None if focus_executable else snapshot.blocking_reason,
                notes=("Only reversible foreground focus is executable in lot 06.",),
            )
        )

    if snapshot.selected_panel == "Map Tree" or any(
        "map tree" in (control.title or "").casefold() for control in snapshot.relevant_controls
    ):
        primitives.append(
            UiNavigationPrimitive(
                primitive_id="nav_toggle_map_tree",
                key="toggle-map-tree",
                label="Toggle Map Tree",
                executable=False,
                preview_payload={
                    "panel": "Map Tree",
                    "current_page": snapshot.active_page_key,
                },
                blocked_reason="Preview only in lot 06.",
                notes=("Map Tree visibility is reversible but stays preview-only until approval flow exists.",),
            )
        )

    seen_page_keys: set[str] = set()
    for match in snapshot.page_matches:
        if match.key in seen_page_keys:
            continue
        seen_page_keys.add(match.key)
        primitives.append(
            UiNavigationPrimitive(
                primitive_id=f"nav_{match.key.replace(':', '_').replace('-', '_')}",
                key=f"select-page:{match.key}",
                label=f"Navigate to {match.label}",
                executable=False,
                preview_payload={
                    "page_key": match.key,
                    "page_label": match.label,
                    "evidence_level": match.evidence_level.value,
                    "cues": list(match.cues),
                },
                blocked_reason="Preview only in lot 06.",
                notes=("Page navigation remains preview-only until explicit approval gating exists.",),
            )
        )
    return tuple(primitives)