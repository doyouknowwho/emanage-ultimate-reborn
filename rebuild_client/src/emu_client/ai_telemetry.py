"""AI-ready engine telemetry snapshots.

This module turns a window of raw EMU runtime samples (either the 106-channel
live record streamed by ``web_monitor`` or a slice of a recorded ``.lg2`` log)
into a compact, physically-scaled summary that a language model can read and
reason about directly.

The diagnostic itself is deliberately *not* produced here. This module only
computes engineering units, aggregates a window, calibrates the wideband AFR
channel, and raises a few deterministic, clearly-labelled heuristic flags. The
actual interpretation (is the mixture too lean under boost? is the timing safe?
should a map cell be corrected?) is left to the reader of the snapshot.

Design constraints mirror the rest of ``emu_client``: stdlib only, no numpy, no
network. The two front-ends (live HTTP poll, ``.lg2`` replay) live in the
``run_ai_snapshot.py`` launcher and feed this module a uniform shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, Mapping, Sequence

from .lg2 import LG2_INVALID_VALUE


# --------------------------------------------------------------------------- #
# Wideband AFR calibration
# --------------------------------------------------------------------------- #
#
# The A/F Meter channel (id 1141) is logged as the 0-5 V analog input the EMU
# samples from a wideband controller. The volts -> AFR transfer function is a
# property of *the controller*, not the Bosch LSU sensor element itself, so it
# must be supplied. The presets below cover the common 0-5 V linear controllers;
# values are gasoline AFR (stoich 14.7). They mirror the legacy ``af.dat`` table
# where applicable (e.g. INNOVATE 7.35..22.39).


@dataclass(frozen=True, slots=True)
class AfrCalibration:
    """Linear volts -> lambda mapping for a 0-5 V wideband controller output.

    Lambda is the physical, fuel-independent quantity the wideband measures, so
    the calibration is expressed in lambda. Controllers whose datasheet is given
    in gasoline AFR are converted to lambda at construction via
    :func:`afr_gasoline`. Fuel-specific AFR (E85, etc.) is derived later from the
    fuel's stoichiometric ratio, not baked into the calibration.
    """

    name: str
    v_min: float
    v_max: float
    lambda_min: float
    lambda_max: float
    note: str = ""

    def volts_to_lambda(self, volts: float) -> float:
        if self.v_max == self.v_min:
            return self.lambda_min
        fraction = (volts - self.v_min) / (self.v_max - self.v_min)
        if fraction < 0.0:
            fraction = 0.0
        elif fraction > 1.0:
            fraction = 1.0
        return self.lambda_min + fraction * (self.lambda_max - self.lambda_min)


def afr_gasoline(afr: float) -> float:
    """Convert a gasoline-referenced AFR figure to lambda."""
    return afr / 14.7


# The user's EMU is set to A/F Meter -> OTHER, range 6.80..13.60, i.e. lambda
# x10 (lambda 0.68..1.36) - the standard Bosch LSU lambda span. That is the
# default. Controllers quoted in gasoline AFR are converted to lambda.
AFR_CALIBRATION_PRESETS: dict[str, AfrCalibration] = {
    "emu_lambda_x10": AfrCalibration(
        "emu_lambda_x10", 0.0, 5.0, 0.68, 1.36,
        note="EMU A/F Meter OTHER 6.80..13.60 read as lambda x10 (Bosch LSU lambda span).",
    ),
    "bosch_lsu_generic": AfrCalibration(
        "bosch_lsu_generic", 0.0, 5.0, 0.68, 1.36,
        note="Generic Bosch LSU controller, 0V=lambda 0.68 / 5V=lambda 1.36.",
    ),
    "aem_xseries": AfrCalibration(
        "aem_xseries", 0.0, 5.0, afr_gasoline(8.5), afr_gasoline(18.0),
        note="AEM X-Series analog default, 0V=8.5 / 5V=18.0 gasoline AFR.",
    ),
    "innovate": AfrCalibration(
        "innovate", 0.0, 5.0, afr_gasoline(7.35), afr_gasoline(22.39),
        note="Innovate LC-1/LC-2 default, 0V=7.35 / 5V=22.39 gasoline AFR (legacy af.dat).",
    ),
}

DEFAULT_AFR_CALIBRATION = AFR_CALIBRATION_PRESETS["emu_lambda_x10"]

# Stoichiometric air/fuel ratios by fuel. Lambda 1.0 == this AFR for that fuel.
FUEL_STOICH: dict[str, float] = {
    "gasoline": 14.7,
    "e10": 14.08,
    "e85": 9.765,
    "ethanol": 9.0,
    "methanol": 6.4,
}

DEFAULT_FUEL = "e85"
STOICH_GASOLINE = 14.7


# --------------------------------------------------------------------------- #
# Channel role resolution
# --------------------------------------------------------------------------- #
#
# Friendly engine roles resolved against whatever channels are present, in
# priority order. The first channel_id present in the catalog wins.

ENGINE_SPEED_CHANNEL_ID = 1101
AFR_CHANNEL_ID = 1141

ROLE_CHANNEL_PRIORITY: dict[str, tuple[int, ...]] = {
    "rpm": (1101,),
    "throttle_pct": (1103,),
    "manifold_pressure": (1131, 1125, 1144, 1160),  # kPa-family pressure sensors
    "intake_air_temp_c": (1135, 1151),
    "coolant_temp_c": (1137, 1149),
    "oil_temp_c": (1139, 1166),
    "ignition_deg": (1123, 1209, 1210),
    "injector_in_duty_pct": (1110,),
    "injector_out_duty_pct": (1112,),
    "injector_adjust_pct": (1113,),
    "airflow_in_v": (1104,),
    "airflow_out_v": (1107,),
    "knock_1": (1153,),
    "knock_2": (1154,),
    "vtec": (1118,),
}

# Heuristic thresholds. These intentionally mirror the companion_app FE3
# reliability gates so the snapshot and the rule engine agree.
COOLANT_WARN_C = 105.0
IAT_WARN_C = 60.0
INJECTOR_DUTY_WARN_PCT = 85.0
WOT_THROTTLE_PCT = 80.0
LOAD_THROTTLE_PCT = 70.0
# Lambda is fuel-independent. Under load you typically want a rich-of-stoich
# target (~lambda 0.78-0.85); leaner than this at WOT is a flag for any fuel.
LAMBDA_LEAN_UNDER_LOAD = 0.90


@dataclass(frozen=True, slots=True)
class ChannelSpec:
    """Minimal channel description shared by the live and .lg2 front-ends."""

    record_index: int
    channel_id: int
    label: str
    display_unit: str
    scale_factor: float
    offset: float
    scale_status: str = "unknown"

    def to_physical(self, raw: int) -> float:
        return raw * self.scale_factor + self.offset


@dataclass(slots=True)
class ChannelStat:
    record_index: int
    channel_id: int
    label: str
    unit: str
    scale_status: str
    valid_samples: int
    raw_last: int | None
    value_last: float | None
    value_min: float | None
    value_mean: float | None
    value_max: float | None
    varies: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "record_index": self.record_index,
            "channel_id": self.channel_id,
            "label": self.label,
            "unit": self.unit,
            "scale_status": self.scale_status,
            "valid_samples": self.valid_samples,
            "raw_last": self.raw_last,
            "last": _round(self.value_last),
            "min": _round(self.value_min),
            "mean": _round(self.value_mean),
            "max": _round(self.value_max),
            "varies": self.varies,
        }


def _round(value: float | None, digits: int = 3) -> float | None:
    if value is None:
        return None
    return round(value, digits)


def channel_specs_from_live_catalog(catalog: Mapping[str, object]) -> list[ChannelSpec]:
    """Build specs from a ``web_monitor`` ``/state`` ``catalog`` payload."""

    live_channels = catalog.get("live_channels", [])  # type: ignore[assignment]
    specs: list[ChannelSpec] = []
    for entry in live_channels:  # type: ignore[assignment]
        specs.append(
            ChannelSpec(
                record_index=int(entry["record_index"]),
                channel_id=int(entry["channel_id"]),
                label=str(entry["label"]),
                display_unit=str(entry["display_unit"]),
                scale_factor=float(entry["scale_factor"]),
                offset=float(entry["offset"]),
                scale_status=str(entry.get("scale_status", "unknown")),
            )
        )
    specs.sort(key=lambda spec: spec.record_index)
    return specs


@dataclass(slots=True)
class EngineTelemetrySnapshot:
    source: dict[str, object]
    window: dict[str, object]
    afr_calibration: dict[str, object]
    key_metrics: dict[str, object]
    afr: dict[str, object]
    flags: dict[str, object]
    channel_stats: list[ChannelStat]

    def as_dict(self, *, include_all_channels: bool = True) -> dict[str, object]:
        payload: dict[str, object] = {
            "source": self.source,
            "window": self.window,
            "afr_calibration": self.afr_calibration,
            "key_metrics": self.key_metrics,
            "afr": self.afr,
            "flags": self.flags,
        }
        if include_all_channels:
            payload["all_channels"] = [stat.as_dict() for stat in self.channel_stats]
        return payload

    def render_text(self) -> str:
        return render_snapshot_text(self)


def build_snapshot(
    specs: Sequence[ChannelSpec],
    samples: Sequence[Sequence[int]],
    *,
    source: Mapping[str, object],
    cycle_ms: float | None = None,
    afr_calibration: AfrCalibration = DEFAULT_AFR_CALIBRATION,
    invalid_marker: int = LG2_INVALID_VALUE,
    fuel: str = DEFAULT_FUEL,
    stoich: float | None = None,
    afr_mode: str = "volts",
) -> EngineTelemetrySnapshot:
    """Aggregate a window of raw samples into an AI-ready snapshot.

    ``samples`` is a sequence of rows; each row holds one raw int per channel,
    indexed by ``record_index``. Rows shorter than the catalog are tolerated
    (missing channels are skipped). ``invalid_marker`` rows are excluded from
    per-channel statistics.
    """

    spec_by_index = {spec.record_index: spec for spec in specs}
    spec_by_channel = {spec.channel_id: spec for spec in specs}
    sample_count = len(samples)

    stats: list[ChannelStat] = []
    for spec in sorted(specs, key=lambda s: s.record_index):
        valid: list[float] = []
        last_raw: int | None = None
        for row in samples:
            if spec.record_index >= len(row):
                continue
            raw = int(row[spec.record_index])
            last_raw = raw
            if raw == invalid_marker:
                continue
            valid.append(spec.to_physical(raw))
        if valid:
            vmin = min(valid)
            vmax = max(valid)
            vmean = sum(valid) / len(valid)
            varies = vmax != vmin
            last_val = spec.to_physical(last_raw) if last_raw is not None and last_raw != invalid_marker else None
        else:
            vmin = vmax = vmean = None
            varies = False
            last_val = None
        stats.append(
            ChannelStat(
                record_index=spec.record_index,
                channel_id=spec.channel_id,
                label=spec.label,
                unit=spec.display_unit,
                scale_status=spec.scale_status,
                valid_samples=len(valid),
                raw_last=last_raw,
                value_last=last_val,
                value_min=vmin,
                value_mean=vmean,
                value_max=vmax,
                varies=varies,
            )
        )

    stat_by_channel = {stat.channel_id: stat for stat in stats}

    if stoich is None:
        stoich = FUEL_STOICH.get(fuel, STOICH_GASOLINE)

    # Resolve friendly roles.
    key_metrics: dict[str, object] = {}
    resolved_role_channel: dict[str, int] = {}
    for role, candidates in ROLE_CHANNEL_PRIORITY.items():
        for channel_id in candidates:
            stat = stat_by_channel.get(channel_id)
            if stat is None or stat.valid_samples == 0:
                continue
            resolved_role_channel[role] = channel_id
            key_metrics[role] = {
                "channel_id": stat.channel_id,
                "label": stat.label,
                "unit": stat.unit,
                "last": _round(stat.value_last),
                "min": _round(stat.value_min),
                "mean": _round(stat.value_mean),
                "max": _round(stat.value_max),
                "scale_status": stat.scale_status,
            }
            break

    # Wideband AFR: convert the raw 0-5 V channel per-sample, then aggregate.
    afr_payload = _build_afr_section(
        spec_by_channel.get(AFR_CHANNEL_ID),
        spec_by_index,
        samples,
        resolved_role_channel,
        afr_calibration=afr_calibration,
        invalid_marker=invalid_marker,
        fuel=fuel,
        stoich=stoich,
        afr_mode=afr_mode,
    )

    flags = _build_flags(key_metrics, stat_by_channel, afr_payload, resolved_role_channel)

    rate_hz = (1000.0 / cycle_ms) if cycle_ms else None
    duration_s = (cycle_ms * sample_count / 1000.0) if cycle_ms else None

    return EngineTelemetrySnapshot(
        source=dict(source),
        window={
            "sample_count": sample_count,
            "cycle_ms": cycle_ms,
            "rate_hz": _round(rate_hz, 2) if rate_hz else None,
            "duration_s": _round(duration_s, 2) if duration_s else None,
        },
        afr_calibration={
            "name": afr_calibration.name,
            "fuel": fuel,
            "stoich": stoich,
            "v_min": afr_calibration.v_min,
            "v_max": afr_calibration.v_max,
            "lambda_min": afr_calibration.lambda_min,
            "lambda_max": afr_calibration.lambda_max,
            "note": afr_calibration.note,
        },
        key_metrics=key_metrics,
        afr=afr_payload,
        flags=flags,
        channel_stats=stats,
    )


def _build_afr_section(
    afr_spec: ChannelSpec | None,
    spec_by_index: Mapping[int, ChannelSpec],
    samples: Sequence[Sequence[int]],
    resolved_role_channel: Mapping[str, int],
    *,
    afr_calibration: AfrCalibration,
    invalid_marker: int,
    fuel: str,
    stoich: float,
    afr_mode: str = "volts",
) -> dict[str, object]:
    if afr_spec is None:
        return {"present": False, "reason": "A/F Meter channel (id 1141) not in catalog."}

    # afr_mode controls how a raw A/F sample becomes lambda:
    #   "volts"         - raw -> volts (via the channel scale), then the wideband
    #                     calibration maps volts -> lambda. Use for the live path
    #                     or files where ch1141 holds the raw 0-5 V input.
    #   "direct_lambda" - the channel already holds lambda after scaling
    #                     (afr_spec.to_physical(raw) == lambda). Use for .lg2 logs
    #                     where the EMU stored its scaled A/F value (lambda x100).
    direct_lambda = afr_mode == "direct_lambda"

    def _raw_to_lambda(raw: int) -> float:
        if direct_lambda:
            return afr_spec.to_physical(raw)
        return afr_calibration.volts_to_lambda(afr_spec.to_physical(raw))

    throttle_index = None
    throttle_channel = resolved_role_channel.get("throttle_pct")
    if throttle_channel is not None:
        for spec in spec_by_index.values():
            if spec.channel_id == throttle_channel:
                throttle_index = spec.record_index
                break

    lambda_values: list[float] = []
    wot_lambda_values: list[float] = []
    volts_values: list[float] = []
    nonzero_raw = False
    for row in samples:
        if afr_spec.record_index >= len(row):
            continue
        raw = int(row[afr_spec.record_index])
        if raw == invalid_marker:
            continue
        if raw != 0:
            nonzero_raw = True
        volts_values.append(afr_spec.to_physical(raw) if not direct_lambda else float(raw))
        lam = _raw_to_lambda(raw)
        lambda_values.append(lam)
        if throttle_index is not None and throttle_index < len(row):
            t_spec = spec_by_index.get(throttle_index)
            if t_spec is not None:
                throttle = t_spec.to_physical(int(row[throttle_index]))
                if throttle >= WOT_THROTTLE_PCT:
                    wot_lambda_values.append(lam)

    if not lambda_values:
        return {"present": False, "reason": "No valid A/F samples in window."}

    # If the channel never moved off zero, the wideband almost certainly was not
    # wired into the EMU analog input during this window. Surface that loudly.
    if not nonzero_raw:
        return {
            "present": True,
            "signal_detected": False,
            "reason": (
                "A/F channel is flat at 0 V for the whole window - the wideband "
                "controller output is likely not connected to the EMU analog input, "
                "so AFR/lambda cannot be trusted. Fuelling diagnosis is blocked."
            ),
            "lambda_at_zero_volts": _round(afr_calibration.volts_to_lambda(0.0)),
        }

    mean_lambda = sum(lambda_values) / len(lambda_values)
    leanest_lambda = max(lambda_values)  # highest lambda = leanest
    richest_lambda = min(lambda_values)
    payload: dict[str, object] = {
        "present": True,
        "signal_detected": True,
        "mode": afr_mode,
        "fuel": fuel,
        "stoich": stoich,
        "mean_lambda": _round(mean_lambda),
        "leanest_lambda": _round(leanest_lambda),
        "richest_lambda": _round(richest_lambda),
        "last_lambda": _round(lambda_values[-1]),
        "mean_afr": _round(mean_lambda * stoich),
        "leanest_afr": _round(leanest_lambda * stoich),
        "richest_afr": _round(richest_lambda * stoich),
        "last_afr": _round(lambda_values[-1] * stoich),
        # Raw passthrough so the volts vs lambda-x10 interpretation can be checked
        # against the user's gauge.
        "raw_volts_last": _round(volts_values[-1]),
        "raw_volts_min": _round(min(volts_values)),
        "raw_volts_max": _round(max(volts_values)),
    }
    if wot_lambda_values:
        wot_mean = sum(wot_lambda_values) / len(wot_lambda_values)
        payload["wot_samples"] = len(wot_lambda_values)
        payload["wot_mean_lambda"] = _round(wot_mean)
        payload["wot_leanest_lambda"] = _round(max(wot_lambda_values))
        payload["wot_mean_afr"] = _round(wot_mean * stoich)
    return payload


def _build_flags(
    key_metrics: Mapping[str, object],
    stat_by_channel: Mapping[int, ChannelStat],
    afr_payload: Mapping[str, object],
    resolved_role_channel: Mapping[str, int],
) -> dict[str, object]:
    flags: dict[str, object] = {}

    coolant = key_metrics.get("coolant_temp_c")
    if isinstance(coolant, dict) and coolant.get("max") is not None:
        flags["coolant_over_105c"] = float(coolant["max"]) >= COOLANT_WARN_C  # type: ignore[arg-type]

    iat = key_metrics.get("intake_air_temp_c")
    if isinstance(iat, dict) and iat.get("max") is not None:
        flags["iat_over_60c"] = float(iat["max"]) >= IAT_WARN_C  # type: ignore[arg-type]

    for duty_role in ("injector_out_duty_pct", "injector_in_duty_pct"):
        metric = key_metrics.get(duty_role)
        # Only meaningful if the channel is actually scaled to percent; the raw
        # logger units for these channels are not a duty cycle.
        if isinstance(metric, dict) and metric.get("max") is not None and metric.get("unit") == "%":
            flags["injector_duty_over_85pct"] = float(metric["max"]) >= INJECTOR_DUTY_WARN_PCT  # type: ignore[arg-type]
            break

    knock_active = False
    for channel_id in (1153, 1154):
        stat = stat_by_channel.get(channel_id)
        if stat is not None and stat.value_max is not None and stat.value_max > 0:
            knock_active = True
    flags["knock_signal_present"] = knock_active

    if afr_payload.get("signal_detected"):
        flags["afr_signal_present"] = True
        wot_lean = afr_payload.get("wot_leanest_lambda")
        if wot_lean is not None:
            flags["lambda_lean_under_load"] = float(wot_lean) >= LAMBDA_LEAN_UNDER_LOAD  # type: ignore[arg-type]
    else:
        flags["afr_signal_present"] = False

    return flags


def render_snapshot_text(snapshot: EngineTelemetrySnapshot) -> str:
    lines: list[str] = []
    src = snapshot.source
    win = snapshot.window
    lines.append(f"# EMU engine snapshot ({src.get('mode', '?')})")
    if src.get("label"):
        lines.append(f"source: {src['label']}")
    rate = win.get("rate_hz")
    dur = win.get("duration_s")
    lines.append(
        f"window: {win.get('sample_count')} samples"
        + (f" @ {rate} Hz" if rate else "")
        + (f" ({dur} s)" if dur else "")
    )
    cal = snapshot.afr_calibration
    lines.append(
        f"AFR calibration: {cal['name']} (0-5V -> lambda {cal['lambda_min']}..{cal['lambda_max']}),"
        f" fuel={cal['fuel']} (stoich {cal['stoich']})"
    )
    lines.append("")
    lines.append("## Key metrics (physical units; last / min / mean / max)")
    for role, metric in snapshot.key_metrics.items():
        if not isinstance(metric, dict):
            continue
        unit = metric.get("unit", "")
        lines.append(
            f"  {role:24} {_fmt(metric.get('last'))} / {_fmt(metric.get('min'))}"
            f" / {_fmt(metric.get('mean'))} / {_fmt(metric.get('max'))} {unit}"
            f"  [{metric.get('scale_status')}]"
        )
    lines.append("")
    lines.append("## Wideband AFR")
    afr = snapshot.afr
    if not afr.get("present"):
        lines.append(f"  not available: {afr.get('reason')}")
    elif not afr.get("signal_detected"):
        lines.append(f"  NO SIGNAL: {afr.get('reason')}")
    else:
        lines.append(
            f"  mean lambda {afr.get('mean_lambda')} (= {afr.get('mean_afr')} AFR {afr.get('fuel')}),"
            f" leanest lambda {afr.get('leanest_lambda')}, richest {afr.get('richest_lambda')},"
            f" last {afr.get('last_lambda')}"
        )
        raw_unit = "counts" if afr.get("mode") == "direct_lambda" else "V"
        lines.append(
            f"  raw input: {afr.get('raw_volts_last')} {raw_unit} last"
            f" ({afr.get('raw_volts_min')}..{afr.get('raw_volts_max')} {raw_unit} over window)"
        )
        if afr.get("wot_mean_lambda") is not None:
            lines.append(
                f"  at WOT (>{int(WOT_THROTTLE_PCT)}% throttle, {afr.get('wot_samples')} samples):"
                f" mean lambda {afr.get('wot_mean_lambda')} (= {afr.get('wot_mean_afr')} AFR),"
                f" leanest lambda {afr.get('wot_leanest_lambda')}"
            )
    lines.append("")
    lines.append("## Heuristic flags (deterministic; confirm before acting)")
    for name, value in snapshot.flags.items():
        lines.append(f"  {name:28} {value}")
    lines.append("")
    varying = [s for s in snapshot.channel_stats if s.varies]
    varying.sort(key=lambda s: (s.value_max or 0) - (s.value_min or 0), reverse=True)
    lines.append(f"## Other varying channels ({len(varying)} of {len(snapshot.channel_stats)})")
    for stat in varying[:24]:
        lines.append(
            f"  id{stat.channel_id} {stat.label[:30]:30} "
            f"{_fmt(stat.value_min)}..{_fmt(stat.value_max)} {stat.unit} [{stat.scale_status}]"
        )
    return "\n".join(lines)


def _fmt(value: object) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)
