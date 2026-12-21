from __future__ import annotations

import argparse
import csv
import re
import shutil
import subprocess
from collections import Counter, deque
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from statistics import mean


COMMON_TSHARK_PATHS = (
    Path(r"C:\Program Files\Wireshark\tshark.exe"),
    Path(r"C:\Program Files (x86)\Wireshark\tshark.exe"),
)


@dataclass(frozen=True)
class Packet:
    frame_number: int
    time_epoch: float
    src: str
    dst: str
    endpoint: str
    transfer_type: str
    setup_brequest: str
    setup_wvalue: str
    setup_windex: str
    setup_wlength: str
    data_len: int
    payload_hex: str

    @property
    def transfer_name(self) -> str:
        return {
            "0x02": "control",
            "0x03": "bulk",
        }.get(self.transfer_type, self.transfer_type or "unknown")

    @property
    def is_host_to_device(self) -> bool:
        return self.src == "host"

    @property
    def is_device_to_host(self) -> bool:
        return self.dst == "host" and self.src != "host"

    @property
    def payload_bytes(self) -> bytes:
        if not self.payload_hex:
            return b""
        if len(self.payload_hex) % 2:
            return b""
        try:
            return bytes.fromhex(self.payload_hex)
        except ValueError:
            return b""

    @property
    def payload_preview(self) -> str:
        return payload_preview(self.payload_bytes)


@dataclass(frozen=True)
class Exchange:
    exchange_id: int
    kind: str
    request: Packet | None
    response: Packet | None

    @property
    def delta_ms(self) -> float | None:
        if self.request is None or self.response is None:
            return None
        return (self.response.time_epoch - self.request.time_epoch) * 1000.0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze EMU USB exchanges from a USBPcap capture.")
    parser.add_argument(
        "input_capture",
        nargs="?",
        default=str(Path("captures_usb") / "Capture_USB_09032026_emu_only.pcapng"),
        help="Path to the EMU-only pcapng capture.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path("notes") / "usb_analysis"),
        help="Directory where the analysis artifacts will be written.",
    )
    parser.add_argument(
        "--tshark",
        default="",
        help="Path to tshark.exe. If omitted, PATH and standard Wireshark install paths are checked.",
    )
    return parser.parse_args()


def find_tshark(explicit_path: str) -> Path:
    if explicit_path:
        candidate = Path(explicit_path)
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"tshark not found at {candidate}")

    in_path = shutil.which("tshark")
    if in_path:
        return Path(in_path)

    for candidate in COMMON_TSHARK_PATHS:
        if candidate.is_file():
            return candidate

    raise FileNotFoundError("tshark.exe was not found in PATH or common Wireshark install paths.")


def export_packets(tshark_path: Path, capture_path: Path) -> list[Packet]:
    fields = [
        "frame.number",
        "frame.time_epoch",
        "usb.src",
        "usb.dst",
        "usb.endpoint_address",
        "usb.transfer_type",
        "usb.setup.bRequest",
        "usb.setup.wValue",
        "usb.setup.wIndex",
        "usb.setup.wLength",
        "usb.data_len",
        "usb.capdata",
    ]
    command = [
        str(tshark_path),
        "-r",
        str(capture_path),
        "-T",
        "fields",
        "-E",
        "header=y",
        "-E",
        "separator=/t",
        "-E",
        "occurrence=f",
    ]
    for field_name in fields:
        command.extend(("-e", field_name))

    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )

    packets: list[Packet] = []
    reader = csv.DictReader(StringIO(completed.stdout), delimiter="\t")
    for row in reader:
        packets.append(
            Packet(
                frame_number=int(row["frame.number"]),
                time_epoch=float(row["frame.time_epoch"]),
                src=row["usb.src"],
                dst=row["usb.dst"],
                endpoint=row["usb.endpoint_address"],
                transfer_type=row["usb.transfer_type"],
                setup_brequest=row["usb.setup.bRequest"],
                setup_wvalue=row["usb.setup.wValue"],
                setup_windex=row["usb.setup.wIndex"],
                setup_wlength=row["usb.setup.wLength"],
                data_len=int(row["usb.data_len"] or "0"),
                payload_hex=(row["usb.capdata"] or "").lower(),
            )
        )
    return packets


def pair_control_exchanges(packets: list[Packet]) -> list[Exchange]:
    exchanges: list[Exchange] = []
    pending: deque[Packet] = deque()
    next_exchange_id = 1
    for packet in packets:
        if packet.transfer_type != "0x02":
            continue
        if packet.is_host_to_device and packet.setup_brequest:
            pending.append(packet)
        elif packet.is_device_to_host and pending:
            request = pending.popleft()
            exchanges.append(
                Exchange(
                    exchange_id=next_exchange_id,
                    kind="control",
                    request=request,
                    response=packet,
                )
            )
            next_exchange_id += 1
    return exchanges


