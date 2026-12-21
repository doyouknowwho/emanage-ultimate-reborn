from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, deque
from datetime import datetime
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a millisecond-precise EMU USB timeline visualization.")
    parser.add_argument(
        "input_packets_csv",
        nargs="?",
        default=str(Path("notes") / "usb_analysis" / "emu_usb_packets.csv"),
        help="Path to emu_usb_packets.csv.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path("notes") / "usb_analysis"),
        help="Directory where the timeline artifacts will be written.",
    )
    return parser.parse_args()


def load_packets(csv_path: Path) -> list[dict[str, object]]:
    packets: list[dict[str, object]] = []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            packets.append(
                {
                    "frame_number": int(row["frame_number"]),
                    "time_epoch": float(row["time_epoch"]),
                    "src": row["src"],
                    "dst": row["dst"],
                    "endpoint": row["endpoint"],
                    "transfer_type": row["transfer_type"],
                    "setup_brequest": row["setup_brequest"],
                    "setup_wvalue": row["setup_wvalue"],
                    "setup_windex": row["setup_windex"],
                    "setup_wlength": row["setup_wlength"],
                    "data_len": int(row["data_len"] or "0"),
                    "payload_hex": row["payload_hex"].lower(),
                    "payload_preview": row["payload_preview"],
                }
            )
    return packets


def request_family(payload_hex: str) -> str:
    if len(payload_hex) >= 6:
        return payload_hex[:6]
    if payload_hex:
        return payload_hex
    return "control"


def format_hex(payload_hex: str) -> str:
    if not payload_hex:
        return ""
    return " ".join(payload_hex[index:index + 2] for index in range(0, len(payload_hex), 2))


def absolute_timestamp_ms(time_epoch: float) -> str:
    return datetime.fromtimestamp(time_epoch).astimezone().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def control_request_label(packet: dict[str, object]) -> str:
    request_names = {
        "6": "GET_DESCRIPTOR",
        "9": "SET_CONFIGURATION",
    }
    request_name = request_names.get(str(packet["setup_brequest"]), f"bRequest={packet['setup_brequest'] or '?'}")
    return (
        f"{request_name}"
        f" wValue={packet['setup_wvalue'] or '-'}"
        f" wIndex={packet['setup_windex'] or '-'}"
        f" wLength={packet['setup_wlength'] or '-'}"
    )


def packet_payload_preview(packet: dict[str, object]) -> str:
    preview = str(packet["payload_preview"] or "")
    if preview:
        return preview
    payload_hex = str(packet["payload_hex"] or "")
    if not payload_hex:
        return ""
    return format_hex(payload_hex[:64])


