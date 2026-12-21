from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from ..sessions.context import EvidenceLevel
from ..state import ActionClass
from ..state.models import UiBlockingState


@dataclass(frozen=True, slots=True)
class UiRect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    def to_dict(self) -> dict[str, object]:
        return {
            "left": self.left,
            "top": self.top,
            "right": self.right,
            "bottom": self.bottom,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> UiRect:
        return cls(
            left=int(raw.get("left", 0)),
            top=int(raw.get("top", 0)),
            right=int(raw.get("right", 0)),
            bottom=int(raw.get("bottom", 0)),
        )


@dataclass(frozen=True, slots=True)
class UiWindow:
    hwnd: int
    pid: int | None = None
    process_name: str | None = None
    class_name: str = ""
    title: str | None = None
    visible: bool = True
    enabled: bool = True
    is_dialog: bool = False
    rect: UiRect | None = None
    children: tuple[UiWindow, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "hwnd": self.hwnd,
            "pid": self.pid,
            "process_name": self.process_name,
            "class_name": self.class_name,
            "title": self.title,
            "visible": self.visible,
            "enabled": self.enabled,
            "is_dialog": self.is_dialog,
            "rect": None if self.rect is None else self.rect.to_dict(),
            "children": [child.to_dict() for child in self.children],
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> UiWindow:
        children_raw = raw.get("children", [])
        children: list[UiWindow] = []
        if isinstance(children_raw, Sequence) and not isinstance(children_raw, (str, bytes)):
            for child in children_raw:
                if isinstance(child, Mapping):
                    children.append(cls.from_dict(child))
        rect_raw = raw.get("rect")
        return cls(
            hwnd=int(raw.get("hwnd", 0)),
            pid=_optional_int(raw.get("pid")),
            process_name=_optional_str(raw.get("process_name")),
            class_name=str(raw.get("class_name", "")),
            title=_optional_str(raw.get("title")),
            visible=bool(raw.get("visible", True)),
            enabled=bool(raw.get("enabled", True)),
            is_dialog=bool(raw.get("is_dialog", False)),
            rect=UiRect.from_dict(rect_raw) if isinstance(rect_raw, Mapping) else None,
            children=tuple(children),
        )


@dataclass(frozen=True, slots=True)
class UiPageMatch:
    key: str
    label: str
    evidence_level: EvidenceLevel
    score: int
    cues: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "label": self.label,
            "evidence_level": self.evidence_level.value,
            "score": self.score,
            "cues": list(self.cues),
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> UiPageMatch:
        return cls(
            key=str(raw["key"]),
            label=str(raw["label"]),
            evidence_level=EvidenceLevel(str(raw.get("evidence_level", EvidenceLevel.RAW.value))),
            score=int(raw.get("score", 0)),
            cues=_string_tuple(raw.get("cues")),
            notes=_string_tuple(raw.get("notes")),
        )


@dataclass(frozen=True, slots=True)
class UiDialogMatch:
    kind: str
    label: str
    hwnd: int | None
    evidence_level: EvidenceLevel
    cues: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "label": self.label,
            "hwnd": self.hwnd,
            "evidence_level": self.evidence_level.value,
            "cues": list(self.cues),
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> UiDialogMatch:
        return cls(
            kind=str(raw["kind"]),
            label=str(raw["label"]),
            hwnd=_optional_int(raw.get("hwnd")),
            evidence_level=EvidenceLevel(str(raw.get("evidence_level", EvidenceLevel.RAW.value))),
            cues=_string_tuple(raw.get("cues")),
            notes=_string_tuple(raw.get("notes")),
        )


@dataclass(frozen=True, slots=True)
class UiNavigationPrimitive:
    primitive_id: str
    key: str
    label: str
    action_class: ActionClass = ActionClass.NAVIGATE
    reversible: bool = True
    executable: bool = False
    target_hwnd: int | None = None
    preview_payload: Mapping[str, object] = field(default_factory=dict)
    blocked_reason: str | None = None
    notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "primitive_id": self.primitive_id,
            "key": self.key,
            "label": self.label,
            "action_class": self.action_class.value,
            "reversible": self.reversible,
            "executable": self.executable,
            "target_hwnd": self.target_hwnd,
            "preview_payload": dict(self.preview_payload),
            "blocked_reason": self.blocked_reason,
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> UiNavigationPrimitive:
        return cls(
            primitive_id=str(raw["primitive_id"]),
            key=str(raw["key"]),
            label=str(raw["label"]),
            action_class=ActionClass(str(raw.get("action_class", ActionClass.NAVIGATE.value))),
            reversible=bool(raw.get("reversible", True)),
            executable=bool(raw.get("executable", False)),
            target_hwnd=_optional_int(raw.get("target_hwnd")),
            preview_payload=_mapping_copy(raw.get("preview_payload")),
            blocked_reason=_optional_str(raw.get("blocked_reason")),
            notes=_string_tuple(raw.get("notes")),
        )


@dataclass(frozen=True, slots=True)
class UiObservationSnapshot:
    observed_at: str
    backend_name: str
    source_ref: str
    target_pid: int | None = None
    process_name: str | None = None
    windows: tuple[UiWindow, ...] = ()
    main_window: UiWindow | None = None
    modal_dialog: UiDialogMatch | None = None
    relevant_controls: tuple[UiWindow, ...] = ()
    page_matches: tuple[UiPageMatch, ...] = ()
    active_page_key: str | None = None
    active_page_label: str | None = None
    selected_panel: str | None = None
    blocking_state: UiBlockingState = UiBlockingState.UNKNOWN
    blocking_reason: str | None = None
    freshness_ms: int | None = None
    evidence_level: EvidenceLevel = EvidenceLevel.RAW
    navigation_primitives: tuple[UiNavigationPrimitive, ...] = ()
    notes: tuple[str, ...] = ()
    fragile_areas: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "observed_at": self.observed_at,
            "backend_name": self.backend_name,
            "source_ref": self.source_ref,
            "target_pid": self.target_pid,
            "process_name": self.process_name,
            "windows": [window.to_dict() for window in self.windows],
            "main_window": None if self.main_window is None else self.main_window.to_dict(),
            "modal_dialog": None if self.modal_dialog is None else self.modal_dialog.to_dict(),
            "relevant_controls": [control.to_dict() for control in self.relevant_controls],
            "page_matches": [match.to_dict() for match in self.page_matches],
            "active_page_key": self.active_page_key,
            "active_page_label": self.active_page_label,
            "selected_panel": self.selected_panel,
            "blocking_state": self.blocking_state.value,
            "blocking_reason": self.blocking_reason,
            "freshness_ms": self.freshness_ms,
            "evidence_level": self.evidence_level.value,
            "navigation_primitives": [primitive.to_dict() for primitive in self.navigation_primitives],
            "notes": list(self.notes),
            "fragile_areas": list(self.fragile_areas),
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, object]) -> UiObservationSnapshot:
        return cls(
            observed_at=str(raw["observed_at"]),
            backend_name=str(raw["backend_name"]),
            source_ref=str(raw["source_ref"]),
            target_pid=_optional_int(raw.get("target_pid")),
            process_name=_optional_str(raw.get("process_name")),
            windows=tuple(UiWindow.from_dict(item) for item in _mapping_sequence(raw.get("windows"))),
            main_window=UiWindow.from_dict(raw.get("main_window")) if isinstance(raw.get("main_window"), Mapping) else None,
            modal_dialog=UiDialogMatch.from_dict(raw.get("modal_dialog"))
            if isinstance(raw.get("modal_dialog"), Mapping)
            else None,
            relevant_controls=tuple(
                UiWindow.from_dict(item) for item in _mapping_sequence(raw.get("relevant_controls"))
            ),
            page_matches=tuple(UiPageMatch.from_dict(item) for item in _mapping_sequence(raw.get("page_matches"))),
            active_page_key=_optional_str(raw.get("active_page_key")),
            active_page_label=_optional_str(raw.get("active_page_label")),
            selected_panel=_optional_str(raw.get("selected_panel")),
            blocking_state=UiBlockingState(str(raw.get("blocking_state", UiBlockingState.UNKNOWN.value))),
            blocking_reason=_optional_str(raw.get("blocking_reason")),
            freshness_ms=_optional_int(raw.get("freshness_ms")),
            evidence_level=EvidenceLevel(str(raw.get("evidence_level", EvidenceLevel.RAW.value))),
            navigation_primitives=tuple(
                UiNavigationPrimitive.from_dict(item)
                for item in _mapping_sequence(raw.get("navigation_primitives"))
            ),
            notes=_string_tuple(raw.get("notes")),
            fragile_areas=_string_tuple(raw.get("fragile_areas")),
        )


def iter_window_tree(window: UiWindow) -> tuple[UiWindow, ...]:
    nodes: list[UiWindow] = [window]
    for child in window.children:
        nodes.extend(iter_window_tree(child))
    return tuple(nodes)


def find_window_by_hwnd(windows: Sequence[UiWindow], hwnd: int) -> UiWindow | None:
    for window in windows:
        if window.hwnd == hwnd:
            return window
        child_match = find_window_by_hwnd(window.children, hwnd)
        if child_match is not None:
            return child_match
    return None


def _mapping_copy(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        return {}
    return {str(key): item for key, item in value.items()}


def _mapping_sequence(value: object) -> tuple[Mapping[str, object], ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    result: list[Mapping[str, object]] = []
    for item in value:
        if isinstance(item, Mapping):
            result.append(item)
    return tuple(result)


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    return None


def _optional_str(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


def _string_tuple(value: object) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    return tuple(item for item in value if isinstance(item, str))