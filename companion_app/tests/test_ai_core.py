# pyright: reportMissingImports=false

from __future__ import annotations

from collections.abc import Iterator
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_companion.ai.config import AiConfig, ModelSelection, ProviderKind  # noqa: E402
from emu_companion.ai.core import CompanionAiCore  # noqa: E402
from emu_companion.ai.errors import ProviderHttpError  # noqa: E402
from emu_companion.ai.events import AssistantCompleted, AssistantFailed, AssistantStateChanged, AssistantTextDelta  # noqa: E402
from emu_companion.ai.messages import ChatMessage, ChatRequest, ChatResponse, ChatRole  # noqa: E402
from emu_companion.ai.presence import AssistantState  # noqa: E402
from emu_companion.ai.providers.base import ProviderCapabilities, ProviderTextDelta  # noqa: E402
from emu_companion.ai.providers.registry import ProviderRegistry  # noqa: E402
from emu_companion.ai.structured import StructuredOutputSpec  # noqa: E402


class FakeProvider:
    def __init__(self) -> None:
        self.kind = ProviderKind.MISTRAL
        self.capabilities = ProviderCapabilities(streaming_text=True)
        self.complete_response = ChatResponse(
            provider=ProviderKind.MISTRAL,
            model="mistral-small-latest",
            text="{\"answer\": \"ok\"}",
        )
        self.stream_items: list[object] = []
        self.stream_error: Exception | None = None

    def complete(self, request: ChatRequest[object]) -> ChatResponse[object]:
        _ = request
        return self.complete_response

    def stream(self, request: ChatRequest[object]) -> Iterator[object]:
        _ = request
        if self.stream_error is not None:
            raise self.stream_error
        return iter(self.stream_items)


class AiCoreTests(unittest.TestCase):
    def test_stream_emits_state_changes_text_deltas_and_completion(self) -> None:
        provider = FakeProvider()
        provider.stream_items = [
            ProviderTextDelta("Hel"),
            ProviderTextDelta("lo"),
            ChatResponse(
                provider=ProviderKind.MISTRAL,
                model="mistral-small-latest",
                text="Hello",
                finish_reason="stop",
            ),
        ]
        registry = ProviderRegistry({ProviderKind.MISTRAL: provider})
        core = CompanionAiCore(config=AiConfig.default(), registry=registry)

        events = list(
            core.stream(
                ChatRequest(
                    messages=[ChatMessage(role=ChatRole.USER, content="hi")],
                )
            )
        )

        self.assertEqual(
            [event.state for event in events if isinstance(event, AssistantStateChanged)],
            [AssistantState.THINKING, AssistantState.SPEAKING, AssistantState.IDLE],
        )
        self.assertEqual(
            [event.text for event in events if isinstance(event, AssistantTextDelta)],
            ["Hel", "lo"],
        )
        self.assertEqual(
            [event.response.text for event in events if isinstance(event, AssistantCompleted)],
            ["Hello"],
        )

    def test_stream_moves_to_error_then_idle_when_provider_fails(self) -> None:
        provider = FakeProvider()
        provider.stream_error = ProviderHttpError(500, "boom")
        registry = ProviderRegistry({ProviderKind.MISTRAL: provider})
        core = CompanionAiCore(config=AiConfig.default(), registry=registry)

        events = list(
            core.stream(
                ChatRequest(
                    messages=[ChatMessage(role=ChatRole.USER, content="hi")],
                )
            )
        )

        self.assertEqual(
            [event.state for event in events if isinstance(event, AssistantStateChanged)],
            [AssistantState.THINKING, AssistantState.ERROR, AssistantState.IDLE],
        )
        self.assertEqual(len([event for event in events if isinstance(event, AssistantFailed)]), 1)

    def test_complete_decodes_structured_output(self) -> None:
        provider = FakeProvider()
        registry = ProviderRegistry({ProviderKind.MISTRAL: provider})
        core = CompanionAiCore(config=AiConfig.default(), registry=registry)

        response = core.complete(
            ChatRequest(
                messages=[ChatMessage(role=ChatRole.USER, content="hi")],
                selection=ModelSelection(ProviderKind.MISTRAL, "mistral-small-latest"),
                structured_output=StructuredOutputSpec(
                    name="answer",
                    decoder=lambda payload: str(payload["answer"]),
                ),
            )
        )

        self.assertEqual(response.structured, "ok")