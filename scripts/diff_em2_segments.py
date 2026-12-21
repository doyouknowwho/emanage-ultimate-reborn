from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path


WORKSPACE_ROOT = Path(__file__).resolve().parents[1]
REBUILD_CLIENT_SRC = WORKSPACE_ROOT / "rebuild_client" / "src"
if str(REBUILD_CLIENT_SRC) not in sys.path:
    sys.path.insert(0, str(REBUILD_CLIENT_SRC))

try:
    from emu_client.em2 import CONTIG_0X20_PAGES, GENERIC_PAGES, PAGE01_BOUNDS, PAGE_BASES, REV16_BLOCK_PAGES

    REGION_IMPORT_ERROR: str | None = None
except Exception as exc:  # pragma: no cover - fallback only used if the local package is unavailable
    CONTIG_0X20_PAGES = {}
    GENERIC_PAGES = set()
    PAGE01_BOUNDS = {}
    PAGE_BASES = {}
    REV16_BLOCK_PAGES = set()
    REGION_IMPORT_ERROR = str(exc)


@dataclass(frozen=True)
class Segment:
    name: str
    file_start: int
    length: int
    runtime_start: int
    description: str

    @property
    def file_end(self) -> int:
        return self.file_start + self.length - 1


@dataclass(frozen=True)
class HintRange:
    label: str
    start: int
    end: int


@dataclass(frozen=True)
class Em2Span:
    file_start: int
    file_end: int
    runtime_start: int
    runtime_end: int

    @property
    def length(self) -> int:
        return self.file_end - self.file_start + 1


@dataclass(frozen=True)
class Em2Region:
    page: int
    subpage: int
    serializer: str
    spans: tuple[Em2Span, ...]

    @property
    def label(self) -> str:
        return f"page {self.page:02X}/{self.subpage:02X}"


SEGMENTS = (
    Segment(
        name="main_a0_snapshot",
        file_start=0x0000,
        length=0x2730,
        runtime_start=0x00D0,
        description="main e-manage snapshot, including page 01 and page 1E",
    ),
    Segment(
        name="v_manage_tail",
        file_start=0x2730,
        length=0x0800,
        runtime_start=0x4F30,
        description="secondary persisted tail, aligned with vcon",
    ),
    Segment(
        name="f_manage_tail",
        file_start=0x2F30,
        length=0x044C,
        runtime_start=0x5F44,
        description="tertiary persisted tail, aligned with gfc@",
    ),
)

HINTS = (
    HintRange("page 01 special packers", 0x0080, 0x023B),
    HintRange("page 01/00", 0x0080, 0x00CE),
    HintRange("page 01/05", 0x018A, 0x01D3),
    HintRange("page 1E/03 runtime-variant cluster", 0x23DC, 0x23FB),
    HintRange("page 1E/04 runtime-variant cluster", 0x23FC, 0x241B),
    HintRange("page 1E/05 runtime-variant cluster", 0x241C, 0x243B),
    HintRange("vcon segment start", 0x2730, 0x2737),
    HintRange("gfc@ segment start", 0x2F30, 0x2F37),
)


PAGE01_SERIALIZERS = {
    0x00: "FUN_0042fc10",
    0x01: "FUN_0042fd00",
    0x02: "FUN_0042fd70",
    0x03: "FUN_0042fe60",
    0x04: "FUN_0042ff90",
    0x05: "FUN_00430000",
    0x06: "FUN_004300f0",
    0x07: "FUN_004301f0",
    0x08: "FUN_00430220",
    0x09: "FUN_00430270",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare two EM2 files by persisted segment, exact page/subpage region, and changed byte ranges."
    )
    parser.add_argument("baseline", help="Path to the baseline EM2 file.")
    parser.add_argument("candidate", help="Path to the modified EM2 file.")
    return parser.parse_args()


def read_bytes(path_str: str) -> bytes:
    path = Path(path_str)
    return path.read_bytes()


def find_segment(offset_start: int, offset_end: int) -> Segment | None:
    for segment in SEGMENTS:
        if segment.file_start <= offset_start and offset_end <= segment.file_end:
            return segment
    return None


def build_span(file_start: int, length: int) -> Em2Span:
    file_end = file_start + length - 1
    segment = find_segment(file_start, file_end)
    if segment is None:
        raise ValueError(f"span {format_hex(file_start)}..{format_hex(file_end)} falls outside the known persisted layout")
    runtime_start = segment.runtime_start + (file_start - segment.file_start)
    runtime_end = runtime_start + length - 1
    return Em2Span(
        file_start=file_start,
        file_end=file_end,
        runtime_start=runtime_start,
        runtime_end=runtime_end,
    )


def build_region(page: int, subpage: int, serializer: str, span_specs: tuple[tuple[int, int], ...]) -> Em2Region:
    spans = tuple(build_span(file_start, length) for file_start, length in span_specs)
    return Em2Region(page=page, subpage=subpage, serializer=serializer, spans=spans)


