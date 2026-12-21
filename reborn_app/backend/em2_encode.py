"""Write-side EM2 encoder: write edited map cells back into a copy of the original blob.

Conservative round-trip (per the project's write-safe principle): only the map DATA regions
of edited maps are overwritten; every other byte (axes, parameters, the opaque persistent
tails, unmodeled fields) is preserved verbatim from the source blob. This is lossless for
unedited maps (raw == round((raw/scale)*... )).

Mirror of em2_decode (same MAP_SPECS, offsets, scales). Used by:
- "Save .EM2" (L7)
- the Cmd0=03 hardware write builder (L6) which serializes the same data regions.
"""
from __future__ import annotations

from .em2_decode import (
    MAP_COLS,
    MAP_ROWS,
    MAP_SPECS,
    EM2_FILE_SIZE,
    _CONTIG_DATA_OFFSET,
    _DATA_OFFSET,
    MapSpec,
)

_INT16_MIN = -0x8000
_INT16_MAX = 0x7FFF
_UNUSED_BYTES = (0xFF, 0xFF)  # 0xFFFF


def _clamp16(x: int) -> int:
    return max(_INT16_MIN, min(_INT16_MAX, x))


def encode_map_data(buf: bytearray, spec: MapSpec, cells: list[list[float | None]]) -> int:
    """Write a map's 256 cells into buf at its data region. Returns bytes written."""
    data_off = _CONTIG_DATA_OFFSET if spec.layout == "contig" else _DATA_OFFSET
    blank_lo, blank_hi = (0x00, 0x00) if spec.blank_zeros else _UNUSED_BYTES
    for r in range(MAP_ROWS):
        for c in range(MAP_COLS):
            off = spec.base + data_off + (r * MAP_COLS + c) * 2
            v = cells[r][c]
            if v is None:
                buf[off] = blank_lo
                buf[off + 1] = blank_hi
                continue
            raw = _clamp16(round(v / spec.value_scale)) & 0xFFFF
            buf[off] = raw & 0xFF
            buf[off + 1] = (raw >> 8) & 0xFF
    return MAP_ROWS * MAP_COLS * 2


def encode_blob(blob: bytes, working_maps: dict[str, dict], only_dirty: bool = True) -> bytes:
    """Return a copy of `blob` with the (dirty) working maps' data regions rewritten."""
    if len(blob) < EM2_FILE_SIZE:
        raise ValueError(f"blob trop court: {len(blob)} < {EM2_FILE_SIZE}")
    out = bytearray(blob)
    for spec in MAP_SPECS:
        m = working_maps.get(spec.id)
        if m is None:
            continue
        if only_dirty and not m.get("dirty"):
            continue
        encode_map_data(out, spec, m["cells"])
    return bytes(out)
