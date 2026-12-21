from __future__ import annotations

from dataclasses import dataclass

from .models import MapReadReply
from .protocol import EmuFrame, parse_map_read_reply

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


@dataclass(frozen=True, slots=True)
class Em2Patch:
    offset: int
    data: bytes


@dataclass(frozen=True, slots=True)
class Em2Projection:
    page: int
    subpage: int
    serializer: str
    region: str
    expected_payload_length: int
    trimmed_zero_tail_bytes: int
    patches: tuple[Em2Patch, ...]


class _SparsePatchBuilder:
    def __init__(self, size: int) -> None:
        self._buffer = bytearray(size)
        self._mask = [False] * size

    def write(self, offset: int, data: bytes) -> None:
        end = offset + len(data)
        self._buffer[offset:end] = data
        for index in range(offset, end):
            self._mask[index] = True

    def build(self, base: int) -> tuple[Em2Patch, ...]:
        patches: list[Em2Patch] = []
        index = 0
        while index < len(self._mask):
            if not self._mask[index]:
                index += 1
                continue
            end = index
            while end < len(self._mask) and self._mask[end]:
                end += 1
            patches.append(Em2Patch(base + index, bytes(self._buffer[index:end])))
            index = end
        return tuple(patches)


def _range_text(start: int, end: int) -> str:
    return f"0x{start:04X}-0x{end:04X}"


def _region_from_patches(patches: tuple[Em2Patch, ...]) -> str:
    return " + ".join(_range_text(patch.offset, patch.offset + len(patch.data) - 1) for patch in patches)


def _swap_pairs(payload: bytes) -> bytes:
    if len(payload) % 2 != 0:
        raise ValueError(f"payload length must be even for 16-bit swap inversion: {len(payload)}")
    out = bytearray()
    for index in range(0, len(payload), 2):
        out.extend(payload[index : index + 2][::-1])
    return bytes(out)


def _swap_dwords(payload: bytes) -> bytes:
    if len(payload) % 4 != 0:
        raise ValueError(f"payload length must be divisible by 4 for 32-bit swap inversion: {len(payload)}")
    out = bytearray()
    for index in range(0, len(payload), 4):
        out.extend(payload[index : index + 4][::-1])
    return bytes(out)


def _normalize_payload(payload: bytes, expected_length: int) -> tuple[bytes, int]:
    if len(payload) < expected_length:
        raise ValueError(f"payload too short: expected {expected_length}, got {len(payload)}")
    if len(payload) == expected_length:
        return payload, 0
    remainder = payload[expected_length:]
    if set(remainder) <= {0}:
        return payload[:expected_length], len(remainder)
    raise ValueError(
        f"payload longer than expected without zero-only tail: expected {expected_length}, got {len(payload)}"
    )


def _build_contiguous_projection(
    page: int,
    subpage: int,
    serializer: str,
    offset: int,
    data: bytes,
    *,
    expected_payload_length: int,
    trimmed_zero_tail_bytes: int,
) -> Em2Projection:
    patch = Em2Patch(offset, data)
    return Em2Projection(
        page=page,
        subpage=subpage,
        serializer=serializer,
        region=_region_from_patches((patch,)),
        expected_payload_length=expected_payload_length,
        trimmed_zero_tail_bytes=trimmed_zero_tail_bytes,
        patches=(patch,),
    )


def _build_sparse_projection(
    page: int,
    subpage: int,
    serializer: str,
    patches: tuple[Em2Patch, ...],
    *,
    expected_payload_length: int,
    trimmed_zero_tail_bytes: int,
) -> Em2Projection:
    return Em2Projection(
        page=page,
        subpage=subpage,
        serializer=serializer,
        region=_region_from_patches(patches),
        expected_payload_length=expected_payload_length,
        trimmed_zero_tail_bytes=trimmed_zero_tail_bytes,
        patches=patches,
    )


def _project_page_00(page: int, subpage: int, payload: bytes) -> Em2Projection:
    if subpage != 0x00:
        raise ValueError("page 00 only exposes subpage 00")
    normalized, trimmed = _normalize_payload(payload, 0x14)
    base = PAGE_BASES[page] + 0x26
    return _build_contiguous_projection(page, subpage, "FUN_0042fac0", base, normalized, expected_payload_length=0x14, trimmed_zero_tail_bytes=trimmed)


