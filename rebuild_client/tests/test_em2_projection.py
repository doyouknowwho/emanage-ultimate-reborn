from __future__ import annotations

import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.em2 import apply_projection, project_frame_to_em2, project_map_read_reply_to_em2  # noqa: E402
from emu_client.models import MapReadReply  # noqa: E402
from emu_client.protocol import EmuFrame  # noqa: E402


EM2_PATH = (
    Path(__file__).resolve().parents[2]
    / "original_software GReddy e-manage Ultimate"
    / "Fichier Map carto EMU2"
    / "mazda 626 e85 550cc VER1,2.EM2"
)


def _swap_pairs(data: bytes) -> bytes:
    out = bytearray()
    for index in range(0, len(data), 2):
        out.extend(data[index : index + 2][::-1])
    return bytes(out)


def _swap_dwords(data: bytes) -> bytes:
    out = bytearray()
    for index in range(0, len(data), 4):
        out.extend(data[index : index + 4][::-1])
    return bytes(out)


class Em2ProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.blob = EM2_PATH.read_bytes()

    def _apply_and_assert(self, projection, expected_ranges: list[tuple[int, int]]) -> None:
        rebuilt = bytearray(len(self.blob))
        apply_projection(rebuilt, projection)
        for start, end in expected_ranges:
            self.assertEqual(rebuilt[start:end], self.blob[start:end])

    def test_generic_mixed_projection_page_06_sub_01(self) -> None:
        base = 0x07B0
        payload = self.blob[base + 0x20 : base + 0x22][::-1] + _swap_dwords(self.blob[base + 0x24 : base + 0x64])
        projection = project_map_read_reply_to_em2(MapReadReply(page=0x06, subpage=0x01, data=payload))
        self.assertEqual(projection.serializer, "FUN_0042f460")
        self._apply_and_assert(projection, [(base + 0x20, base + 0x22), (base + 0x24, base + 0x64)])

    def test_page_01_sub_05_accepts_zero_padded_tail(self) -> None:
        base = 0x0080 + 0x10A
        payload = bytearray(self.blob[base : base + 0x4A])
        for offset in range(0x2A, 0x4A, 2):
            payload[offset : offset + 2] = payload[offset : offset + 2][::-1]
        projection = project_map_read_reply_to_em2(MapReadReply(page=0x01, subpage=0x05, data=bytes(payload) + b"\x00" * 8))
        self.assertEqual(projection.trimmed_zero_tail_bytes, 8)
        self.assertEqual(projection.serializer, "FUN_00430000")
        self._apply_and_assert(projection, [(base, base + 0x4A)])

    def test_page_17_composite_projection(self) -> None:
        base = 0x220C
        payload = self.blob[base : base + 2][::-1] + self.blob[base + 2 : base + 18] + _swap_pairs(self.blob[base + 18 : base + 0x32])
        frame = EmuFrame(0xA1, 0x04, 0x00, bytes([0x17, 0x00]) + payload)
        projection = project_frame_to_em2(frame)
        self.assertEqual(projection.serializer, "FUN_0042f940")
        self._apply_and_assert(projection, [(base, base + 0x32)])

    def test_page_01_sparse_projection_preserves_only_known_bytes(self) -> None:
        base = 0x0080 + 0x086
        src = self.blob[base : base + 0x6C]
        payload = bytearray(0x6C)
        for record_start in (0x00, 0x2E):
            payload[record_start + 0] = src[record_start + 0]
            payload[record_start + 2 : record_start + 4] = src[record_start + 2 : record_start + 4][::-1]
            payload[record_start + 4] = src[record_start + 4]
            payload[record_start + 5] = src[record_start + 5]
            payload[record_start + 6 : record_start + 8] = src[record_start + 6 : record_start + 8][::-1]
            payload[record_start + 8 : record_start + 10] = src[record_start + 8 : record_start + 10][::-1]
            payload[record_start + 10 : record_start + 12] = src[record_start + 10 : record_start + 12][::-1]
            payload[record_start + 12] = src[record_start + 12]
            payload[record_start + 13] = src[record_start + 13]
            payload[record_start + 14 : record_start + 46] = src[record_start + 14 : record_start + 46]
        payload[0x5C:0x62] = src[0x5C:0x62]
        payload[0x62:0x64] = src[0x62:0x64][::-1]
        payload[0x64:0x66] = src[0x64:0x66][::-1]
        payload[0x66:0x6C] = src[0x66:0x6C]
        projection = project_map_read_reply_to_em2(MapReadReply(page=0x01, subpage=0x03, data=bytes(payload)))
        self.assertEqual(projection.serializer, "FUN_0042fe60")
        rebuilt = bytearray(len(self.blob))
        apply_projection(rebuilt, projection)
        for patch in projection.patches:
            self.assertEqual(rebuilt[patch.offset : patch.offset + len(patch.data)], self.blob[patch.offset : patch.offset + len(patch.data)])
        self.assertEqual(rebuilt[base + 1], 0)


if __name__ == "__main__":
    unittest.main()