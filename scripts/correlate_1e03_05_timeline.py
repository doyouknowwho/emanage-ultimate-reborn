from __future__ import annotations

import argparse
import csv
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


TARGET_PAGE = 0x1E
TARGET_SUBPAGES = (0x03, 0x04, 0x05)
VALID_RX_TYPES = {0xA1, 0xA2, 0xB1, 0xB2, 0xC1, 0xC2}


@dataclass(frozen=True)
class Action:
    sequence: int
    absolute_dt: datetime
    category: str
    label: str


@dataclass(frozen=True)
class TimelineEvent:
    frame_number: int
    absolute_dt: datetime
    relative_ms: float
    role: str
    subpage: int
    payload: bytes
    payload_hex: str
    payload_preview: str
    full_packet_hex: str
    in_activity_window: bool


@dataclass(frozen=True)
class VariantRow:
    subpage: int
    payload_label: str
    payload_hex: str
    sample_em2: bool
    read_count: int
    read_activity_count: int
    first_read_frame: int | None
    first_read_time: str
    first_read_context: str
    last_read_frame: int | None
    write_count: int
    write_activity_count: int
    first_write_frame: int | None
    first_write_time: str
    first_write_context: str
    last_write_frame: int | None
    direct_pair_write_frame: int | None
    direct_pair_write_time: str
    direct_pair_write_context: str
    direct_pair_read_frame: int | None
    direct_pair_read_time: str
    first_later_write_frame: int | None
    first_later_write_time: str
    first_later_write_context: str
    direct_pair_delta_ms: str
    verification_status: str
    verification_note: str
    evidence_class: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Correlate page 0x1E subpages 0x03..0x05 write/read variants on the USB timeline.")
    parser.add_argument(
        "--timeline",
        default=str(Path("notes") / "archive" / "usb_analysis_raw" / "emu_usb_timeline.csv"),
        help="Path to the full USB timeline CSV.",
    )
    parser.add_argument(
        "--activity-window",
        default=str(Path("notes") / "archive" / "usb_analysis_raw" / "emu_usb_timeline_activity_window.csv"),
        help="Path to the useful-activity timeline CSV.",
    )
    parser.add_argument(
        "--actions",
        default=str(Path("notes") / "livrables" / "notes_timeline_ai.csv"),
        help="Path to the AI-readable user action timeline.",
    )
    parser.add_argument(
        "--verification",
        default=str(Path("notes") / "livrables" / "a1xx04_em2_verification.csv"),
        help="Path to the A1/EM2 verification CSV.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path("notes") / "livrables"),
        help="Directory where correlation artifacts will be written.",
    )
    return parser.parse_args()


def parse_dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def load_actions(path: Path) -> list[Action]:
    actions: list[Action] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            actions.append(
                Action(
                    sequence=int(row["sequence"]),
                    absolute_dt=parse_dt(row["absolute_time"]),
                    category=row["category"].strip(),
                    label=row["label"].strip(),
                )
            )
    actions.sort(key=lambda item: item.absolute_dt)
    return actions


def load_activity_frames(path: Path) -> set[int]:
    frames: set[int] = set()
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            frames.add(int(row["frame_number"]))
    return frames


def payload_ascii_preview(payload: bytes) -> str:
    chars: list[str] = []
    for offset in range(0, len(payload), 2):
        chunk = payload[offset:offset + 2]
        if len(chunk) < 2:
            break
        if chunk == b"\x00\x00":
            continue
        if chunk[0] == 0 and 0x20 <= chunk[1] <= 0x7E:
            chars.append(chr(chunk[1]))
            continue
        return ""
    preview = "".join(chars).strip()
    return preview if len(preview) >= 4 else ""


def short_action(action: Action | None) -> str:
    if action is None:
        return ""
    return f"#{action.sequence} {action.category}: {action.label}"


