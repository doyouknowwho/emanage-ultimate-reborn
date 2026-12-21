from __future__ import annotations

from dataclasses import replace

from ..state import ActionLifecycleState, PendingActionsDomain, PendingActionRecord, UnifiedCompanionState


_TERMINAL_STATES = {
    ActionLifecycleState.DENIED,
    ActionLifecycleState.COMPLETED,
    ActionLifecycleState.FAILED,
    ActionLifecycleState.EXPIRED,
}


def find_action(state: UnifiedCompanionState, action_id: str) -> PendingActionRecord | None:
    for record in state.pending_actions.records:
        if record.action_id == action_id:
            return record
    return None


def replace_action(state: UnifiedCompanionState, action: PendingActionRecord) -> UnifiedCompanionState:
    records = [record for record in state.pending_actions.records if record.action_id != action.action_id]
    records.append(action)
    return replace(state, pending_actions=PendingActionsDomain(records=tuple(records)))


def append_action(state: UnifiedCompanionState, action: PendingActionRecord) -> UnifiedCompanionState:
    return replace(
        state,
        pending_actions=PendingActionsDomain(records=(*state.pending_actions.records, action)),
    )


def find_active_by_dedupe(state: UnifiedCompanionState, dedupe_key: str | None) -> PendingActionRecord | None:
    if dedupe_key is None:
        return None
    for record in state.pending_actions.records:
        if record.dedupe_key == dedupe_key and not is_terminal(record):
            return record
    return None


def is_terminal(action: PendingActionRecord) -> bool:
    return action.lifecycle_state in _TERMINAL_STATES