def build_known_regions() -> tuple[Em2Region, ...]:
    if not PAGE_BASES:
        return ()

    regions: list[Em2Region] = []
    regions.append(build_region(0x00, 0x00, "FUN_0042fac0", ((PAGE_BASES[0x00] + 0x26, 0x14),)))

    for subpage, (offset, length) in sorted(PAGE01_BOUNDS.items()):
        regions.append(
            build_region(
                0x01,
                subpage,
                PAGE01_SERIALIZERS[subpage],
                ((PAGE_BASES[0x01] + offset, length),),
            )
        )

    for page in sorted(GENERIC_PAGES):
        base = PAGE_BASES[page]
        regions.append(build_region(page, 0x00, "FUN_0042f460", ((base + 0x00, 0x20),)))
        regions.append(build_region(page, 0x01, "FUN_0042f460", ((base + 0x20, 0x02), (base + 0x24, 0x40))))
        for subpage in range(0x02, 0x12):
            regions.append(build_region(page, subpage, "FUN_0042f460", ((base + 0x24 + subpage * 0x20, 0x20),)))
        regions.append(build_region(page, 0x12, "FUN_0042f460", ((base + 0x264, 0x08),)))

    for page in sorted(REV16_BLOCK_PAGES):
        regions.append(build_region(page, 0x00, "FUN_0042f580", ((PAGE_BASES[page], 0x40),)))

    for page in sorted(CONTIG_0X20_PAGES):
        serializer = "FUN_0042f5e0" if page in {0x08, 0x12} else "FUN_0042fa40" if page == 0x09 else "FUN_0042f7e0"
        base = PAGE_BASES[page]
        for subpage in range(CONTIG_0X20_PAGES[page] + 1):
            regions.append(build_region(page, subpage, serializer, ((base + subpage * 0x20, 0x20),)))

    regions.append(build_region(0x05, 0x00, "FUN_0042f9b0", ((PAGE_BASES[0x05], 0x44),)))
    regions.append(build_region(0x0E, 0x00, "FUN_0042f700", ((PAGE_BASES[0x0E] + 0x00, 0x48),)))
    regions.append(build_region(0x0E, 0x01, "FUN_0042f700", ((PAGE_BASES[0x0E] + 0x48, 0x02), (PAGE_BASES[0x0E] + 0x4C, 0x40))))
    regions.append(build_region(0x14, 0x00, "FUN_0042f860", ((PAGE_BASES[0x14] + 0x00, 0x20),)))
    regions.append(build_region(0x14, 0x01, "FUN_0042f860", ((PAGE_BASES[0x14] + 0x20, 0x02), (PAGE_BASES[0x14] + 0x24, 0x40))))
    regions.append(build_region(0x14, 0x02, "FUN_0042f860", ((PAGE_BASES[0x14] + 0x64, 0x22),)))
    regions.append(build_region(0x15, 0x00, "FUN_00431920", ((PAGE_BASES[0x15] + 0x00, 0x20),)))
    regions.append(build_region(0x15, 0x01, "FUN_00431920", ((PAGE_BASES[0x15] + 0x20, 0x02), (PAGE_BASES[0x15] + 0x24, 0x40))))
    regions.append(build_region(0x15, 0x02, "FUN_00431920", ((PAGE_BASES[0x15] + 0x64, 0x20),)))
    regions.append(build_region(0x17, 0x00, "FUN_0042f940", ((PAGE_BASES[0x17], 0x32),)))

    return tuple(sorted(regions, key=lambda region: (region.spans[0].file_start, region.page, region.subpage)))


KNOWN_REGIONS = build_known_regions()


def overlaps(start: int, end: int, hint: HintRange) -> bool:
    return not (end < hint.start or hint.end < start)


def overlap_bounds(start: int, end: int, other_start: int, other_end: int) -> tuple[int, int] | None:
    overlap_start = max(start, other_start)
    overlap_end = min(end, other_end)
    if overlap_start > overlap_end:
        return None
    return overlap_start, overlap_end


def region_overlap_bytes(start: int, end: int, region: Em2Region) -> int:
    total = 0
    for span in region.spans:
        bounds = overlap_bounds(start, end, span.file_start, span.file_end)
        if bounds is None:
            continue
        total += bounds[1] - bounds[0] + 1
    return total


def overlapping_regions(start: int, end: int) -> list[Em2Region]:
    return [region for region in KNOWN_REGIONS if region_overlap_bytes(start, end, region)]


def iter_diff_ranges(left: bytes, right: bytes) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    run_start: int | None = None
    limit = max(len(left), len(right))

    for offset in range(limit):
        left_byte = left[offset] if offset < len(left) else None
        right_byte = right[offset] if offset < len(right) else None
        if left_byte != right_byte:
            if run_start is None:
                run_start = offset
            continue
        if run_start is not None:
            ranges.append((run_start, offset - 1))
            run_start = None

    if run_start is not None:
        ranges.append((run_start, limit - 1))
    return ranges