def classify_events(packets: list[dict[str, object]]) -> tuple[list[dict[str, object]], dict[str, object]]:
    if not packets:
        raise ValueError("No packets found in input CSV")

    capture_start = float(packets[0]["time_epoch"])
    events: list[dict[str, object]] = []
    control_pending: deque[dict[str, object]] = deque()
    bulk_pending: deque[dict[str, object]] = deque()
    next_exchange_id = 1
    kind_counter: Counter[str] = Counter()

    for packet in packets:
        event = {
            "event_id": len(events) + 1,
            "exchange_id": "",
            "frame_number": int(packet["frame_number"]),
            "time_epoch": round(float(packet["time_epoch"]), 6),
            "absolute_time": absolute_timestamp_ms(float(packet["time_epoch"])),
            "relative_ms": round((float(packet["time_epoch"]) - capture_start) * 1000.0, 3),
            "src": str(packet["src"]),
            "dst": str(packet["dst"]),
            "direction": f"{packet['src']} -> {packet['dst']}",
            "endpoint": str(packet["endpoint"]),
            "transfer_type": str(packet["transfer_type"]),
            "data_len": int(packet["data_len"]),
            "payload_hex": str(packet["payload_hex"]),
            "payload_preview": packet_payload_preview(packet),
            "pair_frame": "",
            "kind": "other",
            "lane": "other",
            "family": "",
            "summary": "Other USB packet",
        }

        transfer_type = str(packet["transfer_type"])
        endpoint = str(packet["endpoint"])
        data_len = int(packet["data_len"])
        is_host_to_device = str(packet["src"]) == "host"
        is_device_to_host = str(packet["dst"]) == "host" and str(packet["src"]) != "host"

        if transfer_type == "control":
            if is_host_to_device and packet["setup_brequest"]:
                event["kind"] = "control_request"
                event["lane"] = "control_out"
                event["summary"] = control_request_label(packet)
                control_pending.append(event)
            elif is_device_to_host:
                event["kind"] = "control_response"
                event["lane"] = "control_in"
                if control_pending:
                    request_event = control_pending.popleft()
                    event["exchange_id"] = next_exchange_id
                    request_event["exchange_id"] = next_exchange_id
                    event["pair_frame"] = request_event["frame_number"]
                    request_event["pair_frame"] = event["frame_number"]
                    event["summary"] = f"Response to {request_event['summary']} ({data_len} B)"
                    next_exchange_id += 1
                else:
                    event["summary"] = f"Control response ({data_len} B)"

        elif transfer_type == "bulk":
            if endpoint == "0x01" and is_host_to_device and data_len > 0:
                family = request_family(str(packet["payload_hex"]))
                event["kind"] = "bulk_request"
                event["lane"] = "bulk_out"
                event["family"] = family
                event["summary"] = f"Bulk OUT {format_hex(family)} ({data_len} B)"
                bulk_pending.append(event)
            elif endpoint == "0x01" and is_device_to_host and data_len == 0:
                event["kind"] = "bulk_ack"
                event["lane"] = "bulk_ack"
                event["summary"] = "Device ACK on endpoint 0x01"
                if bulk_pending:
                    event["pair_frame"] = bulk_pending[0]["frame_number"]
            elif endpoint == "0x81" and is_device_to_host and data_len > 0:
                if bulk_pending:
                    request_event = bulk_pending.popleft()
                    event["kind"] = "bulk_response"
                    event["lane"] = "bulk_in"
                    event["exchange_id"] = next_exchange_id
                    request_event["exchange_id"] = next_exchange_id
                    event["pair_frame"] = request_event["frame_number"]
                    request_event["pair_frame"] = event["frame_number"]
                    event["family"] = request_event["family"]
                    event["summary"] = f"Bulk IN response to {format_hex(str(request_event['family']))} ({data_len} B)"
                    next_exchange_id += 1
                else:
                    event["kind"] = "bulk_unsolicited"
                    event["lane"] = "bulk_unsolicited"
                    event["summary"] = f"Unsolicited bulk IN ({data_len} B)"
            elif endpoint == "0x81" and is_host_to_device and data_len == 0:
                event["kind"] = "bulk_poll"
                event["lane"] = "bulk_poll"
                event["summary"] = "Host poll on endpoint 0x81"
                if events:
                    last_event = events[-1]
                    if last_event["kind"] in {"bulk_response", "bulk_unsolicited"}:
                        event["pair_frame"] = last_event["frame_number"]

        kind_counter[str(event["kind"])] += 1
        events.append(event)

    stats = {
        "capture_start_epoch": round(capture_start, 6),
        "capture_start": absolute_timestamp_ms(capture_start),
        "capture_end_epoch": round(float(packets[-1]["time_epoch"]), 6),
        "capture_end": absolute_timestamp_ms(float(packets[-1]["time_epoch"])),
        "duration_ms": round((float(packets[-1]["time_epoch"]) - capture_start) * 1000.0, 3),
        "packet_count": len(packets),
        "kind_counts": dict(kind_counter),
    }
    return events, stats


def write_timeline_csv(output_dir: Path, events: list[dict[str, object]]) -> Path:
    target = output_dir / "emu_usb_timeline.csv"
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "event_id",
                "exchange_id",
                "frame_number",
                "absolute_time",
                "time_epoch",
                "relative_ms",
                "kind",
                "lane",
                "direction",
                "endpoint",
                "transfer_type",
                "data_len",
                "family",
                "summary",
                "payload_preview",
                "payload_hex",
                "pair_frame",
            ]
        )
        for event in events:
            writer.writerow(
                [
                    event["event_id"],
                    event["exchange_id"],
                    event["frame_number"],
                    event["absolute_time"],
                    f"{event['time_epoch']:.6f}",
                    f"{event['relative_ms']:.3f}",
                    event["kind"],
                    event["lane"],
                    event["direction"],
                    event["endpoint"],
                    event["transfer_type"],
                    event["data_len"],
                    event["family"],
                    event["summary"],
                    event["payload_preview"],
                    event["payload_hex"],
                    event["pair_frame"],
                ]
            )
    return target


def write_actions_template(output_dir: Path) -> Path:
    target = output_dir / "user_actions_template.csv"
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["relative_ms", "label", "details"])
        writer.writerow([0.000, "Launch connection", "Open software and connect to EMU"])
        writer.writerow([1200.000, "Read status", "Example marker, replace with your real action"])
        writer.writerow([5000.000, "Read map", "Use millisecond offsets from the capture start"])
    return target


