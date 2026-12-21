# pyright: reportMissingImports=false
r"""Produce an AI-ready engine telemetry snapshot.

Two sources, one output shape:

  * ``live``  - poll the running web monitor (``run_live_monitor_web.py``) over
                HTTP for a short window and summarise it. The monitor owns the
                USB link; this launcher only reads its ``/state`` endpoint, so it
                never opens a second USB owner.
  * ``lg2``   - replay a recorded ``.lg2`` log (the legacy logger format). Works
                fully offline, no hardware needed.

The printed/JSON snapshot is meant to be read by a language model (or a human)
to diagnose AFR, fuelling, intake/thermal state, knock and so on. Map writes are
never performed here - this is read/observe only.

Examples (from the workspace root, PowerShell):

  & .\.venv\Scripts\python.exe rebuild_client\run_ai_snapshot.py \
        --lg2 "original_software GReddy e-manage Ultimate\Fichier log EMU2\14 09 2025 17L100.lg2" \
        --start-s 60 --end-s 65

  & .\.venv\Scripts\python.exe rebuild_client\run_ai_snapshot.py \
        --source live --window-s 4 --afr-preset bosch_lsu_generic --out notes\live_snapshots\snap.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path


def _add_src_to_path() -> Path:
    root = Path(__file__).resolve().parent
    sys.path.insert(0, str(root / "src"))
    return root


def _original_software_dir(root: Path) -> Path:
    return root.parent / "original_software GReddy e-manage Ultimate"


def _resolve_afr_calibration(args: argparse.Namespace):
    from emu_client.ai_telemetry import AFR_CALIBRATION_PRESETS, AfrCalibration

    base = AFR_CALIBRATION_PRESETS[args.afr_preset]
    overridden = any(v is not None for v in (args.lambda_min, args.lambda_max, args.afr_v_min, args.afr_v_max))
    return AfrCalibration(
        name=base.name if not overridden else f"{base.name}+override",
        v_min=args.afr_v_min if args.afr_v_min is not None else base.v_min,
        v_max=args.afr_v_max if args.afr_v_max is not None else base.v_max,
        lambda_min=args.lambda_min if args.lambda_min is not None else base.lambda_min,
        lambda_max=args.lambda_max if args.lambda_max is not None else base.lambda_max,
        note=base.note,
    )


def _load_lg2_window(args: argparse.Namespace, root: Path):
    """Decode a .lg2 file and return (specs, sample_rows, cycle_ms, label)."""
    import array

    from emu_client.ai_telemetry import ChannelSpec
    from emu_client.lg2 import (
        LG2_CHANNEL_COUNT,
        build_default_channel_catalog,
        load_lg2,
    )

    osw = _original_software_dir(root)
    catalog = build_default_channel_catalog(osw / "e-manage2US.txt", osw / "em2_scale.def")
    lg2 = load_lg2(args.lg2, channel_catalog=catalog)
    cycle_ms = lg2.header.cycle_ms
    total = lg2.header.sample_count

    raw = array.array("h")
    raw.frombytes(bytes(lg2.record_payload)[: total * LG2_CHANNEL_COUNT * 2])
    if sys.byteorder == "big":
        raw.byteswap()

    # Resolve the sample window. Default: last 10 s (or whole log if shorter).
    if args.all:
        start_idx, end_idx = 0, total
    else:
        rate = lg2.header.sample_rate_hz or 50.0
        if args.start_s is not None or args.end_s is not None:
            start_idx = int((args.start_s or 0.0) * rate)
            end_idx = int(args.end_s * rate) if args.end_s is not None else total
        else:
            end_idx = total
            start_idx = max(0, total - int(10.0 * rate))
    start_idx = max(0, min(start_idx, total))
    end_idx = max(start_idx, min(end_idx, total))

    rows = [
        raw[i * LG2_CHANNEL_COUNT : (i + 1) * LG2_CHANNEL_COUNT]
        for i in range(start_idx, end_idx)
    ]

    if args.lg2_channel_map == "header":
        specs = _specs_from_lg2_header(lg2, catalog)
    else:
        specs = [
            ChannelSpec(ch.record_index, ch.channel_id, ch.label, ch.display_unit,
                        ch.scale_factor, ch.offset, ch.scale_status)
            for ch in catalog
        ]
    label = f"{Path(args.lg2).name} [{start_idx}-{end_idx} of {total}, map={args.lg2_channel_map}]"
    return specs, rows, float(cycle_ms), label


def _specs_from_lg2_header(lg2, catalog):
    """Map record slots to channels using the file's own header code table.

    The .lg2 record stores the logger-selected channels at the slot indices given
    by the header ``code_table`` (slot -> channel_id = 1100 + code), not the
    project's fixed 106-channel order. Trusting the header is what makes the
    A/F Meter (id 1141) and Ignition Timing (id 1123) land on the right columns.

    Two scalings are corrected here against ground truth from the original
    eManagerII logger display (A/F=9.8, Ignition=29.6 at t=243 s in 17L100):
      * A/F Meter (1141): the EMU stored its scaled A/F display value, which the
        user configured as lambda x10, persisted x10 again -> lambda = raw / 100.
      * Ignition Timing (1123): degrees = raw / 10 (range about -5..+34, with
        negative = retard), instead of the catalog's unconfirmed raw units.
    """
    from emu_client.ai_telemetry import ChannelSpec

    by_id = {c.channel_id: c for c in catalog}
    specs = []
    for slot, code in enumerate(lg2.header.code_table):
        if code <= 0:
            continue
        channel_id = 1100 + code
        ch = by_id.get(channel_id)
        if ch is None:
            continue
        unit, scale, status = ch.display_unit, ch.scale_factor, ch.scale_status
        # Ground truth from the original eManagerII logger (cursor readouts +
        # the I/J injector model): these EMU logger channels are all stored as
        # the display value x10, i.e. physical = raw / 10.
        if channel_id == 1141:  # A/F Meter -> lambda (display A/F = raw/10 = lambda x10)
            unit, scale, status = "lambda", 0.01, "ground-truth"
        elif channel_id == 1123:  # Ignition Timing -> degrees
            unit, scale, status = "deg", 0.1, "ground-truth"
        elif channel_id in (1109, 1111):  # I/J Input / Output Duration -> ms
            unit, scale, status = "ms", 0.1, "ground-truth"
        elif channel_id in (1110, 1112):  # I/J Input / Output Duty cycle -> %
            unit, scale, status = "%", 0.1, "ground-truth"
        elif channel_id == 1113:  # I/J Adjustment Map -> % (user fuel correction)
            unit, scale, status = "%", 0.1, "ground-truth"
        elif channel_id in (1104, 1106, 1107):  # Airflow in/out voltage -> V (load axis)
            unit, scale, status = "V", 0.01, "ground-truth"
        elif channel_id == 1196:  # Pressure -> PSI. Scale matches the EMU display,
            # BUT no pressure sensor is wired on this car: the analog input is
            # configured (K6A DENSO) yet floats at a phantom ~28 PSI. Do not trust
            # it as a load/boost reference -- use airflow voltage instead.
            unit, scale, status = "PSI", 0.1, "phantom-no-sensor"
        specs.append(
            ChannelSpec(
                record_index=slot,
                channel_id=channel_id,
                label=ch.label,
                display_unit=unit,
                scale_factor=scale,
                offset=ch.offset,
                scale_status=status,
            )
        )
    return specs


def _collect_live_window(args: argparse.Namespace):
    """Poll the web monitor /state endpoint and return (specs, rows, cycle_ms, label)."""
    import urllib.request

    from emu_client.ai_telemetry import channel_specs_from_live_catalog

    base = args.base_url.rstrip("/")

    def _get_state() -> dict:
        with urllib.request.urlopen(f"{base}/state", timeout=args.http_timeout_s) as resp:
            return json.loads(resp.read().decode("utf-8"))

    first = _get_state()
    catalog = first.get("catalog") or {}
    specs = channel_specs_from_live_catalog(catalog)
    if not specs:
        raise SystemExit("live monitor returned an empty catalog; is the box connected?")

    rows: list[list[int]] = []
    seen_counts: set[int] = set()
    deadline = time.monotonic() + args.window_s
    poll_s = max(0.005, args.poll_ms / 1000.0)
    started = time.monotonic()
    while time.monotonic() < deadline:
        try:
            state = _get_state()
        except Exception as exc:  # transient HTTP hiccup; keep polling
            time.sleep(poll_s)
            continue
        sample = state.get("last_sample")
        if isinstance(sample, dict):
            count = sample.get("sample_count")
            values = sample.get("channel_values")
            if isinstance(values, list) and count not in seen_counts:
                seen_counts.add(count)
                rows.append([int(v) for v in values])
        time.sleep(poll_s)
    elapsed = time.monotonic() - started

    cycle_ms = (elapsed * 1000.0 / len(rows)) if rows else None
    status = first.get("status") or {}
    label = f"{base} (phase={status.get('phase')}, selector={status.get('selector')})"
    return specs, rows, cycle_ms, label


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Build an AI-ready EMU engine telemetry snapshot.")
    p.add_argument("--source", choices=("lg2", "live"), help="Data source (auto: lg2 if --lg2 given, else live).")
    # lg2 source
    p.add_argument("--lg2", help="Path to a recorded .lg2 log (deferred analysis).")
    p.add_argument("--start-s", type=float, help="Window start in seconds into the log.")
    p.add_argument("--end-s", type=float, help="Window end in seconds into the log.")
    p.add_argument("--all", action="store_true", help="Use the whole log instead of a window.")
    p.add_argument("--lg2-channel-map", choices=("header", "fixed"), default="header",
                   help="Map record slots via the file header code table (correct) or the project's fixed order.")
    # live source
    p.add_argument("--base-url", default="http://127.0.0.1:8765", help="Web monitor base URL.")
    p.add_argument("--window-s", type=float, default=4.0, help="Live capture window in seconds.")
    p.add_argument("--poll-ms", type=float, default=60.0, help="Live poll period in milliseconds.")
    p.add_argument("--http-timeout-s", type=float, default=2.0, help="Per-request HTTP timeout.")
    # Wideband calibration (lambda-based) + fuel
    p.add_argument("--afr-preset", default="emu_lambda_x10",
                   choices=("emu_lambda_x10", "bosch_lsu_generic", "aem_xseries", "innovate"),
                   help="Wideband volts->lambda calibration preset (default matches the EMU OTHER 6.80-13.60 setting).")
    p.add_argument("--lambda-min", type=float, help="Override lambda at v-min.")
    p.add_argument("--lambda-max", type=float, help="Override lambda at v-max.")
    p.add_argument("--afr-v-min", type=float, help="Override controller min voltage.")
    p.add_argument("--afr-v-max", type=float, help="Override controller max voltage.")
    p.add_argument("--fuel", default="e85", choices=("gasoline", "e10", "e85", "ethanol", "methanol"),
                   help="Fuel, used to convert lambda to AFR (default e85).")
    p.add_argument("--stoich", type=float, help="Override stoichiometric AFR for the fuel.")
    # output
    p.add_argument("--out", help="Write the JSON snapshot to this path.")
    p.add_argument("--format", choices=("text", "json", "both"), default="text",
                   help="Console output format (a JSON file is always written if --out is set).")
    p.add_argument("--no-all-channels", action="store_true", help="Omit the full per-channel array from JSON.")
    return p.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    root = _add_src_to_path()

    from emu_client.ai_telemetry import build_snapshot

    source_mode = args.source or ("lg2" if args.lg2 else "live")
    afr_cal = _resolve_afr_calibration(args)

    if source_mode == "lg2":
        if not args.lg2:
            raise SystemExit("--lg2 PATH is required for the lg2 source.")
        specs, rows, cycle_ms, label = _load_lg2_window(args, root)
        # With the header map the A/F channel is already scaled to lambda.
        afr_mode = "direct_lambda" if args.lg2_channel_map == "header" else "volts"
    else:
        specs, rows, cycle_ms, label = _collect_live_window(args)
        afr_mode = "volts"

    if not rows:
        raise SystemExit("no samples collected; nothing to summarise.")

    snapshot = build_snapshot(
        specs,
        rows,
        source={"mode": source_mode, "label": label},
        cycle_ms=cycle_ms,
        afr_calibration=afr_cal,
        fuel=args.fuel,
        stoich=args.stoich,
        afr_mode=afr_mode,
    )

    payload = snapshot.as_dict(include_all_channels=not args.no_all_channels)

    if args.format in ("text", "both"):
        print(snapshot.render_text())
    if args.format in ("json", "both"):
        print(json.dumps(payload, indent=2))

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"\n[wrote snapshot JSON to {out_path}]", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
