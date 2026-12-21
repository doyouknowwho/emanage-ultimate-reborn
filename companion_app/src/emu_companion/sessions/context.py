from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum


class SourceKind(StrEnum):
    BRIDGE = "bridge"
    TRANSPORT = "transport"
    UI_OBSERVER = "ui_observer"
    ASSISTANT = "assistant"
    AGENT = "agent"
    USER = "user"
    SYSTEM = "system"


class EvidenceLevel(StrEnum):
    RAW = "raw"
    PARTIAL = "partial"
    RELIABLE = "reliable"


@dataclass(frozen=True)
class AgentRef:
    identifier: str
    display_name: str | None = None
    version: str | None = None


@dataclass(frozen=True)
class PersonaRef:
    identifier: str
    display_name: str | None = None
    version: str | None = None


@dataclass(frozen=True)
class ObservationMeta:
    source_kind: SourceKind
    source_ref: str
    observed_at: str
    freshness_ms: int | None = None
    evidence_level: EvidenceLevel = EvidenceLevel.RAW
    corroborated_by: tuple[str, ...] = field(default_factory=tuple)
    notes: str | None = None


@dataclass(frozen=True)
class ContextPayload:
    domain: str
    meta: ObservationMeta
    data: Mapping[str, object]


@dataclass(frozen=True)
class ContextBundle:
    bundle_id: str
    session_id: str | None
    created_at: str
    schema_version: int = 1
    agent_ref: AgentRef | None = None
    persona_ref: PersonaRef | None = None
    bridge_state: ContextPayload | None = None
    legacy_ui_state: ContextPayload | None = None
    engine_observations: ContextPayload | None = None
    extras: tuple[ContextPayload, ...] = field(default_factory=tuple)


def agent_ref_to_dict(ref: AgentRef | None) -> dict[str, object] | None:
    if ref is None:
        return None
    return {
        "identifier": ref.identifier,
        "display_name": ref.display_name,
        "version": ref.version,
    }


def persona_ref_to_dict(ref: PersonaRef | None) -> dict[str, object] | None:
    if ref is None:
        return None
    return {
        "identifier": ref.identifier,
        "display_name": ref.display_name,
        "version": ref.version,
    }


def agent_ref_from_dict(raw: Mapping[str, object] | None) -> AgentRef | None:
    if raw is None:
        return None
    identifier = raw.get("identifier")
    if not isinstance(identifier, str) or not identifier:
        return None
    display_name = raw.get("display_name")
    version = raw.get("version")
    return AgentRef(
        identifier=identifier,
        display_name=display_name if isinstance(display_name, str) else None,
        version=version if isinstance(version, str) else None,
    )


def persona_ref_from_dict(raw: Mapping[str, object] | None) -> PersonaRef | None:
    if raw is None:
        return None
    identifier = raw.get("identifier")
    if not isinstance(identifier, str) or not identifier:
        return None
    display_name = raw.get("display_name")
    version = raw.get("version")
    return PersonaRef(
        identifier=identifier,
        display_name=display_name if isinstance(display_name, str) else None,
        version=version if isinstance(version, str) else None,
    )


def observation_meta_to_dict(meta: ObservationMeta) -> dict[str, object]:
    return {
        "source_kind": meta.source_kind.value,
        "source_ref": meta.source_ref,
        "observed_at": meta.observed_at,
        "freshness_ms": meta.freshness_ms,
        "evidence_level": meta.evidence_level.value,
        "corroborated_by": list(meta.corroborated_by),
        "notes": meta.notes,
    }


def observation_meta_from_dict(raw: Mapping[str, object]) -> ObservationMeta:
    source_kind = raw.get("source_kind")
    source_ref = raw.get("source_ref")
    observed_at = raw.get("observed_at")
    if not isinstance(source_kind, str) or not isinstance(source_ref, str) or not isinstance(observed_at, str):
        raise ValueError("Observation metadata is missing required string fields.")
    freshness_ms = raw.get("freshness_ms")
    corroborated_by_raw = raw.get("corroborated_by", [])
    corroborated_by: tuple[str, ...]
    if isinstance(corroborated_by_raw, Sequence) and not isinstance(corroborated_by_raw, (str, bytes)):
        corroborated_by = tuple(item for item in corroborated_by_raw if isinstance(item, str))
    else:
        corroborated_by = ()
    notes = raw.get("notes")
    evidence_level = raw.get("evidence_level")
    return ObservationMeta(
        source_kind=SourceKind(source_kind),
        source_ref=source_ref,
        observed_at=observed_at,
        freshness_ms=freshness_ms if isinstance(freshness_ms, int) else None,
        evidence_level=EvidenceLevel(evidence_level) if isinstance(evidence_level, str) else EvidenceLevel.RAW,
        corroborated_by=corroborated_by,
        notes=notes if isinstance(notes, str) else None,
    )


def context_payload_to_dict(payload: ContextPayload | None) -> dict[str, object] | None:
    if payload is None:
        return None
    return {
        "domain": payload.domain,
        "meta": observation_meta_to_dict(payload.meta),
        "data": dict(payload.data),
    }