def build_timeline_html(events: list[dict[str, object]], stats: dict[str, object], timeline_csv: Path, actions_template: Path) -> str:
    lane_meta = {
        "control_out": {"label": "Control OUT", "color": "#ff7a59", "default": True},
        "control_in": {"label": "Control IN", "color": "#ffb703", "default": True},
        "bulk_out": {"label": "Bulk OUT", "color": "#00b894", "default": True},
        "bulk_in": {"label": "Bulk IN", "color": "#0984e3", "default": True},
        "bulk_unsolicited": {"label": "Bulk IN unsolicited", "color": "#6c5ce7", "default": True},
        "bulk_ack": {"label": "Bulk ACK", "color": "#8d99ae", "default": False},
        "bulk_poll": {"label": "Bulk poll", "color": "#adb5bd", "default": False},
        "other": {"label": "Other", "color": "#95a5a6", "default": False},
    }
    default_lanes = [lane for lane, meta in lane_meta.items() if meta["default"]]

    html = """<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>EMU USB Timeline</title>
  <style>
    :root {
      --bg: #f5efe4;
      --panel: rgba(255, 252, 245, 0.86);
      --ink: #1f2a30;
      --muted: #5d6b73;
      --line: rgba(31, 42, 48, 0.14);
      --accent: #0f766e;
      --accent-2: #c2410c;
      --shadow: 0 20px 50px rgba(40, 47, 54, 0.12);
      --radius: 18px;
      --font-main: "Segoe UI Variable", "Bahnschrift", "Trebuchet MS", sans-serif;
      --font-mono: "Cascadia Code", "Consolas", monospace;
    }

    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: var(--font-main);
      color: var(--ink);
      background:
        radial-gradient(circle at top left, rgba(15, 118, 110, 0.16), transparent 34%),
        radial-gradient(circle at right 20%, rgba(194, 65, 12, 0.12), transparent 28%),
        linear-gradient(180deg, #f6f0e6 0%, #efe7da 100%);
    }

    .shell {
      max-width: 1480px;
      margin: 0 auto;
      padding: 24px;
    }

    .hero {
      background: linear-gradient(135deg, rgba(255, 252, 245, 0.9), rgba(245, 232, 216, 0.88));
      border: 1px solid rgba(31, 42, 48, 0.08);
      border-radius: 28px;
      box-shadow: var(--shadow);
      padding: 28px;
      margin-bottom: 20px;
      position: relative;
      overflow: hidden;
    }

    .hero::after {
      content: "";
      position: absolute;
      inset: auto -80px -80px auto;
      width: 260px;
      height: 260px;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(15, 118, 110, 0.16), rgba(15, 118, 110, 0));
    }

    h1 {
      margin: 0 0 8px;
      font-size: clamp(28px, 4vw, 44px);
      letter-spacing: 0.02em;
    }

    .lede {
      margin: 0;
      color: var(--muted);
      max-width: 920px;
      line-height: 1.5;
    }

    .stats {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
      margin-top: 22px;
    }

    .stat {
      background: rgba(255, 255, 255, 0.64);
      border: 1px solid rgba(31, 42, 48, 0.08);
      border-radius: 16px;
      padding: 14px 16px;
      min-height: 92px;
    }

    .stat strong {
      display: block;
      font-size: 24px;
      margin-bottom: 4px;
    }

    .grid {
      display: grid;
      grid-template-columns: minmax(300px, 360px) minmax(0, 1fr);
      gap: 20px;
    }

    .panel {
      background: var(--panel);
      border: 1px solid rgba(31, 42, 48, 0.08);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      padding: 18px;
      backdrop-filter: blur(12px);
    }

    .panel h2 {
      margin-top: 0;
      font-size: 18px;
    }

    .controls label,
    .details dt,
    .hint {
      color: var(--muted);
      font-size: 13px;
      letter-spacing: 0.02em;
      text-transform: uppercase;
    }

    .controls input[type="text"],
    .controls input[type="number"] {
      width: 100%;
      padding: 10px 12px;
      margin-top: 6px;
      border-radius: 12px;
      border: 1px solid rgba(31, 42, 48, 0.14);
      background: rgba(255, 255, 255, 0.9);
      color: var(--ink);
      font-family: var(--font-main);
    }

    .controls .row {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
      margin-top: 12px;
    }

    .lane-list {
      display: grid;
      gap: 8px;
      margin-top: 12px;
    }

    .lane-item {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 8px 10px;
      border-radius: 12px;
      background: rgba(255, 255, 255, 0.72);
    }

    .chip {
      width: 12px;
      height: 12px;
      border-radius: 50%;
      flex: none;
    }

    .actions-box {
      margin-top: 18px;
      padding: 12px;
      border-radius: 14px;
      background: linear-gradient(135deg, rgba(15, 118, 110, 0.08), rgba(194, 65, 12, 0.08));
      border: 1px dashed rgba(31, 42, 48, 0.16);
    }

    .actions-box input[type="file"] {
      display: block;
      margin-top: 10px;
    }

    .stage {
      display: grid;
      gap: 16px;
    }

    canvas {
      width: 100%;
      height: 520px;
      border-radius: 16px;
      background: linear-gradient(180deg, rgba(255,255,255,0.88), rgba(252,247,239,0.92));
      border: 1px solid rgba(31, 42, 48, 0.08);
    }

    .selection {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
    }

    .details {
      margin: 0;
      display: grid;
      grid-template-columns: 150px 1fr;
      gap: 8px 12px;
      font-family: var(--font-mono);
      font-size: 13px;
      line-height: 1.5;
    }

    .details dt {
      font-family: var(--font-main);
    }

    .table-wrap {
      max-height: 460px;
      overflow: auto;
      border-radius: 14px;
      border: 1px solid rgba(31, 42, 48, 0.08);
      background: rgba(255, 255, 255, 0.7);
    }

    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
    }

    thead th {
      position: sticky;
      top: 0;
      background: #f8f3ec;
      z-index: 1;
    }

    th,
    td {
      text-align: left;
      padding: 8px 10px;
      border-bottom: 1px solid rgba(31, 42, 48, 0.08);
      vertical-align: top;
    }

    tr:hover {
      background: rgba(15, 118, 110, 0.06);
    }

    .mono { font-family: var(--font-mono); }
    .muted { color: var(--muted); }
    .mini { font-size: 12px; }
    .path { word-break: break-all; }

    @media (max-width: 1180px) {
      .grid { grid-template-columns: 1fr; }
      .selection { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div class="shell">
    <section class="hero">
      <h1>Timeline EMU USB</h1>
      <p class="lede">Chaque paquet du boitier EMU est placé sur une timeline à la milliseconde. La voie “User actions” s’active dès que tu importes un CSV basé sur le template fourni, ce qui te permet de corréler tes notes avec les échanges USB.</p>
      <div class="stats" id="stats"></div>
    </section>

    <div class="grid">
      <aside class="panel controls">
        <h2>Filtres</h2>
        <label for="search">Recherche</label>
        <input id="search" type="text" placeholder="frame, payload, famille, texte UTF-16...">

        <div class="row">
          <div>
            <label for="startMs">Début (ms)</label>
            <input id="startMs" type="number" step="0.001">
          </div>
          <div>
            <label for="endMs">Fin (ms)</label>
            <input id="endMs" type="number" step="0.001">
          </div>
        </div>

        <div class="row">
          <button id="resetRange" type="button">Vue complète</button>
          <button id="focusSelection" type="button">Zoom sélection</button>
        </div>

        <div class="hint" style="margin-top: 16px;">Voies visibles</div>
        <div class="lane-list" id="laneList"></div>

        <div class="actions-box">
          <div class="hint">Corrélation notes</div>
          <div class="mini muted">Importe un CSV avec les colonnes <span class="mono">relative_ms,label,details</span>. Les notes seront tracées sur une voie dédiée.</div>
          <input id="actionsFile" type="file" accept=".csv,.tsv,text/csv,text/tab-separated-values">
          <div class="mini" style="margin-top: 8px;">Template: <span class="path" id="templatePath"></span></div>
        </div>

        <div class="actions-box">
          <div class="hint">Artefacts</div>
          <div class="mini">Timeline CSV: <span class="path" id="timelinePath"></span></div>
          <div class="mini muted" style="margin-top: 8px;">Astuce: commence par masquer les polls/ACKs puis resserre une fenêtre de 100 à 500 ms autour d’une action UI.</div>
        </div>
      </aside>

      <main class="stage">
        <section class="panel">
          <h2>Vue milliseconde</h2>
          <canvas id="timelineCanvas"></canvas>
          <div class="mini muted" style="margin-top: 8px;">Clique un événement pour afficher le détail. Les traits verticaux fins représentent les communications individuelles.</div>
        </section>

        <section class="selection">
          <div class="panel">
            <h2>Détail sélection</h2>
            <dl class="details" id="details"></dl>
          </div>
          <div class="panel">
            <h2>Fenêtre active</h2>
            <div class="mini muted" id="windowInfo"></div>
            <div class="table-wrap" style="margin-top: 12px; max-height: 220px;">
              <table>
                <thead>
                  <tr>
                    <th>ms</th>
                    <th>Frame</th>
                    <th>Type</th>
                    <th>Résumé</th>
                  </tr>
                </thead>
                <tbody id="windowTable"></tbody>
              </table>
            </div>
          </div>
        </section>

        <section class="panel">
          <h2>Liste filtrée</h2>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>ms</th>
                  <th>Time</th>
                  <th>Frame</th>
                  <th>Exchange</th>
                  <th>Lane</th>
                  <th>Résumé</th>
                  <th>Preview</th>
                </tr>
              </thead>
              <tbody id="eventTable"></tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  </div>

  <script>
    const TIMELINE_EVENTS = __TIMELINE_EVENTS__;
    const TIMELINE_STATS = __TIMELINE_STATS__;
    const LANE_META = __LANE_META__;
    const DEFAULT_LANES = __DEFAULT_LANES__;
    const TIMELINE_PATH = __TIMELINE_PATH__;
    const TEMPLATE_PATH = __TEMPLATE_PATH__;

    const state = {
      search: "",
      startMs: 0,
      endMs: TIMELINE_STATS.duration_ms,
      activeLanes: new Set(DEFAULT_LANES),
      selectedEventId: TIMELINE_EVENTS.find((event) => !["bulk_poll", "bulk_ack"].includes(event.kind))?.event_id || TIMELINE_EVENTS[0]?.event_id || null,
      notes: [],
    };

    const statsRoot = document.getElementById("stats");
    const laneList = document.getElementById("laneList");
    const searchInput = document.getElementById("search");
    const startMsInput = document.getElementById("startMs");
    const endMsInput = document.getElementById("endMs");
    const detailsRoot = document.getElementById("details");
    const tableRoot = document.getElementById("eventTable");
    const windowTableRoot = document.getElementById("windowTable");
    const windowInfoRoot = document.getElementById("windowInfo");
    const canvas = document.getElementById("timelineCanvas");
    const context = canvas.getContext("2d");
    const templatePathRoot = document.getElementById("templatePath");
    const timelinePathRoot = document.getElementById("timelinePath");
    const actionsFileInput = document.getElementById("actionsFile");
    const resetRangeButton = document.getElementById("resetRange");
    const focusSelectionButton = document.getElementById("focusSelection");

    templatePathRoot.textContent = TEMPLATE_PATH;
    timelinePathRoot.textContent = TIMELINE_PATH;
    startMsInput.value = state.startMs.toFixed(3);
    endMsInput.value = state.endMs.toFixed(3);

    function summarizeStats() {
      const cards = [
        [TIMELINE_STATS.packet_count.toLocaleString("fr-FR"), "paquets traces"],
        [TIMELINE_STATS.duration_ms.toLocaleString("fr-FR", { maximumFractionDigits: 3 }), "durée en ms"],
        [TIMELINE_STATS.capture_start, "début de capture"],
        [TIMELINE_STATS.capture_end, "fin de capture"],
      ];
      const meaningful = [
        [TIMELINE_STATS.kind_counts.bulk_request || 0, "bulk OUT utiles"],
        [TIMELINE_STATS.kind_counts.bulk_response || 0, "bulk IN corrélés"],
        [TIMELINE_STATS.kind_counts.bulk_unsolicited || 0, "bulk IN spontanés"],
        [TIMELINE_STATS.kind_counts.control_request || 0, "requêtes control"],
      ];
      for (const [value, label] of [...cards, ...meaningful]) {
        const card = document.createElement("div");
        card.className = "stat";
        card.innerHTML = `<strong>${value}</strong><span>${label}</span>`;
        statsRoot.appendChild(card);
      }
    }

    function buildLaneControls() {
      Object.entries(LANE_META).forEach(([lane, meta]) => {
        const wrapper = document.createElement("label");
        wrapper.className = "lane-item";
        const checked = state.activeLanes.has(lane) ? "checked" : "";
        wrapper.innerHTML = `
          <input type="checkbox" data-lane="${lane}" ${checked}>
          <span class="chip" style="background:${meta.color}"></span>
          <span>${meta.label}</span>
        `;
        laneList.appendChild(wrapper);
      });
      laneList.addEventListener("change", (event) => {
        const target = event.target;
        if (!(target instanceof HTMLInputElement) || !target.dataset.lane) {
          return;
        }
        if (target.checked) {
          state.activeLanes.add(target.dataset.lane);
        } else {
          state.activeLanes.delete(target.dataset.lane);
        }
        render();
      });
    }

    function eventSearchText(event) {
      return [
        event.kind,
        event.lane,
        event.summary,
        event.payload_preview,
        event.payload_hex,
        event.family,
        String(event.frame_number),
        String(event.exchange_id || ""),
      ].join(" ").toLowerCase();
    }

    function getVisibleEvents() {
      const search = state.search.trim().toLowerCase();
      return TIMELINE_EVENTS.filter((event) => {
        if (!state.activeLanes.has(event.lane)) {
          return false;
        }
        if (event.relative_ms < state.startMs || event.relative_ms > state.endMs) {
          return false;
        }
        if (search && !eventSearchText(event).includes(search)) {
          return false;
        }
        return true;
      });
    }

    function getLaneOrder() {
      const lanes = Object.keys(LANE_META).filter((lane) => state.activeLanes.has(lane));
      if (state.notes.length) {
        lanes.unshift("user_action");
      }
      return lanes;
    }

    function laneLabel(lane) {
      if (lane === "user_action") {
        return "User actions";
      }
      return LANE_META[lane]?.label || lane;
    }

    function laneColor(lane) {
      if (lane === "user_action") {
        return "#d9480f";
      }
      return LANE_META[lane]?.color || "#95a5a6";
    }

    function resizeCanvas() {
      const ratio = window.devicePixelRatio || 1;
      const rect = canvas.getBoundingClientRect();
      canvas.width = Math.round(rect.width * ratio);
      canvas.height = Math.round(rect.height * ratio);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
    }

    function pickGridStep(rangeMs) {
      const steps = [1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 30000, 60000, 120000];
      return steps.find((step) => rangeMs / step <= 16) || 300000;
    }

    function drawTimeline() {
      resizeCanvas();
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      context.clearRect(0, 0, width, height);

      const padding = { top: 28, right: 24, bottom: 42, left: 150 };
      const innerWidth = Math.max(1, width - padding.left - padding.right);
      const innerHeight = Math.max(1, height - padding.top - padding.bottom);
      const lanes = getLaneOrder();
      const laneGap = lanes.length > 1 ? innerHeight / (lanes.length - 1) : 1;
      const visibleEvents = getVisibleEvents();
      const notes = state.notes.filter((note) => note.relative_ms >= state.startMs && note.relative_ms <= state.endMs);
      const rangeMs = Math.max(0.001, state.endMs - state.startMs);
      const selected = TIMELINE_EVENTS.find((event) => event.event_id === state.selectedEventId) || state.notes.find((note) => note.event_id === state.selectedEventId) || null;

      context.font = '12px "Segoe UI Variable", "Bahnschrift", sans-serif';
      context.fillStyle = '#5d6b73';
      context.strokeStyle = 'rgba(31, 42, 48, 0.12)';

      lanes.forEach((lane, index) => {
        const y = padding.top + (lanes.length === 1 ? innerHeight / 2 : index * laneGap);
        context.beginPath();
        context.moveTo(padding.left, y);
        context.lineTo(width - padding.right, y);
        context.stroke();
        context.fillText(laneLabel(lane), 12, y + 4);
      });

      const gridStep = pickGridStep(rangeMs);
      const gridStart = Math.floor(state.startMs / gridStep) * gridStep;
      for (let tick = gridStart; tick <= state.endMs; tick += gridStep) {
        const x = padding.left + ((tick - state.startMs) / rangeMs) * innerWidth;
        context.beginPath();
        context.moveTo(x, padding.top - 6);
        context.lineTo(x, height - padding.bottom + 6);
        context.strokeStyle = 'rgba(31, 42, 48, 0.10)';
        context.stroke();
        context.fillStyle = '#5d6b73';
        context.fillText(`${tick.toFixed(0)} ms`, x + 4, height - 12);
      }

      const laneIndex = new Map(lanes.map((lane, index) => [lane, index]));

      function eventPoint(event) {
        const lane = event.lane || 'user_action';
        const x = padding.left + ((event.relative_ms - state.startMs) / rangeMs) * innerWidth;
        const y = padding.top + (lanes.length === 1 ? innerHeight / 2 : laneIndex.get(lane) * laneGap);
        return { x, y };
      }

      visibleEvents.forEach((event) => {
        const { x, y } = eventPoint(event);
        context.strokeStyle = laneColor(event.lane);
        context.lineWidth = event.kind === 'bulk_unsolicited' ? 3 : 2;
        const half = event.kind === 'bulk_poll' || event.kind === 'bulk_ack' ? 5 : 9;
        context.beginPath();
        context.moveTo(x, y - half);
        context.lineTo(x, y + half);
        context.stroke();
      });

      notes.forEach((note) => {
        const noteEvent = { ...note, lane: 'user_action' };
        const { x, y } = eventPoint(noteEvent);
        context.fillStyle = laneColor('user_action');
        context.beginPath();
        context.moveTo(x, y - 10);
        context.lineTo(x - 7, y + 6);
        context.lineTo(x + 7, y + 6);
        context.closePath();
        context.fill();
      });

      if (selected) {
        const selectedLane = selected.lane || 'user_action';
        if (laneIndex.has(selectedLane)) {
          const { x, y } = eventPoint({ ...selected, lane: selectedLane });
          context.strokeStyle = '#1f2a30';
          context.lineWidth = 2;
          context.beginPath();
          context.arc(x, y, 10, 0, Math.PI * 2);
          context.stroke();
        }
      }

      canvas._drawState = { padding, innerWidth, innerHeight, lanes, laneIndex, visibleEvents, notes, rangeMs };
    }

    function renderDetails() {
      const selected = TIMELINE_EVENTS.find((event) => event.event_id === state.selectedEventId) || state.notes.find((note) => note.event_id === state.selectedEventId) || null;
      if (!selected) {
        detailsRoot.innerHTML = '<dt>Aucune sélection</dt><dd>Cliquer sur un événement dans la timeline.</dd>';
        return;
      }

      if (selected.note === true) {
        detailsRoot.innerHTML = `
          <dt>Type</dt><dd>User action</dd>
          <dt>Relative ms</dt><dd>${selected.relative_ms.toFixed(3)}</dd>
          <dt>Label</dt><dd>${selected.label}</dd>
          <dt>Details</dt><dd>${selected.details || '-'}</dd>
        `;
        return;
      }

      detailsRoot.innerHTML = `
        <dt>Frame</dt><dd>${selected.frame_number}</dd>
        <dt>Exchange</dt><dd>${selected.exchange_id || '-'}</dd>
        <dt>Kind</dt><dd>${selected.kind}</dd>
        <dt>Lane</dt><dd>${laneLabel(selected.lane)}</dd>
        <dt>Time</dt><dd>${selected.absolute_time}</dd>
        <dt>Relative ms</dt><dd>${selected.relative_ms.toFixed(3)}</dd>
        <dt>Direction</dt><dd>${selected.direction}</dd>
        <dt>Endpoint</dt><dd>${selected.endpoint}</dd>
        <dt>Transfer</dt><dd>${selected.transfer_type}</dd>
        <dt>Bytes</dt><dd>${selected.data_len}</dd>
        <dt>Pair frame</dt><dd>${selected.pair_frame || '-'}</dd>
        <dt>Summary</dt><dd>${selected.summary}</dd>
        <dt>Family</dt><dd>${selected.family ? selected.family.replace(/(..)/g, '$1 ').trim() : '-'}</dd>
        <dt>Preview</dt><dd>${selected.payload_preview || '-'}</dd>
        <dt>Payload</dt><dd>${selected.payload_hex || '-'}</dd>
      `;
    }

    function renderTables() {
      const visible = getVisibleEvents();
      const selected = TIMELINE_EVENTS.find((event) => event.event_id === state.selectedEventId) || null;
      const windowCenter = selected ? selected.relative_ms : (state.startMs + state.endMs) / 2;
      const windowSize = Math.min(250, Math.max(25, (state.endMs - state.startMs) / 10));
      const windowStart = Math.max(state.startMs, windowCenter - windowSize);
      const windowEnd = Math.min(state.endMs, windowCenter + windowSize);
      const windowEvents = visible.filter((event) => event.relative_ms >= windowStart && event.relative_ms <= windowEnd).slice(0, 200);

      windowInfoRoot.textContent = `Fenêtre ${windowStart.toFixed(3)} ms -> ${windowEnd.toFixed(3)} ms, ${windowEvents.length} événements affichés.`;
      windowTableRoot.innerHTML = windowEvents.map((event) => `
        <tr data-event-id="${event.event_id}">
          <td class="mono">${event.relative_ms.toFixed(3)}</td>
          <td class="mono">${event.frame_number}</td>
          <td>${laneLabel(event.lane)}</td>
          <td>${event.summary}</td>
        </tr>
      `).join('');

      tableRoot.innerHTML = visible.slice(0, 1000).map((event) => `
        <tr data-event-id="${event.event_id}">
          <td class="mono">${event.relative_ms.toFixed(3)}</td>
          <td class="mono">${event.absolute_time}</td>
          <td class="mono">${event.frame_number}</td>
          <td class="mono">${event.exchange_id || '-'}</td>
          <td>${laneLabel(event.lane)}</td>
          <td>${event.summary}</td>
          <td>${event.payload_preview || '-'}</td>
        </tr>
      `).join('');

      document.querySelectorAll('tbody tr[data-event-id]').forEach((row) => {
        row.addEventListener('click', () => {
          state.selectedEventId = Number(row.dataset.eventId);
          render();
        });
      });
    }

    function render() {
      startMsInput.value = state.startMs.toFixed(3);
      endMsInput.value = state.endMs.toFixed(3);
      drawTimeline();
      renderDetails();
      renderTables();
    }

    function parseDelimitedText(text) {
      const lines = text.replace(/\r/g, '').split('\n').filter((line) => line.trim().length > 0);
      if (!lines.length) {
        return [];
      }
      const firstLine = lines[0];
      const delimiter = [';', '\t', ','].sort((a, b) => firstLine.split(b).length - firstLine.split(a).length)[0];

      function parseLine(line) {
        const result = [];
        let current = '';
        let insideQuotes = false;
        for (let index = 0; index < line.length; index += 1) {
          const char = line[index];
          const next = line[index + 1];
          if (char === '"') {
            if (insideQuotes && next === '"') {
              current += '"';
              index += 1;
            } else {
              insideQuotes = !insideQuotes;
            }
            continue;
          }
          if (!insideQuotes && char === delimiter) {
            result.push(current);
            current = '';
            continue;
          }
          current += char;
        }
        result.push(current);
        return result;
      }

      const headers = parseLine(lines[0]).map((header) => header.trim());
      return lines.slice(1).map((line) => {
        const values = parseLine(line);
        const row = {};
        headers.forEach((header, index) => {
          row[header] = (values[index] || '').trim();
        });
        return row;
      });
    }

    function loadNotesFromRows(rows) {
      const notes = [];
      rows.forEach((row, index) => {
        let relativeMs = Number.parseFloat(row.relative_ms || '');
        if (Number.isNaN(relativeMs) && row.absolute_time) {
          const parsed = Date.parse(row.absolute_time);
          if (!Number.isNaN(parsed)) {
            relativeMs = parsed - (TIMELINE_STATS.capture_start_epoch * 1000);
          }
        }
        if (Number.isNaN(relativeMs)) {
          return;
        }
        notes.push({
          event_id: 1000000 + index,
          note: true,
          relative_ms: relativeMs,
          label: row.label || row.action || 'User action',
          details: row.details || row.note || '',
        });
      });
      state.notes = notes.sort((left, right) => left.relative_ms - right.relative_ms);
      if (state.notes.length) {
        state.selectedEventId = state.notes[0].event_id;
      }
      render();
    }

    searchInput.addEventListener('input', () => {
      state.search = searchInput.value;
      render();
    });

    startMsInput.addEventListener('change', () => {
      state.startMs = Math.max(0, Number.parseFloat(startMsInput.value || '0'));
      state.endMs = Math.max(state.startMs, Number.parseFloat(endMsInput.value || String(TIMELINE_STATS.duration_ms)));
      render();
    });

    endMsInput.addEventListener('change', () => {
      state.endMs = Math.max(state.startMs, Number.parseFloat(endMsInput.value || String(TIMELINE_STATS.duration_ms)));
      render();
    });

    resetRangeButton.addEventListener('click', () => {
      state.startMs = 0;
      state.endMs = TIMELINE_STATS.duration_ms;
      render();
    });

    focusSelectionButton.addEventListener('click', () => {
      const selected = TIMELINE_EVENTS.find((event) => event.event_id === state.selectedEventId) || state.notes.find((note) => note.event_id === state.selectedEventId);
      if (!selected) {
        return;
      }
      state.startMs = Math.max(0, selected.relative_ms - 150);
      state.endMs = Math.min(TIMELINE_STATS.duration_ms, selected.relative_ms + 150);
      render();
    });

    actionsFileInput.addEventListener('change', async () => {
      const [file] = actionsFileInput.files || [];
      if (!file) {
        return;
      }
      const text = await file.text();
      loadNotesFromRows(parseDelimitedText(text));
    });

    canvas.addEventListener('click', (event) => {
      const drawState = canvas._drawState;
      if (!drawState) {
        return;
      }
      const rect = canvas.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const y = event.clientY - rect.top;
      const candidates = [];

      function collect(items, laneOverride = null) {
        items.forEach((item) => {
          const lane = laneOverride || item.lane;
          if (!drawState.laneIndex.has(lane)) {
            return;
          }
          const pointX = drawState.padding.left + ((item.relative_ms - state.startMs) / drawState.rangeMs) * drawState.innerWidth;
          const pointY = drawState.padding.top + (drawState.lanes.length === 1 ? drawState.innerHeight / 2 : drawState.laneIndex.get(lane) * (drawState.innerHeight / Math.max(1, drawState.lanes.length - 1)));
          const distance = Math.hypot(x - pointX, y - pointY);
          if (distance <= 12) {
            candidates.push({ distance, item });
          }
        });
      }

      collect(drawState.visibleEvents);
      collect(drawState.notes, 'user_action');
      candidates.sort((left, right) => left.distance - right.distance);
      if (candidates[0]) {
        state.selectedEventId = candidates[0].item.event_id;
        render();
      }
    });

    summarizeStats();
    buildLaneControls();
    render();
    window.addEventListener('resize', render);
  </script>
</body>
</html>
"""

    return (
        html.replace("__TIMELINE_EVENTS__", json.dumps(events, ensure_ascii=False, separators=(",", ":")))
        .replace("__TIMELINE_STATS__", json.dumps(stats, ensure_ascii=False, separators=(",", ":")))
        .replace("__LANE_META__", json.dumps(lane_meta, ensure_ascii=False, separators=(",", ":")))
        .replace("__DEFAULT_LANES__", json.dumps(default_lanes, ensure_ascii=False, separators=(",", ":")))
        .replace("__TIMELINE_PATH__", json.dumps(str(timeline_csv), ensure_ascii=False))
        .replace("__TEMPLATE_PATH__", json.dumps(str(actions_template), ensure_ascii=False))
    )


def main() -> int:
    args = parse_args()
    input_packets_csv = Path(args.input_packets_csv).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    packets = load_packets(input_packets_csv)
    events, stats = classify_events(packets)

    timeline_csv = write_timeline_csv(output_dir, events)
    actions_template = write_actions_template(output_dir)
    timeline_html = output_dir / "emu_usb_timeline.html"
    timeline_html.write_text(
        build_timeline_html(events, stats, timeline_csv, actions_template),
        encoding="utf-8",
    )

    print(f"Wrote timeline CSV: {timeline_csv}")
    print(f"Wrote timeline HTML: {timeline_html}")
    print(f"Wrote actions template: {actions_template}")
    print(f"Events classified: {len(events)}")
    print(f"Duration: {stats['duration_ms']} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())