from __future__ import annotations

from collections.abc import Mapping, Sequence

from ..sessions.context import AgentRef, PersonaRef
from .boundaries import ensure_task_capabilities, merge_boundary_profiles
from .errors import CustomizationResolutionError
from .models import AgentDefinition, InstructionLayer, PersonaDefinition, ResolvedCustomization, ReusableTaskDefinition, SpecializationContract


class CustomizationRegistry:
    def __init__(
        self,
        *,
        agents: Mapping[str, AgentDefinition] | None = None,
        personas: Mapping[str, PersonaDefinition] | None = None,
        tasks: Mapping[str, ReusableTaskDefinition] | None = None,
        specializations: Mapping[str, SpecializationContract] | None = None,
        global_layers: Sequence[InstructionLayer] = (),
        default_agent_id: str,
    ) -> None:
        self._agents = dict(agents or {})
        self._personas = dict(personas or {})
        self._tasks = dict(tasks or {})
        self._specializations = dict(specializations or {})
        self._global_layers = tuple(global_layers)
        self._default_agent_id = default_agent_id

    @property
    def global_layers(self) -> tuple[InstructionLayer, ...]:
        return self._global_layers

    @property
    def default_agent_id(self) -> str:
        return self._default_agent_id

    def default_agent_ref(self) -> AgentRef:
        agent = self.get_agent(self._default_agent_id)
        return AgentRef(identifier=agent.identifier, display_name=agent.display_name, version=agent.version)

    def default_persona_ref_for(self, agent_identifier: str) -> PersonaRef | None:
        agent = self.get_agent(agent_identifier)
        if agent.default_persona_id is None:
            return None
        persona = self.get_persona(agent.default_persona_id)
        return PersonaRef(identifier=persona.identifier, display_name=persona.display_name)

    def list_agents(self) -> tuple[AgentDefinition, ...]:
        return tuple(sorted(self._agents.values(), key=lambda agent: (agent.display_name.casefold(), agent.identifier)))

    def list_personas(self, *, agent_identifier: str | None = None) -> tuple[PersonaDefinition, ...]:
        personas = list(self._personas.values())
        if agent_identifier is not None:
            personas = [
                persona
                for persona in personas
                if not persona.compatible_agent_ids or agent_identifier in persona.compatible_agent_ids
            ]
        return tuple(sorted(personas, key=lambda persona: (persona.display_name.casefold(), persona.identifier)))

    def list_tasks(self) -> tuple[ReusableTaskDefinition, ...]:
        return tuple(sorted(self._tasks.values(), key=lambda task: (task.display_name.casefold(), task.identifier)))

    def list_specializations(self) -> tuple[SpecializationContract, ...]:
        return tuple(
            sorted(self._specializations.values(), key=lambda specialization: (specialization.display_name.casefold(), specialization.identifier))
        )

    def get_agent(self, identifier: str) -> AgentDefinition:
        try:
            return self._agents[identifier]
        except KeyError as exc:
            raise CustomizationResolutionError(f"Unknown agent '{identifier}'.") from exc

    def get_persona(self, identifier: str) -> PersonaDefinition:
        try:
            return self._personas[identifier]
        except KeyError as exc:
            raise CustomizationResolutionError(f"Unknown persona '{identifier}'.") from exc

    def get_task(self, identifier: str) -> ReusableTaskDefinition:
        try:
            return self._tasks[identifier]
        except KeyError as exc:
            raise CustomizationResolutionError(f"Unknown reusable task '{identifier}'.") from exc

    def get_specialization(self, identifier: str) -> SpecializationContract:
        try:
            return self._specializations[identifier]
        except KeyError as exc:
            raise CustomizationResolutionError(f"Unknown specialization '{identifier}'.") from exc

    def resolve(
        self,
        *,
        agent_ref: AgentRef | None = None,
        persona_ref: PersonaRef | None = None,
        task_ids: Sequence[str] = (),
    ) -> ResolvedCustomization:
        agent_identifier = agent_ref.identifier if agent_ref is not None else self._default_agent_id
        agent = self.get_agent(agent_identifier)

        if persona_ref is not None:
            persona = self.get_persona(persona_ref.identifier)
        elif agent.default_persona_id is not None:
            persona = self.get_persona(agent.default_persona_id)
        else:
            persona = None

        if persona is not None and persona.compatible_agent_ids and agent.identifier not in persona.compatible_agent_ids:
            allowed = ", ".join(persona.compatible_agent_ids)
            raise CustomizationResolutionError(
                f"Persona '{persona.identifier}' is not compatible with agent '{agent.identifier}'. Allowed agents: {allowed}."
            )

        tasks: list[ReusableTaskDefinition] = []
        resolved_task_ids = tuple(task_ids) if task_ids else agent.default_task_ids
        for task_id in resolved_task_ids:
            task = self.get_task(task_id)
            if task.allowed_agent_ids and agent.identifier not in task.allowed_agent_ids:
                allowed = ", ".join(task.allowed_agent_ids)
                raise CustomizationResolutionError(
                    f"Task '{task.identifier}' is not allowed for agent '{agent.identifier}'. Allowed agents: {allowed}."
                )
            tasks.append(task)

        specialization = self.get_specialization(agent.specialization_id) if agent.specialization_id else None
        effective_boundary = merge_boundary_profiles(
            agent.boundary_profile,
            specialization.boundary_profile if specialization is not None else None,
        )
        try:
            ensure_task_capabilities(tasks, effective_boundary)
        except ValueError as exc:
            raise CustomizationResolutionError(str(exc)) from exc

        return ResolvedCustomization(
            agent=agent,
            persona=persona,
            tasks=tuple(tasks),
            specialization=specialization,
            effective_boundary=effective_boundary,
        )

    @classmethod
    def build_default(cls, workspace_root=None) -> "CustomizationRegistry":
        from .builtins import build_default_registry

        return build_default_registry(workspace_root=workspace_root)