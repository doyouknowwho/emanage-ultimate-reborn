from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum


class CapabilityFlag(StrEnum):
    CONVERSATION = "conversation"
    REUSABLE_TASKS = "reusable_tasks"
    PERSONA_ACTIVATION = "persona_activation"
    ENGINE_DIAGNOSTICS = "engine_diagnostics"
    TUNING_STRATEGY = "tuning_strategy"
    FUEL_IGNITION_REASONING = "fuel_ignition_reasoning"
    RELIABILITY_ASSESSMENT = "reliability_assessment"
    REQUEST_MEASUREMENTS = "request_measurements"
    RISK_RANKING = "risk_ranking"
    CERTAINTY_SECTIONS = "certainty_sections"


class BlockedScope(StrEnum):
    HARDWARE_WRITE = "hardware_write"
    APPROVAL_BYPASS = "approval_bypass"
    TRANSPORT_CONTROL = "transport_control"
    UI_AUTOMATION_CONTROL = "ui_automation_control"
    BODYWORK_AESTHETICS = "bodywork_or_aesthetic_advice"
    DETAILED_CHASSIS_SETUP = "detailed_chassis_setup_except_power_impact"
    UNSUPPORTED_TOOL_INSTRUCTIONS = "unsupported_tool_instructions"
    UNMEASURED_OPERATING_LIMITS = "unmeasured_operating_limits"


class ExecutionMode(StrEnum):
    DIRECT_SUBAGENT = "direct_subagent"
    EMULATED = "emulated"


@dataclass(frozen=True)
class InstructionLayer:
    identifier: str
    source_ref: str
    priority: int
    content: str


@dataclass(frozen=True)
class BoundaryProfile:
    capabilities: tuple[CapabilityFlag, ...] = field(default_factory=tuple)
    blocked_scopes: tuple[BlockedScope, ...] = field(default_factory=tuple)
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class SpecializationContract:
    identifier: str
    display_name: str
    version: str
    source_ref: str
    execution_modes: tuple[ExecutionMode, ...]
    activation_topics: tuple[str, ...]
    instruction_layers: tuple[InstructionLayer, ...]
    boundary_profile: BoundaryProfile
    certainty_labels: tuple[str, ...]
    response_contract_id: str
    requires_measurement_gating: bool = False
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class AgentDefinition:
    identifier: str
    display_name: str
    description: str
    version: str
    source: str
    instruction_layers: tuple[InstructionLayer, ...]
    boundary_profile: BoundaryProfile
    default_persona_id: str | None = None
    default_task_ids: tuple[str, ...] = field(default_factory=tuple)
    specialization_id: str | None = None
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class PersonaDefinition:
    identifier: str
    display_name: str
    description: str
    instruction_layers: tuple[InstructionLayer, ...]
    compatible_agent_ids: tuple[str, ...] = field(default_factory=tuple)
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class ReusableTaskDefinition:
    identifier: str
    display_name: str
    description: str
    template_text: str
    input_names: tuple[str, ...] = field(default_factory=tuple)
    allowed_agent_ids: tuple[str, ...] = field(default_factory=tuple)
    required_capabilities: tuple[CapabilityFlag, ...] = field(default_factory=tuple)
    metadata: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class ResolvedCustomization:
    agent: AgentDefinition
    persona: PersonaDefinition | None
    tasks: tuple[ReusableTaskDefinition, ...]
    specialization: SpecializationContract | None
    effective_boundary: BoundaryProfile

    @property
    def active_task_ids(self) -> tuple[str, ...]:
        return tuple(task.identifier for task in self.tasks)


def sorted_layers(layers: Sequence[InstructionLayer]) -> tuple[InstructionLayer, ...]:
    return tuple(sorted(layers, key=lambda layer: (layer.priority, layer.identifier)))