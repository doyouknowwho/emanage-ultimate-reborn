from __future__ import annotations


class CustomizationError(Exception):
    """Base exception for agent and persona customization failures."""


class CustomizationResolutionError(CustomizationError):
    """Raised when an agent, persona, or task activation cannot be resolved safely."""


class TaskTemplateError(CustomizationError):
    """Raised when a reusable task cannot be rendered with the provided inputs."""


class WorkspaceImportError(CustomizationError):
    """Raised when a workspace markdown definition cannot be imported."""