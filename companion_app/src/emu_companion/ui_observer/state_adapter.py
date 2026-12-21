from __future__ import annotations

from dataclasses import replace
from uuid import uuid4

from ..sessions.context import ObservationMeta, SourceKind
from ..state import PendingActionRecord, UnifiedCompanionState, confidence_from_evidence
from ..state.models import ActionClass, ActionLifecycleState, LegacyUiDomain, LegacyUiSnapshot, StateObservation
from .models import UiNavigationPrimitive, UiObservationSnapshot


def adapt_ui_snapshot(snapshot: UiObservationSnapshot) -> StateObservation:
    modal_label = snapshot.modal_dialog.kind if snapshot.modal_dialog is not None else None
    return StateObservation(
        observation_id=f"ui_snapshot_{uuid4().hex}",
        value=LegacyUiSnapshot(
            main_window_presence=_main_window_presence(snapshot),
            active_page_key=snapshot.active_page_key,
            active_page_label=snapshot.active_page_label,
            modal_dialog=modal_label,
            selected_panel=snapshot.selected_panel,
            blocking_state=snapshot.blocking_state,
            blocking_reason=snapshot.blocking_reason,
        ),
        meta=ObservationMeta(
            source_kind=SourceKind.UI_OBSERVER,
            source_ref=snapshot.source_ref,
            observed_at=snapshot.observed_at,
            freshness_ms=snapshot.freshness_ms,
            evidence_level=snapshot.evidence_level,
            notes="; ".join(snapshot.notes) if snapshot.notes else None,
        ),
        confidence=confidence_from_evidence(
            snapshot.evidence_level,
            basis=(snapshot.backend_name,),
            missing_inputs=snapshot.fragile_areas,
        ),
    )


def apply_ui_snapshot(state: UnifiedCompanionState, snapshot: UiObservationSnapshot) -> UnifiedCompanionState:
    return replace(state, legacy_ui=LegacyUiDomain(snapshot=adapt_ui_snapshot(snapshot)))


def navigation_preview_to_action(primitive: UiNavigationPrimitive, *, created_at: str) -> PendingActionRecord:
    risk_label = "low" if primitive.reversible else "medium"
    justification = primitive.blocked_reason or "Reversible navigation preview generated from the legacy UI observer."
    return PendingActionRecord(
        action_id=f"action_{uuid4().hex}",
        action_class=ActionClass.NAVIGATE,
        lifecycle_state=ActionLifecycleState.PREVIEW_READY,
        created_at=created_at,
        preview_payload={
            "primitive_id": primitive.primitive_id,
            "primitive_key": primitive.key,
            "label": primitive.label,
            "target_hwnd": primitive.target_hwnd,
            "executable": primitive.executable,
            "blocked_reason": primitive.blocked_reason,
            "preview": dict(primitive.preview_payload),
        },
        justification=justification,
        risk_label=risk_label,
    )


def _main_window_presence(snapshot: UiObservationSnapshot):
    from ..state.models import ConnectionStatus

    if snapshot.main_window is None:
        return ConnectionStatus.DISCONNECTED
    return ConnectionStatus.CONNECTED