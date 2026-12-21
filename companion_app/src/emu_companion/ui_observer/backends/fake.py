from __future__ import annotations

from collections.abc import Sequence

from ..models import UiWindow


class FakeUiBackend:
    backend_name = "fake"

    def __init__(self, windows: Sequence[UiWindow] = ()) -> None:
        self._windows = tuple(windows)
        self.focused_hwnds: list[int] = []

    def list_windows(self, *, target_pid: int | None = None, process_name: str | None = None) -> tuple[UiWindow, ...]:
        filtered: list[UiWindow] = []
        normalized_process = process_name.casefold() if isinstance(process_name, str) and process_name else None
        for window in self._windows:
            if target_pid is not None and window.pid != target_pid:
                continue
            if normalized_process is not None:
                if window.process_name is None or window.process_name.casefold() != normalized_process:
                    continue
            filtered.append(window)
        return tuple(filtered)

    def focus_window(self, hwnd: int) -> bool:
        if any(window.hwnd == hwnd for window in self._windows):
            self.focused_hwnds.append(hwnd)
            return True
        return False