from __future__ import annotations

from typing import Protocol

from ..models import UiWindow


class UiObserverBackend(Protocol):
    backend_name: str

    def list_windows(self, *, target_pid: int | None = None, process_name: str | None = None) -> tuple[UiWindow, ...]:
        ...

    def focus_window(self, hwnd: int) -> bool:
        ...