def action_context(event_dt: datetime, actions: list[Action]) -> str:
    action_times = [action.absolute_dt for action in actions]
    index = bisect_right(action_times, event_dt)
    previous_action = actions[index - 1] if index > 0 else None
    next_action = actions[index] if index < len(actions) else None
    previous_text = short_action(previous_action) or "start"
    next_text = short_action(next_action) or "end"
    return f"after {previous_text} / before {next_text}"


def event_time_text(event: TimelineEvent | None) -> str:
    if event is None:
        return ""
    return event.absolute_dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def delta_ms_text(first_event: TimelineEvent | None, second_event: TimelineEvent | None) -> str:
    if first_event is None or second_event is None:
        return ""
    delta_ms = (second_event.absolute_dt - first_event.absolute_dt).total_seconds() * 1000.0
    return f"{delta_ms:.3f}"


def load_verification(path: Path) -> tuple[dict[int, str], dict[tuple[int, str], tuple[str, str]], dict[int, Counter[str]]]:
    sample_payloads: dict[int, str] = {}
    payload_status: dict[tuple[int, str], tuple[str, str]] = {}
    weighted_status_by_subpage: dict[int, Counter[str]] = defaultdict(Counter)

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            page = int(row["page"], 16)
            subpage = int(row["subpage"], 16)
            status = row["status"].strip()
            note = row["note"].strip()
            count = int(row["count"])

            if page != TARGET_PAGE or subpage not in TARGET_SUBPAGES:
                continue

            weighted_status_by_subpage[subpage][status] += count

            expected_hex = row["expected_response_hex"].strip().lower()
            if expected_hex and subpage not in sample_payloads:
                expected = bytes.fromhex(expected_hex)
                if len(expected) >= 7:
                    sample_payloads[subpage] = expected[6:-1].hex()

            actual_hex = row["actual_response_hex"].strip().lower()
            if not actual_hex:
                continue
            actual = bytes.fromhex(actual_hex)
            if len(actual) < 7 or actual[0] not in VALID_RX_TYPES or actual[2] != 0x04 or actual[4] != TARGET_PAGE or actual[5] != subpage:
                continue
            payload_status[(subpage, actual[6:-1].hex())] = (status, note)

    return sample_payloads, payload_status, weighted_status_by_subpage


def load_timeline_events(path: Path, activity_frames: set[int]) -> list[TimelineEvent]:
    events: list[TimelineEvent] = []

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            payload_hex = row["payload_hex"].strip().lower()
            if not payload_hex:
                continue

            try:
                packet = bytes.fromhex(payload_hex)
            except ValueError:
                continue

            if len(packet) < 7:
                continue

            role = ""
            if packet[0] == 0xA0 and packet[2] == 0x03 and packet[4] == TARGET_PAGE and packet[5] in TARGET_SUBPAGES:
                role = "write"
            elif packet[0] in VALID_RX_TYPES and packet[2] == 0x04 and packet[4] == TARGET_PAGE and packet[5] in TARGET_SUBPAGES:
                role = "read"
            else:
                continue

            frame_number = int(row["frame_number"])
            events.append(
                TimelineEvent(
                    frame_number=frame_number,
                    absolute_dt=parse_dt(row["absolute_time"]),
                    relative_ms=float(row["relative_ms"]),
                    role=role,
                    subpage=packet[5],
                    payload=packet[6:-1],
                    payload_hex=packet[6:-1].hex(),
                    payload_preview=row["payload_preview"].strip(),
                    full_packet_hex=payload_hex,
                    in_activity_window=frame_number in activity_frames,
                )
            )

    events.sort(key=lambda item: item.frame_number)
    return events


def choose_payload_label(
    subpage: int,
    payload_hex: str,
    preview_counts: dict[tuple[int, str], Counter[str]],
    sample_payloads: dict[int, str],
) -> str:
    if payload_hex == sample_payloads.get(subpage):
        return "sample_em2"

    previews = preview_counts.get((subpage, payload_hex))
    if previews:
        best_preview, _ = previews.most_common(1)[0]
        if best_preview:
            return best_preview

    decoded = payload_ascii_preview(bytes.fromhex(payload_hex))
    if decoded:
        return decoded

    return f"hex:{payload_hex[:16]}..."


