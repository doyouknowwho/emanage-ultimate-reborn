# EMU AI Companion

This package holds the modern companion runtime that wraps around `eManagerII.exe`.

Lots `02` through `09` currently implement:

- provider and model selection from configuration
- a provider registry that keeps SDK details out of product layers
- a `Mistral` HTTP adapter as the default provider implementation
- streaming assistant events and the contract presence states
- optional structured-output decoding on final responses
- SQLite-backed conversation sessions and resume snapshots
- context bundle injection for bridge, legacy UI, engine, agent, and persona refs
- transcript reduction, rolling summaries, and handoff generation
- agent registry, persona activation, reusable tasks, and layered instruction composition
- FE3 specialization metadata and guardrails for later tuning-specific lots
- a unified state backbone that keeps transport, protocol, runtime, legacy UI, recommendations, and pending actions separate
- adapters for existing `rebuild_client` monitor/import/session payloads and projection back into `ContextBundle`
- a zero-dependency Windows UI observer seam with a fake backend for tests and a native Win32 backend for live discovery
- safe UI navigation primitives that stay read-only or reversible, with only main-window focus executable in this lot
- a dependency-light local web shell with JSON plus SSE endpoints, workshop chat, telemetry panels, selector controls, and an approval center
- an FE3-governed advisory layer that converts live constants and legacy UI context into measurement-gated observations, risks, and workshop next steps without inventing facts
- an approval workflow that records previews, request or allow-once or deny decisions, and per-action audit events in SQLite
- explicit preview, request, allow-once, deny, and execute routes, with execution limited to reversible navigation and hardware writes still blocked
- explicit runtime modes for the shell: `demo`, `monitor`, and `legacy-ui`
- read-only `monitor` ingestion from `rebuild_client` over HTTP, plus `legacy-ui` observation through the native Win32 observer without opening USB

It intentionally limits execution to explicit allow-once reversible navigation. Edit proposals and hardware writes remain previewed or blocked in this lot.

## Configuration Shape

Example `ai-config.toml`:

```toml
[default]
provider = "mistral"
model = "mistral-small-latest"

[providers.mistral]
base_url = "https://api.mistral.ai"
api_key_env = "MISTRAL_API_KEY"
timeout_s = 60.0

[providers.mistral.extra_headers]
X-Companion = "emu-ai"
```

## Running Tests

From the workspace root:

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s companion_app/tests -t companion_app
```

## Demo UI

From the workspace root:

```powershell
& .\.venv\Scripts\python.exe companion_app\run_web_companion.py
```

## Live Modes

Read-only `monitor` mode, with `rebuild_client/run_live_monitor_web.py` owning the USB link:

```powershell
& .\.venv\Scripts\python.exe rebuild_client\run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8765
& .\.venv\Scripts\python.exe companion_app\run_web_companion.py --mode monitor --monitor-base-url http://127.0.0.1:8765
```

Read-only `legacy-ui` mode, with `bridge_emgusb/launch_original_with_bridge.ps1` owning the USB link through the original software:

```powershell
& .\bridge_emgusb\launch_original_with_bridge.ps1
& .\.venv\Scripts\python.exe companion_app\run_web_companion.py --mode legacy-ui --legacy-process-name eManagerII.exe
```

Do not run `monitor` mode and the bridge-backed original software against the same box at the same time. The companion stays read-only in both modes and never opens a second USB owner path.