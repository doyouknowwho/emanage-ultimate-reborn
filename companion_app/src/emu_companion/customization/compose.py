from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from string import Template

from ..ai.messages import ChatMessage, ChatRole
from ..sessions.context import ContextBundle, EvidenceLevel
from .boundaries import task_intent_class
from .errors import TaskTemplateError
from .models import InstructionLayer, ResolvedCustomization, SpecializationContract, sorted_layers
from .registry import CustomizationRegistry


@dataclass(frozen=True)
class ComposedInstructions:
    system_message: ChatMessage
    active_instruction_layer_ids: tuple[str, ...]
    source_refs: tuple[str, ...]
    metadata: Mapping[str, object]


class InstructionComposer:
    def __init__(self, registry: CustomizationRegistry) -> None:
        self._registry = registry

    def compose(
        self,
        *,
        resolved: ResolvedCustomization,
        context_bundle: ContextBundle | None = None,
        task_inputs: Mapping[str, str] | None = None,
    ) -> ComposedInstructions:
        layers = list(sorted_layers(self._registry.global_layers))
        layers.extend(sorted_layers(resolved.agent.instruction_layers))
        if resolved.specialization is not None:
            layers.extend(sorted_layers(resolved.specialization.instruction_layers))
        if resolved.persona is not None:
            layers.extend(sorted_layers(resolved.persona.instruction_layers))
        task_layers = self._render_task_layers(resolved, task_inputs or {})
        layers.extend(task_layers)

        boundary_section = self._render_boundary_section(resolved)
        system_sections = [layer.content.strip() for layer in layers if layer.content.strip()]
        if boundary_section:
            system_sections.append(boundary_section)
        system_message = ChatMessage(role=ChatRole.SYSTEM, content="\n\n".join(system_sections))

        source_refs = tuple(dict.fromkeys([layer.source_ref for layer in layers] + _context_source_refs(context_bundle)))
        metadata = {
            "active_agent_id": resolved.agent.identifier,
            "active_persona_id": resolved.persona.identifier if resolved.persona is not None else None,
            "active_task_ids": list(resolved.active_task_ids),
            "specialization_id": resolved.specialization.identifier if resolved.specialization is not None else None,
            "specialization_version": resolved.specialization.version if resolved.specialization is not None else None,
            "execution_mode": self._execution_mode(resolved.specialization),
            "intent_class": task_intent_class(resolved.tasks[0]) if resolved.tasks else "general_chat",
            "active_instruction_block_ids": [layer.identifier for layer in layers],
            "source_refs": list(source_refs),
            "capabilities": [capability.value for capability in resolved.effective_boundary.capabilities],
            "blocked_scopes": [scope.value for scope in resolved.effective_boundary.blocked_scopes],
            "context_bundle_id": context_bundle.bundle_id if context_bundle is not None else None,
            "consumed_evidence_levels": [level.value for level in _context_evidence_levels(context_bundle)],
            "certainty_labels_available": list(resolved.specialization.certainty_labels) if resolved.specialization is not None else [],
            "certainty_labels_emitted": [],
            "missing_measurements": [],
            "guardrail_state": self._guardrail_state(resolved.specialization),
            "guardrail_reasons": self._guardrail_reasons(resolved.specialization),
        }
        return ComposedInstructions(
            system_message=system_message,
            active_instruction_layer_ids=tuple(layer.identifier for layer in layers),
            source_refs=source_refs,
            metadata=metadata,
        )

    def _render_task_layers(
        self,
        resolved: ResolvedCustomization,
        task_inputs: Mapping[str, str],
    ) -> list[InstructionLayer]:
        rendered_layers: list[InstructionLayer] = []
        for index, task in enumerate(resolved.tasks, start=1):
            missing_inputs = [name for name in task.input_names if name not in task_inputs]
            if missing_inputs:
                missing_text = ", ".join(missing_inputs)
                raise TaskTemplateError(
                    f"Task '{task.identifier}' is missing required inputs: {missing_text}."
                )
            content = Template(task.template_text).safe_substitute(task_inputs)
            rendered_layers.append(
                InstructionLayer(
                    identifier=f"task_{task.identifier}_{index}",
                    source_ref=str(task.metadata.get("source_ref", f"task:{task.identifier}")),
                    priority=900 + index,
                    content=content,
                )
            )
        return rendered_layers

    def _render_boundary_section(self, resolved: ResolvedCustomization) -> str:
        lines = ["Runtime boundary profile:"]
        lines.append(
            "- allowed_capabilities: " + ", ".join(capability.value for capability in resolved.effective_boundary.capabilities)
        )
        lines.append(
            "- blocked_scopes: " + ", ".join(scope.value for scope in resolved.effective_boundary.blocked_scopes)
        )
        if resolved.specialization is not None and resolved.specialization.requires_measurement_gating:
            lines.append("- measurement_gating: active")
            lines.append("- certainty_labels: " + ", ".join(resolved.specialization.certainty_labels))
        return "\n".join(lines)

    def _execution_mode(self, specialization: SpecializationContract | None) -> str | None:
        if specialization is None:
            return None
        return "emulated"

    def _guardrail_state(self, specialization: SpecializationContract | None) -> str:
        if specialization is None:
            return "standard"
        if specialization.requires_measurement_gating:
            return "measurement-gated"
        return "specialized"

    def _guardrail_reasons(self, specialization: SpecializationContract | None) -> list[str]:
        if specialization is None:
            return []
        reasons = [scope.value for scope in specialization.boundary_profile.blocked_scopes]
        if specialization.requires_measurement_gating:
            reasons.append("missing critical measurements must block strong conclusions")
        return reasons


def _context_source_refs(context_bundle: ContextBundle | None) -> list[str]:
    if context_bundle is None:
        return []
    refs: list[str] = []
    for payload in _iter_context_payloads(context_bundle):
        refs.append(payload.meta.source_ref)
    return list(dict.fromkeys(refs))


def _context_evidence_levels(context_bundle: ContextBundle | None) -> list[EvidenceLevel]:
    if context_bundle is None:
        return []
    return [payload.meta.evidence_level for payload in _iter_context_payloads(context_bundle)]


def _iter_context_payloads(context_bundle: ContextBundle):
    for payload in (
        context_bundle.bridge_state,
        context_bundle.legacy_ui_state,
        context_bundle.engine_observations,
    ):
        if payload is not None:
            yield payload
    for payload in context_bundle.extras:
        yield payload