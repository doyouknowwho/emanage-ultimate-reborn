from __future__ import annotations

import os
from pathlib import Path

from ..models import UiRect, UiWindow


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    SW_RESTORE = 9
    MAX_CLASS_NAME = 256

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", ctypes.c_long),
            ("top", ctypes.c_long),
            ("right", ctypes.c_long),
            ("bottom", ctypes.c_long),
        ]


    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class NativeWin32UiBackend:
    backend_name = "native-win32"

    def list_windows(self, *, target_pid: int | None = None, process_name: str | None = None) -> tuple[UiWindow, ...]:
        if os.name != "nt":
            return ()

        normalized_process = process_name.casefold() if isinstance(process_name, str) and process_name else None
        windows: list[UiWindow] = []

        def callback(hwnd: int, _: int) -> bool:
            if not bool(user32.IsWindow(hwnd)):
                return True
            pid = _window_pid(hwnd)
            if target_pid is not None and pid != target_pid:
                return True
            executable_name = _process_name(pid) if pid is not None else None
            if normalized_process is not None:
                if executable_name is None or executable_name.casefold() != normalized_process:
                    return True
            if not bool(user32.IsWindowVisible(hwnd)):
                return True
            windows.append(_build_window(hwnd, pid=pid, process_name=executable_name))
            return True

        enum_proc = WNDENUMPROC(callback)
        user32.EnumWindows(enum_proc, 0)
        return tuple(windows)

    def focus_window(self, hwnd: int) -> bool:
        if os.name != "nt":
            return False
        if not bool(user32.IsWindow(hwnd)):
            return False
        user32.ShowWindow(hwnd, SW_RESTORE)
        return bool(user32.SetForegroundWindow(hwnd))


def _build_window(hwnd: int, *, pid: int | None, process_name: str | None) -> UiWindow:
    children: list[UiWindow] = []

    def callback(child_hwnd: int, _: int) -> bool:
        children.append(_build_window(child_hwnd, pid=pid, process_name=process_name))
        return True

    if os.name == "nt":
        enum_proc = WNDENUMPROC(callback)
        user32.EnumChildWindows(hwnd, enum_proc, 0)

    return UiWindow(
        hwnd=int(hwnd),
        pid=pid,
        process_name=process_name,
        class_name=_window_class_name(hwnd),
        title=_window_text(hwnd),
        visible=bool(user32.IsWindowVisible(hwnd)) if os.name == "nt" else True,
        enabled=bool(user32.IsWindowEnabled(hwnd)) if os.name == "nt" else True,
        is_dialog=_window_class_name(hwnd) == "#32770",
        rect=_window_rect(hwnd),
        children=tuple(children),
    )


def _window_pid(hwnd: int) -> int | None:
    if os.name != "nt":
        return None
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value) if pid.value else None


def _process_name(pid: int | None) -> str | None:
    if os.name != "nt" or pid is None:
        return None
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return Path(buffer.value).name
    finally:
        kernel32.CloseHandle(handle)
    return None


def _window_text(hwnd: int) -> str | None:
    if os.name != "nt":
        return None
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return None
    buffer = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buffer, len(buffer))
    value = buffer.value.strip()
    return value or None


def _window_class_name(hwnd: int) -> str:
    if os.name != "nt":
        return ""
    buffer = ctypes.create_unicode_buffer(MAX_CLASS_NAME)
    user32.GetClassNameW(hwnd, buffer, len(buffer))
    return buffer.value


def _window_rect(hwnd: int) -> UiRect | None:
    if os.name != "nt":
        return None
    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return UiRect(left=int(rect.left), top=int(rect.top), right=int(rect.right), bottom=int(rect.bottom))