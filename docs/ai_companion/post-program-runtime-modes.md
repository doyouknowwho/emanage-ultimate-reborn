# EMU AI Companion Post-Program Runtime Modes

## Scope implemented

- explicit companion bootstrap modes: `demo`, `monitor`, and `legacy-ui`
- read-only `monitor` ingestion from `rebuild_client` over HTTP using `/state` and `/import/state`
- read-only `legacy-ui` observation through the native Win32 UI observer pointed at `eManagerII.exe`
- operator-facing shell context now surfaces monitor message, sample count, and import phase or message

## Ownership rules preserved

- `monitor` mode assumes `rebuild_client` is the single USB owner
- `legacy-ui` mode assumes `bridge_emgusb` plus `eManagerII.exe` is the single USB owner
- the companion does not open USB in either mode and does not trigger `/import/start` automatically
- approved execution remains limited to reversible main-window focus only

## Operator commands

Start `monitor` mode:

```powershell
& .\.venv\Scripts\python.exe rebuild_client\run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8765
& .\.venv\Scripts\python.exe companion_app\run_web_companion.py --mode monitor --monitor-base-url http://127.0.0.1:8765
```

Start `legacy-ui` mode:

```powershell
& .\bridge_emgusb\launch_original_with_bridge.ps1
& .\.venv\Scripts\python.exe companion_app\run_web_companion.py --mode legacy-ui --legacy-process-name eManagerII.exe
```

## Current limits

- the live shell still uses a local safe stub assistant for these modes; this pass focuses on runtime consolidation, not remote provider wiring
- `monitor` mode mirrors the existing rebuild_client contract and intentionally keeps import start outside the companion
- `legacy-ui` mode observes the live original software surface but does not widen UI execution beyond `focus-main-window`