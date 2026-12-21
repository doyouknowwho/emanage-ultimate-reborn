# pyright: reportMissingImports=false

from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.errors import InvalidAssistantStateTransition  # noqa: E402
from emu_companion.ai.presence import AssistantPresenceMachine, AssistantState  # noqa: E402


class PresenceTests(unittest.TestCase):
    def test_assistant_state_values_match_contract(self) -> None:
        self.assertEqual(
            [state.value for state in AssistantState],
            [
                "idle",
                "thinking",
                "observing-engine",
                "speaking",
                "awaiting-approval",
                "acting",
                "error",
            ],
        )

    def test_presence_machine_rejects_invalid_transition(self) -> None:
        machine = AssistantPresenceMachine()

        with self.assertRaises(InvalidAssistantStateTransition):
            machine.transition_to(AssistantState.SPEAKING)

    def test_presence_machine_allows_streaming_happy_path(self) -> None:
        machine = AssistantPresenceMachine()

        machine.transition_to(AssistantState.THINKING)
        machine.transition_to(AssistantState.SPEAKING)
        machine.transition_to(AssistantState.IDLE)

        self.assertEqual(machine.state, AssistantState.IDLE)