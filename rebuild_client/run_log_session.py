# pyright: reportMissingImports=false

from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "src"))

    from emu_client.cli import main as cli_main

    argv = [sys.argv[0], "log-session"]
    if len(sys.argv) > 1:
        argv.extend(sys.argv[1:])
    else:
        argv.extend(["--timeout-ms", "1000", "--request-kind", "1", "--start-index", "0", "--end-index", "4", "--max-reads", "4"])
    sys.argv = argv
    return cli_main()


if __name__ == "__main__":
    raise SystemExit(main())
