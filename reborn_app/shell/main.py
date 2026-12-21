"""pywebview shell for E-Manage Ultimate Reborn.

Starts the local backend HTTP server (serves the built Svelte UI + JSON API), then
opens it in a native WebView2 window (no browser).
  --dev   loads the Vite dev server (run `npm run dev`); Vite proxies /api to the backend
  default loads the backend server URL (serves built dist + API, same origin)
  --url   loads an explicit URL
"""
from __future__ import annotations

import argparse
import os
import sys

import webview

HERE = os.path.dirname(os.path.abspath(__file__))
REBORN_APP = os.path.dirname(HERE)
FRONTEND = os.path.join(REBORN_APP, "frontend")
DIST_DIR = os.path.join(FRONTEND, "dist")
DEV_URL = "http://localhost:5173"

# allow `from backend...` when running this file directly
if REBORN_APP not in sys.path:
    sys.path.insert(0, REBORN_APP)

from backend.core import RebornBackend  # noqa: E402
from backend.server import DEFAULT_PORT, RebornServer  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="E-Manage Ultimate Reborn desktop shell")
    ap.add_argument("--dev", action="store_true", help="charge le serveur Vite (npm run dev)")
    ap.add_argument("--url", default=None, help="URL explicite a charger")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="port du backend local")
    # Default: start with NO file loaded (real box import / manual open drives loading).
    ap.add_argument("--demo", action="store_true", help="ouvrir l'echantillon Mazda au demarrage (demo)")
    ap.add_argument("--no-autoload", action="store_true", help="(obsolete) conserve pour compat")
    return ap


class Api:
    """JS bridge: native OS file dialogs (window.pywebview.api.* from the frontend).

    NB: keep NO public attributes here — pywebview serializes the js_api object to JS, and
    holding a reference to the window causes infinite recursion on its native COM tree.
    Always resolve the window lazily via webview.windows.
    """

    def pick_em2(self) -> str:
        win = webview.windows[0] if webview.windows else None
        if not win:
            return ""
        res = win.create_file_dialog(
            webview.OPEN_DIALOG,
            allow_multiple=False,
            file_types=("Cartographie EMU (*.EM2;*.em2)", "Tous les fichiers (*.*)"),
        )
        if not res:
            return ""
        return res[0] if isinstance(res, (list, tuple)) else str(res)

    def save_em2(self, default_name: str = "tune_reborn.EM2") -> str:
        win = webview.windows[0] if webview.windows else None
        if not win:
            return ""
        res = win.create_file_dialog(
            webview.SAVE_DIALOG, save_filename=default_name,
            file_types=("Cartographie EMU (*.EM2;*.em2)", "Tous les fichiers (*.*)"),
        )
        if not res:
            return ""
        return res[0] if isinstance(res, (list, tuple)) else str(res)

    def save_reblog(self, default_name: str = "passe.reblog", fmt: str = ".reblog") -> str:
        """Native Save-As for a logger pass. `fmt` (.reblog or .lg2) is chosen in the app
        and FORCED onto the returned path — the native filter alone is unreliable about the
        extension. Opens in / remembers the last-used folder. Returns "" if cancelled."""
        win = webview.windows[0] if webview.windows else None
        if not win:
            return ""
        from backend import logs  # noqa: E402

        fmt = (fmt or ".reblog").lower()
        if fmt == ".lg2":
            file_types = ("Log boitier GReddy (*.lg2)", "Tous les fichiers (*.*)")
        else:
            file_types = ("Passe Reborn (*.reblog)", "Tous les fichiers (*.*)")
        res = win.create_file_dialog(
            webview.SAVE_DIALOG,
            directory=logs.get_last_save_dir() or "",
            save_filename=default_name,
            file_types=file_types,
        )
        if not res:
            return ""
        path = res[0] if isinstance(res, (list, tuple)) else str(res)
        if path and not path.lower().endswith(fmt):
            path = os.path.splitext(path)[0] + fmt
        if path:
            logs.set_last_save_dir(os.path.dirname(os.path.abspath(path)))
        return path

    def open_log_file(self) -> str:
        """Native Open dialog for a saved pass / box log. Opens in the last-used
        folder. Returns the chosen path, or "" if cancelled."""
        win = webview.windows[0] if webview.windows else None
        if not win:
            return ""
        from backend import logs  # noqa: E402

        res = win.create_file_dialog(
            webview.OPEN_DIALOG,
            directory=logs.get_last_save_dir() or "",
            allow_multiple=False,
            file_types=(
                "Logs (*.reblog;*.lg2)",
                "Passe Reborn (*.reblog)",
                "Log boitier GReddy (*.lg2)",
                "Tous les fichiers (*.*)",
            ),
        )
        if not res:
            return ""
        path = res[0] if isinstance(res, (list, tuple)) else str(res)
        if path:
            logs.set_last_save_dir(os.path.dirname(os.path.abspath(path)))
        return path

    # --- frameless window controls (called by the custom titlebar) ----------
    def minimize(self) -> None:
        win = webview.windows[0] if webview.windows else None
        if win:
            win.minimize()

    def maximize(self) -> None:
        win = webview.windows[0] if webview.windows else None
        if win:
            win.maximize()

    def restore(self) -> None:
        win = webview.windows[0] if webview.windows else None
        if win:
            win.restore()

    def close(self) -> None:
        win = webview.windows[0] if webview.windows else None
        if win:
            win.destroy()


