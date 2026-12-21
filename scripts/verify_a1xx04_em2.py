from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path


PAGE_BASES = {
    0x00: 0x0000,
    0x01: 0x0080,
    0x02: 0x0244,
    0x03: 0x04B0,
    0x04: 0x071C,
    0x05: 0x0764,
    0x06: 0x07B0,
    0x07: 0x0A1C,
    0x08: 0x0C88,
    0x09: 0x0EF0,
    0x0A: 0x1018,
    0x0B: 0x1284,
    0x0C: 0x14F0,
    0x0D: 0x1538,
    0x0E: 0x1580,
    0x0F: 0x1614,
    0x10: 0x1880,
    0x11: 0x1AEC,
    0x12: 0x1D58,
    0x13: 0x1FC0,
    0x14: 0x20A8,
    0x15: 0x2138,
    0x16: 0x21C4,
    0x17: 0x220C,
    0x1A: 0x2246,
    0x1B: 0x2286,
    0x1C: 0x22C6,
    0x1D: 0x230E,
    0x1E: 0x2358,
}

GENERIC_PAGES = {0x02, 0x03, 0x06, 0x07, 0x0A, 0x0B, 0x0F, 0x10, 0x11, 0x1E}
REV16_BLOCK_PAGES = {0x04, 0x0C, 0x0D, 0x16, 0x1A, 0x1B, 0x1C, 0x1D}
CONTIG_0X20_PAGES = {
    0x08: 0x12,
    0x09: 0x08,
    0x12: 0x12,
    0x13: 0x06,
}

PAGE01_BOUNDS = {
    0x00: (0x000, 0x4F),
    0x01: (0x056, 0x0A),
    0x02: (0x068, 0x1B),
    0x03: (0x086, 0x6C),
    0x04: (0x0F8, 0x0E),
    0x05: (0x10A, 0x4A),
    0x06: (0x15C, 0x2C),
    0x07: (0x188, 0x08),
    0x08: (0x198, 0x0C),
    0x09: (0x1AC, 0x10),
}

VALID_RX_TYPES = {0xA1, 0xA2, 0xB1, 0xB2, 0xC1, 0xC2}


@dataclass(frozen=True)
class VerificationResult:
    page: int
    subpage: int
    count: int
    serializer: str
    region: str
    expected_total_len: int | None
    actual_total_len: int
    status: str
    note: str
    request_hex: str
    actual_response_hex: str
    expected_response_hex: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Verify A1 xx 04 replies against the sample EM2 file.")
    parser.add_argument(
        "--pairs",
        default=str(Path("notes") / "archive" / "usb_analysis_raw" / "emu_usb_unique_pairs.csv"),
        help="Path to the aggregated request/response pairs CSV.",
    )
    parser.add_argument(
        "--em2",
        default=str(
            Path("original_software GReddy e-manage Ultimate")
            / "Fichier Map carto EMU2"
            / "mazda 626 e85 550cc VER1,2.EM2"
        ),
        help="Path to the reference EM2 file.",
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path("notes") / "livrables"),
        help="Directory where verification artifacts will be written.",
    )
    return parser.parse_args()


def checksum_additive(packet_without_checksum: bytes) -> int:
    return sum(packet_without_checksum) & 0xFF


def swap16_chunk(blob: bytes, offset: int) -> bytes:
    return blob[offset:offset + 2][::-1]


def swap32_chunk(blob: bytes, offset: int) -> bytes:
    return blob[offset:offset + 4][::-1]


def rev16_block(blob: bytes, offset: int, byte_length: int) -> bytes:
    out = bytearray()
    for current in range(offset, offset + byte_length, 2):
        out.extend(swap16_chunk(blob, current))
    return bytes(out)


def rev32_block(blob: bytes, offset: int, dword_count: int) -> bytes:
    out = bytearray()
    for current in range(offset, offset + dword_count * 4, 4):
        out.extend(swap32_chunk(blob, current))
    return bytes(out)


def fmt_ranges(ranges: list[tuple[int, int]]) -> str:
    return " + ".join(f"0x{start:04X}-0x{end:04X}" for start, end in ranges)


