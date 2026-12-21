from __future__ import annotations

from dataclasses import replace

from ..customization import CustomizationRegistry, FE3_SPECIALIZATION_ID
from ..state import RecommendationDomain, UnifiedCompanionState
from ..ui_observer.models import UiObservationSnapshot
from .rules import build_fe3_recommendations
from .selectors import build_fe3_advisory_snapshot


class Fe3AdvisoryService:
    def __init__(self, *, customization_registry: CustomizationRegistry) -> None:
        self._registry = customization_registry
        self._specialization = customization_registry.get_specialization(FE3_SPECIALIZATION_ID)

    def recommend(
        self,
        state: UnifiedCompanionState,
        *,
        ui_snapshot: UiObservationSnapshot | None = None,
    ) -> tuple[object, ...]:
        snapshot = build_fe3_advisory_snapshot(state, ui_snapshot=ui_snapshot)
        source_persona_id = self._resolve_persona_id(state)
        return build_fe3_recommendations(
            snapshot,
            specialization=self._specialization,
            source_persona_id=source_persona_id,
        )

    def refresh_state(
        self,
        state: UnifiedCompanionState,
        *,
        ui_snapshot: UiObservationSnapshot | None = None,
    ) -> UnifiedCompanionState:
        recommendations = tuple(self.recommend(state, ui_snapshot=ui_snapshot))
        return replace(state, recommendations=RecommendationDomain(records=recommendations))

    def _resolve_persona_id(self, state: UnifiedCompanionState) -> str | None:
        if state.conversation.persona_ref is not None:
            try:
                persona = self._registry.get_persona(state.conversation.persona_ref.identifier)
            except Exception:
                persona = None
            if persona is not None and (
                not persona.compatible_agent_ids or FE3_SPECIALIZATION_ID in persona.compatible_agent_ids
            ):
                return persona.identifier
        default_persona = self._registry.default_persona_ref_for(FE3_SPECIALIZATION_ID)
        return default_persona.identifier if default_persona is not None else None