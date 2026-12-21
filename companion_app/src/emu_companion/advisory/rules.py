from __future__ import annotations

from dataclasses import dataclass

from ..customization.models import SpecializationContract
from ..sessions.context import EvidenceLevel
from ..state import (
    AdvisoryNextMode,
    MeasurementGap,
    MeasurementPriority,
    MeasurementStatus,
    ObservationConfidence,
    RecommendationKind,
    RecommendationNavigationTarget,
    RecommendationRecord,
    RecommendationRisk,
    RecommendationRiskSeverity,
    confidence_from_evidence,
    merge_evidence_floor,
)
from ..sessions.models import utc_now_iso
from .models import AdvisoryNavigationOption, CanonicalSignal, Fe3AdvisorySnapshot
from .selectors import pick_navigation_targets


@dataclass(frozen=True, slots=True)
class _MeasurementRule:
    measurement_id: str
    domain: str
    priority: MeasurementPriority
    label: str
    why_needed: str
    required_for: tuple[str, ...]
    signal_keys: tuple[str, ...] = ()
    suggested_source: str | None = None
    operator_input_only: bool = False


_MEASUREMENT_RULES: tuple[_MeasurementRule, ...] = (
    _MeasurementRule(
        measurement_id="wideband_afr",
        domain="afr",
        priority=MeasurementPriority.BLOCKING,
        label="Wideband AFR or lambda tied to RPM and load",
        why_needed="Fueling claims stay blocked until mixture is measured under the same conditions being discussed.",
        required_for=("fueling_advice", "stronger_tuning_claims"),
        signal_keys=("wideband_afr", "wideband_lambda"),
        suggested_source="synchronized pull log with wideband channel",
    ),
    _MeasurementRule(
        measurement_id="ignition_advance",
        domain="ignition",
        priority=MeasurementPriority.BLOCKING,
        label="Measured or commanded ignition advance tied to RPM and load",
        why_needed="Timing recommendations require advance context, not just operator intent.",
        required_for=("ignition_advice", "knock_assessment"),
        signal_keys=("ignition_advance",),
        suggested_source="timing capture aligned with the same runtime sample",
    ),
    _MeasurementRule(
        measurement_id="knock_status",
        domain="knock",
        priority=MeasurementPriority.BLOCKING,
        label="Knock status or verified knock-sensing method",
        why_needed="Without knock evidence the advisor must refuse stronger ignition claims.",
        required_for=("ignition_advice", "reliability_assessment"),
        signal_keys=("knock_status",),
        suggested_source="knock logger, calibrated knock ears, or validated knock channel",
    ),
    _MeasurementRule(
        measurement_id="fuel_octane",
        domain="fuel",
        priority=MeasurementPriority.BLOCKING,
        label="Exact fuel and octane in the tank",
        why_needed="Octane is an operator input that changes timing margin and knock interpretation immediately.",
        required_for=("ignition_advice", "reliability_assessment"),
        operator_input_only=True,
        suggested_source="operator confirmation",
    ),
    _MeasurementRule(
        measurement_id="coolant_temp",
        domain="temp",
        priority=MeasurementPriority.BLOCKING,
        label="Coolant temperature",
        why_needed="Thermal state gates safe interpretation of fueling and ignition behavior.",
        required_for=("ignition_advice", "reliability_assessment"),
        signal_keys=("coolant_temp",),
        suggested_source="live coolant channel",
    ),
    _MeasurementRule(
        measurement_id="intake_air_temp",
        domain="temp",
        priority=MeasurementPriority.BLOCKING,
        label="Intake air temperature",
        why_needed="Charge temperature shifts knock margin and should travel with any timing discussion.",
        required_for=("ignition_advice", "reliability_assessment"),
        signal_keys=("intake_air_temp",),
        suggested_source="live intake air temperature channel",
    ),
    _MeasurementRule(
        measurement_id="fuel_pressure",
        domain="fuel",
        priority=MeasurementPriority.IMPORTANT,
        label="Fuel pressure under load",
        why_needed="Fuel delivery faults can mimic calibration problems.",
        required_for=("fueling_advice", "reliability_assessment"),
        signal_keys=("fuel_pressure",),
        suggested_source="mechanical or electronic fuel pressure log",
    ),
    _MeasurementRule(
        measurement_id="oil_temp",
        domain="reliability",
        priority=MeasurementPriority.IMPORTANT,
        label="Oil temperature",
        why_needed="Reliability conclusions stay weak without a hot oil picture.",
        required_for=("reliability_assessment",),
        signal_keys=("oil_temp",),
        suggested_source="live oil temperature channel",
    ),
    _MeasurementRule(
        measurement_id="oil_pressure",
        domain="reliability",
        priority=MeasurementPriority.IMPORTANT,
        label="Oil pressure at hot idle and under load",
        why_needed="Load safety cannot be escalated without pressure context.",
        required_for=("reliability_assessment",),
        signal_keys=("oil_pressure",),
        suggested_source="mechanical gauge or validated pressure channel",
    ),
    _MeasurementRule(
        measurement_id="compression",
        domain="reliability",
        priority=MeasurementPriority.SUPPORTING,
        label="Compression on all cylinders",
        why_needed="Engine health needs a baseline before aggressive tuning claims.",
        required_for=("reliability_assessment", "operating_limits"),
        operator_input_only=True,
        suggested_source="workshop compression test",
    ),
    _MeasurementRule(
        measurement_id="leakdown",
        domain="reliability",
        priority=MeasurementPriority.SUPPORTING,
        label="Leakdown on all cylinders",
        why_needed="Leakdown confirms mechanical sealing before strong reliability escalation.",
        required_for=("reliability_assessment", "operating_limits"),
        operator_input_only=True,
        suggested_source="workshop leakdown test",
    ),
)