def format_hex(offset: int) -> str:
    return f"0x{offset:04X}"


def format_spans(spans: tuple[Em2Span, ...], *, runtime: bool = False) -> str:
    parts: list[str] = []
    for span in spans:
        span_start = span.runtime_start if runtime else span.file_start
        span_end = span.runtime_end if runtime else span.file_end
        parts.append(f"{format_hex(span_start)}..{format_hex(span_end)}")
    return " + ".join(parts)


def preview(blob: bytes, start: int, end: int) -> str:
    if start >= len(blob):
        return "<missing>"
    preview_bytes = blob[start : min(end + 1, start + 16)]
    return preview_bytes.hex(" ").upper()


def count_changed_bytes(ranges: list[tuple[int, int]], segment: Segment) -> int:
    total = 0
    for start, end in ranges:
        overlap_start = max(start, segment.file_start)
        overlap_end = min(end, segment.file_end)
        if overlap_start <= overlap_end:
            total += overlap_end - overlap_start + 1
    return total


def touched_regions(ranges: list[tuple[int, int]]) -> list[tuple[Em2Region, int, int]]:
    touched: list[tuple[Em2Region, int, int]] = []
    for region in KNOWN_REGIONS:
        changed_bytes = 0
        changed_ranges = 0
        for start, end in ranges:
            overlap_len = region_overlap_bytes(start, end, region)
            if overlap_len == 0:
                continue
            changed_bytes += overlap_len
            changed_ranges += 1
        if changed_bytes:
            touched.append((region, changed_bytes, changed_ranges))
    return touched


def main() -> int:
    args = parse_args()
    baseline = read_bytes(args.baseline)
    candidate = read_bytes(args.candidate)
    ranges = iter_diff_ranges(baseline, candidate)

    print("EM2 segment diff")
    print(f"- baseline: {args.baseline}")
    print(f"- candidate: {args.candidate}")
    print(f"- baseline size: {len(baseline)} bytes")
    print(f"- candidate size: {len(candidate)} bytes")
    print("- expected legacy full size: 0x337C / 13180 bytes")
    print()
    print("Per-segment changed byte counts:")
    for segment in SEGMENTS:
        changed = count_changed_bytes(ranges, segment)
        print(
            f"- {segment.name}: {changed} bytes changed "
            f"(file {format_hex(segment.file_start)}..{format_hex(segment.file_end)}, "
            f"runtime {format_hex(segment.runtime_start)}.."
            f"{format_hex(segment.runtime_start + segment.length - 1)})"
        )

    if REGION_IMPORT_ERROR is not None:
        print()
        print(f"Region annotation unavailable: {REGION_IMPORT_ERROR}")

    if not ranges:
        print()
        print("No byte differences found.")
        return 0

    if KNOWN_REGIONS:
        print()
        print("Touched EM2 regions:")
        for region, changed_bytes, changed_ranges in touched_regions(ranges):
            print(
                f"- {region.label}: {changed_bytes} bytes changed across {changed_ranges} diff range(s) "
                f"[{region.serializer}]"
            )
            print(f"  file region: {format_spans(region.spans)}")
            print(f"  runtime region: {format_spans(region.spans, runtime=True)}")

    print()
    print(f"Changed ranges: {len(ranges)}")
    for index, (start, end) in enumerate(ranges, start=1):
        segment = find_segment(start, end)
        changed_len = end - start + 1
        print()
        print(f"[{index}] {format_hex(start)}..{format_hex(end)} ({changed_len} bytes)")
        if segment is None:
            print("  segment: crosses a persisted boundary or falls outside the known legacy layout")
        else:
            runtime_start = segment.runtime_start + (start - segment.file_start)
            runtime_end = segment.runtime_start + (end - segment.file_start)
            print(f"  segment: {segment.name} ({segment.description})")
            print(f"  runtime: {format_hex(runtime_start)}..{format_hex(runtime_end)}")

        labels = [hint.label for hint in HINTS if overlaps(start, end, hint)]
        if labels:
            print(f"  hints: {', '.join(labels)}")

        regions = overlapping_regions(start, end)
        if regions:
            print("  exact regions:")
            for region in regions:
                overlap_segments: list[str] = []
                for span in region.spans:
                    bounds = overlap_bounds(start, end, span.file_start, span.file_end)
                    if bounds is None:
                        continue
                    overlap_segments.append(f"{format_hex(bounds[0])}..{format_hex(bounds[1])}")
                overlap_text = ", ".join(overlap_segments)
                print(
                    f"    - {region.label} [{region.serializer}] "
                    f"overlap {region_overlap_bytes(start, end, region)} byte(s) at {overlap_text}"
                )
                print(f"      file region: {format_spans(region.spans)}")
                print(f"      runtime region: {format_spans(region.spans, runtime=True)}")

        print(f"  baseline preview:  {preview(baseline, start, end)}")
        print(f"  candidate preview: {preview(candidate, start, end)}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())