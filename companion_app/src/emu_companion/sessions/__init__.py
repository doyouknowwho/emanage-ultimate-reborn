from __future__ import annotations

from typing import Any

from .context import (
    AgentRef,
    ContextBundle,
    ContextPayload,
    EvidenceLevel,
    ObservationMeta,
    PersonaRef,
    SourceKind,
)
from .models import (
    ConversationSession,
    ConversationStreamEvent,
    MessageState,
    RollingSummary,
    SessionHandoff,
    SessionMessage,
    SessionResumeSnapshot,
)
from .reduction import NoopConversationPromptAugmenter, ReductionPlan, TranscriptReducer

__all__ = [
    "AgentRef",
    "ContextBundle",
    "ContextPayload",
    "ConversationService",
    "ConversationSession",
    "ConversationStreamEvent",
    "EvidenceLevel",
    "MessageState",
    "NoopConversationPromptAugmenter",
    "ObservationMeta",
    "PersonaRef",
    "ReductionPlan",
    "RollingSummary",
    "SQLiteConversationStore",
    "SessionHandoff",
    "SessionMessage",
    "SessionResumeSnapshot",
    "SourceKind",
    "SummaryBuilder",
    "SummaryPayload",
    "TranscriptReducer",
]


def __getattr__(name: str) -> Any:
    if name == "ConversationService":
        from .service import ConversationService

        return ConversationService
    if name == "SQLiteConversationStore":
        from .sqlite_store import SQLiteConversationStore

        return SQLiteConversationStore
    if name in {"SummaryBuilder", "SummaryPayload"}:
        from .summary import SummaryBuilder, SummaryPayload

        return {"SummaryBuilder": SummaryBuilder, "SummaryPayload": SummaryPayload}[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")