def classify_evidence(
    sample_em2: bool,
    read_events: list[TimelineEvent],
    direct_pair_write: TimelineEvent | None,
    later_write: TimelineEvent | None,
    direct_pair_read: TimelineEvent | None,
    verification_status: str,
) -> str:
    if not read_events:
        return "write_only_variant"
    if verification_status == "exact_frame" and sample_em2 and direct_pair_read is not None:
        return "sample_state_reasserted"
    if verification_status == "exact_frame" and sample_em2:
        return "sample_state_read"
    if verification_status == "observed_write_variant" and direct_pair_read is not None:
        return "direct_prior_write"
    if verification_status == "observed_write_variant" and later_write is not None:
        return "later_write_corroborated"
    if direct_pair_read is not None:
        return "direct_prior_write_unclassified"
    if later_write is not None:
        return "later_write_corroborated"
    return "read_only_runtime_variant"


def markdown_escape(value: str) -> str:
    return value.replace("`", "'").replace("|", "\\|")


def build_variant_rows(
    events: list[TimelineEvent],
    actions: list[Action],
    sample_payloads: dict[int, str],
    payload_status: dict[tuple[int, str], tuple[str, str]],
) -> list[VariantRow]:
    read_events_by_key: dict[tuple[int, str], list[TimelineEvent]] = defaultdict(list)
    write_events_by_key: dict[tuple[int, str], list[TimelineEvent]] = defaultdict(list)
    preview_counts: dict[tuple[int, str], Counter[str]] = defaultdict(Counter)

    for event in events:
        key = (event.subpage, event.payload_hex)
        if event.role == "read":
            read_events_by_key[key].append(event)
            if event.payload_preview:
                preview_counts[key][event.payload_preview] += 1
        else:
            write_events_by_key[key].append(event)

    rows: list[VariantRow] = []
    keys = sorted(set(read_events_by_key) | set(write_events_by_key))
    for subpage, payload_hex in keys:
        reads = read_events_by_key.get((subpage, payload_hex), [])
        writes = write_events_by_key.get((subpage, payload_hex), [])
        first_read = reads[0] if reads else None
        last_read = reads[-1] if reads else None
        first_write = writes[0] if writes else None
        last_write = writes[-1] if writes else None

        prior_writes: list[TimelineEvent] = []
        later_writes: list[TimelineEvent] = []
        if first_read is not None:
            prior_writes = [event for event in writes if event.frame_number < first_read.frame_number]
            later_writes = [event for event in writes if event.frame_number >= first_read.frame_number]

        first_later_write = later_writes[0] if later_writes else None

        direct_pair_write = None
        direct_pair_read = None
        for read_event in reads:
            matching_prior_writes = [event for event in writes if event.frame_number < read_event.frame_number]
            if matching_prior_writes:
                direct_pair_write = matching_prior_writes[-1]
                direct_pair_read = read_event
                break

        verification_status, verification_note = payload_status.get((subpage, payload_hex), ("", ""))
        sample_em2 = payload_hex == sample_payloads.get(subpage)
        payload_label = choose_payload_label(subpage, payload_hex, preview_counts, sample_payloads)
        evidence_class = classify_evidence(
            sample_em2,
            reads,
            direct_pair_write,
            first_later_write,
            direct_pair_read,
            verification_status,
        )

        rows.append(
            VariantRow(
                subpage=subpage,
                payload_label=payload_label,
                payload_hex=payload_hex,
                sample_em2=sample_em2,
                read_count=len(reads),
                read_activity_count=sum(1 for event in reads if event.in_activity_window),
                first_read_frame=first_read.frame_number if first_read else None,
                first_read_time=event_time_text(first_read),
                first_read_context=action_context(first_read.absolute_dt, actions) if first_read else "",
                last_read_frame=last_read.frame_number if last_read else None,
                write_count=len(writes),
                write_activity_count=sum(1 for event in writes if event.in_activity_window),
                first_write_frame=first_write.frame_number if first_write else None,
                first_write_time=event_time_text(first_write),
                first_write_context=action_context(first_write.absolute_dt, actions) if first_write else "",
                last_write_frame=last_write.frame_number if last_write else None,
                direct_pair_write_frame=direct_pair_write.frame_number if direct_pair_write else None,
                direct_pair_write_time=event_time_text(direct_pair_write),
                direct_pair_write_context=action_context(direct_pair_write.absolute_dt, actions) if direct_pair_write else "",
                direct_pair_read_frame=direct_pair_read.frame_number if direct_pair_read else None,
                direct_pair_read_time=event_time_text(direct_pair_read),
                first_later_write_frame=first_later_write.frame_number if first_later_write else None,
                first_later_write_time=event_time_text(first_later_write),
                first_later_write_context=action_context(first_later_write.absolute_dt, actions) if first_later_write else "",
                direct_pair_delta_ms=delta_ms_text(direct_pair_write, direct_pair_read),
                verification_status=verification_status,
                verification_note=verification_note,
                evidence_class=evidence_class,
            )
        )

    rows.sort(key=lambda item: (item.subpage, item.first_read_frame or 10**9, item.first_write_frame or 10**9, item.payload_label))
    return rows