def _window_state_file() -> str:
    from backend import logs
    return os.path.join(logs.LOGS_DIR, "window_state.json")


def _manage_window() -> None:
    """Frameless pywebview windows aren't natively maximizable (pywebview limitation), so we
    drive the native window in PHYSICAL pixels via Win32: fill the monitor work area on first
    run (or restore the saved geometry), then persist position/size as the user moves/resizes."""
    import ctypes
    import json
    import time
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    our_pid = kernel32.GetCurrentProcessId()
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def find_hwnd():
        res: list[tuple[int, int]] = []

        def cb(hwnd, _l):  # noqa: ANN001
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == our_pid and user32.IsWindowVisible(hwnd):
                r = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                res.append((hwnd, (r.right - r.left) * (r.bottom - r.top)))
            return True

        user32.EnumWindows(WNDENUMPROC(cb), 0)
        return max(res, key=lambda t: t[1])[0] if res else None

    hwnd = None
    for _ in range(80):  # up to ~8s until the native window exists
        hwnd = find_hwnd()
        if hwnd:
            break
        time.sleep(0.1)
    if not hwnd:
        return

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    def work_area() -> tuple[int, int, int, int]:
        hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        w = mi.rcWork
        return (w.left, w.top, w.right - w.left, w.bottom - w.top)

    def set_rect(x: int, y: int, w: int, h: int) -> None:
        user32.SetWindowPos(hwnd, 0, x, y, w, h, 0x0004 | 0x0010)  # NOZORDER | NOACTIVATE

    def on_screen(x: int, y: int, w: int, h: int) -> bool:
        """True if the rect overlaps the virtual desktop by a usable amount. Rejects the
        (-32000,-32000) sentinel Windows reports for minimized windows and stale geometry
        from a monitor that's no longer connected — otherwise the window restores invisible."""
        gsm = user32.GetSystemMetrics
        vx, vy, vw, vh = gsm(76), gsm(77), gsm(78), gsm(79)  # SM_*VIRTUALSCREEN
        ix, iy = max(x, vx), max(y, vy)
        ax, ay = min(x + w, vx + vw), min(y + h, vy + vh)
        return (ax - ix) >= 200 and (ay - iy) >= 150

    st: dict = {}
    try:
        with open(_window_state_file(), encoding="utf-8") as f:
            st = json.load(f)
    except Exception:  # noqa: BLE001
        pass

    if st.get("maximized", True) or "w" not in st:
        set_rect(*work_area())                       # first run / maximized -> fill work area
    else:
        x, y, w, h = int(st["x"]), int(st["y"]), int(st["w"]), int(st["h"])
        if w >= 300 and h >= 200 and on_screen(x, y, w, h):
            set_rect(x, y, w, h)
        else:
            set_rect(*work_area())                   # saved geometry is off-screen -> recover

    last = None
    while user32.IsWindow(hwnd):
        if user32.IsIconic(hwnd):                    # minimized: GetWindowRect is (-32000,…);
            time.sleep(1.5)                          # never persist that, or restore breaks
            continue
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        wa = work_area()
        cur = (r.left, r.top, r.right - r.left, r.bottom - r.top)
        if cur[0] <= -30000 or cur[1] <= -30000 or cur[2] < 300 or cur[3] < 200:
            time.sleep(1.5)                          # guard against any other off-screen sentinel
            continue
        maximized = abs(cur[2] - wa[2]) < 6 and abs(cur[3] - wa[3]) < 6
        snap = (cur, maximized)
        if snap != last:
            last = snap
            try:
                with open(_window_state_file(), "w", encoding="utf-8") as f:
                    json.dump({"x": cur[0], "y": cur[1], "w": cur[2], "h": cur[3],
                               "maximized": maximized}, f)
            except Exception:  # noqa: BLE001
                pass
        time.sleep(1.5)


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)

    backend = RebornBackend()
    if args.demo:  # opt-in only; normal startup has no file loaded
        backend.autoload_default()

    server = RebornServer(backend, DIST_DIR, port=args.port)
    server.start_background()

    if args.url:
        target = args.url
    elif args.dev:
        target = DEV_URL  # Vite proxies /api + /events to the backend
    else:
        target = server.url  # serves built dist + API at the same origin

    window = webview.create_window(
        "E-Manage Ultimate Reborn",
        target,
        width=1440,
        height=900,
        min_size=(1024, 680),
        background_color="#0e1014",
        js_api=Api(),
        frameless=True,      # custom in-app titlebar (App.svelte .titlebar)
        easy_drag=False,     # drag only via .pywebview-drag-region, not the whole window
        maximized=True,      # request maximized; also forced below for frameless/WebView2
    )

    def _maximize_on_start() -> None:
        # frameless + WebView2 ignores maximized= and window.maximize(); force a real OS
        # maximize via Win32 ShowWindow(SW_MAXIMIZE) on every top-level window owned by THIS
        # process (robust — no dependency on the exact window title). Runs in pywebview's
        # worker thread, so it won't block the GUI.
        try:
            _manage_window()
        except Exception:  # noqa: BLE001
            pass

    webview.start(_maximize_on_start, debug=args.dev)


if __name__ == "__main__":
    main()
