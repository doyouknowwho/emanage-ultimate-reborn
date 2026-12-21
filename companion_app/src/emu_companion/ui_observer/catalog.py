from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from ..sessions.context import EvidenceLevel
from .models import UiDialogMatch, UiPageMatch, UiWindow, iter_window_tree


@dataclass(frozen=True, slots=True)
class UiPagePattern:
    key: str
    label: str
    class_names: tuple[str, ...] = ()
    class_prefixes: tuple[str, ...] = ()
    title_markers: tuple[str, ...] = ()
    panel_markers: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    fragile_areas: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class UiDialogPattern:
    kind: str
    label: str
    class_names: tuple[str, ...] = ()
    class_prefixes: tuple[str, ...] = ()
    title_markers: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class UiCatalog:
    page_patterns: tuple[UiPagePattern, ...] = field(default_factory=tuple)
    dialog_patterns: tuple[UiDialogPattern, ...] = field(default_factory=tuple)


def build_default_catalog() -> UiCatalog:
    return UiCatalog(
        page_patterns=(
            UiPagePattern(
                key="page:parameter-setting",
                label="Parameter Setting",
                class_prefixes=("CParamSetDlgPage",),
                title_markers=("Parameter Setting",),
                notes=(
                    "Page identity is stronger than full sub-control semantics in the current reverse corpus.",
                ),
                fragile_areas=(
                    "Parameter Setting sub-controls remain partially closed beyond the page identity anchor.",
                ),
            ),
            UiPagePattern(
                key="map:airflow",
                label="Airflow Adjustment Map",
                class_prefixes=("CMap",),
                title_markers=("Airflow Adjustment Map",),
                panel_markers=("Map Tree",),
                notes=("Map view relies on resource label plus view-family corroboration.",),
                fragile_areas=("Owner-drawn map grid and trace overlay semantics remain external blind spots.",),
            ),
            UiPagePattern(
                key="map:injector-adjustment-1",
                label="I/J Adj. Map1",
                class_prefixes=("CMap",),
                title_markers=("I/J Adj. Map1", "Injector Adjustment Map 1"),
                panel_markers=("Map Tree",),
                fragile_areas=("Owner-drawn map grid and cell selection stay unresolved in lot 06.",),
            ),
            UiPagePattern(
                key="map:ignition-adjustment-1",
                label="Ignition Adj. Map1",
                class_prefixes=("CMap",),
                title_markers=("Ignition Adj. Map1", "Ignition Adjustment Map 1"),
                panel_markers=("Map Tree",),
                fragile_areas=("Owner-drawn map grid and cell selection stay unresolved in lot 06.",),
            ),
            UiPagePattern(
                key="map:data-sampling",
                label="Data Sampling Map",
                class_prefixes=("CMap",),
                title_markers=("Data Sampling Map",),
                panel_markers=("Map Tree",),
                fragile_areas=("Sampling map follows the generic map view family but still needs live UI corroboration.",),
            ),
            UiPagePattern(
                key="panel:map-trace",
                label="Map Trace",
                title_markers=("Map Trace",),
                notes=("Trace presence can be observed, but trace semantics stay partial.",),
                fragile_areas=("Trace overlay semantics are not externally decodable in lot 06.",),
            ),
        ),
        dialog_patterns=(
            UiDialogPattern(
                kind="save-confirmation",
                label="Save confirmation",
                class_names=("#32770",),
                title_markers=("Save confirmation",),
                notes=("Save/export choice is a blocker, not a navigation opportunity.",),
            ),
            UiDialogPattern(
                kind="import-data",
                label="Import Data",
                class_names=("#32770",),
                title_markers=("Import Data",),
            ),
            UiDialogPattern(
                kind="export-data",
                label="Export Data",
                class_names=("#32770",),
                title_markers=("Export Data",),
            ),
        ),
    )


