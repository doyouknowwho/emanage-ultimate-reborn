# pyright: reportMissingImports=false

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "src"))

    from emu_client.cli import main as cli_main

    argv = [sys.argv[0], "map-read-once"]
    if len(sys.argv) > 1:
        argv.extend(sys.argv[1:])
    sys.argv = argv
    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())