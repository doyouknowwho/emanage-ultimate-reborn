from __future__ import annotations


class SessionError(Exception):
    """Base exception for the session layer."""


class SessionNotFoundError(SessionError):
    """Raised when a conversation session cannot be found."""


class SessionStoreError(SessionError):
    """Raised when the store cannot persist or reload session data."""


class SessionSummaryError(SessionError):
    """Raised when summary or handoff generation fails irrecoverably."""