def _project_page_01(page: int, subpage: int, payload: bytes) -> Em2Projection:
    if subpage not in PAGE01_BOUNDS:
        raise ValueError(f"page 01 subpage 0x{subpage:02X} is unsupported")
    start_offset, expected_length = PAGE01_BOUNDS[subpage]
    base = PAGE_BASES[page] + start_offset
    normalized, trimmed = _normalize_payload(payload, expected_length)

    builder = _SparsePatchBuilder(expected_length)

    if subpage == 0x00:
        restored = bytearray(normalized)
        for offset in range(0, 8, 2):
            restored[offset : offset + 2] = restored[offset : offset + 2][::-1]
        builder.write(0, restored)
        serializer = "FUN_0042fc10"
    elif subpage == 0x01:
        restored = bytearray(normalized)
        for offset in range(2, 10, 2):
            restored[offset : offset + 2] = restored[offset : offset + 2][::-1]
        builder.write(0, restored)
        serializer = "FUN_0042fd00"
    elif subpage == 0x02:
        restored = bytearray(normalized)
        for offset in (2, 4, 8, 10, 16, 22, 24):
            restored[offset : offset + 2] = restored[offset : offset + 2][::-1]
        builder.write(0, restored)
        serializer = "FUN_0042fd70"
    elif subpage == 0x03:
        serializer = "FUN_0042fe60"
        for record_start in (0x00, 0x2E):
            builder.write(record_start + 0, normalized[record_start + 0 : record_start + 1])
            builder.write(record_start + 2, normalized[record_start + 2 : record_start + 4][::-1])
            builder.write(record_start + 4, normalized[record_start + 4 : record_start + 6])
            builder.write(record_start + 6, normalized[record_start + 6 : record_start + 8][::-1])
            builder.write(record_start + 8, normalized[record_start + 8 : record_start + 10][::-1])
            builder.write(record_start + 10, normalized[record_start + 10 : record_start + 12][::-1])
            builder.write(record_start + 12, normalized[record_start + 12 : record_start + 14])
            builder.write(record_start + 14, normalized[record_start + 14 : record_start + 46])
        builder.write(0x5C, normalized[0x5C:0x62])
        builder.write(0x62, normalized[0x62:0x64][::-1])
        builder.write(0x64, normalized[0x64:0x66][::-1])
        builder.write(0x66, normalized[0x66:0x6C])
    elif subpage == 0x04:
        serializer = "FUN_0042ff90"
        builder.write(0x00, normalized[0x00:0x04])
        builder.write(0x04, normalized[0x04:0x06][::-1])
        builder.write(0x06, normalized[0x06:0x08][::-1])
        builder.write(0x08, normalized[0x08:0x0A][::-1])
        builder.write(0x0C, normalized[0x0C:0x0E][::-1])
    elif subpage == 0x05:
        restored = bytearray(normalized)
        for offset in range(0x2A, 0x4A, 2):
            restored[offset : offset + 2] = restored[offset : offset + 2][::-1]
        builder.write(0, restored)
        serializer = "FUN_00430000"
    elif subpage == 0x06:
        serializer = "FUN_004300f0"
        builder.write(0x00, normalized[0x00:0x1A])
        builder.write(0x0E, normalized[0x0E:0x10][::-1])
        builder.write(0x10, normalized[0x10:0x12][::-1])
        builder.write(0x12, normalized[0x12:0x14][::-1])
        builder.write(0x14, normalized[0x14:0x16][::-1])
        builder.write(0x16, normalized[0x16:0x18][::-1])
        builder.write(0x18, normalized[0x18:0x1A][::-1])
        builder.write(0x1A, normalized[0x1A:0x1F])
        builder.write(0x20, normalized[0x20:0x22][::-1])
        builder.write(0x22, normalized[0x22:0x24])
        builder.write(0x24, normalized[0x24:0x26][::-1])
        builder.write(0x26, normalized[0x26:0x2C])
    elif subpage == 0x07:
        builder.write(0, normalized)
        serializer = "FUN_004301f0"
    elif subpage == 0x08:
        serializer = "FUN_00430220"
        builder.write(0x00, normalized[0x00:0x02][::-1])
        builder.write(0x02, normalized[0x02:0x0B])
    else:
        serializer = "FUN_00430270"
        for offset in range(0, 14, 2):
            builder.write(offset, normalized[offset : offset + 2][::-1])
        builder.write(14, normalized[14:15])

    patches = builder.build(base)
    return _build_sparse_projection(page, subpage, serializer, patches, expected_payload_length=expected_length, trimmed_zero_tail_bytes=trimmed)


