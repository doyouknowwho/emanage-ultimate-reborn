from __future__ import annotations


class CompanionAiError(Exception):
    """Base exception for the companion AI core."""


class AiConfigError(CompanionAiError):
    """Raised when the AI configuration is invalid."""


class ProviderSelectionError(AiConfigError):
    """Raised when a provider cannot be selected or resolved."""


class ProviderAuthError(CompanionAiError):
    """Raised when provider authentication is missing or rejected."""


class ProviderHttpError(CompanionAiError):
    """Raised when the HTTP transport returns an unsuccessful response."""

    def __init__(self, status_code: int, message: str, body: bytes | None = None) -> None:
        self.status_code = status_code
        self.body = body
        super().__init__(message)


class ProviderProtocolError(CompanionAiError):
    """Raised when a provider returns an unexpected payload shape."""


class StreamDecodingError(CompanionAiError):
    """Raised when a streaming payload cannot be decoded."""


class StructuredOutputError(CompanionAiError):
    """Raised when structured output cannot be parsed or validated."""


class InvalidAssistantStateTransition(CompanionAiError):
    """Raised when the presence state machine receives an invalid transition."""