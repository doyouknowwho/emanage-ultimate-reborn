# pyright: reportMissingImports=false

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "src"))

    from emu_client.cli import main as cli_main

    argv = [sys.argv[0], "live-monitor"]
    if len(sys.argv) > 1:
        argv.extend(sys.argv[1:])
    else:
        argv.extend(["--timeout-ms", "1000", "--selector", "0", "--max-frames", "16", "--idle-timeouts", "4"])
    sys.argv = argv
    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
