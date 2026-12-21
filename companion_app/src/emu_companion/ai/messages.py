from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Generic, TypeVar

from .config import ModelSelection, ProviderKind
from .structured import StructuredOutputSpec

T = TypeVar("T")


class ChatRole(StrEnum):
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True)
class ChatMessage:
    role: ChatRole
    content: str


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class ChatRequest(Generic[T]):
    messages: Sequence[ChatMessage]
    selection: ModelSelection | None = None
    temperature: float | None = None
    max_output_tokens: int | None = None
    structured_output: StructuredOutputSpec[T] | None = None
    metadata: Mapping[str, str] = field(default_factory=dict)

    def with_selection(self, selection: ModelSelection) -> "ChatRequest[T]":
        return replace(self, selection=selection)


@dataclass(frozen=True)
class ChatResponse(Generic[T]):
    provider: ProviderKind
    model: str
    text: str
    structured: T | None = None
    finish_reason: str | None = None
    usage: TokenUsage | None = None