def match_page_patterns(main_window: UiWindow | None, catalog: UiCatalog | None = None) -> tuple[UiPageMatch, ...]:
    if main_window is None:
        return ()
    resolved_catalog = catalog or build_default_catalog()
    windows = iter_window_tree(main_window)
    texts = tuple(_normalized_text(window.title) for window in windows if _normalized_text(window.title))
    class_names = tuple(window.class_name for window in windows if window.class_name)

    matches: list[UiPageMatch] = []
    for pattern in resolved_catalog.page_patterns:
        cues: list[str] = []
        score = 0
        has_class = False
        has_title = False
        has_panel = False

        for class_name in class_names:
            if class_name in pattern.class_names:
                cues.append(f"class:{class_name}")
                score += 3
                has_class = True
                break
            if any(class_name.startswith(prefix) for prefix in pattern.class_prefixes):
                cues.append(f"class-prefix:{class_name}")
                score += 2
                has_class = True
                break

        for marker in pattern.title_markers:
            normalized_marker = _normalized_text(marker)
            if normalized_marker and any(normalized_marker in text for text in texts):
                cues.append(f"title:{marker}")
                score += 4
                has_title = True
                break

        for marker in pattern.panel_markers:
            normalized_marker = _normalized_text(marker)
            if normalized_marker and any(normalized_marker in text for text in texts):
                cues.append(f"panel:{marker}")
                score += 1
                has_panel = True
                break

        if not cues:
            continue
        evidence = _match_evidence(has_class=has_class, has_title=has_title, has_panel=has_panel)
        matches.append(
            UiPageMatch(
                key=pattern.key,
                label=pattern.label,
                evidence_level=evidence,
                score=score,
                cues=tuple(cues),
                notes=tuple(pattern.notes) + tuple(pattern.fragile_areas),
            )
        )

    return tuple(sorted(matches, key=lambda match: (-match.score, match.key)))


def pick_active_page(matches: Sequence[UiPageMatch]) -> UiPageMatch | None:
    if not matches:
        return None
    ordered = sorted(matches, key=lambda match: (-match.score, match.key))
    best = ordered[0]
    if len(ordered) > 1 and ordered[1].score == best.score:
        return None
    return best


def match_dialog_patterns(windows: Sequence[UiWindow], catalog: UiCatalog | None = None) -> UiDialogMatch | None:
    resolved_catalog = catalog or build_default_catalog()
    candidates = [window for window in windows if window.visible and (window.is_dialog or window.class_name == "#32770")]
    best_match: UiDialogMatch | None = None
    best_score = -1
    for window in candidates:
        title = _normalized_text(window.title)
        for pattern in resolved_catalog.dialog_patterns:
            cues: list[str] = []
            score = 0
            has_class = False
            has_title = False
            if window.class_name in pattern.class_names:
                cues.append(f"class:{window.class_name}")
                score += 3
                has_class = True
            elif any(window.class_name.startswith(prefix) for prefix in pattern.class_prefixes):
                cues.append(f"class-prefix:{window.class_name}")
                score += 2
                has_class = True
            for marker in pattern.title_markers:
                normalized_marker = _normalized_text(marker)
                if normalized_marker and normalized_marker in title:
                    cues.append(f"title:{marker}")
                    score += 4
                    has_title = True
                    break
            if score <= 0:
                continue
            evidence = EvidenceLevel.RELIABLE if has_class and has_title else EvidenceLevel.PARTIAL
            match = UiDialogMatch(
                kind=pattern.kind,
                label=pattern.label,
                hwnd=window.hwnd,
                evidence_level=evidence,
                cues=tuple(cues),
                notes=pattern.notes,
            )
            if score > best_score:
                best_score = score
                best_match = match

    if best_match is not None:
        return best_match
    if candidates:
        dialog = candidates[0]
        label = dialog.title or dialog.class_name or "Unknown dialog"
        return UiDialogMatch(
            kind="unknown-dialog",
            label=label,
            hwnd=dialog.hwnd,
            evidence_level=EvidenceLevel.RAW,
            cues=(f"class:{dialog.class_name}",) if dialog.class_name else (),
            notes=("Visible modal-like dialog requires operator review.",),
        )
    return None


def _match_evidence(*, has_class: bool, has_title: bool, has_panel: bool) -> EvidenceLevel:
    if has_class and has_title:
        return EvidenceLevel.RELIABLE
    if has_title or has_panel or has_class:
        return EvidenceLevel.PARTIAL
    return EvidenceLevel.RAW


def _normalized_text(value: str | None) -> str:
    if value is None:
        return ""
    return " ".join(value.casefold().split())