r"""Launcher for the E-Manage Ultimate Reborn desktop app.

From the workspace root:
    & .\.venv\Scripts\python.exe reborn_app\run_app.py --dev   # with Vite dev server running
    & .\.venv\Scripts\python.exe reborn_app\run_app.py         # loads built frontend/dist
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shell.main import main  # noqa: E402

if __name__ == "__main__":
    main()
