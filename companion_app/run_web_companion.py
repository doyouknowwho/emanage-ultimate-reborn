# pyright: reportMissingImports=false

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the EMU AI companion web shell")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8877)
    parser.add_argument("--mode", choices=("demo", "monitor", "legacy-ui"), default="demo")
    parser.add_argument("--monitor-base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--poll-interval-s", type=float, default=1.0)
    parser.add_argument("--legacy-process-name", default="eManagerII.exe")
    parser.add_argument("--legacy-pid", type=int, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "src"))

    from emu_companion.web import CompanionWebServer, create_demo_runtime, create_legacy_ui_runtime, create_monitor_runtime

    args = build_parser().parse_args(argv)
    if args.mode == "monitor":
        runtime = create_monitor_runtime(
            monitor_base_url=args.monitor_base_url,
            poll_interval_s=args.poll_interval_s,
        )
    elif args.mode == "legacy-ui":
        runtime = create_legacy_ui_runtime(
            target_pid=args.legacy_pid,
            process_name=args.legacy_process_name,
            poll_interval_s=args.poll_interval_s,
        )
    else:
        runtime = create_demo_runtime()

    server = CompanionWebServer(runtime, host=args.host, port=args.port)
    host, port = server.address
    print(f"EMU companion workshop console available at http://{host}:{port}/")
    print(f"mode={args.mode}")
    if args.mode == "monitor":
        print(f"monitor_base_url={args.monitor_base_url} poll_interval_s={args.poll_interval_s}")
    elif args.mode == "legacy-ui":
        print(
            "legacy_process_name="
            f"{args.legacy_process_name} legacy_pid={args.legacy_pid} poll_interval_s={args.poll_interval_s}"
        )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))