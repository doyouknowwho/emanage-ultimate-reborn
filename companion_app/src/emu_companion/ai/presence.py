from __future__ import annotations

from enum import StrEnum

from .errors import InvalidAssistantStateTransition


class AssistantState(StrEnum):
    IDLE = "idle"
    THINKING = "thinking"
    OBSERVING_ENGINE = "observing-engine"
    SPEAKING = "speaking"
    AWAITING_APPROVAL = "awaiting-approval"
    ACTING = "acting"
    ERROR = "error"


_ALLOWED_TRANSITIONS: dict[AssistantState, frozenset[AssistantState]] = {
    AssistantState.IDLE: frozenset(
        {
            AssistantState.THINKING,
            AssistantState.OBSERVING_ENGINE,
            AssistantState.AWAITING_APPROVAL,
            AssistantState.ACTING,
            AssistantState.ERROR,
        }
    ),
    AssistantState.THINKING: frozenset(
        {
            AssistantState.SPEAKING,
            AssistantState.AWAITING_APPROVAL,
            AssistantState.ACTING,
            AssistantState.IDLE,
            AssistantState.ERROR,
        }
    ),
    AssistantState.OBSERVING_ENGINE: frozenset(
        {
            AssistantState.THINKING,
            AssistantState.IDLE,
            AssistantState.ERROR,
        }
    ),
    AssistantState.SPEAKING: frozenset(
        {
            AssistantState.THINKING,
            AssistantState.AWAITING_APPROVAL,
            AssistantState.ACTING,
            AssistantState.IDLE,
            AssistantState.ERROR,
        }
    ),
    AssistantState.AWAITING_APPROVAL: frozenset(
        {
            AssistantState.THINKING,
            AssistantState.ACTING,
            AssistantState.IDLE,
            AssistantState.ERROR,
        }
    ),
    AssistantState.ACTING: frozenset(
        {
            AssistantState.THINKING,
            AssistantState.IDLE,
            AssistantState.ERROR,
        }
    ),
    AssistantState.ERROR: frozenset(
        {
            AssistantState.IDLE,
            AssistantState.THINKING,
        }
    ),
}


class AssistantPresenceMachine:
    def __init__(self, initial_state: AssistantState = AssistantState.IDLE) -> None:
        self._state = initial_state

    @property
    def state(self) -> AssistantState:
        return self._state

    def can_transition_to(self, target: AssistantState) -> bool:
        if target == self._state:
            return True
        return target in _ALLOWED_TRANSITIONS[self._state]

    def transition_to(self, target: AssistantState) -> AssistantState:
        if target == self._state:
            return self._state
        if not self.can_transition_to(target):
            raise InvalidAssistantStateTransition(
                f"Cannot transition assistant state from '{self._state.value}' to '{target.value}'."
            )
        self._state = target
        return self._state