def write_csv(rows: list[VariantRow], output_path: Path) -> None:
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "subpage",
                "payload_label",
                "payload_hex",
                "sample_em2",
                "read_count",
                "read_activity_count",
                "first_read_frame",
                "first_read_time",
                "first_read_context",
                "last_read_frame",
                "write_count",
                "write_activity_count",
                "first_write_frame",
                "first_write_time",
                "first_write_context",
                "last_write_frame",
                "direct_pair_write_frame",
                "direct_pair_write_time",
                "direct_pair_write_context",
                "direct_pair_read_frame",
                "direct_pair_read_time",
                "first_later_write_frame",
                "first_later_write_time",
                "first_later_write_context",
                "direct_pair_delta_ms",
                "verification_status",
                "verification_note",
                "evidence_class",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    f"0x{row.subpage:02X}",
                    row.payload_label,
                    row.payload_hex,
                    "yes" if row.sample_em2 else "no",
                    row.read_count,
                    row.read_activity_count,
                    row.first_read_frame or "",
                    row.first_read_time,
                    row.first_read_context,
                    row.last_read_frame or "",
                    row.write_count,
                    row.write_activity_count,
                    row.first_write_frame or "",
                    row.first_write_time,
                    row.first_write_context,
                    row.last_write_frame or "",
                    row.direct_pair_write_frame or "",
                    row.direct_pair_write_time,
                    row.direct_pair_write_context,
                    row.direct_pair_read_frame or "",
                    row.direct_pair_read_time,
                    row.first_later_write_frame or "",
                    row.first_later_write_time,
                    row.first_later_write_context,
                    row.direct_pair_delta_ms,
                    row.verification_status,
                    row.verification_note,
                    row.evidence_class,
                ]
            )


