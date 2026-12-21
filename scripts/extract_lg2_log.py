from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
import sys
from pathlib import Path

import numpy as np


WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
CLIENT_SRC = WORKSPACE_ROOT / "rebuild_client" / "src"
if str(CLIENT_SRC) not in sys.path:
    sys.path.insert(0, str(CLIENT_SRC))

from emu_client.lg2 import (  # noqa: E402  # pyright: ignore[reportMissingImports]
    LG2_CHANNEL_COUNT,
    LG2_HEADER_SIZE,
    LG2_INVALID_VALUE,
    LG2_RECORD_SIZE,
    LG2_V3_EXCLUDED_CHANNEL_IDS,
    ChannelDefinition,
    Lg2File,
    build_channel_catalog_by_id,
    load_af_sensor_definitions,
    load_lg2_with_header_order,
    load_scale_definitions,
    parse_resource_strings,
)


ORIGINAL_SOFTWARE_DIR = WORKSPACE_ROOT / "original_software GReddy e-manage Ultimate"
US_RESOURCE_PATH = ORIGINAL_SOFTWARE_DIR / "e-manage2US.txt"
JP_RESOURCE_PATH = ORIGINAL_SOFTWARE_DIR / "e-manage2JP.txt"
SCALE_DEF_PATH = ORIGINAL_SOFTWARE_DIR / "em2_scale.def"
AF_DEF_PATH = ORIGINAL_SOFTWARE_DIR / "af.dat"

CORE_GRAPH_CHANNEL_IDS = (1101, 1104, 1107, 1109, 1110, 1111, 1116, 1123, 1130, 1177, 1141)
AF_CHANNEL_IDS = (1141, 1219, 1220, 1221)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extract a legacy EMU .lg2 file into CSV, JSON, and an HTML dashboard.")
    parser.add_argument("input", help="Path to the .lg2 file to decode.")
    parser.add_argument(
        "--output-dir",
        help="Directory where outputs are written. Defaults to notes/livrables/lg2_<stem>/",
    )
    return parser.parse_args()


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")
    return cleaned.lower() or "lg2"