def pair_bulk_exchanges(packets: list[Packet], starting_id: int) -> tuple[list[Exchange], list[Exchange]]:
    paired: list[Exchange] = []
    unsolicited: list[Exchange] = []
    pending_out: deque[Packet] = deque()
    next_exchange_id = starting_id

    for packet in packets:
        if packet.transfer_type != "0x03":
            continue
        if packet.endpoint == "0x01" and packet.is_host_to_device and packet.data_len > 0:
            pending_out.append(packet)
        elif packet.endpoint == "0x81" and packet.is_device_to_host and packet.data_len > 0:
            if pending_out:
                request = pending_out.popleft()
                paired.append(
                    Exchange(
                        exchange_id=next_exchange_id,
                        kind="bulk_pair",
                        request=request,
                        response=packet,
                    )
                )
            else:
                paired_request = None
                unsolicited.append(
                    Exchange(
                        exchange_id=next_exchange_id,
                        kind="bulk_unsolicited",
                        request=paired_request,
                        response=packet,
                    )
                )
            next_exchange_id += 1

    return paired, unsolicited


def format_hex(payload_hex: str) -> str:
    return " ".join(payload_hex[index:index + 2] for index in range(0, len(payload_hex), 2))


def payload_preview(payload: bytes) -> str:
    previews: list[str] = []

    ascii_match = re.search(rb"[\x20-\x7e]{4,}", payload)
    if ascii_match:
        previews.append(ascii_match.group(0).decode("ascii", errors="ignore"))

    utf16_matches = re.findall(rb"(?:[\x20-\x7e]\x00){3,}", payload)
    for match in utf16_matches[:2]:
        try:
            decoded = match.decode("utf-16le").rstrip("\x00")
        except UnicodeDecodeError:
            continue
        if decoded and decoded not in previews:
            previews.append(decoded)

    return " | ".join(previews[:2])


def request_family(payload_hex: str) -> str:
    if len(payload_hex) >= 6:
        return payload_hex[:6]
    if payload_hex:
        return payload_hex
    return "control"


def control_request_label(packet: Packet) -> str:
    request_names = {
        "6": "GET_DESCRIPTOR",
        "9": "SET_CONFIGURATION",
    }
    request_name = request_names.get(packet.setup_brequest, f"bRequest={packet.setup_brequest or '?'}")
    return (
        f"{request_name}"
        f" wValue={packet.setup_wvalue or '-'}"
        f" wIndex={packet.setup_windex or '-'}"
        f" wLength={packet.setup_wlength or '-'}"
    )


def write_packets_csv(output_dir: Path, packets: list[Packet]) -> Path:
    target = output_dir / "emu_usb_packets.csv"
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "frame_number",
                "time_epoch",
                "src",
                "dst",
                "endpoint",
                "transfer_type",
                "setup_brequest",
                "setup_wvalue",
                "setup_windex",
                "setup_wlength",
                "data_len",
                "payload_hex",
                "payload_preview",
            ]
        )
        for packet in packets:
            writer.writerow(
                [
                    packet.frame_number,
                    f"{packet.time_epoch:.6f}",
                    packet.src,
                    packet.dst,
                    packet.endpoint,
                    packet.transfer_name,
                    packet.setup_brequest,
                    packet.setup_wvalue,
                    packet.setup_windex,
                    packet.setup_wlength,
                    packet.data_len,
                    packet.payload_hex,
                    packet.payload_preview,
                ]
            )
    return target


def write_exchanges_csv(output_dir: Path, exchanges: list[Exchange]) -> Path:
    target = output_dir / "emu_usb_exchanges.csv"
    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "exchange_id",
                "kind",
                "request_frame",
                "request_time_epoch",
                "request_endpoint",
                "request_summary",
                "request_data_len",
                "request_payload_hex",
                "request_payload_preview",
                "response_frame",
                "response_time_epoch",
                "response_endpoint",
                "response_data_len",
                "response_payload_hex",
                "response_payload_preview",
                "delta_ms",
            ]
        )
        for exchange in exchanges:
            request = exchange.request
            response = exchange.response
            request_summary = ""
            if request is not None:
                request_summary = control_request_label(request) if exchange.kind == "control" else request_family(request.payload_hex)
            writer.writerow(
                [
                    exchange.exchange_id,
                    exchange.kind,
                    request.frame_number if request else "",
                    f"{request.time_epoch:.6f}" if request else "",
                    request.endpoint if request else "",
                    request_summary,
                    request.data_len if request else "",
                    request.payload_hex if request else "",
                    request.payload_preview if request else "",
                    response.frame_number if response else "",
                    f"{response.time_epoch:.6f}" if response else "",
                    response.endpoint if response else "",
                    response.data_len if response else "",
                    response.payload_hex if response else "",
                    response.payload_preview if response else "",
                    f"{exchange.delta_ms:.3f}" if exchange.delta_ms is not None else "",
                ]
            )
    return target