def build_fe3_recommendations(
    snapshot: Fe3AdvisorySnapshot,
    *,
    specialization: SpecializationContract,
    source_persona_id: str | None,
) -> tuple[RecommendationRecord, ...]:
    signal_map = snapshot.signal_map()
    recommendations: list[RecommendationRecord] = []
    recommendations.append(_build_context_recommendation(snapshot, specialization, source_persona_id))
    measurement_gaps = _collect_measurement_gaps(signal_map)
    navigation_targets = _navigation_targets_for(snapshot)
    if measurement_gaps:
        recommendations.append(
            _build_measurement_gate_recommendation(
                snapshot,
                specialization=specialization,
                source_persona_id=source_persona_id,
                measurement_gaps=measurement_gaps,
                navigation_targets=navigation_targets,
            )
        )
    recommendations.extend(
        _build_thermal_recommendations(
            snapshot,
            specialization=specialization,
            source_persona_id=source_persona_id,
        )
    )
    return tuple(recommendations)


def _build_context_recommendation(
    snapshot: Fe3AdvisorySnapshot,
    specialization: SpecializationContract,
    source_persona_id: str | None,
) -> RecommendationRecord:
    evidence_floor = merge_evidence_floor(snapshot.ui_context.context_evidence_levels)
    confidence = confidence_from_evidence(
        evidence_floor,
        basis=(
            snapshot.ui_context.box_connection,
            snapshot.ui_context.original_software_connection,
            snapshot.ui_context.blocking_state,
        ),
    )
    if snapshot.ui_context.blocking_state == "modal":
        rationale = "A modal dialog is currently blocking safe page-specific work inside eManagerII. Clear the dialog before treating the visible page as stable tuning context."
        next_allowed_mode = AdvisoryNextMode.OBSERVE_ONLY
        certainty_label = _validated_label("[CERTIFIE]", specialization)
    elif snapshot.ui_context.active_page_label is not None:
        rationale = (
            f"The live bridge is visible, the legacy UI is on {snapshot.ui_context.active_page_label}, "
            "and no modal dialog is currently blocking observation. This is safe context for read-only diagnosis, not for unmeasured edits."
        )
        next_allowed_mode = AdvisoryNextMode.OBSERVE_ONLY
        certainty_label = _validated_label("[CERTIFIE]", specialization)
    else:
        rationale = "The companion can see the current session, but the legacy UI page context is still partial. Keep the discussion at observation level until page context and measurements are clearer."
        next_allowed_mode = AdvisoryNextMode.REQUEST_DATA
        certainty_label = _validated_label("[FORTEMENT PROBABLE]", specialization)
    return RecommendationRecord(
        recommendation_id="fe3_context_observation",
        created_at=utc_now_iso(),
        rationale=rationale,
        kind=RecommendationKind.OBSERVATION,
        source_agent_id=specialization.identifier,
        source_persona_id=source_persona_id,
        linked_observation_ids=snapshot.ui_context.context_observation_ids,
        certainty_label=certainty_label,
        confidence_label=confidence.label,
        confidence=confidence,
        evidence_floor=evidence_floor,
        guardrail_state="observe-only" if next_allowed_mode is AdvisoryNextMode.OBSERVE_ONLY else "context-partial",
        next_allowed_mode=next_allowed_mode,
        missing_data_requests=(),
        suggested_next_steps=_context_next_steps(snapshot),
    )


