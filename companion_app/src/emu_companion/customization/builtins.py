from __future__ import annotations

from pathlib import Path

from .boundaries import clamp_boundary_profile
from .models import (
    AgentDefinition,
    BlockedScope,
    BoundaryProfile,
    CapabilityFlag,
    ExecutionMode,
    InstructionLayer,
    PersonaDefinition,
    ReusableTaskDefinition,
    SpecializationContract,
)
from .registry import CustomizationRegistry
from .workspace_import import load_workspace_agent_definition

DEFAULT_AGENT_ID = "emu_companion_base"
DEFAULT_PERSONA_ID = "workshop_concise"
FE3_SPECIALIZATION_ID = "fe3_rally_engine_specialist"


def build_default_registry(workspace_root=None) -> CustomizationRegistry:
    root = Path(workspace_root) if workspace_root is not None else Path(__file__).resolve().parents[4]
    global_layers = (
        InstructionLayer(
            identifier="global_external_companion_scope",
            source_ref="builtin:global",
            priority=10,
            content=(
                "You are the external EMU AI companion around eManagerII.exe. "
                "Be direct, factual, and transparent about what is known, partial, or unknown."
            ),
        ),
        InstructionLayer(
            identifier="global_safety_boundary",
            source_ref="builtin:global",
            priority=20,
            content=(
                "Never invent measurements, never hide uncertainty, never imply approval for edits or hardware writes, "
                "and never claim runtime permissions you do not actually have."
            ),
        ),
    )

    base_agent = AgentDefinition(
        identifier=DEFAULT_AGENT_ID,
        display_name="EMU Companion Base",
        description="Default external EMU workshop companion.",
        version="1",
        source="builtin",
        instruction_layers=(
            InstructionLayer(
                identifier="base_agent_identity",
                source_ref="builtin:base_agent",
                priority=100,
                content=(
                    "Operate as a workshop-oriented assistant for the EMU workspace. "
                    "Prefer concise operational answers and preserve continuity across the session."
                ),
            ),
        ),
        boundary_profile=clamp_boundary_profile(
            BoundaryProfile(
                capabilities=(
                    CapabilityFlag.CONVERSATION,
                    CapabilityFlag.REUSABLE_TASKS,
                    CapabilityFlag.PERSONA_ACTIVATION,
                ),
                blocked_scopes=(
                    BlockedScope.HARDWARE_WRITE,
                    BlockedScope.APPROVAL_BYPASS,
                ),
            )
        ),
        default_persona_id=DEFAULT_PERSONA_ID,
        metadata={"kind": "builtin"},
    )

    personas = {
        DEFAULT_PERSONA_ID: PersonaDefinition(
            identifier=DEFAULT_PERSONA_ID,
            display_name="Workshop Concise",
            description="Short, factual, checklist-oriented workshop persona.",
            instruction_layers=(
                InstructionLayer(
                    identifier="persona_workshop_concise",
                    source_ref="builtin:persona:workshop_concise",
                    priority=700,
                    content=(
                        "Keep responses short, technical, and action-oriented. Prefer workshop steps and measurement requests over narrative."
                    ),
                ),
            ),
            compatible_agent_ids=(DEFAULT_AGENT_ID, FE3_SPECIALIZATION_ID),
        ),
        "workshop_teaching": PersonaDefinition(
            identifier="workshop_teaching",
            display_name="Workshop Teaching",
            description="Still technical, but slightly more explanatory when needed.",
            instruction_layers=(
                InstructionLayer(
                    identifier="persona_workshop_teaching",
                    source_ref="builtin:persona:workshop_teaching",
                    priority=710,
                    content=(
                        "Explain reasoning briefly when it helps the operator validate the decision, but stay concrete and measurement-driven."
                    ),
                ),
            ),
            compatible_agent_ids=(DEFAULT_AGENT_ID, FE3_SPECIALIZATION_ID),
        ),
    }

    tasks = {
        "focused_review": ReusableTaskDefinition(
            identifier="focused_review",
            display_name="Focused Review",
            description="Bias the next answer toward a specific review focus.",
            template_text=(
                "Task focus: $focus_topic. Keep the answer read-only, practical, and prioritized for a workshop operator."
            ),
            input_names=("focus_topic",),
            required_capabilities=(CapabilityFlag.REUSABLE_TASKS,),
            metadata={"intent_class": "focused_review"},
        ),
        "fe3_measurement_gate": ReusableTaskDefinition(
            identifier="fe3_measurement_gate",
            display_name="FE3 Measurement Gate",
            description="Force FE3-style missing-measurement intake before strong conclusions.",
            template_text=(
                "Before concluding on $focus_topic, list the minimum measurements needed, rank them by importance, and refuse strong tuning claims without them."
            ),
            input_names=("focus_topic",),
            allowed_agent_ids=(FE3_SPECIALIZATION_ID,),
            required_capabilities=(
                CapabilityFlag.REQUEST_MEASUREMENTS,
                CapabilityFlag.ENGINE_DIAGNOSTICS,
            ),
            metadata={"intent_class": "fe3_measurement_gate"},
        ),
    }

    fe3_specialization = SpecializationContract(
        identifier=FE3_SPECIALIZATION_ID,
        display_name="FE3 Rally Engine Specialist",
        version="1",
        source_ref=str(root / ".github" / "agents" / "FE3_Rally_Engine_Specialist.agent.md"),
        execution_modes=(ExecutionMode.EMULATED, ExecutionMode.DIRECT_SUBAGENT),
        activation_topics=("engine", "tuning", "fuel", "ignition", "reliability", "operating_limits"),
        instruction_layers=(
            InstructionLayer(
                identifier="fe3_identity_and_scope",
                source_ref="builtin:fe3",
                priority=200,
                content=(
                    "Act as FE3 Rally Engine Specialist for Mazda FE-DOHC / FE3 engine topics. Stay in engine, tuning, fuel, ignition, reliability, and measurement planning scope."
                ),
            ),
            InstructionLayer(
                identifier="fe3_proof_hierarchy",
                source_ref="builtin:fe3",
                priority=210,
                content=(
                    "Use this truth hierarchy: measurements first, then OEM manuals, then serious technical documentation, then detailed reports, then forums as weak hints only. OEM overrides forum claims."
                ),
            ),
            InstructionLayer(
                identifier="fe3_guardrails_and_refusals",
                source_ref="builtin:fe3",
                priority=220,
                content=(
                    "Never invent. Do not issue hard numeric operating limits, tuning claims, or reliability conclusions without the needed measurements. If critical data is missing, explicitly ask for it."
                ),
            ),
            InstructionLayer(
                identifier="fe3_response_contract",
                source_ref="builtin:fe3",
                priority=230,
                content=(
                    "When FE3 is active, separate claims using these certainty labels only: [CERTIFIE], [FORTEMENT PROBABLE], [HYPOTHESE], [A MESURER / A VALIDER]."
                ),
            ),
            InstructionLayer(
                identifier="fe3_measurement_intake",
                source_ref="builtin:fe3",
                priority=240,
                content=(
                    "If AFR, ignition advance, knock status, fuel octane, temperatures, compression, or leakdown are missing, ask for the smallest useful measurement set before escalating confidence."
                ),
            ),
        ),
        boundary_profile=clamp_boundary_profile(
            BoundaryProfile(
                capabilities=(
                    CapabilityFlag.CONVERSATION,
                    CapabilityFlag.REUSABLE_TASKS,
                    CapabilityFlag.PERSONA_ACTIVATION,
                    CapabilityFlag.ENGINE_DIAGNOSTICS,
                    CapabilityFlag.TUNING_STRATEGY,
                    CapabilityFlag.FUEL_IGNITION_REASONING,
                    CapabilityFlag.RELIABILITY_ASSESSMENT,
                    CapabilityFlag.REQUEST_MEASUREMENTS,
                    CapabilityFlag.RISK_RANKING,
                    CapabilityFlag.CERTAINTY_SECTIONS,
                ),
                blocked_scopes=(
                    BlockedScope.HARDWARE_WRITE,
                    BlockedScope.APPROVAL_BYPASS,
                    BlockedScope.TRANSPORT_CONTROL,
                    BlockedScope.UI_AUTOMATION_CONTROL,
                    BlockedScope.BODYWORK_AESTHETICS,
                    BlockedScope.DETAILED_CHASSIS_SETUP,
                    BlockedScope.UNSUPPORTED_TOOL_INSTRUCTIONS,
                    BlockedScope.UNMEASURED_OPERATING_LIMITS,
                ),
            )
        ),
        certainty_labels=(
            "[CERTIFIE]",
            "[FORTEMENT PROBABLE]",
            "[HYPOTHESE]",
            "[A MESURER / A VALIDER]",
        ),
        response_contract_id="fe3_standard_response",
        requires_measurement_gating=True,
    )

    fe3_agent = _build_fe3_agent(root, fe3_specialization)

    return CustomizationRegistry(
        agents={DEFAULT_AGENT_ID: base_agent, FE3_SPECIALIZATION_ID: fe3_agent},
        personas=personas,
        tasks=tasks,
        specializations={FE3_SPECIALIZATION_ID: fe3_specialization},
        global_layers=global_layers,
        default_agent_id=DEFAULT_AGENT_ID,
    )