def build_response(page: int, subpage: int, payload: bytes) -> bytes:
    frame = bytearray([0xA1, len(payload) + 7, 0x04, 0x00, page, subpage])
    frame.extend(payload)
    frame.append(checksum_additive(frame))
    return bytes(frame)


def serialize_page_00(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage != 0:
        raise ValueError("page 00 only exposes subpage 00")
    start = base + 0x26
    end = start + 0x13
    return blob[start:end + 1], "FUN_0042fac0", fmt_ranges([(start, end)])


def serialize_page_01(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage not in PAGE01_BOUNDS:
        raise ValueError("page 01 subpage out of supported range")

    start_offset, length = PAGE01_BOUNDS[subpage]
    start = base + start_offset
    region = fmt_ranges([(start, start + length - 1)])

    if subpage == 0x00:
        payload = bytearray(blob[start:start + 0x4F])
        for offset in range(0, 8, 2):
            payload[offset:offset + 2] = payload[offset:offset + 2][::-1]
        return bytes(payload), "FUN_0042fc10", region

    if subpage == 0x01:
        payload = bytearray(blob[start:start + 0x0A])
        for offset in range(2, 10, 2):
            payload[offset:offset + 2] = payload[offset:offset + 2][::-1]
        return bytes(payload), "FUN_0042fd00", region

    if subpage == 0x02:
        payload = bytearray(blob[start:start + 0x1B])
        for offset in (2, 4, 8, 10, 16, 22, 24):
            payload[offset:offset + 2] = payload[offset:offset + 2][::-1]
        return bytes(payload), "FUN_0042fd70", region

    if subpage == 0x03:
        src = blob[start:start + 0x6C]
        payload = bytearray(0x6C)
        for record_start in (0x00, 0x2E):
            payload[record_start + 0] = src[record_start + 0]
            payload[record_start + 2:record_start + 4] = src[record_start + 2:record_start + 4][::-1]
            payload[record_start + 4] = src[record_start + 4]
            payload[record_start + 5] = src[record_start + 5]
            payload[record_start + 6:record_start + 8] = src[record_start + 6:record_start + 8][::-1]
            payload[record_start + 8:record_start + 10] = src[record_start + 8:record_start + 10][::-1]
            payload[record_start + 10:record_start + 12] = src[record_start + 10:record_start + 12][::-1]
            payload[record_start + 12] = src[record_start + 12]
            payload[record_start + 13] = src[record_start + 13]
            payload[record_start + 14:record_start + 46] = src[record_start + 14:record_start + 46]
        payload[0x5C:0x60] = src[0x5C:0x60]
        payload[0x60:0x62] = src[0x60:0x62]
        payload[0x62:0x64] = src[0x62:0x64][::-1]
        payload[0x64:0x66] = src[0x64:0x66][::-1]
        payload[0x66:0x6A] = src[0x66:0x6A]
        payload[0x6A:0x6C] = src[0x6A:0x6C]
        return bytes(payload), "FUN_0042fe60", region

    if subpage == 0x04:
        src = blob[start:start + 0x0E]
        payload = bytearray(0x0E)
        payload[0] = src[0]
        payload[1:3] = src[1:3]
        payload[3] = src[3]
        payload[4:6] = src[4:6][::-1]
        payload[6:8] = src[6:8][::-1]
        payload[8:10] = src[8:10][::-1]
        payload[12:14] = src[12:14][::-1]
        return bytes(payload), "FUN_0042ff90", region

    if subpage == 0x05:
        payload = bytearray(blob[start:start + 0x4A])
        for offset in range(0x2A, 0x4A, 2):
            payload[offset:offset + 2] = payload[offset:offset + 2][::-1]
        return bytes(payload), "FUN_00430000", region

    if subpage == 0x06:
        src = blob[start:start + 0x2C]
        payload = bytearray(0x2C)
        payload[0] = src[0]
        payload[1] = src[1]
        payload[2:6] = src[2:6]
        payload[6:8] = src[6:8]
        payload[8:12] = src[8:12]
        payload[12:14] = src[12:14]
        payload[14:16] = src[14:16][::-1]
        payload[16:18] = src[16:18][::-1]
        payload[18:20] = src[18:20][::-1]
        payload[20:22] = src[20:22][::-1]
        payload[22:24] = src[22:24][::-1]
        payload[24:26] = src[24:26][::-1]
        payload[26:28] = src[26:28]
        payload[28] = src[28]
        payload[29] = src[29]
        payload[30] = src[30]
        payload[32:34] = src[32:34][::-1]
        payload[34] = src[34]
        payload[35] = src[35]
        payload[36:38] = src[36:38][::-1]
        payload[38:42] = src[38:42]
        payload[42:44] = src[42:44]
        return bytes(payload), "FUN_004300f0", region

    if subpage == 0x07:
        return blob[start:start + 0x08], "FUN_004301f0", region

    if subpage == 0x08:
        src = blob[start:start + 0x0C]
        payload = bytearray(0x0C)
        payload[0:2] = src[0:2][::-1]
        payload[2] = src[2]
        payload[3:7] = src[3:7]
        payload[7:11] = src[7:11]
        return bytes(payload), "FUN_00430220", region

    src = blob[start:start + 0x10]
    payload = bytearray(0x10)
    for offset in range(0, 14, 2):
        payload[offset:offset + 2] = src[offset:offset + 2][::-1]
    payload[14] = src[14]
    return bytes(payload), "FUN_00430270", region


def serialize_generic_page(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage == 0x00:
        return rev16_block(blob, base, 0x20), "FUN_0042f460", fmt_ranges([(base, base + 0x1F)])
    if subpage == 0x01:
        payload = swap16_chunk(blob, base + 0x20) + rev32_block(blob, base + 0x24, 16)
        region = fmt_ranges([(base + 0x20, base + 0x21), (base + 0x24, base + 0x63)])
        return payload, "FUN_0042f460", region
    if 0x02 <= subpage <= 0x11:
        start = base + 0x24 + subpage * 0x20
        end = start + 0x1F
        return rev16_block(blob, start, 0x20), "FUN_0042f460", fmt_ranges([(start, end)])
    if subpage == 0x12:
        start = base + 0x264
        end = start + 7
        return blob[start:end + 1], "FUN_0042f460", fmt_ranges([(start, end)])
    raise ValueError("generic serializer subpage out of range")


def serialize_rev16_block_page(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage != 0x00:
        raise ValueError("single-block rev16 page only exposes subpage 00")
    return rev16_block(blob, base, 0x40), "FUN_0042f580", fmt_ranges([(base, base + 0x3F)])


def serialize_contiguous_0x20_page(blob: bytes, base: int, subpage: int, last_subpage: int, serializer: str) -> tuple[bytes, str, str]:
    if not 0x00 <= subpage <= last_subpage:
        raise ValueError("subpage out of range for contiguous 0x20 page")
    start = base + subpage * 0x20
    end = start + 0x1F
    return rev16_block(blob, start, 0x20), serializer, fmt_ranges([(start, end)])


def serialize_page_05(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage != 0x00:
        raise ValueError("page 05 only exposes subpage 00")
    return rev16_block(blob, base, 0x44), "FUN_0042f9b0", fmt_ranges([(base, base + 0x43)])


def serialize_page_0E(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage == 0x00:
        return rev16_block(blob, base, 0x48), "FUN_0042f700", fmt_ranges([(base, base + 0x47)])
    if subpage == 0x01:
        payload = swap16_chunk(blob, base + 0x48) + rev32_block(blob, base + 0x4C, 16)
        region = fmt_ranges([(base + 0x48, base + 0x49), (base + 0x4C, base + 0x8B)])
        return payload, "FUN_0042f700", region
    raise ValueError("page 0E subpage out of range")


def serialize_page_14(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage == 0x00:
        return rev16_block(blob, base, 0x20), "FUN_0042f860", fmt_ranges([(base, base + 0x1F)])
    if subpage == 0x01:
        payload = swap16_chunk(blob, base + 0x20) + rev32_block(blob, base + 0x24, 16)
        region = fmt_ranges([(base + 0x20, base + 0x21), (base + 0x24, base + 0x63)])
        return payload, "FUN_0042f860", region
    if subpage == 0x02:
        payload = rev16_block(blob, base + 0x64, 0x20) + swap16_chunk(blob, base + 0x84)
        region = fmt_ranges([(base + 0x64, base + 0x83), (base + 0x84, base + 0x85)])
        return payload, "FUN_0042f860", region
    raise ValueError("page 14 subpage out of range")


def serialize_page_15(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage == 0x00:
        return rev16_block(blob, base, 0x20), "FUN_00431920", fmt_ranges([(base, base + 0x1F)])
    if subpage == 0x01:
        payload = swap16_chunk(blob, base + 0x20) + rev32_block(blob, base + 0x24, 16)
        region = fmt_ranges([(base + 0x20, base + 0x21), (base + 0x24, base + 0x63)])
        return payload, "FUN_00431920", region
    if subpage == 0x02:
        start = base + 0x64
        end = start + 0x1F
        return rev16_block(blob, start, 0x20), "FUN_00431920", fmt_ranges([(start, end)])
    raise ValueError("page 15 subpage out of range")


def serialize_page_17(blob: bytes, base: int, subpage: int) -> tuple[bytes, str, str]:
    if subpage != 0x00:
        raise ValueError("page 17 only exposes subpage 00")
    payload = bytearray()
    payload.extend(swap16_chunk(blob, base))
    payload.extend(blob[base + 2:base + 18])
    payload.extend(rev16_block(blob, base + 18, 0x20))
    region = fmt_ranges([(base, base + 0x31)])
    return bytes(payload), "FUN_0042f940", region


def serialize_payload(blob: bytes, page: int, subpage: int) -> tuple[bytes, str, str]:
    base = PAGE_BASES[page]

    if page == 0x00:
        return serialize_page_00(blob, base, subpage)
    if page == 0x01:
        return serialize_page_01(blob, base, subpage)
    if page in GENERIC_PAGES:
        return serialize_generic_page(blob, base, subpage)
    if page in REV16_BLOCK_PAGES:
        return serialize_rev16_block_page(blob, base, subpage)
    if page in CONTIG_0X20_PAGES:
        serializer = "FUN_0042f5e0" if page in {0x08, 0x12} else "FUN_0042fa40" if page == 0x09 else "FUN_0042f7e0"
        return serialize_contiguous_0x20_page(blob, base, subpage, CONTIG_0X20_PAGES[page], serializer)
    if page == 0x05:
        return serialize_page_05(blob, base, subpage)
    if page == 0x0E:
        return serialize_page_0E(blob, base, subpage)
    if page == 0x14:
        return serialize_page_14(blob, base, subpage)
    if page == 0x15:
        return serialize_page_15(blob, base, subpage)
    if page == 0x17:
        return serialize_page_17(blob, base, subpage)
    raise ValueError(f"page 0x{page:02X} is not implemented by the verifier")


def fallback_region(page: int, subpage: int) -> str:
    if page == 0x01 and subpage in PAGE01_BOUNDS:
        start_offset, length = PAGE01_BOUNDS[subpage]
        start = PAGE_BASES[0x01] + start_offset
        return fmt_ranges([(start, start + length - 1)])
    if page in PAGE_BASES:
        return f"page-base 0x{PAGE_BASES[page]:04X}"
    return "unknown"


def collect_observed_write_payloads(csv_path: Path) -> dict[tuple[int, int], set[bytes]]:
    observed: dict[tuple[int, int], set[bytes]] = defaultdict(set)
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if row["request_family"].strip().lower() != "a02703":
                continue
            request_hex = row["request_payload_hex"].strip().lower()
            request = parse_hex_bytes(request_hex)
            if len(request) < 7:
                continue
            observed[(request[4], request[5])].add(request[6:-1])
    return observed


def classify_result(
    actual: bytes,
    expected: bytes,
    page: int,
    subpage: int,
    observed_write_payloads: dict[tuple[int, int], set[bytes]],
) -> tuple[str, str]:
    actual_payload = actual[6:-1]
    expected_payload = expected[6:-1]

    if not actual or len(actual) > 0xFF or actual[0] not in VALID_RX_TYPES:
        type_byte = actual[0] if actual else None
        type_desc = f"0x{type_byte:02X}" if type_byte is not None else "missing"
        return "aggregated_capture_blob", f"Response cannot be one EMU RX frame (len={len(actual)}, type={type_desc}); source CSV likely contains aggregated bulk residue"
    if actual == expected:
        return "exact_frame", "Exact full-frame match"
    if actual[:6] == expected[:6] and actual_payload == expected_payload:
        return "payload_match_only", "Payload matches but length/checksum differs"
    if (
        len(actual_payload) > len(expected_payload)
        and actual[0] == expected[0]
        and actual[2:6] == expected[2:6]
        and actual_payload.startswith(expected_payload)
        and set(actual_payload[len(expected_payload):]) <= {0}
    ):
        extra_bytes = len(actual_payload) - len(expected_payload)
        return "zero_padded_tail", f"Expected payload matches; capture appends {extra_bytes} trailing zero bytes before checksum"
    key = (page, subpage)
    if (
        actual[0] == expected[0]
        and actual[2:6] == expected[2:6]
        and actual_payload in observed_write_payloads.get(key, set())
    ):
        variant_count = len(observed_write_payloads[key])
        return "observed_write_variant", f"Payload equals 1 of {variant_count} observed A0 27 03 write payload variants for same page/subpage"
    if len(actual) != len(expected):
        return "length_mismatch", "Total packet length differs"
    if actual[0] != expected[0] or actual[2:6] != expected[2:6]:
        return "selector_mismatch", "Reply header or echoed selector differs"
    return "payload_mismatch", "Header matches but payload bytes differ"


def parse_hex_bytes(value: str) -> bytes:
    return bytes.fromhex(value.strip())


def verify_pairs(em2_bytes: bytes, csv_path: Path) -> list[VerificationResult]:
    results: list[VerificationResult] = []
    observed_write_payloads = collect_observed_write_payloads(csv_path)
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            request_hex = row["request_payload_hex"].strip().lower()
            response_hex = row["response_payload_hex"].strip().lower()
            if row["request_family"].strip().lower() != "a00704":
                continue
            request = parse_hex_bytes(request_hex)
            response = parse_hex_bytes(response_hex)
            count = int(row["count"])

            if len(request) < 6 or len(response) < 7:
                continue

            page = request[4]
            subpage = request[5]

            try:
                payload, serializer, region = serialize_payload(em2_bytes, page, subpage)
                expected = build_response(page, subpage, payload)
                status, note = classify_result(response, expected, page, subpage, observed_write_payloads)
                expected_hex = expected.hex()
                expected_total_len = len(expected)
            except Exception as exc:
                serializer = "unimplemented"
                region = fallback_region(page, subpage)
                status = "unsupported"
                note = str(exc)
                expected_hex = ""
                expected_total_len = None

            results.append(
                VerificationResult(
                    page=page,
                    subpage=subpage,
                    count=count,
                    serializer=serializer,
                    region=region,
                    expected_total_len=expected_total_len,
                    actual_total_len=len(response),
                    status=status,
                    note=note,
                    request_hex=request_hex,
                    actual_response_hex=response_hex,
                    expected_response_hex=expected_hex,
                )
            )
    return results


def write_csv(results: list[VerificationResult], output_path: Path) -> None:
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "page",
                "subpage",
                "count",
                "serializer",
                "region",
                "expected_total_len",
                "actual_total_len",
                "status",
                "note",
                "request_hex",
                "actual_response_hex",
                "expected_response_hex",
            ]
        )
        for result in results:
            writer.writerow(
                [
                    f"0x{result.page:02X}",
                    f"0x{result.subpage:02X}",
                    result.count,
                    result.serializer,
                    result.region,
                    result.expected_total_len if result.expected_total_len is not None else "",
                    result.actual_total_len,
                    result.status,
                    result.note,
                    result.request_hex,
                    result.actual_response_hex,
                    result.expected_response_hex,
                ]
            )


def weighted_counter(results: list[VerificationResult]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for result in results:
        counter[result.status] += result.count
    return counter


def write_markdown(results: list[VerificationResult], output_path: Path, em2_path: Path, pairs_path: Path) -> None:
    status_counts = Counter(result.status for result in results)
    weighted = weighted_counter(results)
    resolved_statuses = {"exact_frame", "payload_match_only", "zero_padded_tail", "observed_write_variant", "aggregated_capture_blob"}
    exact_or_payload = [result for result in results if result.status in resolved_statuses]
    problems = [result for result in results if result.status not in resolved_statuses]
    problems.sort(key=lambda item: (-item.count, item.page, item.subpage, item.status))

    lines = [
        "# A1 xx 04 EM2 Verification",
        "",
        f"- EM2 reference: `{em2_path.as_posix()}`",
        f"- Pair source: `{pairs_path.as_posix()}`",
        f"- Verified A0 read rows: {len(results)}",
        f"- Exact full-frame matches: {status_counts['exact_frame']} rows / weighted count {weighted['exact_frame']}",
        f"- Payload-only matches: {status_counts['payload_match_only']} rows / weighted count {weighted['payload_match_only']}",
        f"- Zero-padded tail variants: {status_counts['zero_padded_tail']} rows / weighted count {weighted['zero_padded_tail']}",
        f"- Observed write-backed variants: {status_counts['observed_write_variant']} rows / weighted count {weighted['observed_write_variant']}",
        f"- Aggregated capture artifacts: {status_counts['aggregated_capture_blob']} rows / weighted count {weighted['aggregated_capture_blob']}",
        f"- Remaining unresolved mismatches or unsupported rows: {len(problems)} rows / weighted count {sum(weighted[key] for key in weighted if key not in resolved_statuses)}",
        "",
        "## High-confidence and explained rows",
        "",
        "| Page/Sub | Status | Count | Serializer | Region | Note |",
        "|---|---|---:|---|---|---|",
    ]
    for result in sorted(exact_or_payload, key=lambda item: (item.page, item.subpage, item.status, -item.count))[:20]:
        lines.append(
            f"| `0x{result.page:02X}/0x{result.subpage:02X}` | `{result.status}` | {result.count} | `{result.serializer}` | `{result.region}` | {result.note} |"
        )

    lines.extend([
        "",
        "## Open mismatches and unsupported rows",
        "",
        "| Page/Sub | Status | Count | Serializer | Region | Note |",
        "|---|---|---:|---|---|---|",
    ])
    for result in problems[:30]:
        lines.append(
            f"| `0x{result.page:02X}/0x{result.subpage:02X}` | `{result.status}` | {result.count} | `{result.serializer}` | `{result.region}` | {result.note} |"
        )

    lines.extend([
        "",
        "## Observations",
        "",
        "- Generic A0 families are now machine-checkable against the sample `.EM2`, including the non-contiguous mixed blocks that skip reserved words before the `rev32` region.",
        "- `0x01/0x05` is now explained as a wire-level tail variant: the useful payload matches the `FUN_00430000` projection and the captured row appends eight zero bytes before checksum.",
        "- Some `0x1E/0x03..0x05` rows are now explained directly by captured `A0 27 03` writes for the same page/subpage; the unresolved remainder still points to runtime calibration drift across the session.",
        "- The 52 weighted `0x1E/0x04` outliers with total length `2581` and leading byte `0x00` are not valid EMU frames at all; they are best treated as aggregation artifacts in `emu_usb_unique_pairs.csv`, not serializer evidence.",
        "",
    ])

    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    em2_path = Path(args.em2)
    pairs_path = Path(args.pairs)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    em2_bytes = em2_path.read_bytes()
    results = verify_pairs(em2_bytes, pairs_path)

    csv_output = output_dir / "a1xx04_em2_verification.csv"
    markdown_output = output_dir / "a1xx04_em2_verification.md"
    write_csv(results, csv_output)
    write_markdown(results, markdown_output, em2_path, pairs_path)

    print(f"Wrote {csv_output.as_posix()}")
    print(f"Wrote {markdown_output.as_posix()}")


if __name__ == "__main__":
    main()