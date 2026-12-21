from __future__ import annotations

import re

from ..state import UnifiedCompanionState, select_box_connection, select_original_software_connection
from ..state.models import LiveConstantValue
from ..ui_observer.models import UiObservationSnapshot
from .models import AdvisoryNavigationOption, CanonicalSignal, Fe3AdvisorySnapshot, Fe3UiContext


_SIGNAL_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("engine_speed", ("engine speed", "engine rpm", "rpm")),
    ("battery_voltage", ("battery voltage", "voltage")),
    ("coolant_temp", ("coolant temp", "coolant temperature", "water temp", "ect")),
    ("intake_air_temp", ("intake air temp", "intake temperature", "air temp", "iat")),
    ("wideband_afr", ("wideband afr", "afr", "air fuel ratio")),
    ("wideband_lambda", ("wideband lambda", "lambda")),
    ("ignition_advance", ("ignition advance", "spark advance", "timing advance", "advance")),
    ("knock_status", ("knock status", "knock", "detonation")),
    ("fuel_pressure", ("fuel pressure",)),
    ("oil_temp", ("oil temp", "oil temperature")),
    ("oil_pressure", ("oil pressure",)),
    ("throttle_position", ("throttle position", "throttle", "tps")),
    ("manifold_pressure", ("manifold pressure", "boost pressure", "boost", "map pressure")),
    ("load", ("engine load", "load")),
)


def build_fe3_advisory_snapshot(
    state: UnifiedCompanionState,
    *,
    ui_snapshot: UiObservationSnapshot | None = None,
) -> Fe3AdvisorySnapshot:
    signals = tuple(_extract_canonical_signals(state))
    context_observation_ids: list[str] = []
    context_evidence_levels = []
    if state.transport.status is not None:
        context_observation_ids.append(state.transport.status.observation_id)
        context_evidence_levels.append(state.transport.status.meta.evidence_level)
    if state.legacy_ui.snapshot is not None:
        context_observation_ids.append(state.legacy_ui.snapshot.observation_id)
        context_evidence_levels.append(state.legacy_ui.snapshot.meta.evidence_level)
    legacy = state.legacy_ui.snapshot.value if state.legacy_ui.snapshot is not None else None
    transport_status = state.transport.status.value if state.transport.status is not None else None
    navigation_options = tuple(_extract_navigation_options(ui_snapshot))
    return Fe3AdvisorySnapshot(
        signals=signals,
        ui_context=Fe3UiContext(
            box_connection=select_box_connection(state).value,
            original_software_connection=select_original_software_connection(state).value,
            session_phase=transport_status.session_phase if transport_status is not None else None,
            active_page_key=legacy.active_page_key if legacy is not None else None,
            active_page_label=legacy.active_page_label if legacy is not None else None,
            blocking_state=legacy.blocking_state.value if legacy is not None else "unknown",
            blocking_reason=legacy.blocking_reason if legacy is not None else None,
            modal_dialog=legacy.modal_dialog if legacy is not None else None,
            selected_panel=legacy.selected_panel if legacy is not None else None,
            transport_message=transport_status.message if transport_status is not None else None,
            navigation_options=navigation_options,
            fragile_areas=ui_snapshot.fragile_areas if ui_snapshot is not None else (),
            context_observation_ids=tuple(context_observation_ids),
            context_evidence_levels=tuple(context_evidence_levels),
        ),
    )


def pick_navigation_targets(snapshot: Fe3AdvisorySnapshot) -> tuple[AdvisoryNavigationOption, ...]:
    targets: list[AdvisoryNavigationOption] = []
    active_key = snapshot.ui_context.active_page_key
    if active_key is not None:
        for option in snapshot.ui_context.navigation_options:
            if option.key == f"select-page:{active_key}":
                targets.append(option)
                break
    for option in snapshot.ui_context.navigation_options:
        if option.key == "toggle-map-tree":
            targets.append(option)
            break
    if snapshot.ui_context.blocking_state != "clear":
        for option in snapshot.ui_context.navigation_options:
            if option.key == "focus-main-window":
                targets.append(option)
                break
    if not targets and snapshot.ui_context.navigation_options:
        targets.append(snapshot.ui_context.navigation_options[0])
    deduped: list[AdvisoryNavigationOption] = []
    seen: set[str] = set()
    for option in targets:
        if option.primitive_id in seen:
            continue
        seen.add(option.primitive_id)
        deduped.append(option)
    return tuple(deduped)


def _extract_canonical_signals(state: UnifiedCompanionState) -> list[CanonicalSignal]:
    signals: list[CanonicalSignal] = []
    seen: set[str] = set()
    for observation in state.runtime.constants:
        if not isinstance(observation.value, LiveConstantValue):
            continue
        value = observation.value.display_value
        if value is None:
            continue
        signal_key = _canonical_signal_key(observation.value.label)
        if signal_key is None or signal_key in seen:
            continue
        seen.add(signal_key)
        signals.append(
            CanonicalSignal(
                signal_key=signal_key,
                label=observation.value.label,
                display_value=value,
                display_unit=observation.value.display_unit,
                observation_id=observation.observation_id,
                evidence_level=observation.meta.evidence_level,
                freshness_ms=observation.meta.freshness_ms,
                note=observation.value.note or None,
                related_constant_key=observation.value.constant_key,
            )
        )
    return signals


def _extract_navigation_options(ui_snapshot: UiObservationSnapshot | None) -> list[AdvisoryNavigationOption]:
    if ui_snapshot is None:
        return []
    return [
        AdvisoryNavigationOption(
            primitive_id=primitive.primitive_id,
            key=primitive.key,
            label=primitive.label,
            available=primitive.blocked_reason is None,
            blocked_reason=primitive.blocked_reason,
        )
        for primitive in ui_snapshot.navigation_primitives
    ]


def _canonical_signal_key(label: str) -> str | None:
    normalized = _normalize(label)
    for signal_key, candidates in _SIGNAL_PATTERNS:
        for candidate in candidates:
            candidate_normalized = _normalize(candidate)
            if normalized == candidate_normalized or candidate_normalized in normalized:
                return signal_key
    return None


def _normalize(value: str) -> str:
    collapsed = re.sub(r"[^a-z0-9]+", " ", value.casefold())
    return " ".join(collapsed.split())