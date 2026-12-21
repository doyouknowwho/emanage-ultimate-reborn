from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, TypeVar

from .messages import ChatResponse
from .presence import AssistantState

T = TypeVar("T")


@dataclass(frozen=True)
class AssistantStateChanged:
    state: AssistantState
    detail: str | None = None


@dataclass(frozen=True)
class AssistantTextDelta:
    text: str


@dataclass(frozen=True)
class AssistantStructuredReady(Generic[T]):
    value: T


@dataclass(frozen=True)
class AssistantCompleted(Generic[T]):
    response: ChatResponse[T]


@dataclass(frozen=True)
class AssistantFailed:
    error: Exception