def context_payload_from_dict(raw: Mapping[str, object] | None) -> ContextPayload | None:
    if raw is None:
        return None
    domain = raw.get("domain")
    meta = raw.get("meta")
    data = raw.get("data")
    if not isinstance(domain, str) or not isinstance(meta, Mapping) or not isinstance(data, Mapping):
        return None
    return ContextPayload(
        domain=domain,
        meta=observation_meta_from_dict(meta),
        data=data,
    )


def context_bundle_to_dict(bundle: ContextBundle) -> dict[str, object]:
    return {
        "bundle_id": bundle.bundle_id,
        "session_id": bundle.session_id,
        "created_at": bundle.created_at,
        "schema_version": bundle.schema_version,
        "agent_ref": agent_ref_to_dict(bundle.agent_ref),
        "persona_ref": persona_ref_to_dict(bundle.persona_ref),
        "bridge_state": context_payload_to_dict(bundle.bridge_state),
        "legacy_ui_state": context_payload_to_dict(bundle.legacy_ui_state),
        "engine_observations": context_payload_to_dict(bundle.engine_observations),
        "extras": [context_payload_to_dict(payload) for payload in bundle.extras],
    }


def context_bundle_from_dict(raw: Mapping[str, object]) -> ContextBundle:
    extras_raw = raw.get("extras", [])
    extras: list[ContextPayload] = []
    if isinstance(extras_raw, Sequence) and not isinstance(extras_raw, (str, bytes)):
        for item in extras_raw:
            if isinstance(item, Mapping):
                payload = context_payload_from_dict(item)
                if payload is not None:
                    extras.append(payload)
    return ContextBundle(
        bundle_id=str(raw["bundle_id"]),
        session_id=str(raw["session_id"]) if raw.get("session_id") is not None else None,
        created_at=str(raw["created_at"]),
        schema_version=int(raw.get("schema_version", 1)),
        agent_ref=agent_ref_from_dict(raw.get("agent_ref") if isinstance(raw.get("agent_ref"), Mapping) else None),
        persona_ref=persona_ref_from_dict(raw.get("persona_ref") if isinstance(raw.get("persona_ref"), Mapping) else None),
        bridge_state=context_payload_from_dict(raw.get("bridge_state") if isinstance(raw.get("bridge_state"), Mapping) else None),
        legacy_ui_state=context_payload_from_dict(raw.get("legacy_ui_state") if isinstance(raw.get("legacy_ui_state"), Mapping) else None),
        engine_observations=context_payload_from_dict(
            raw.get("engine_observations") if isinstance(raw.get("engine_observations"), Mapping) else None
        ),
        extras=tuple(extras),
    )


def bundle_fingerprint(bundle: ContextBundle) -> str:
    canonical_payload = {
        "schema_version": bundle.schema_version,
        "agent_ref": agent_ref_to_dict(bundle.agent_ref),
        "persona_ref": persona_ref_to_dict(bundle.persona_ref),
        "bridge_state": context_payload_to_dict(bundle.bridge_state),
        "legacy_ui_state": context_payload_to_dict(bundle.legacy_ui_state),
        "engine_observations": context_payload_to_dict(bundle.engine_observations),
        "extras": [context_payload_to_dict(payload) for payload in bundle.extras],
    }
    encoded = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def bundle_domains(bundle: ContextBundle) -> tuple[str, ...]:
    domains: list[str] = []
    if bundle.bridge_state is not None:
        domains.append("bridge")
    if bundle.legacy_ui_state is not None:
        domains.append("legacy_ui")
    if bundle.engine_observations is not None:
        domains.append("engine")
    for payload in bundle.extras:
        domains.append(payload.domain)
    return tuple(domains)


def format_context_bundle_for_prompt(bundle: ContextBundle, *, max_payload_chars: int = 600) -> str:
    lines = ["Conversation context bundle:"]
    if bundle.agent_ref is not None:
        agent_text = bundle.agent_ref.identifier
        if bundle.agent_ref.version:
            agent_text = f"{agent_text} ({bundle.agent_ref.version})"
        lines.append(f"- active_agent: {agent_text}")
    if bundle.persona_ref is not None:
        persona_text = bundle.persona_ref.identifier
        if bundle.persona_ref.version:
            persona_text = f"{persona_text} ({bundle.persona_ref.version})"
        lines.append(f"- active_persona: {persona_text}")
    for label, payload in (
        ("bridge_state", bundle.bridge_state),
        ("legacy_ui_state", bundle.legacy_ui_state),
        ("engine_observations", bundle.engine_observations),
    ):
        if payload is None:
            continue
        lines.append(
            f"- {label}: source={payload.meta.source_ref} evidence={payload.meta.evidence_level.value} payload={_compact_json(payload.data, max_payload_chars)}"
        )
    for payload in bundle.extras:
        lines.append(
            f"- extra:{payload.domain}: source={payload.meta.source_ref} evidence={payload.meta.evidence_level.value} payload={_compact_json(payload.data, max_payload_chars)}"
        )
    return "\n".join(lines)


def _compact_json(payload: Mapping[str, object], max_chars: int) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    if len(encoded) <= max_chars:
        return encoded
    return f"{encoded[: max_chars - 3]}..."