def write_unique_pairs_csv(output_dir: Path, bulk_pairs: list[Exchange]) -> Path:
    target = output_dir / "emu_usb_unique_pairs.csv"
    counter: Counter[tuple[str, str]] = Counter()
    examples: dict[tuple[str, str], Exchange] = {}
    for exchange in bulk_pairs:
        request = exchange.request
        response = exchange.response
        if request is None or response is None:
            continue
        key = (request.payload_hex, response.payload_hex)
        counter[key] += 1
        examples.setdefault(key, exchange)

    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "count",
                "request_family",
                "request_len",
                "request_payload_hex",
                "request_payload_preview",
                "response_len",
                "response_payload_hex",
                "response_payload_preview",
                "example_request_frame",
                "example_response_frame",
                "example_delta_ms",
            ]
        )
        for (request_payload, response_payload), count in counter.most_common():
            example = examples[(request_payload, response_payload)]
            request = example.request
            response = example.response
            if request is None or response is None:
                continue
            writer.writerow(
                [
                    count,
                    request_family(request.payload_hex),
                    request.data_len,
                    request.payload_hex,
                    request.payload_preview,
                    response.data_len,
                    response.payload_hex,
                    response.payload_preview,
                    request.frame_number,
                    response.frame_number,
                    f"{example.delta_ms:.3f}" if example.delta_ms is not None else "",
                ]
            )
    return target