def _project_generic_page(page: int, subpage: int, payload: bytes) -> Em2Projection:
    base = PAGE_BASES[page]
    if subpage == 0x00:
        normalized, trimmed = _normalize_payload(payload, 0x20)
        return _build_contiguous_projection(page, subpage, "FUN_0042f460", base, _swap_pairs(normalized), expected_payload_length=0x20, trimmed_zero_tail_bytes=trimmed)
    if subpage == 0x01:
        normalized, trimmed = _normalize_payload(payload, 0x42)
        patches = (
            Em2Patch(base + 0x20, normalized[0:2][::-1]),
            Em2Patch(base + 0x24, _swap_dwords(normalized[2:])),
        )
        return _build_sparse_projection(page, subpage, "FUN_0042f460", patches, expected_payload_length=0x42, trimmed_zero_tail_bytes=trimmed)
    if 0x02 <= subpage <= 0x11:
        normalized, trimmed = _normalize_payload(payload, 0x20)
        offset = base + 0x24 + subpage * 0x20
        return _build_contiguous_projection(page, subpage, "FUN_0042f460", offset, _swap_pairs(normalized), expected_payload_length=0x20, trimmed_zero_tail_bytes=trimmed)
    if subpage == 0x12:
        normalized, trimmed = _normalize_payload(payload, 0x08)
        return _build_contiguous_projection(page, subpage, "FUN_0042f460", base + 0x264, normalized, expected_payload_length=0x08, trimmed_zero_tail_bytes=trimmed)
    raise ValueError(f"generic serializer subpage 0x{subpage:02X} is unsupported")


def _project_rev16_block_page(page: int, subpage: int, payload: bytes, serializer: str, length: int) -> Em2Projection:
    if subpage != 0x00:
        raise ValueError(f"page 0x{page:02X} only exposes subpage 00")
    normalized, trimmed = _normalize_payload(payload, length)
    return _build_contiguous_projection(page, subpage, serializer, PAGE_BASES[page], _swap_pairs(normalized), expected_payload_length=length, trimmed_zero_tail_bytes=trimmed)


def _project_contiguous_0x20_page(page: int, subpage: int, payload: bytes, serializer: str) -> Em2Projection:
    if not 0x00 <= subpage <= CONTIG_0X20_PAGES[page]:
        raise ValueError(f"page 0x{page:02X} subpage 0x{subpage:02X} is unsupported")
    normalized, trimmed = _normalize_payload(payload, 0x20)
    offset = PAGE_BASES[page] + subpage * 0x20
    return _build_contiguous_projection(page, subpage, serializer, offset, _swap_pairs(normalized), expected_payload_length=0x20, trimmed_zero_tail_bytes=trimmed)


def _project_page_0E(page: int, subpage: int, payload: bytes) -> Em2Projection:
    base = PAGE_BASES[page]
    if subpage == 0x00:
        normalized, trimmed = _normalize_payload(payload, 0x48)
        return _build_contiguous_projection(page, subpage, "FUN_0042f700", base, _swap_pairs(normalized), expected_payload_length=0x48, trimmed_zero_tail_bytes=trimmed)
    if subpage == 0x01:
        normalized, trimmed = _normalize_payload(payload, 0x42)
        patches = (
            Em2Patch(base + 0x48, normalized[0:2][::-1]),
            Em2Patch(base + 0x4C, _swap_dwords(normalized[2:])),
        )
        return _build_sparse_projection(page, subpage, "FUN_0042f700", patches, expected_payload_length=0x42, trimmed_zero_tail_bytes=trimmed)
    raise ValueError(f"page 0E subpage 0x{subpage:02X} is unsupported")


