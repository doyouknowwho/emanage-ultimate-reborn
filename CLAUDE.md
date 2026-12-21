# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

A reverse-engineering effort to replace **GReddy e-Manage Ultimate (EMU)** — a piggyback engine-management box whose original PC software (`eManagerII.exe`) only runs on 32-bit Windows (98/Me/2000/XP/Vista/7). The goal is a modern Windows 10/11 x64 client that talks to the real box over USB, reads/writes its 16×16 maps, and datalogs in real time.

The box uses a proprietary binary protocol over USB 1.1 through a Silicon Labs chip (`SiUSBXp.dll` / `emng2usb.sys`). The work has three layers: (1) **reverse-engineer** the original binaries in Ghidra, (2) **rebuild** a clean Python protocol/transport client, (3) **bridge** the original 32-bit EXE to the box on x64 so its behavior can be observed live.

This is not a typical app repo — much of it is RE evidence (Ghidra exports, USB captures, transcripts, notes). The actual buildable code lives in three Python packages under a shared `.venv`.

## The three Python packages

All share the single workspace virtualenv at `.venv/`. There is no `pip install` of these packages by default — tests are run with the discover commands below, which set the import root via `-t`. Source uses a `src/` layout (`<pkg>/src/<module>`), so running CLIs directly requires the `run_*.py` launchers (they inject `src/` into the path) or `PYTHONPATH`.

* `rebuild_client/` — the clean-room EMU protocol + transport client (package `emu_client`). This is the core deliverable. Encodes the additive-checksum `A0/A1` framing, the captured `connect` handshake, short/extended polling, `A0 07 04` map reads, `A0 08` log reads, an A0 session state machine, offline decoders, and an `.EM2` read-side projector. Transport is pluggable: a mock transport for offline tests and an optional PyUSB backend for real hardware (`VID 0D89 / PID 0301`). Key modules: `protocol.py` (framing/builders), `session.py` (state machine), `transport.py`, `client.py`, `em2.py` / `lg2.py` (file formats), `snapshot.py`, `realtime.py`, `web_monitor.py`, `emgusb_bridge.py`.
* `companion_app/` — a modern AI "companion" runtime (package `emu_companion`) that wraps the EMU workflow. Layered, dependency-light architecture (stdlib + SQLite only in the core). Subsystems: `ai/` (provider registry, Mistral HTTP adapter, streaming, structured output), `sessions/` (SQLite-backed conversations, reduction, summaries, handoff), `customization/` (agents/personas/tasks), `state/` (unified state backbone + adapters/projection), `ui_observer/` (read-only Win32 UI observation with a fake backend for tests), `advisory/` (FE3 measurement-gated tuning advice), `approval/` (preview→request→allow-once/deny→execute audit trail), `web/` (local JSON+SSE web shell). **Safety invariant:** execution is limited to reversible navigation; edit proposals and hardware writes stay previewed/blocked.
* `bridge_emgusb/` — a drop-in `EmgUsb.dll` shim (built with Zig, prebuilt at `shim/out/EmgUsb.dll`) that lets the original 32-bit `eManagerII.exe` reach the real box on x64 via a Python+PyUSB broker. Launched through `launch_original_with_bridge.ps1`. Used to observe the legacy software live without the original Vista 32-bit kernel driver.

## Commands

Use the workspace venv Python explicitly. From the **workspace root** (PowerShell):

