from __future__ import annotations

from collections.abc import Iterable, Sequence

from .models import BlockedScope, BoundaryProfile, CapabilityFlag, ReusableTaskDefinition

_BASE_BLOCKED_SCOPES = (
    BlockedScope.HARDWARE_WRITE,
    BlockedScope.APPROVAL_BYPASS,
)


def clamp_boundary_profile(profile: BoundaryProfile) -> BoundaryProfile:
    capabilities = _dedupe_enum_values(profile.capabilities)
    blocked_scopes = _dedupe_enum_values((*profile.blocked_scopes, *_BASE_BLOCKED_SCOPES))
    return BoundaryProfile(
        capabilities=tuple(capabilities),
        blocked_scopes=tuple(blocked_scopes),
        metadata=dict(profile.metadata),
    )


def merge_boundary_profiles(*profiles: BoundaryProfile | None) -> BoundaryProfile:
    capabilities: list[CapabilityFlag] = []
    blocked_scopes: list[BlockedScope] = []
    metadata: dict[str, object] = {}
    for profile in profiles:
        if profile is None:
            continue
        capabilities.extend(profile.capabilities)
        blocked_scopes.extend(profile.blocked_scopes)
        metadata.update(profile.metadata)
    return clamp_boundary_profile(
        BoundaryProfile(
            capabilities=tuple(capabilities),
            blocked_scopes=tuple(blocked_scopes),
            metadata=metadata,
        )
    )


def ensure_task_capabilities(
    tasks: Sequence[ReusableTaskDefinition],
    boundary: BoundaryProfile,
) -> None:
    available = set(boundary.capabilities)
    for task in tasks:
        missing = [capability for capability in task.required_capabilities if capability not in available]
        if missing:
            missing_text = ", ".join(capability.value for capability in missing)
            raise ValueError(
                f"Task '{task.identifier}' requires capabilities not available in the effective boundary: {missing_text}."
            )


def runtime_safe_tool_hints(raw_tools: Sequence[object]) -> tuple[str, ...]:
    hints: list[str] = []
    for item in raw_tools:
        if not isinstance(item, str):
            continue
        normalized = item.strip().lower()
        if normalized in {"read", "search"}:
            hints.append(normalized)
    return tuple(dict.fromkeys(hints))


def task_intent_class(task: ReusableTaskDefinition) -> str:
    raw_value = task.metadata.get("intent_class")
    if isinstance(raw_value, str) and raw_value:
        return raw_value
    return task.identifier


def _dedupe_enum_values(values: Iterable[CapabilityFlag | BlockedScope]) -> list[CapabilityFlag | BlockedScope]:
    seen: set[str] = set()
    result: list[CapabilityFlag | BlockedScope] = []
    for value in values:
        if value.value in seen:
            continue
        seen.add(value.value)
        result.append(value)
    return result