def _project_page_14(page: int, subpage: int, payload: bytes) -> Em2Projection:
    base = PAGE_BASES[page]
    if subpage == 0x00:
        normalized, trimmed = _normalize_payload(payload, 0x20)
        return _build_contiguous_projection(page, subpage, "FUN_0042f860", base, _swap_pairs(normalized), expected_payload_length=0x20, trimmed_zero_tail_bytes=trimmed)
    if subpage == 0x01:
        normalized, trimmed = _normalize_payload(payload, 0x42)
        patches = (
            Em2Patch(base + 0x20, normalized[0:2][::-1]),
            Em2Patch(base + 0x24, _swap_dwords(normalized[2:])),
        )
        return _build_sparse_projection(page, subpage, "FUN_0042f860", patches, expected_payload_length=0x42, trimmed_zero_tail_bytes=trimmed)
    if subpage == 0x02:
        normalized, trimmed = _normalize_payload(payload, 0x22)
        return _build_contiguous_projection(page, subpage, "FUN_0042f860", base + 0x64, _swap_pairs(normalized), expected_payload_length=0x22, trimmed_zero_tail_bytes=trimmed)
    raise ValueError(f"page 14 subpage 0x{subpage:02X} is unsupported")


def _project_page_15(page: int, subpage: int, payload: bytes) -> Em2Projection:
    base = PAGE_BASES[page]
    if subpage == 0x00:
        normalized, trimmed = _normalize_payload(payload, 0x20)
        return _build_contiguous_projection(page, subpage, "FUN_00431920", base, _swap_pairs(normalized), expected_payload_length=0x20, trimmed_zero_tail_bytes=trimmed)
    if subpage == 0x01:
        normalized, trimmed = _normalize_payload(payload, 0x42)
        patches = (
            Em2Patch(base + 0x20, normalized[0:2][::-1]),
            Em2Patch(base + 0x24, _swap_dwords(normalized[2:])),
        )
        return _build_sparse_projection(page, subpage, "FUN_00431920", patches, expected_payload_length=0x42, trimmed_zero_tail_bytes=trimmed)
    if subpage == 0x02:
        normalized, trimmed = _normalize_payload(payload, 0x20)
        return _build_contiguous_projection(page, subpage, "FUN_00431920", base + 0x64, _swap_pairs(normalized), expected_payload_length=0x20, trimmed_zero_tail_bytes=trimmed)
    raise ValueError(f"page 15 subpage 0x{subpage:02X} is unsupported")


def _project_page_17(page: int, subpage: int, payload: bytes) -> Em2Projection:
    if subpage != 0x00:
        raise ValueError("page 17 only exposes subpage 00")
    normalized, trimmed = _normalize_payload(payload, 0x32)
    base = PAGE_BASES[page]
    patches = (
        Em2Patch(base + 0x00, normalized[0:2][::-1]),
        Em2Patch(base + 0x02, normalized[2:18]),
        Em2Patch(base + 0x12, _swap_pairs(normalized[18:])),
    )
    return _build_sparse_projection(page, subpage, "FUN_0042f940", patches, expected_payload_length=0x32, trimmed_zero_tail_bytes=trimmed)


def project_map_read_reply_to_em2(reply: MapReadReply) -> Em2Projection:
    page = reply.page
    subpage = reply.subpage
    payload = reply.data
    if page not in PAGE_BASES:
        raise ValueError(f"page 0x{page:02X} is not mapped to .EM2")
    if page == 0x00:
        return _project_page_00(page, subpage, payload)
    if page == 0x01:
        return _project_page_01(page, subpage, payload)
    if page in GENERIC_PAGES:
        return _project_generic_page(page, subpage, payload)
    if page in REV16_BLOCK_PAGES:
        return _project_rev16_block_page(page, subpage, payload, "FUN_0042f580", 0x40)
    if page in CONTIG_0X20_PAGES:
        serializer = "FUN_0042f5e0" if page in {0x08, 0x12} else "FUN_0042fa40" if page == 0x09 else "FUN_0042f7e0"
        return _project_contiguous_0x20_page(page, subpage, payload, serializer)
    if page == 0x05:
        return _project_rev16_block_page(page, subpage, payload, "FUN_0042f9b0", 0x44)
    if page == 0x0E:
        return _project_page_0E(page, subpage, payload)
    if page == 0x14:
        return _project_page_14(page, subpage, payload)
    if page == 0x15:
        return _project_page_15(page, subpage, payload)
    if page == 0x17:
        return _project_page_17(page, subpage, payload)
    raise ValueError(f"page 0x{page:02X} is not implemented")


def project_frame_to_em2(frame: EmuFrame) -> Em2Projection:
    return project_map_read_reply_to_em2(parse_map_read_reply(frame))


def apply_projection(blob: bytearray, projection: Em2Projection) -> None:
    for patch in projection.patches:
        blob[patch.offset : patch.offset + len(patch.data)] = patch.data