def _build_measurement_gate_recommendation(
    snapshot: Fe3AdvisorySnapshot,
    *,
    specialization: SpecializationContract,
    source_persona_id: str | None,
    measurement_gaps: tuple[MeasurementGap, ...],
    navigation_targets: tuple[RecommendationNavigationTarget, ...],
) -> RecommendationRecord:
    gap_labels = tuple(gap.label for gap in measurement_gaps)
    evidence_floor = merge_evidence_floor(
        tuple(signal.evidence_level for signal in snapshot.signals) + snapshot.ui_context.context_evidence_levels
    )
    confidence = ObservationConfidence(
        label="low",
        score=0.2,
        basis=("measurement-gating", "fe3-proof-hierarchy"),
        missing_inputs=gap_labels,
    )
    suggested_steps = _measurement_gate_steps(measurement_gaps)
    blocking_risks = tuple(
        RecommendationRisk(
            risk_id=f"risk_{gap.measurement_id}",
            domain=gap.domain,
            severity=(
                RecommendationRiskSeverity.HIGH
                if gap.priority is MeasurementPriority.BLOCKING
                else RecommendationRiskSeverity.MEDIUM
            ),
            summary=f"{gap.label} is not available yet.",
            mitigation=gap.why_needed,
            blocks_escalation=gap.priority is MeasurementPriority.BLOCKING,
        )
        for gap in measurement_gaps
        if gap.priority in {MeasurementPriority.BLOCKING, MeasurementPriority.IMPORTANT}
    )
    return RecommendationRecord(
        recommendation_id="fe3_measurement_gate",
        created_at=utc_now_iso(),
        rationale="Fueling, ignition, and reliability advice remain measurement-gated. The current session can support observation, but stronger tuning conclusions would overstate what has been measured.",
        kind=RecommendationKind.TUNING_ADVICE,
        source_agent_id=specialization.identifier,
        source_persona_id=source_persona_id,
        linked_observation_ids=tuple(signal.observation_id for signal in snapshot.signals),
        certainty_label=_validated_label("[A MESURER / A VALIDER]", specialization),
        confidence_label=confidence.label,
        confidence=confidence,
        evidence_floor=evidence_floor,
        guardrail_state="measurement-gated",
        next_allowed_mode=AdvisoryNextMode.REQUEST_DATA,
        measurement_gaps=measurement_gaps,
        navigation_targets=navigation_targets,
        risks=blocking_risks,
        missing_data_requests=gap_labels,
        suggested_next_steps=suggested_steps,
    )