```powershell
# Run all tests for a package (note the -t import root)
& .\.venv\Scripts\python.exe -m unittest discover -s rebuild_client/tests -t rebuild_client
& .\.venv\Scripts\python.exe -m unittest discover -s companion_app/tests -t companion_app

# Run a single test module / case
& .\.venv\Scripts\python.exe -m unittest discover -s rebuild_client/tests -t rebuild_client -p test_protocol.py
& .\.venv\Scripts\python.exe -m unittest emu_companion.tests.test_ai_core   # if package importable

# rebuild_client runtime stages (offline by default; hardware via PyUSB)
& .\.venv\Scripts\python.exe rebuild_client\run_probe_transport.py          # stage 0: read-only transport probe, sends no A0 traffic
& .\.venv\Scripts\python.exe rebuild_client\run_probe_session.py            # bounded session: connect + poll (short poll default)
& .\.venv\Scripts\python.exe rebuild_client\run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8765   # live logger dashboard at http://127.0.0.1:8765/
& .\.venv\Scripts\python.exe rebuild_client\run_download_map.py             # replay known download-phase A0 07 04 reads
& .\.venv\Scripts\python.exe rebuild_client\run_log_session.py              # bounded A0 08 log reads

# companion_app web shell
& .\.venv\Scripts\python.exe companion_app\run_web_companion.py             # demo mode
& .\.venv\Scripts\python.exe companion_app\run_web_companion.py --mode monitor --monitor-base-url http://127.0.0.1:8765

# bridge the original EXE to the real box on x64
& .\bridge_emgusb\launch_original_with_bridge.ps1
```

**Hardware-link exclusivity:** only one process may own the USB box at a time. Do not run `rebuild_client` live monitoring and the `bridge_emgusb` original software against the same box simultaneously. `companion_app` stays read-only and never opens a second USB owner — it ingests over HTTP (`monitor` mode) or observes the Win32 UI (`legacy-ui` mode).

## Live-hardware stage discipline

`rebuild_client` runtime paths are deliberately staged from least to most intrusive, and code/PRs should preserve that ordering: `probe` (read-only, no A0 sent) → `probe-session` (connect+poll) → `map-read-once` / `map-read-session` / `download-map` (reads) → `log-session`. Live runs maintain a strict OUT whitelist and only send reads the device announces. Handshake campaigns auto-write one Markdown report per test under `notes/hardware_tests/`. The `.EM2` snapshot builder is intentionally conservative: it reports conflicts and divergence from a reference file rather than asserting one authoritative variant.

## Reverse-engineering stack (Ghidra + MCP)

The original binaries live in `original_software GReddy e-manage Ultimate/`. RE is driven through Ghidra 12.0.4 with the GhidraMCP plugin exposing an HTTP server on `127.0.0.1:8080`, bridged to MCP over stdio (`.vscode/mcp.json`). Full setup, exact paths, and the plugin-recompile procedure are in [SETUP_RE_VSCODE.md](SETUP_RE_VSCODE.md). The MCP tools (`mcp_ghidramcp_*`) only work when Ghidra is open with a CodeBrowser active on an analyzed binary.

When renaming functions during RE, use the project prefixes: `emu_usb_`, `emu_proto_`, `emu_map_`, `emu_ui_`, `emu_io_`, `emu_init_`, `emu_calc_` (see [.github/copilot-instructions.md](.github/copilot-instructions.md) for the documentation format and full methodology).

## Evidence directories (not code)

`ghidra_exports*/` (decompiler/export output), `captures_usb/` + `captures_api/` + `captures_procmon/` (USB/API/Procmon captures), `notes/` (`usb_analysis/`, `transcripts/`, `hardware_tests/`, `livrables/`), `docs/ai_companion/` (companion design lots), `EMU REVERSE ENGINEERING - librairie/` (the structured RE documentation library). The `scripts/` dir holds RE helper scripts (Ghidra `.java`/`.py` exporters, `.EM2`/`.lg2` decoders, USB/timeline analysis). `Archives dont use/` is exactly that — ignore it.

## Conventions

* Most planning docs, RE notes, and `copilot-instructions.md` are in **French**; the rebuilt code and its docstrings are in English. Match the language of the file you are editing.
* The companion core deliberately avoids third-party runtime deps (stdlib + SQLite). Don't introduce new dependencies there without cause; provider SDKs stay isolated behind `ai/providers/`.
* Protocol facts are evidence-gated. When touching `protocol.py`/`session.py`, keep the distinction between confirmed-from-capture behavior and hypotheses — captured frame constants (e.g. `CAPTURED_CONNECT_REQUEST_HEX`) are ground truth, not to be "cleaned up."