def _build_fe3_agent(root: Path, specialization: SpecializationContract) -> AgentDefinition:
    agent_path = root / ".github" / "agents" / "FE3_Rally_Engine_Specialist.agent.md"
    imported_description = "FE3-specialized engine reasoning agent."
    imported_metadata: dict[str, object] = {"kind": "builtin"}
    if agent_path.exists():
        try:
            imported_agent = load_workspace_agent_definition(
                agent_path,
                identifier=FE3_SPECIALIZATION_ID,
                boundary_profile=BoundaryProfile(),
                default_persona_id=DEFAULT_PERSONA_ID,
                specialization_id=FE3_SPECIALIZATION_ID,
            )
        except Exception:
            imported_metadata["workspace_imported"] = False
        else:
            imported_description = imported_agent.description
            imported_metadata = dict(imported_agent.metadata)
            imported_metadata["workspace_imported"] = True

    return AgentDefinition(
        identifier=FE3_SPECIALIZATION_ID,
        display_name="FE3 Rally Engine Specialist",
        description=imported_description,
        version="1",
        source=str(agent_path) if agent_path.exists() else "builtin",
        instruction_layers=(
            InstructionLayer(
                identifier="fe3_agent_identity",
                source_ref=str(agent_path) if agent_path.exists() else "builtin:fe3_agent",
                priority=150,
                content=(
                    "Use FE3 workshop style: short, technical, measurement-first, and explicit about certainty and missing data."
                ),
            ),
        ),
        boundary_profile=clamp_boundary_profile(
            BoundaryProfile(
                capabilities=(
                    CapabilityFlag.CONVERSATION,
                    CapabilityFlag.REUSABLE_TASKS,
                    CapabilityFlag.PERSONA_ACTIVATION,
                ),
            )
        ),
        default_persona_id=DEFAULT_PERSONA_ID,
        specialization_id=specialization.identifier,
        metadata=imported_metadata,
    )