def _build_thermal_recommendations(
    snapshot: Fe3AdvisorySnapshot,
    *,
    specialization: SpecializationContract,
    source_persona_id: str | None,
) -> tuple[RecommendationRecord, ...]:
    signal_map = snapshot.signal_map()
    coolant = signal_map.get("coolant_temp")
    intake = signal_map.get("intake_air_temp")
    risks: list[RecommendationRecord] = []
    if coolant is not None:
        coolant_c = _value_in_celsius(coolant)
        if coolant_c is not None and coolant_c >= 105.0:
            evidence_floor = merge_evidence_floor((coolant.evidence_level,))
            confidence = confidence_from_evidence(evidence_floor, basis=("coolant-temp",))
            risks.append(
                RecommendationRecord(
                    recommendation_id="fe3_thermal_risk_coolant",
                    created_at=utc_now_iso(),
                    rationale="Coolant temperature is already elevated. Hold load and timing escalation until cooling margin is understood and repeatability is checked.",
                    kind=RecommendationKind.RELIABILITY_WARNING,
                    source_agent_id=specialization.identifier,
                    source_persona_id=source_persona_id,
                    linked_observation_ids=(coolant.observation_id,),
                    certainty_label=_validated_label("[CERTIFIE]", specialization),
                    confidence_label=confidence.label,
                    confidence=confidence,
                    evidence_floor=evidence_floor,
                    guardrail_state="conservative-only",
                    next_allowed_mode=AdvisoryNextMode.CONSERVATIVE_ADVICE_ONLY,
                    risks=(
                        RecommendationRisk(
                            risk_id="thermal_margin",
                            domain="temp",
                            severity=RecommendationRiskSeverity.HIGH,
                            summary="Coolant temperature is in the elevated range.",
                            mitigation="Reduce load, review cooling system behavior, and log ignition plus knock before any timing change.",
                            blocks_escalation=True,
                            triggered_by_observation_ids=(coolant.observation_id,),
                        ),
                    ),
                    suggested_next_steps=(
                        "Back out of sustained load and let the engine stabilize.",
                        "Collect coolant, intake air temperature, ignition advance, and knock status in the same log window.",
                    ),
                )
            )
    if intake is not None:
        intake_c = _value_in_celsius(intake)
        if intake_c is not None and intake_c >= 60.0:
            evidence_floor = merge_evidence_floor((intake.evidence_level,))
            confidence = confidence_from_evidence(evidence_floor, basis=("intake-air-temp",))
            risks.append(
                RecommendationRecord(
                    recommendation_id="fe3_thermal_risk_iat",
                    created_at=utc_now_iso(),
                    rationale="Intake air temperature is elevated enough to reduce knock margin. Keep any ignition discussion conservative until knock status and advance are logged with the same pull.",
                    kind=RecommendationKind.RELIABILITY_WARNING,
                    source_agent_id=specialization.identifier,
                    source_persona_id=source_persona_id,
                    linked_observation_ids=(intake.observation_id,),
                    certainty_label=_validated_label("[CERTIFIE]", specialization),
                    confidence_label=confidence.label,
                    confidence=confidence,
                    evidence_floor=evidence_floor,
                    guardrail_state="conservative-only",
                    next_allowed_mode=AdvisoryNextMode.CONSERVATIVE_ADVICE_ONLY,
                    risks=(
                        RecommendationRisk(
                            risk_id="iat_margin",
                            domain="temp",
                            severity=RecommendationRiskSeverity.MEDIUM,
                            summary="Intake air temperature is elevated.",
                            mitigation="Log knock status and advance before discussing more timing.",
                            blocks_escalation=True,
                            triggered_by_observation_ids=(intake.observation_id,),
                        ),
                    ),
                    suggested_next_steps=(
                        "Verify charge temperature trend over repeated pulls.",
                        "Pair intake temperature with knock status and advance before any ignition recommendation.",
                    ),
                )
            )
    return tuple(risks)


