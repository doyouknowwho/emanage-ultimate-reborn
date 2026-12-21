# EMU Rebuild Client

This package is the first implementation-oriented slice of a modern e-manage-only client.

What is already encoded here:

- exact additive checksum framing for `A0/A1`
- exact captured `Tx: connect` frame builder
- short and extended poll builders
- `A0 07 04` map-read builder
- `Tx: log read` builder with an explicit zero-filled reserved tail byte
- a minimal A0 session state machine derived from the EXE
- offline decoders for handshake, poll replies, map reads, diagnostic tables, and log chunks
- `.EM2` read-side projector that turns `A1 xx 04` replies into deterministic file patches for the serializer families already closed in RE
- a pluggable transport layer with a mock transport and an optional PyUSB backend
- offline CLI/demo and unit tests

What is still intentionally left open:

- selector `1` extended-poll capture-backed behavior
- write-safe `.EM2` mutation and upload serialization
- hardware validation on a real Windows x64 transport stack

The optional PyUSB backend requires user-space USB access. WinUSB or libusbK are common choices, but this workspace has also observed a successful stage-0 open while Windows reported the legacy Silicon Labs USBXpress stack.

The live probe flow is intentionally split into stages:

- `probe` is a read-only stage 0 transport probe. It opens the device, resolves interface/endpoints, drains a bounded number of decoded RX frames, and never sends any A0 traffic.
- `probe-session` is the later stage that sends the session `connect` and `poll` frames.
- `probe-session` now also reports interleaved frames observed and filtered inside synchronous exchanges, including a dedicated `interleaved_cmd08_frames` view for live monitor/log traffic.
- `live-monitor` is the focused runtime path: it sends `connect`, enables extended poll, preserves any early interleaved `cmd0 = 0x08` frames, then drains the live stream and returns a compact summary of the observed log frames.
- `run_live_monitor_web.py` serves a small HTML dashboard over HTTP and streams the current runtime logger frame to the browser using Server-Sent Events, with RPM kept as the primary hero metric, checkbox-driven large charts for selected live constants, and a second read-only import tab that pauses the live worker, replays the proven `download-map` read path, and exposes JSON plus projected `.EM2` artifacts.
- `campaign-handshake` runs a bounded serial campaign of connect-focused variants to search for the first valid RX frame while keeping a strict OUT whitelist.
- `map-read-session` runs a bounded short-poll loop, sends only the scheduled `A0 07 04` reads announced by the device, and can now be capped with `--max-reads` for first-contact runtime validation.
- `map-read-once` runs the smallest explicit read path possible: `connect` then one chosen `A0 07 04` request.
- `download-map` connects once and proactively replays the known download-phase `A0 07 04` page/subpage set observed in capture.
- `log-session` connects once and drives bounded explicit `A0 08` reads, advancing by returned `current_index` when it moves and otherwise falling back to `requested_index + 1`.
- `run_probe_transport.py` is the simplest launcher for stage 0 from a fresh checkout because it injects `src/` automatically before calling the CLI.
- `run_probe_session.py` is the simplest launcher for the first bounded session test because it injects `src/` automatically and defaults to short poll, not extended poll.
- `run_live_monitor.py` is the simplest launcher for the continuous live runtime stream currently observed behind extended poll.
- `run_live_monitor_web.py` is the simplest launcher for a browser-based live logger page at `http://127.0.0.1:8765/`, with the 106 closed live channels, the documented out-of-frame logger constants, dedicated large charts for whichever live constants are checked in the table, and a browser-triggered read-only import workflow for the current box maps and parameters.
- `run_handshake_campaign.py` is the simplest launcher for the serial handshake campaign and auto-writes one Markdown report per executed test under `notes/hardware_tests/`.
- `run_map_read_session.py` is the simplest launcher for the bounded short-poll plus runtime-read stage.
- `run_map_read_once.py` is the simplest launcher for a direct single-block live read.
- `run_download_map.py` is the simplest launcher for a full proactive download-phase replay.
- `run_log_session.py` is the simplest launcher for a bounded explicit log-read session and defaults to the current RE-backed first-contact window.

Useful commands from the workspace root:

- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe -m unittest discover -s rebuild_client/tests -t rebuild_client`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_probe_transport.py`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_probe_transport.py --timeout-ms 250 --max-frames 16 --idle-timeouts 4`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_probe_session.py`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_probe_session.py --timeout-ms 1000`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_live_monitor.py --timeout-ms 1000 --selector 0 --max-frames 16 --idle-timeouts 4`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8765`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_handshake_campaign.py`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_map_read_session.py --timeout-ms 1000 --max-polls 1 --max-reads 1`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_map_read_once.py --page 0x01 --subpage 0x00`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_download_map.py --timeout-ms 2000`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe rebuild_client/run_log_session.py --timeout-ms 1000 --request-kind 1 --start-index 0 --end-index 4 --max-reads 4`
- `C:/path/to/emanage-ultimate-reborn/.venv/Scripts/python.exe -m unittest discover -s tests` from `rebuild_client/`

If you want to invoke `python -m emu_client.cli ...` directly, first install the package in editable mode or add `rebuild_client/src` to `PYTHONPATH`.

The snapshot builder is intentionally conservative:

- it groups all aggregated `A0 07 04` rows by `(page, subpage)`
- it selects the dominant response by count for patch application
- it reports conflicts when multiple projected variants exist for the same `(page, subpage)`
- it keeps the `1E/03..05` instability visible instead of pretending the sample `.EM2` is authoritative there
- when a reference `.EM2` is provided, it also reports the byte ranges where the dominant runtime snapshot diverges from that file
