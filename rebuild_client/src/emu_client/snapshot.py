from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .em2 import Em2Patch, Em2Projection, apply_projection, project_frame_to_em2
from .protocol import EmuFrame


@dataclass(frozen=True, slots=True)
class SnapshotVariant:
    page: int
    subpage: int
    count: int
    request_hex: str
    response_hex: str
    projection: Em2Projection | None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class MapReadAggregate:
    page: int
    subpage: int
    dominant: SnapshotVariant
    variants: tuple[SnapshotVariant, ...]


@dataclass(frozen=True, slots=True)
class SnapshotConflict:
    page: int
    subpage: int
    reason: str
    variants: tuple[SnapshotVariant, ...]


@dataclass(frozen=True, slots=True)
class SnapshotBuild:
    image: bytes
    applied_aggregates: tuple[MapReadAggregate, ...]
    conflicts: tuple[SnapshotConflict, ...]
    skipped: tuple[SnapshotVariant, ...]
    coverage_ranges: tuple[tuple[int, int], ...]


@dataclass(frozen=True, slots=True)
class SnapshotDiffRange:
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class SnapshotComparison:
    differing_bytes: int
    differing_ranges: tuple[SnapshotDiffRange, ...]


def _merge_ranges(patches: tuple[Em2Patch, ...]) -> tuple[tuple[int, int], ...]:
    ranges = sorted((patch.offset, patch.offset + len(patch.data)) for patch in patches)
    if not ranges:
        return ()
    merged: list[list[int]] = [[ranges[0][0], ranges[0][1]]]
    for start, end in ranges[1:]:
        current = merged[-1]
        if start <= current[1]:
            current[1] = max(current[1], end)
        else:
            merged.append([start, end])
    return tuple((start, end) for start, end in merged)


def _projection_signature(projection: Em2Projection) -> tuple[tuple[int, bytes], ...]:
    return tuple((patch.offset, patch.data) for patch in projection.patches)


def load_map_read_aggregates(csv_path: str | Path) -> tuple[MapReadAggregate, ...]:
    path = Path(csv_path)
    grouped: dict[tuple[int, int], list[SnapshotVariant]] = defaultdict(list)
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if row["request_family"].strip().lower() != "a00704":
                continue
            request_hex = row["request_payload_hex"].strip().lower()
            response_hex = row["response_payload_hex"].strip().lower()
            count = int(row["count"])
            try:
                request_frame = EmuFrame.from_hex(request_hex)
            except ValueError:
                continue
            page = request_frame.payload[0]
            subpage = request_frame.payload[1]
            try:
                projection = project_frame_to_em2(EmuFrame.from_hex(response_hex))
                variant = SnapshotVariant(
                    page=page,
                    subpage=subpage,
                    count=count,
                    request_hex=request_hex,
                    response_hex=response_hex,
                    projection=projection,
                )
            except Exception as exc:
                variant = SnapshotVariant(
                    page=page,
                    subpage=subpage,
                    count=count,
                    request_hex=request_hex,
                    response_hex=response_hex,
                    projection=None,
                    error=str(exc),
                )
            grouped[(page, subpage)].append(variant)

    aggregates: list[MapReadAggregate] = []
    for page_subpage, variants in grouped.items():
        _ = page_subpage
        variants_sorted = tuple(sorted(variants, key=lambda item: (-item.count, item.response_hex)))
        dominant = variants_sorted[0]
        aggregates.append(
            MapReadAggregate(
                page=dominant.page,
                subpage=dominant.subpage,
                dominant=dominant,
                variants=variants_sorted,
            )
        )
    aggregates.sort(key=lambda item: (item.page, item.subpage))
    return tuple(aggregates)


def build_snapshot(
    aggregates: tuple[MapReadAggregate, ...] | list[MapReadAggregate],
    *,
    base_image: bytes | None = None,
    image_size: int | None = None,
) -> SnapshotBuild:
    aggregate_list = tuple(aggregates)
    max_end = 0
    applied: list[MapReadAggregate] = []
    conflicts: list[SnapshotConflict] = []
    skipped: list[SnapshotVariant] = []
    all_patches: list[Em2Patch] = []

    for aggregate in aggregate_list:
        projected_variants = tuple(variant for variant in aggregate.variants if variant.projection is not None)
        if not projected_variants:
            skipped.extend(aggregate.variants)
            conflicts.append(
                SnapshotConflict(
                    page=aggregate.page,
                    subpage=aggregate.subpage,
                    reason="no_projectable_variant",
                    variants=aggregate.variants,
                )
            )
            continue
        signatures = {_projection_signature(variant.projection) for variant in projected_variants}
        if len(signatures) > 1:
            conflicts.append(
                SnapshotConflict(
                    page=aggregate.page,
                    subpage=aggregate.subpage,
                    reason="multiple_projected_variants",
                    variants=projected_variants,
                )
            )
        dominant = aggregate.dominant if aggregate.dominant.projection is not None else projected_variants[0]
        applied.append(MapReadAggregate(aggregate.page, aggregate.subpage, dominant, aggregate.variants))
        all_patches.extend(dominant.projection.patches)
        for patch in dominant.projection.patches:
            max_end = max(max_end, patch.offset + len(patch.data))
        skipped.extend(variant for variant in aggregate.variants if variant is not dominant and variant.projection is None)

    if base_image is not None:
        image = bytearray(base_image)
        if max_end > len(image):
            raise ValueError(f"base_image too small for projected data: need {max_end}, have {len(image)}")
    else:
        final_size = image_size if image_size is not None else max_end
        image = bytearray(final_size)
    for aggregate in applied:
        apply_projection(image, aggregate.dominant.projection)
    coverage_ranges = _merge_ranges(tuple(all_patches))
    return SnapshotBuild(
        image=bytes(image),
        applied_aggregates=tuple(applied),
        conflicts=tuple(conflicts),
        skipped=tuple(skipped),
        coverage_ranges=coverage_ranges,
    )


def compare_snapshot_image(image: bytes, reference: bytes) -> SnapshotComparison:
    if len(image) != len(reference):
        raise ValueError(f"image length mismatch: {len(image)} != {len(reference)}")
    differing_indices = [index for index, (lhs, rhs) in enumerate(zip(image, reference)) if lhs != rhs]
    if not differing_indices:
        return SnapshotComparison(differing_bytes=0, differing_ranges=())
    ranges: list[SnapshotDiffRange] = []
    start = differing_indices[0]
    previous = start
    for index in differing_indices[1:]:
        if index == previous + 1:
            previous = index
            continue
        ranges.append(SnapshotDiffRange(start, previous + 1))
        start = index
        previous = index
    ranges.append(SnapshotDiffRange(start, previous + 1))
    return SnapshotComparison(differing_bytes=len(differing_indices), differing_ranges=tuple(ranges))
