"""Cmd0=03 write-frame builder (derived from the original binary's serializer).

Frame format (from FUN_0042f410 / FUN_004316f0, see
EMU REVERSE ENGINEERING - librairie/30_Protocole_EMU/Serializer_Write_Cmd0_03_Et_Dispatch_A0_B0_C0.md):
    [type=0xA0][len][03][00][page][subpage][data...][checksum]
    len  = datalen + 7         (whole frame incl. checksum)
    data = 16-bit cells, big-endian on the wire (FUN_00430490 hi/lo swap)
    checksum = sum(all preceding bytes) & 0xFF

SAFETY: this only BUILDS the frame bytes. The exact device page/subpage routing + the
runtime cell ordering (FUN_0042f020) are derived-from-code but NOT yet capture-validated,
so actually sending these to a live box stays gated/experimental until a write/readback
capture confirms byte-identity.
"""
from __future__ import annotations

TX_TYPE_A0 = 0xA0
CMD0_WRITE = 0x03


def checksum(buf: bytes) -> int:
    return sum(buf) & 0xFF


def raw_word(value: float | None, value_scale: float) -> int:
    """Map a display value back to the device's 16-bit word (None -> 0xFFFF unused)."""
    if value is None:
        return 0xFFFF
    return int(round(value / value_scale)) & 0xFFFF


def build_map_write_frame(page: int, subpage: int, cells_words: list[int]) -> bytes:
    data = bytearray()
    for w in cells_words:
        data += (int(w) & 0xFFFF).to_bytes(2, "big")
    body = bytearray([TX_TYPE_A0, 0x00, CMD0_WRITE, 0x00, page & 0xFF, subpage & 0xFF]) + data
    body[1] = (len(body) + 1) & 0xFF  # total length incl. checksum
    body.append(checksum(bytes(body)))
    return bytes(body)


def build_map_row_frame(page: int, subpage: int, row_values: list[float | None], value_scale: float) -> bytes:
    return build_map_write_frame(page, subpage, [raw_word(v, value_scale) for v in row_values])