def write_markdown(
    rows: list[VariantRow],
    output_path: Path,
    timeline_path: Path,
    activity_path: Path,
    actions_path: Path,
    verification_path: Path,
    weighted_status_by_subpage: dict[int, Counter[str]],
) -> None:
    lines = [
        "# 1E/03..05 Timeline Correlation",
        "",
        f"- Timeline source: `{timeline_path.as_posix()}`",
        f"- Useful activity window: `{activity_path.as_posix()}`",
        f"- User action timeline: `{actions_path.as_posix()}`",
        f"- Verifier source: `{verification_path.as_posix()}`",
        "",
        "## Summary",
        "",
        "| Subpage | Read variants | Write variants | Exact sample weight | Write-backed weight | Aggregated-artifact weight | Remaining payload-mismatch weight |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]

    for subpage in TARGET_SUBPAGES:
        sub_rows = [row for row in rows if row.subpage == subpage]
        weights = weighted_status_by_subpage.get(subpage, Counter())
        lines.append(
            f"| `0x{subpage:02X}` | {sum(1 for row in sub_rows if row.read_count)} | {sum(1 for row in sub_rows if row.write_count)} | {weights['exact_frame']} | {weights['observed_write_variant']} | {weights['aggregated_capture_blob']} | {weights['payload_mismatch']} |"
        )

    lines.extend(
        [
            "",
            "## Key Windows",
            "",
        ]
    )

    highlighted = [
        row
        for row in rows
        if row.evidence_class in {"sample_state_reasserted", "direct_prior_write", "later_write_corroborated"}
    ]
    highlighted.sort(key=lambda item: (item.direct_pair_write_frame or item.first_later_write_frame or 10**9, item.subpage, item.payload_label))
    for row in highlighted:
        if row.evidence_class == "sample_state_reasserted":
            evidence_text = "sample state reasserted"
        elif row.evidence_class == "direct_prior_write":
            evidence_text = "direct write-before-read"
        else:
            evidence_text = "later write corroboration"

        write_frame = row.direct_pair_write_frame or row.first_later_write_frame or row.first_write_frame
        write_time = row.direct_pair_write_time or row.first_later_write_time or row.first_write_time
        write_context = row.direct_pair_write_context or row.first_later_write_context or row.first_write_context
        read_frame = row.direct_pair_read_frame or row.first_read_frame
        read_time = row.direct_pair_read_time or row.first_read_time
        delta = row.direct_pair_delta_ms or ""
        lines.append(
            f"- `1E/{row.subpage:02X}` `{markdown_escape(row.payload_label)}`: write frame `{write_frame}` at `{write_time}` -> read frame `{read_frame}` at `{read_time}` ({evidence_text}, delta `{delta}` ms). Context: {markdown_escape(write_context)}."
        )

    if not highlighted:
        lines.append("- No write/read correlations were detected.")

    lines.extend(["", "## Variant Tables", ""])
    for subpage in TARGET_SUBPAGES:
        lines.extend(
            [
                f"### 1E/{subpage:02X}",
                "",
                "| Payload | Reads | Reads in useful window | Writes | Writes in useful window | First read frame | Direct-pair write | First later write | Evidence | Verifier status |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---|---|",
            ]
        )
        for row in [item for item in rows if item.subpage == subpage]:
            lines.append(
                f"| `{markdown_escape(row.payload_label)}` | {row.read_count} | {row.read_activity_count} | {row.write_count} | {row.write_activity_count} | {row.first_read_frame or ''} | {row.direct_pair_write_frame or ''} | {row.first_later_write_frame or ''} | `{row.evidence_class}` | `{row.verification_status or '-'}` |"
            )
        lines.append("")

    artifact_weight = weighted_status_by_subpage.get(0x04, Counter())["aggregated_capture_blob"]
    if artifact_weight:
        lines.extend(
            [
                "## Notes",
                "",
                f"- `1E/04` still has `{artifact_weight}` weighted verifier rows classified as `aggregated_capture_blob`; they are not valid RX frames on the timeline and are therefore excluded from the variant tables above.",
                "",
            ]
        )

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    timeline_path = Path(args.timeline)
    activity_path = Path(args.activity_window)
    actions_path = Path(args.actions)
    verification_path = Path(args.verification)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    actions = load_actions(actions_path)
    activity_frames = load_activity_frames(activity_path)
    sample_payloads, payload_status, weighted_status_by_subpage = load_verification(verification_path)
    events = load_timeline_events(timeline_path, activity_frames)
    rows = build_variant_rows(events, actions, sample_payloads, payload_status)

    csv_output = output_dir / "1e03_05_timeline_correlation.csv"
    markdown_output = output_dir / "1e03_05_timeline_correlation.md"
    write_csv(rows, csv_output)
    write_markdown(rows, markdown_output, timeline_path, activity_path, actions_path, verification_path, weighted_status_by_subpage)

    print(f"Wrote {csv_output.as_posix()}")
    print(f"Wrote {markdown_output.as_posix()}")


if __name__ == "__main__":
    main()