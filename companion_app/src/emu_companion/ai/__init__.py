from __future__ import annotations

from .config import AiConfig, ModelSelection, ProviderConfig, ProviderKind, ResolvedProviderConfig, load_ai_config
from .core import CompanionAiCore, build_default_ai_core
from .events import (
    AssistantCompleted,
    AssistantFailed,
    AssistantStateChanged,
    AssistantStructuredReady,
    AssistantTextDelta,
)
from .messages import ChatMessage, ChatRequest, ChatResponse, ChatRole, TokenUsage
from .presence import AssistantPresenceMachine, AssistantState
from .structured import StructuredOutputMode, StructuredOutputSpec

__all__ = [
    "AiConfig",
    "AssistantCompleted",
    "AssistantFailed",
    "AssistantPresenceMachine",
    "AssistantState",
    "AssistantStateChanged",
    "AssistantStructuredReady",
    "AssistantTextDelta",
    "ChatMessage",
    "ChatRequest",
    "ChatResponse",
    "ChatRole",
    "CompanionAiCore",
    "ModelSelection",
    "ProviderConfig",
    "ProviderKind",
    "ResolvedProviderConfig",
    "StructuredOutputMode",
    "StructuredOutputSpec",
    "TokenUsage",
    "build_default_ai_core",
    "load_ai_config",
]