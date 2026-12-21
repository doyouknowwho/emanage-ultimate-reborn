from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import Any, TypeVar

from .config import AiConfig
from .events import (
    AssistantCompleted,
    AssistantFailed,
    AssistantStateChanged,
    AssistantStructuredReady,
    AssistantTextDelta,
)
from .errors import ProviderProtocolError
from .messages import ChatRequest, ChatResponse
from .presence import AssistantPresenceMachine, AssistantState
from .providers.base import ProviderTextDelta
from .providers.http_transport import HttpTransport
from .providers.registry import ProviderRegistry
from .structured import StructuredOutputSpec

T = TypeVar("T")


class CompanionAiCore:
    def __init__(self, *, config: AiConfig, registry: ProviderRegistry) -> None:
        self._config = config
        self._registry = registry

    @property
    def default_selection(self):
        return self._config.default_selection

    def complete(self, request: ChatRequest[T]) -> ChatResponse[T]:
        resolved_request = self._resolve_request(request)
        provider = self._registry.get(resolved_request.selection.provider)
        response = provider.complete(resolved_request)
        return self._apply_structured_output(response, resolved_request.structured_output)

    def stream(self, request: ChatRequest[T]) -> Iterator[object]:
        resolved_request = self._resolve_request(request)
        provider = self._registry.get(resolved_request.selection.provider)
        machine = AssistantPresenceMachine()

        yield self._transition(machine, AssistantState.THINKING)

        speaking_started = False
        final_response: ChatResponse[T] | None = None
        try:
            if not provider.capabilities.streaming_text:
                response = self.complete(resolved_request)
                if response.text:
                    yield self._transition(machine, AssistantState.SPEAKING)
                    yield AssistantTextDelta(response.text)
                if response.structured is not None:
                    yield AssistantStructuredReady(response.structured)
                yield AssistantCompleted(response)
                yield self._transition(machine, AssistantState.IDLE)
                return

            for item in provider.stream(resolved_request):
                if isinstance(item, ProviderTextDelta):
                    if item.text and not speaking_started:
                        yield self._transition(machine, AssistantState.SPEAKING)
                        speaking_started = True
                    if item.text:
                        yield AssistantTextDelta(item.text)
                    continue

                final_response = self._apply_structured_output(item, resolved_request.structured_output)
                if final_response.text and not speaking_started:
                    yield self._transition(machine, AssistantState.SPEAKING)
                    yield AssistantTextDelta(final_response.text)
                    speaking_started = True
                if final_response.structured is not None:
                    yield AssistantStructuredReady(final_response.structured)
                yield AssistantCompleted(final_response)

            if final_response is None:
                raise ProviderProtocolError("Provider stream ended without a final response.")

            yield self._transition(machine, AssistantState.IDLE)
        except Exception as exc:
            if machine.can_transition_to(AssistantState.ERROR):
                yield self._transition(machine, AssistantState.ERROR, detail=str(exc))
            yield AssistantFailed(exc)
            if machine.can_transition_to(AssistantState.IDLE):
                yield self._transition(machine, AssistantState.IDLE)

    def _resolve_request(self, request: ChatRequest[T]) -> ChatRequest[T]:
        selection = request.selection or self._config.default_selection
        self._registry.get(selection.provider)
        return request.with_selection(selection)

    def _apply_structured_output(
        self,
        response: ChatResponse[Any],
        structured_output: StructuredOutputSpec[T] | None,
    ) -> ChatResponse[T]:
        if structured_output is None:
            return response
        structured_value = structured_output.decode_text(response.text)
        return replace(response, structured=structured_value)

    def _transition(
        self,
        machine: AssistantPresenceMachine,
        state: AssistantState,
        *,
        detail: str | None = None,
    ) -> AssistantStateChanged:
        machine.transition_to(state)
        return AssistantStateChanged(state=state, detail=detail)


def build_default_ai_core(
    *,
    config: AiConfig | None = None,
    env: dict[str, str] | None = None,
    transport: HttpTransport | None = None,
) -> CompanionAiCore:
    resolved_config = config or AiConfig.default()
    registry = ProviderRegistry.build_default(config=resolved_config, env=env, transport=transport)
    return CompanionAiCore(config=resolved_config, registry=registry)