def output_directory(input_path: Path, explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    return WORKSPACE_ROOT / "notes" / "livrables" / f"lg2_{slugify(input_path.stem)}"


def load_context(
    input_path: Path,
) -> tuple[Lg2File, np.ndarray, dict[int, str], dict[int, str], tuple[ChannelDefinition, ...], dict[int, object], tuple[object, ...]]:
    catalog_by_id = build_channel_catalog_by_id(US_RESOURCE_PATH, SCALE_DEF_PATH)
    lg2 = load_lg2_with_header_order(input_path, catalog_by_id=catalog_by_id)
    channel_catalog = lg2.channels
    data = np.frombuffer(lg2.record_payload, dtype="<i2", count=lg2.header.sample_count * LG2_CHANNEL_COUNT)
    data = data.reshape((lg2.header.sample_count, LG2_CHANNEL_COUNT))
    us_labels = parse_resource_strings(US_RESOURCE_PATH)
    jp_labels = parse_resource_strings(JP_RESOURCE_PATH)
    scale_defs = load_scale_definitions(SCALE_DEF_PATH)
    af_defs = load_af_sensor_definitions(AF_DEF_PATH)
    return lg2, data, us_labels, jp_labels, channel_catalog, scale_defs, af_defs


def channel_by_id(channels: tuple[ChannelDefinition, ...]) -> dict[int, ChannelDefinition]:
    return {channel.channel_id: channel for channel in channels}


def channel_by_record_index(channels: tuple[ChannelDefinition, ...]) -> dict[int, ChannelDefinition]:
    # With header-driven mapping, record_index is the file slot (0..71), not the
    # position in the channel list, so callers must look channels up by slot.
    return {channel.record_index: channel for channel in channels}


def display_values(channel: ChannelDefinition, raw_values: np.ndarray) -> np.ndarray:
    return raw_values.astype(np.float64) * channel.scale_factor + channel.offset


def channel_stats(data: np.ndarray, channels: tuple[ChannelDefinition, ...]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for channel in channels:
        raw_values = data[:, channel.record_index]
        valid_raw = raw_values[raw_values != LG2_INVALID_VALUE]
        display_valid = display_values(channel, valid_raw) if valid_raw.size else np.array([], dtype=np.float64)
        if valid_raw.size:
            raw_min = int(valid_raw.min())
            raw_max = int(valid_raw.max())
            raw_mean = float(valid_raw.mean())
            unique_count = int(np.unique(valid_raw).size)
            display_min = float(display_valid.min())
            display_max = float(display_valid.max())
            display_mean = float(display_valid.mean())
            graphable = unique_count > 1
        else:
            raw_min = None
            raw_max = None
            raw_mean = None
            unique_count = 0
            display_min = None
            display_max = None
            display_mean = None
            graphable = False
        rows.append(
            {
                "record_index": channel.record_index,
                "channel_id": channel.channel_id,
                "label": channel.label,
                "label_unit": channel.label_unit or "",
                "display_unit": channel.display_unit,
                "mapping_status": channel.mapping_status,
                "scale_status": channel.scale_status,
                "scale_factor": channel.scale_factor,
                "offset": channel.offset,
                "valid_count": int(valid_raw.size),
                "invalid_count": int(raw_values.size - valid_raw.size),
                "min_raw": raw_min,
                "max_raw": raw_max,
                "mean_raw": raw_mean,
                "min_display": display_min,
                "max_display": display_max,
                "mean_display": display_mean,
                "unique_count": unique_count,
                "graphable": graphable,
                "scale_profile_hint": channel.scale_profile_hint or "",
                "note": channel.note,
            }
        )
    return rows


def choose_graph_channels(lg2: Lg2File, stats: list[dict[str, object]]) -> list[int]:
    by_id = channel_by_id(lg2.channels)
    chosen: list[int] = []
    seen: set[int] = set()
    for channel_id in CORE_GRAPH_CHANNEL_IDS:
        channel = by_id.get(channel_id)
        if channel is None:
            continue
        chosen.append(channel.record_index)
        seen.add(channel.record_index)
    varying = [row for row in stats if row["graphable"]]
    varying.sort(key=lambda row: (int(row["unique_count"]), int(row["valid_count"])), reverse=True)
    for row in varying:
        record_index = int(row["record_index"])
        if record_index in seen:
            continue
        chosen.append(record_index)
        seen.add(record_index)
        if len(chosen) >= 14:
            break
    return chosen


def write_full_csv(path: Path, lg2: Lg2File, data: np.ndarray) -> None:
    headers = ["sample_index", "time_ms", "time_seconds"]
    for channel in lg2.channels:
        headers.append(f"ch{channel.record_index:03d}_id{channel.channel_id}_raw")
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for sample_index, row in enumerate(data.tolist()):
            time_ms = sample_index * lg2.header.cycle_ms
            writer.writerow([sample_index, time_ms, f"{time_ms / 1000.0:.3f}", *row])


def write_channel_catalog_csv(path: Path, channels: tuple[ChannelDefinition, ...]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "record_index",
                "channel_id",
                "label",
                "label_unit",
                "display_unit",
                "scale_factor",
                "offset",
                "mapping_status",
                "scale_status",
                "scale_profile_hint",
                "note",
            ],
        )
        writer.writeheader()
        for channel in channels:
            writer.writerow(
                {
                    "record_index": channel.record_index,
                    "channel_id": channel.channel_id,
                    "label": channel.label,
                    "label_unit": channel.label_unit or "",
                    "display_unit": channel.display_unit,
                    "scale_factor": channel.scale_factor,
                    "offset": channel.offset,
                    "mapping_status": channel.mapping_status,
                    "scale_status": channel.scale_status,
                    "scale_profile_hint": channel.scale_profile_hint or "",
                    "note": channel.note,
                }
            )


def write_channel_stats_csv(path: Path, stats: list[dict[str, object]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "record_index",
                "channel_id",
                "label",
                "label_unit",
                "display_unit",
                "mapping_status",
                "scale_status",
                "scale_factor",
                "offset",
                "valid_count",
                "invalid_count",
                "min_raw",
                "max_raw",
                "mean_raw",
                "min_display",
                "max_display",
                "mean_display",
                "unique_count",
                "graphable",
                "scale_profile_hint",
                "note",
            ],
        )
        writer.writeheader()
        writer.writerows(stats)


def write_selected_csv(path: Path, lg2: Lg2File, data: np.ndarray, graph_indices: list[int]) -> None:
    by_idx = channel_by_record_index(lg2.channels)
    headers = ["sample_index", "time_ms", "time_seconds"]
    for record_index in graph_indices:
        channel = by_idx[record_index]
        slug = slugify(channel.label)
        headers.append(f"id{channel.channel_id}_{slug}_raw")
        headers.append(f"id{channel.channel_id}_{slug}_display")
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for sample_index in range(data.shape[0]):
            time_ms = sample_index * lg2.header.cycle_ms
            row: list[object] = [sample_index, time_ms, f"{time_ms / 1000.0:.3f}"]
            for record_index in graph_indices:
                channel = by_idx[record_index]
                raw_value = int(data[sample_index, record_index])
                if raw_value == LG2_INVALID_VALUE:
                    row.extend(["", ""])
                    continue
                row.extend([raw_value, f"{raw_value * channel.scale_factor + channel.offset:.6f}"])
            writer.writerow(row)


def write_header_json(path: Path, lg2: Lg2File, us_labels: dict[int, str]) -> None:
    non_zero_codes = []
    for slot_index, code in enumerate(lg2.header.code_table):
        if code <= 0:
            continue
        channel_id = 1100 + code
        non_zero_codes.append(
            {
                "slot_index": slot_index,
                "code": code,
                "channel_id": channel_id,
                "label": us_labels.get(channel_id, ""),
            }
        )
    payload = {
        "file_size": lg2.header.file_size,
        "header_size": LG2_HEADER_SIZE,
        "record_size": LG2_RECORD_SIZE,
        "channel_count": LG2_CHANNEL_COUNT,
        "invalid_value": LG2_INVALID_VALUE,
        "layout": {
            "prefix_size": 0x2C,
            "code_table_size": 0x48,
            "order_table_size": 0x48,
            "color_table_size": 0x400,
            "primary_profile_block_size": 0x800,
            "secondary_profile_block_size": 0x800,
        },
        "prefix": {
            "cycle_ms": lg2.header.cycle_ms,
            "reserved_0x02": lg2.header.reserved_0x02,
            "sample_count": lg2.header.sample_count,
            "year": lg2.header.year,
            "month": lg2.header.month,
            "day": lg2.header.day,
            "hour": lg2.header.hour,
            "minute": lg2.header.minute,
            "second": lg2.header.second,
            "version": lg2.header.version,
            "reserved_0x15_0x2b_hex": lg2.header.prefix_raw[0x15:0x2C].hex(),
            "prefix_hex": lg2.header.prefix_raw.hex(),
        },
        "sample_rate_hz": lg2.header.sample_rate_hz,
        "duration_seconds": lg2.header.duration_seconds,
        "display_code_table": list(lg2.header.code_table),
        "display_order_table": list(lg2.header.order_table),
        "visible_order": list(lg2.header.visible_order),
        "non_zero_display_codes": non_zero_codes,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_display_profiles_json(path: Path, lg2: Lg2File, us_labels: dict[int, str]) -> None:
    by_id = channel_by_id(lg2.channels)
    entries = []
    visible_entries = []
    for entry in lg2.display_profile_entries():
        channel = by_id.get(entry.channel_id)
        payload = {
            "slot_index": entry.slot_index,
            "code": entry.code,
            "channel_id": entry.channel_id,
            "label": us_labels.get(entry.channel_id, channel.label if channel is not None else ""),
            "record_index": channel.record_index if channel is not None else None,
            "order_position": entry.order_position,
            "color_ref": f"0x{entry.color_ref:08X}",
            "color_hex": entry.color_hex,
            "primary_profile": {
                "raw_u32_a": f"0x{entry.primary_profile.raw_u32_a:08X}",
                "raw_u32_b": f"0x{entry.primary_profile.raw_u32_b:08X}",
                "float_a": entry.primary_profile.float_a,
                "float_b": entry.primary_profile.float_b,
            },
            "secondary_profile": {
                "raw_u32_a": f"0x{entry.secondary_profile.raw_u32_a:08X}",
                "raw_u32_b": f"0x{entry.secondary_profile.raw_u32_b:08X}",
                "float_a": entry.secondary_profile.float_a,
                "float_b": entry.secondary_profile.float_b,
            },
        }
        entries.append(payload)
        if entry.order_position is not None:
            visible_entries.append(payload)
    payload = {
        "status": {
            "color_table": "confirmed",
            "primary_profile_block": "correlation-partial",
            "secondary_profile_block": "correlation-partial",
            "note": "Colors are directly consumed as COLORREF values. The two float blocks are confirmed as display-profile tables keyed by channel code, but their exact field semantics remain bounded rather than closed.",
        },
        "entries": entries,
        "visible_entries": sorted(visible_entries, key=lambda item: int(item["order_position"])),
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def build_af_status(
    lg2: Lg2File,
    stats: list[dict[str, object]],
    us_labels: dict[int, str],
    jp_labels: dict[int, str],
    af_defs: tuple[object, ...],
) -> dict[str, object]:
    stats_by_id = {int(row["channel_id"]): row for row in stats}
    channel_1141 = next((channel for channel in lg2.channels if channel.channel_id == 1141), None)
    stats_1141 = stats_by_id.get(1141)
    if channel_1141 is not None and stats_1141 is not None:
        channel_1141_payload: dict[str, object] = {
            "label_us": us_labels.get(1141, channel_1141.label),
            "label_jp": jp_labels.get(1141, ""),
            "present_in_record": True,
            "record_index": channel_1141.record_index,
            "display_unit": channel_1141.display_unit,
            "scale_factor": channel_1141.scale_factor,
            "mapping_status": channel_1141.mapping_status,
            "scale_status": channel_1141.scale_status,
            "raw_min": stats_1141["min_raw"],
            "raw_max": stats_1141["max_raw"],
            "display_min": stats_1141["min_display"],
            "display_max": stats_1141["max_display"],
            "validation_status": "ground-truth-confirmed",
            "reason": (
                f"A/F Meter logge dans ce fichier au slot {channel_1141.record_index} "
                f"(code_table). Echelle confirmee {channel_1141.scale_factor} -> affichage A/F."
            ),
        }
    else:
        channel_1141_payload = {
            "present_in_record": False,
            "record_index": None,
            "mapping_status": "header-driven",
            "reason": "A/F Meter (1141) n'est pas selectionne dans la code_table de ce fichier.",
        }
    payload: dict[str, object] = {
        "business_constraint": {
            "statement": "Le logiciel legacy expose les valeurs A/F selon la config OTHER (affichage A/F = stocke / 10).",
            "plausible_range": [7.0, 14.0],
            "status": "ground-truth-confirmed",
        },
        "channels": {
            "1141": channel_1141_payload,
        },
        "af_sensor_definitions": [
            {
                "index": sensor.index,
                "name": sensor.name,
                "selector_raw": sensor.selector_raw,
                "min_raw": sensor.min_raw,
                "max_raw": sensor.max_raw,
            }
            for sensor in af_defs
        ],
    }
    for channel_id in (1219, 1220, 1221):
        payload["channels"][str(channel_id)] = {
            "label_us": us_labels.get(channel_id, ""),
            "label_jp": jp_labels.get(channel_id, ""),
            "present_in_record": False,
            "record_index": None,
            "mapping_status": "confirmed-out-of-record",
            "reason": "Le record LG2 v3 se ferme a l'ID 1210 une fois les IDs 1178-1181 retires de la plage 1101..1210. Les IDs 1219-1221 existent dans les ressources UI mais pas dans le record on-disk a 106 slots de cette version.",
            "next_step": "Capturer un export TXT natif ou une configuration logger UI-only avec les canaux A/F calcules actifs pour tracer leur chemin hors LG2.",
        }
    return payload


def write_af_status_json(path: Path, payload: dict[str, object]) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def minmax_downsample(series: np.ndarray, max_points: int = 1800) -> list[tuple[int, float]]:
    finite_indices = np.where(np.isfinite(series))[0]
    if finite_indices.size == 0:
        return []
    if finite_indices.size <= max_points:
        return [(int(index), float(series[index])) for index in finite_indices]
    bucket_count = max(1, max_points // 2)
    bucket_size = math.ceil(finite_indices.size / bucket_count)
    points: list[tuple[int, float]] = []
    for bucket_start in range(0, finite_indices.size, bucket_size):
        bucket_indices = finite_indices[bucket_start : bucket_start + bucket_size]
        bucket_values = series[bucket_indices]
        min_pos = int(np.argmin(bucket_values))
        max_pos = int(np.argmax(bucket_values))
        first = (int(bucket_indices[min_pos]), float(bucket_values[min_pos]))
        second = (int(bucket_indices[max_pos]), float(bucket_values[max_pos]))
        if first[0] <= second[0]:
            points.append(first)
            if second != first:
                points.append(second)
        else:
            points.append(second)
            if second != first:
                points.append(first)
    points.sort(key=lambda item: item[0])
    return points


def svg_polyline(points: list[tuple[int, float]], total_samples: int, cycle_ms: int, width: int = 980, height: int = 240) -> str:
    if not points:
        return '<svg viewBox="0 0 980 240" class="chart"><text x="20" y="40">No data</text></svg>'
    left = 68
    right = 16
    top = 18
    bottom = 28
    x_max = max(total_samples - 1, 1)
    y_values = [value for _, value in points]
    y_min = min(y_values)
    y_max = max(y_values)
    if y_max == y_min:
        y_max += 1.0

    def x_coord(sample_index: int) -> float:
        usable = width - left - right
        return left + (sample_index / x_max) * usable

    def y_coord(value: float) -> float:
        usable = height - top - bottom
        return top + (1.0 - ((value - y_min) / (y_max - y_min))) * usable

    polyline = " ".join(f"{x_coord(index):.2f},{y_coord(value):.2f}" for index, value in points)
    grid = []
    for ratio in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = top + ratio * (height - top - bottom)
        grid.append(f'<line x1="{left}" y1="{y:.2f}" x2="{width-right}" y2="{y:.2f}" class="grid" />')
    duration_seconds = (cycle_ms * max(total_samples - 1, 0)) / 1000.0
    label_nodes = "".join(
        f'<text x="8" y="{y + 4:.2f}" class="axis">{value:.3f}</text>'
        for value, y in ((y_min, height - bottom), ((y_min + y_max) / 2, (top + height - bottom) / 2), (y_max, top))
    )
    label_nodes += f'<text x="{left}" y="{height - 6}" class="axis">0.00 s</text>'
    label_nodes += f'<text x="{width - 120}" y="{height - 6}" class="axis">{duration_seconds:.2f} s</text>'
    return (
        f'<svg viewBox="0 0 {width} {height}" class="chart">'
        f'<rect x="0" y="0" width="{width}" height="{height}" class="bg" />'
        f"{''.join(grid)}"
        f'<polyline points="{polyline}" class="trace" />'
        f"{label_nodes}"
        f"</svg>"
    )


def dashboard_card(lg2: Lg2File, channel: ChannelDefinition, raw_values: np.ndarray) -> str:
    display_series = np.where(raw_values == LG2_INVALID_VALUE, np.nan, display_values(channel, raw_values))
    valid_display = display_series[np.isfinite(display_series)]
    stats_text = "no valid samples"
    if valid_display.size:
        stats_text = (
            f"min {float(valid_display.min()):.3f} | max {float(valid_display.max()):.3f} | "
            f"mean {float(valid_display.mean()):.3f} | {int(valid_display.size)} samples"
        )
    subtitle_parts = [f"ch{channel.record_index:03d}", f"id {channel.channel_id}", channel.display_note]
    if channel.label_unit and channel.display_unit == "raw":
        subtitle_parts.append(f"UI unit hint: {channel.label_unit}")
    chart = svg_polyline(minmax_downsample(display_series), lg2.header.sample_count, lg2.header.cycle_ms)
    return (
        '<section class="card">'
        f"<h2>{html.escape(channel.label)}</h2>"
        f'<p class="meta">{" | ".join(html.escape(part) for part in subtitle_parts)}</p>'
        f"{chart}"
        f'<p class="stats">{html.escape(stats_text)}</p>'
        "</section>"
    )


def write_dashboard(
    path: Path,
    input_path: Path,
    lg2: Lg2File,
    data: np.ndarray,
    stats: list[dict[str, object]],
    graph_indices: list[int],
    af_status: dict[str, object],
) -> None:
    by_idx = channel_by_record_index(lg2.channels)
    cards = [dashboard_card(lg2, by_idx[index], data[:, index]) for index in graph_indices]
    varying = [row for row in stats if row["graphable"]]
    varying.sort(key=lambda row: (int(row["unique_count"]), int(row["valid_count"])), reverse=True)
    top_list = "".join(
        f"<li>ch{int(row['record_index']):03d} / id {int(row['channel_id'])} {html.escape(str(row['label']))}: unique={int(row['unique_count'])}, raw_min={row['min_raw']}, raw_max={row['max_raw']}</li>"
        for row in varying[:12]
    )
    visible_entries = [entry for entry in lg2.display_profile_entries() if entry.order_position is not None]
    visible_entries.sort(key=lambda entry: int(entry.order_position))
    visible_list = "".join(
        f"<li>order {int(entry.order_position)} -> slot {entry.slot_index:02d} -> id {entry.channel_id} -> color {entry.color_hex}</li>"
        for entry in visible_entries
    ) or "<li>No visible slot recorded</li>"
    af_lines = []
    for channel_id in AF_CHANNEL_IDS:
        payload = af_status["channels"][str(channel_id)]
        if payload["present_in_record"]:
            af_lines.append(
                f"<li>id {channel_id}: record index {payload['record_index']}, raw range {payload['raw_min']}..{payload['raw_max']}, display range {payload['display_min']}..{payload['display_max']} {payload['display_unit']}</li>"
            )
        else:
            af_lines.append(f"<li>id {channel_id}: not stored in the 106-slot LG2 v3 record</li>")
    document = f"""<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>LG2 Dashboard - {html.escape(input_path.name)}</title>
  <style>
    :root {{
      --bg: #ece5d5;
      --ink: #151515;
      --panel: #fffaf0;
      --muted: #5c564c;
      --accent: #8d2b14;
      --grid: #d9ccb8;
    }}
    body {{
      margin: 0;
      color: var(--ink);
      font-family: Georgia, "Times New Roman", serif;
      background:
        radial-gradient(circle at top left, rgba(255,255,255,0.7), transparent 38%),
        linear-gradient(180deg, #f7f0e2 0%, var(--bg) 100%);
    }}
    main {{
      max-width: 1280px;
      margin: 0 auto;
      padding: 28px 20px 42px;
    }}
    h1 {{
      margin: 0 0 10px;
      font-size: 2.2rem;
    }}
    h2 {{
      margin: 0 0 6px;
      font-size: 1.15rem;
    }}
    p, li {{
      line-height: 1.45;
    }}
    .intro {{
      color: var(--muted);
      max-width: 940px;
    }}
    .facts {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 12px;
      margin: 22px 0;
    }}
    .fact, .card, .panel {{
      background: rgba(255, 250, 240, 0.9);
      border: 1px solid rgba(0, 0, 0, 0.08);
      box-shadow: 0 10px 28px rgba(46, 34, 24, 0.08);
    }}
    .fact {{
      padding: 10px 12px;
      border-left: 4px solid var(--accent);
    }}
    .fact strong {{ display: block; }}
    .panel {{
      padding: 18px;
      margin-top: 18px;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(520px, 1fr));
      gap: 18px;
      margin-top: 24px;
    }}
    .card {{
      padding: 18px;
    }}
    .meta, .stats {{
      margin: 0 0 12px;
      color: var(--muted);
      font-size: 0.95rem;
    }}
    .chart {{
      width: 100%;
      height: auto;
      display: block;
      border: 1px solid rgba(0, 0, 0, 0.08);
      background: white;
    }}
    .bg {{ fill: white; }}
    .trace {{
      fill: none;
      stroke: var(--accent);
      stroke-width: 1.2;
      stroke-linejoin: round;
      stroke-linecap: round;
    }}
    .grid line, line.grid {{
      stroke: var(--grid);
      stroke-width: 1;
    }}
    .axis {{
      font-size: 11px;
      fill: var(--muted);
    }}
    ul {{
      margin: 0;
      padding-left: 18px;
    }}
  </style>
</head>
<body>
  <main>
    <h1>Extraction LG2 v3</h1>
    <p class="intro">Fichier source: {html.escape(str(input_path))}. Le format est decode comme un LG2 version 3 a cadence fixe. Les valeurs sont affichees soit dans leur unite confirmee, soit en raw clairement etiquete quand la preuve de scaling reste partielle.</p>
    <div class="facts">
      <div class="fact"><strong>Samples</strong>{lg2.header.sample_count}</div>
      <div class="fact"><strong>Cadence</strong>{lg2.header.cycle_ms} ms ({lg2.header.sample_rate_hz:.2f} Hz)</div>
      <div class="fact"><strong>Duree</strong>{lg2.header.duration_seconds:.2f} s</div>
      <div class="fact"><strong>Date</strong>{lg2.header.day:02d}/{lg2.header.month:02d}/{lg2.header.year} {lg2.header.hour:02d}:{lg2.header.minute:02d}:{lg2.header.second:02d}</div>
      <div class="fact"><strong>Header</strong>0x{LG2_HEADER_SIZE:04X} bytes</div>
      <div class="fact"><strong>Record</strong>{LG2_RECORD_SIZE} bytes / {LG2_CHANNEL_COUNT} int16</div>
    </div>
    <section class="panel">
      <h2>Configuration d'affichage legacy</h2>
      <p class="meta">Le bloc apres 0x2C contient une table de codes canaux, une table d'ordre sur 72 slots, puis une palette couleur et deux blocs de profils float indexes par code canal.</p>
      <ul>{visible_list}</ul>
    </section>
    <section class="panel">
      <h2>Etat A/F</h2>
      <p class="meta">La contrainte metier lambda x 10 a ete testee contre ce log de reference. Elle ne peut pas etre validee ici car le seul slot A/F on-disk actif est nul et les canaux calcules 1219-1221 ne sont pas stockes dans la trame v3 a 106 slots.</p>
      <ul>{''.join(af_lines)}</ul>
    </section>
    <section class="panel">
      <h2>Canaux les plus variables</h2>
      <ul>{top_list}</ul>
    </section>
    <div class="grid">
      {''.join(cards)}
    </div>
  </main>
</body>
</html>
"""
    path.write_text(document, encoding="utf-8")


def write_summary(
    path: Path,
    input_path: Path,
    lg2: Lg2File,
    stats: list[dict[str, object]],
    af_status: dict[str, object],
    graph_indices: list[int],
) -> None:
    by_idx = channel_by_record_index(lg2.channels)
    stats_by_idx = {int(row["record_index"]): row for row in stats}
    graph_lines = []
    for record_index in graph_indices:
        channel = by_idx[record_index]
        row = stats_by_idx[record_index]
        graph_lines.append(
            f"- ch{record_index:03d} / id {channel.channel_id} {channel.label}: raw_min={row['min_raw']}, raw_max={row['max_raw']}, display_unit={channel.display_unit}, scale_status={channel.scale_status}"
        )
    summary = [
        "# LG2 Extraction Summary",
        "",
        f"- Source: `{input_path.as_posix()}`",
        f"- Samples: `{lg2.header.sample_count}`",
        f"- Date: `{lg2.header.day:02d}/{lg2.header.month:02d}/{lg2.header.year} {lg2.header.hour:02d}:{lg2.header.minute:02d}:{lg2.header.second:02d}`",
        f"- Cadence: `{lg2.header.cycle_ms} ms` (`{lg2.header.sample_rate_hz:.2f} Hz`)",
        f"- Duree: `{lg2.header.duration_seconds:.2f} s`",
        f"- Header size: `0x{LG2_HEADER_SIZE:04X}` (`{LG2_HEADER_SIZE}` bytes)",
        f"- Record size: `{LG2_RECORD_SIZE}` bytes (`{LG2_CHANNEL_COUNT}` signed little-endian int16)",
        f"- Invalid marker: `{LG2_INVALID_VALUE}`",
        "",
        "## Header v3 ferme",
        "- Prefixe `0x2C`: cycle a `0x00`, reserved `0x02`, sample_count a `0x04`, date/heure a `0x08..0x13`, version a `0x14`, zeros reserves jusqu'a `0x2B`.",
        "- `code_table[72]`: codes canaux sur un octet, interpretes comme `1100 + code` quand `code > 0`.",
        "- `order_table[72]`: ordre d'affichage sur les 72 slots, termine par `0xFF`.",
        "- `0x14C..0x54B`: palette `COLORREF[256]` confirmee.",
        "- `0x550..0xD4F` et `0xD50..0x154F`: profils d'affichage confirmes comme paires `float32`, semantique fine encore bornee.",
        "",
        "## Catalogue record 106 canaux",
        f"- Sequence on-disk: `1101..1210` en excluant `{', '.join(str(value) for value in LG2_V3_EXCLUDED_CHANNEL_IDS)}`.",
        "- Le mapping complet et le statut de preuve sont exportes dans `channel_catalog.csv`.",
        "",
        "## A/F",
        f"- `1141`: {af_status['channels']['1141']['reason']}",
        "- `1219..1221`: hors trame LG2 v3 a 106 slots; ces IDs restent des canaux UI/compute tant qu'un export TXT ou une variante logger dediee n'a pas ete trace.",
        "",
        "## Graphed channels",
        *graph_lines,
        "",
        "## Outputs",
        "- `full_raw.csv`: tous les samples avec axe temps explicite.",
        "- `channel_catalog.csv`: table complete des 106 canaux avec ID, unite, facteur, offset et statut de preuve.",
        "- `channel_stats.csv`: stats du log joins au catalogue et aux conversions appliquees.",
        "- `selected_channels.csv`: sous-ensemble trace dans le dashboard, en raw et display.",
        "- `header.json`: structure complete du header v3 et slots d'affichage.",
        "- `display_profiles.json`: palette couleur et profils float indexes par code canal.",
        "- `af_status.json`: statut explicite de 1141, 1219, 1220 et 1221.",
        "- `dashboard.html`: synthese visuelle avec axe temps.",
        "",
        "## Reste borne",
        "- Semantique champ-a-champ des deux blocs float `0x550` et `0xD50`.",
        "- Chemin natif exact des canaux calcules `1219..1221` hors trame LG2 v3.",
    ]
    path.write_text("\n".join(summary) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    input_path = Path(args.input)
    out_dir = output_directory(input_path, args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    lg2, data, us_labels, jp_labels, channel_catalog, _, af_defs = load_context(input_path)
    stats = channel_stats(data, channel_catalog)
    graph_indices = choose_graph_channels(lg2, stats)
    af_status = build_af_status(lg2, stats, us_labels, jp_labels, af_defs)

    write_full_csv(out_dir / "full_raw.csv", lg2, data)
    write_channel_catalog_csv(out_dir / "channel_catalog.csv", channel_catalog)
    write_channel_stats_csv(out_dir / "channel_stats.csv", stats)
    write_selected_csv(out_dir / "selected_channels.csv", lg2, data, graph_indices)
    write_header_json(out_dir / "header.json", lg2, us_labels)
    write_display_profiles_json(out_dir / "display_profiles.json", lg2, us_labels)
    write_af_status_json(out_dir / "af_status.json", af_status)
    write_dashboard(out_dir / "dashboard.html", input_path, lg2, data, stats, graph_indices, af_status)
    write_summary(out_dir / "summary.md", input_path, lg2, stats, af_status, graph_indices)

    print(f"Wrote LG2 extraction to {out_dir}")
    print(f"- full_raw.csv ({data.shape[0]} samples x {data.shape[1]} channels)")
    print("- channel_catalog.csv")
    print("- channel_stats.csv")
    print("- selected_channels.csv")
    print("- header.json")
    print("- display_profiles.json")
    print("- af_status.json")
    print("- dashboard.html")
    print("- summary.md")


if __name__ == "__main__":
    main()