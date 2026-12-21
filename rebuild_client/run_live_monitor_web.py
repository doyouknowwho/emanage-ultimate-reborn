# pyright: reportMissingImports=false

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "src"))

    from emu_client.web_monitor import main as monitor_main

    return monitor_main(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())