def _collect_measurement_gaps(signal_map: dict[str, CanonicalSignal]) -> tuple[MeasurementGap, ...]:
    gaps: list[MeasurementGap] = []
    for rule in _MEASUREMENT_RULES:
        if rule.operator_input_only:
            gaps.append(
                MeasurementGap(
                    measurement_id=rule.measurement_id,
                    domain=rule.domain,
                    priority=rule.priority,
                    status=MeasurementStatus.OPERATOR_INPUT_REQUIRED,
                    label=rule.label,
                    why_needed=rule.why_needed,
                    required_for=rule.required_for,
                    suggested_source=rule.suggested_source,
                    related_constant_keys=rule.signal_keys,
                )
            )
            continue
        signal = _first_signal(signal_map, rule.signal_keys)
        if signal is None:
            gaps.append(
                MeasurementGap(
                    measurement_id=rule.measurement_id,
                    domain=rule.domain,
                    priority=rule.priority,
                    status=MeasurementStatus.MISSING,
                    label=rule.label,
                    why_needed=rule.why_needed,
                    required_for=rule.required_for,
                    suggested_source=rule.suggested_source,
                    related_constant_keys=rule.signal_keys,
                )
            )
            continue
        if signal.freshness_ms is not None and signal.freshness_ms > 8000:
            gaps.append(
                MeasurementGap(
                    measurement_id=rule.measurement_id,
                    domain=rule.domain,
                    priority=rule.priority,
                    status=MeasurementStatus.STALE,
                    label=rule.label,
                    why_needed=rule.why_needed,
                    required_for=rule.required_for,
                    suggested_source=rule.suggested_source,
                    related_constant_keys=tuple(
                        key for key in (signal.related_constant_key,) if key is not None
                    ),
                )
            )
    return tuple(gaps)


def _measurement_gate_steps(gaps: tuple[MeasurementGap, ...]) -> tuple[str, ...]:
    steps = [
        "Capture one synchronized log with RPM, load, coolant temp, intake air temp, and wideband AFR or lambda.",
        "Pair the same log window with measured ignition advance and a verified knock signal before any timing discussion.",
    ]
    if any(gap.measurement_id == "fuel_pressure" for gap in gaps):
        steps.append("Check fuel pressure under load before treating mixture drift as a calibration-only problem.")
    if any(gap.measurement_id == "fuel_octane" for gap in gaps):
        steps.append("Confirm the exact fuel and octane before escalating timing or reliability claims.")
    if any(gap.measurement_id in {"compression", "leakdown"} for gap in gaps):
        steps.append("If aggressive tuning is planned, add compression and leakdown to establish an engine health baseline.")
    return tuple(steps)


def _context_next_steps(snapshot: Fe3AdvisorySnapshot) -> tuple[str, ...]:
    if snapshot.ui_context.blocking_state == "modal":
        return ("Clear the modal dialog before relying on page-specific context.",)
    if snapshot.ui_context.active_page_label is not None:
        return (
            f"Stay on {snapshot.ui_context.active_page_label} for read-only review until the missing measurements are collected.",
        )
    return ("Refresh the page context before planning any map-specific check.",)


def _navigation_targets_for(snapshot: Fe3AdvisorySnapshot) -> tuple[RecommendationNavigationTarget, ...]:
    return tuple(
        RecommendationNavigationTarget(
            primitive_id=option.primitive_id,
            key=option.key,
            label=option.label,
            reason=_navigation_reason(snapshot, option),
            available=option.available,
        )
        for option in pick_navigation_targets(snapshot)
    )


def _navigation_reason(snapshot: Fe3AdvisorySnapshot, option: AdvisoryNavigationOption) -> str:
    if option.key.startswith("select-page:"):
        return "Keeps the operator on the relevant legacy page while measurements are gathered."
    if option.key == "toggle-map-tree":
        return "Useful for rechecking page context without proposing any edit."
    if snapshot.ui_context.blocking_state != "clear":
        return "Helps re-establish safe observation context before any further advice."
    return "Read-only navigation preview only."


def _first_signal(signal_map: dict[str, CanonicalSignal], keys: tuple[str, ...]) -> CanonicalSignal | None:
    for key in keys:
        signal = signal_map.get(key)
        if signal is not None:
            return signal
    return None


def _validated_label(label: str, specialization: SpecializationContract) -> str:
    if label in specialization.certainty_labels:
        return label
    return specialization.certainty_labels[-1]


def _value_in_celsius(signal: CanonicalSignal) -> float | None:
    value = signal.display_value
    if not isinstance(value, (int, float)):
        return None
    unit = (signal.display_unit or "").casefold()
    if unit in {"c", "deg c", "°c"}:
        return float(value)
    if unit in {"f", "deg f", "°f"}:
        return (float(value) - 32.0) * 5.0 / 9.0
    return float(value) if signal.signal_key in {"coolant_temp", "intake_air_temp"} else None