def build_report(
    capture_path: Path,
    packets: list[Packet],
    control_pairs: list[Exchange],
    bulk_pairs: list[Exchange],
    unsolicited: list[Exchange],
    packet_csv: Path,
    exchange_csv: Path,
    pair_csv: Path,
) -> str:
    non_zero_packets = [packet for packet in packets if packet.data_len > 0]
    host_bulk_out = [packet for packet in packets if packet.endpoint == "0x01" and packet.is_host_to_device and packet.data_len > 0]
    device_bulk_in = [packet for packet in packets if packet.endpoint == "0x81" and packet.is_device_to_host and packet.data_len > 0]
    host_bulk_polls = [packet for packet in packets if packet.endpoint == "0x81" and packet.is_host_to_device and packet.data_len == 0]
    device_bulk_acks = [packet for packet in packets if packet.endpoint == "0x01" and packet.is_device_to_host and packet.data_len == 0]

    request_family_counts = Counter(request_family(packet.payload_hex) for packet in host_bulk_out)
    pair_counts = Counter(
        (exchange.request.payload_hex, exchange.response.payload_hex)
        for exchange in bulk_pairs
        if exchange.request is not None and exchange.response is not None
    )

    top_pairs = pair_counts.most_common(20)
    top_requests = request_family_counts.most_common(12)
    unsolicited_examples = [exchange for exchange in unsolicited[:10] if exchange.response is not None]

    pair_latencies = [exchange.delta_ms for exchange in bulk_pairs if exchange.delta_ms is not None]
    control_latencies = [exchange.delta_ms for exchange in control_pairs if exchange.delta_ms is not None]

    lines: list[str] = []
    lines.append("# EMU USB Exchange Report")
    lines.append("")
    lines.append(f"Capture: {capture_path}")
    lines.append("")
    lines.append("## Scope")
    lines.append("")
    lines.append(f"- Packets analyzed: {len(packets)}")
    lines.append(f"- Non-empty USB payload packets: {len(non_zero_packets)}")
    lines.append(f"- Control request/response pairs: {len(control_pairs)}")
    lines.append(f"- Bulk request/response pairs: {len(bulk_pairs)}")
    lines.append(f"- Unsolicited bulk IN frames: {len(unsolicited)}")
    lines.append(f"- Host bulk OUT payload frames: {len(host_bulk_out)}")
    lines.append(f"- Device bulk IN payload frames: {len(device_bulk_in)}")
    lines.append(f"- Host endpoint 0x81 poll frames with empty payload: {len(host_bulk_polls)}")
    lines.append(f"- Device endpoint 0x01 ACK frames with empty payload: {len(device_bulk_acks)}")
    if control_latencies:
        lines.append(f"- Mean control response latency: {mean(control_latencies):.3f} ms")
    if pair_latencies:
        lines.append(f"- Mean bulk response latency: {mean(pair_latencies):.3f} ms")
    lines.append("")
    lines.append("## Initialization Sequence")
    lines.append("")
    lines.append("The capture starts with standard USB enumeration on endpoint 0, then a short vendor-specific control setup before bulk traffic begins.")
    lines.append("")
    lines.append("| Exchange | Request frame | Request summary | Response frame | Response bytes | Delta ms |")
    lines.append("| --- | ---: | --- | ---: | ---: | ---: |")
    for exchange in control_pairs:
        if exchange.request is None or exchange.response is None:
            continue
        lines.append(
            "| "
            f"{exchange.exchange_id} | "
            f"{exchange.request.frame_number} | "
            f"{control_request_label(exchange.request)} | "
            f"{exchange.response.frame_number} | "
            f"{exchange.response.data_len} | "
            f"{exchange.delta_ms:.3f} |"
        )
    lines.append("")
    lines.append("## Request Families")
    lines.append("")
    lines.append("The host request payloads follow a stable framing convention. The most common families are listed below by the first three bytes.")
    lines.append("")
    lines.append("| Count | Family |")
    lines.append("| ---: | --- |")
    for family, count in top_requests:
        lines.append(f"| {count} | {format_hex(family)} |")
    lines.append("")
    lines.append("## Most Common Request/Response Pairs")
    lines.append("")
    lines.append("| Count | Request | Response | Example frames | Notes |")
    lines.append("| ---: | --- | --- | --- | --- |")
    for request_payload, response_payload in (pair for pair, _ in top_pairs):
        count = pair_counts[(request_payload, response_payload)]
        example = next(
            exchange
            for exchange in bulk_pairs
            if exchange.request is not None
            and exchange.response is not None
            and exchange.request.payload_hex == request_payload
            and exchange.response.payload_hex == response_payload
        )
        request = example.request
        response = example.response
        note_parts = []
        if request is not None and request.payload_preview:
            note_parts.append(f"REQ preview: {request.payload_preview}")
        if response is not None and response.payload_preview:
            note_parts.append(f"RSP preview: {response.payload_preview}")
        lines.append(
            "| "
            f"{count} | "
            f"{format_hex(request_payload)} | "
            f"{format_hex(response_payload)} | "
            f"{request.frame_number}->{response.frame_number} | "
            f"{' ; '.join(note_parts) if note_parts else '-'} |"
        )
    lines.append("")
    lines.append("## Unsolicited Device Frames")
    lines.append("")
    lines.append("These device-to-host bulk IN frames were observed without a pending host bulk OUT request. They look like multi-record status or memory dumps.")
    lines.append("")
    lines.append("| Frame | Bytes | Payload preview |")
    lines.append("| ---: | ---: | --- |")
    for exchange in unsolicited_examples:
        response = exchange.response
        if response is None:
            continue
        preview = response.payload_preview or format_hex(response.payload_hex[:64])
        lines.append(f"| {response.frame_number} | {response.data_len} | {preview} |")
    lines.append("")
    lines.append("## Generated Artifacts")
    lines.append("")
    lines.append(f"- Packet dump CSV: {packet_csv}")
    lines.append(f"- Logical exchange CSV: {exchange_csv}")
    lines.append(f"- Unique bulk pair CSV: {pair_csv}")
    return "\n".join(lines) + "\n"


def main() -> int:
    args = parse_args()
    capture_path = Path(args.input_capture).resolve()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    tshark_path = find_tshark(args.tshark)
    packets = export_packets(tshark_path, capture_path)
    control_pairs = pair_control_exchanges(packets)
    bulk_pairs, unsolicited = pair_bulk_exchanges(packets, starting_id=len(control_pairs) + 1)
    all_exchanges = control_pairs + bulk_pairs + unsolicited

    packet_csv = write_packets_csv(output_dir, packets)
    exchange_csv = write_exchanges_csv(output_dir, all_exchanges)
    pair_csv = write_unique_pairs_csv(output_dir, bulk_pairs)

    report_path = output_dir / "emu_usb_report.md"
    report_path.write_text(
        build_report(
            capture_path=capture_path,
            packets=packets,
            control_pairs=control_pairs,
            bulk_pairs=bulk_pairs,
            unsolicited=unsolicited,
            packet_csv=packet_csv,
            exchange_csv=exchange_csv,
            pair_csv=pair_csv,
        ),
        encoding="utf-8",
    )

    print(f"Wrote report: {report_path}")
    print(f"Wrote packet CSV: {packet_csv}")
    print(f"Wrote exchange CSV: {exchange_csv}")
    print(f"Wrote unique pair CSV: {pair_csv}")
    print(f"Control pairs: {len(control_pairs)}")
    print(f"Bulk pairs: {len(bulk_pairs)}")
    print(f"Unsolicited bulk IN frames: {len(unsolicited)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())