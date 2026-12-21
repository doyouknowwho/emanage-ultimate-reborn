from __future__ import annotations

from dataclasses import dataclass, field

from ..sessions.context import EvidenceLevel


@dataclass(frozen=True, slots=True)
class CanonicalSignal:
    signal_key: str
    label: str
    display_value: int | float | str | bool
    display_unit: str | None
    observation_id: str
    evidence_level: EvidenceLevel
    freshness_ms: int | None = None
    note: str | None = None
    related_constant_key: str | None = None


@dataclass(frozen=True, slots=True)
class AdvisoryNavigationOption:
    primitive_id: str
    key: str
    label: str
    available: bool
    blocked_reason: str | None = None


@dataclass(frozen=True, slots=True)
class Fe3UiContext:
    box_connection: str
    original_software_connection: str
    session_phase: str | None
    active_page_key: str | None
    active_page_label: str | None
    blocking_state: str
    blocking_reason: str | None
    modal_dialog: str | None
    selected_panel: str | None
    transport_message: str | None = None
    navigation_options: tuple[AdvisoryNavigationOption, ...] = ()
    fragile_areas: tuple[str, ...] = ()
    context_observation_ids: tuple[str, ...] = ()
    context_evidence_levels: tuple[EvidenceLevel, ...] = ()


@dataclass(frozen=True, slots=True)
class Fe3AdvisorySnapshot:
    signals: tuple[CanonicalSignal, ...] = ()
    ui_context: Fe3UiContext = field(default_factory=lambda: Fe3UiContext(
        box_connection="unknown",
        original_software_connection="unknown",
        session_phase=None,
        active_page_key=None,
        active_page_label=None,
        blocking_state="unknown",
        blocking_reason=None,
        modal_dialog=None,
        selected_panel=None,
    ))

    def signal_map(self) -> dict[str, CanonicalSignal]:
        mapping: dict[str, CanonicalSignal] = {}
        for signal in self.signals:
            mapping.setdefault(signal.signal_key, signal)
        return mapping