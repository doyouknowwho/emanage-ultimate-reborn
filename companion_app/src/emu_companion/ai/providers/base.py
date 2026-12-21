from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, Protocol

from ..config import ProviderKind
from ..messages import ChatRequest, ChatResponse
from ..structured import StructuredOutputMode


@dataclass(frozen=True)
class ProviderCapabilities:
    streaming_text: bool = True
    structured_output: StructuredOutputMode = StructuredOutputMode.JSON_OBJECT


@dataclass(frozen=True)
class ProviderTextDelta:
    text: str


class LlmProvider(Protocol):
    kind: ProviderKind
    capabilities: ProviderCapabilities

    def complete(self, request: ChatRequest[Any]) -> ChatResponse[Any]: ...

    def stream(self, request: ChatRequest[Any]) -> Iterator[ProviderTextDelta | ChatResponse[Any]]: ...