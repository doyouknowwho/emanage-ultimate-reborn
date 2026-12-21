from __future__ import annotations

from ..sessions.context import EvidenceLevel
from .models import (
    ActionLifecycleState,
    ConnectionStatus,
    LiveConstantDefinition,
    LiveConstantValue,
    PendingActionRecord,
    StateObservation,
    UnifiedCompanionState,
)


def select_box_connection(state: UnifiedCompanionState) -> ConnectionStatus:
    if state.transport.status is None:
        return ConnectionStatus.UNKNOWN
    return state.transport.status.value.device_connection


def select_original_software_connection(state: UnifiedCompanionState) -> ConnectionStatus:
    if state.legacy_ui.snapshot is not None:
        value = state.legacy_ui.snapshot.value.main_window_presence
        if value != ConnectionStatus.UNKNOWN:
            return value
    if state.transport.status is None:
        return ConnectionStatus.UNKNOWN
    return state.transport.status.value.original_software_connection


def select_active_page(state: UnifiedCompanionState) -> str | None:
    if state.legacy_ui.snapshot is None:
        return None
    snapshot = state.legacy_ui.snapshot.value
    return snapshot.active_page_key or snapshot.active_page_label


def select_available_live_constants(state: UnifiedCompanionState) -> tuple[StateObservation, ...]:
    return tuple(
        observation
        for observation in state.runtime.catalog
        if isinstance(observation.value, LiveConstantDefinition) and observation.value.availability.value == "live"
    )


def select_runtime_value(state: UnifiedCompanionState, constant_key: str) -> StateObservation | None:
    for observation in state.runtime.constants:
        if isinstance(observation.value, LiveConstantValue) and observation.value.constant_key == constant_key:
            return observation
    return None


def select_runtime_values_at_or_above(
    state: UnifiedCompanionState,
    evidence_level: EvidenceLevel,
) -> tuple[StateObservation, ...]:
    rank = {
        EvidenceLevel.RAW: 0,
        EvidenceLevel.PARTIAL: 1,
        EvidenceLevel.RELIABLE: 2,
    }
    minimum = rank[evidence_level]
    return tuple(
        observation
        for observation in state.runtime.constants
        if rank[observation.meta.evidence_level] >= minimum
    )


def select_pending_approval_actions(state: UnifiedCompanionState) -> tuple[PendingActionRecord, ...]:
    return tuple(
        record
        for record in state.pending_actions.records
        if record.lifecycle_state
        in {
            ActionLifecycleState.PREVIEW_READY,
            ActionLifecycleState.AWAITING_APPROVAL,
            ActionLifecycleState.ALLOWED_ONCE,
            ActionLifecycleState.EXECUTING,
        }
    )