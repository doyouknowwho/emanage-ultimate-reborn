from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.snapshot import build_snapshot, compare_snapshot_image, load_map_read_aggregates  # noqa: E402


class SnapshotTests(unittest.TestCase):
    def _write_csv(self, rows: list[str]) -> Path:
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        path = Path(temp_dir.name) / "pairs.csv"
        path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        return path

    def test_load_aggregates_groups_variants_by_page_subpage(self) -> None:
        csv_path = self._write_csv(
            [
                "count,request_family,request_len,request_payload_hex,request_payload_preview,response_len,response_payload_hex,response_payload_preview,example_request_frame,example_response_frame,example_delta_ms",
                "5,a00704,7,a00704000100ac,,86,a156040001007fff07ceffff00004d5a5f310000000000030402020100a0a000000000556e6976657273616c000000000000000000000000000000000000000000000000000000000000000000000000000000000089,,0,0,0.0",
                "2,a00704,7,a00704000100ac,,86,a156040001007fff07ceffff00004d5a5f310000000000030402020100a0a000000000556e6976657273616c000000000000000000000000000000000000000000000000000000000000000000000000000000000089,,0,0,0.0",
                "4,a00704,7,a00704000105b1,,89,a15904000105040400000000ffffffff01020304ffffffff01020304ffffffffffffffffffffffff000000000000000000000000000000000000000000000000016c00000000000002260000000000000000000000000000a1,,0,0,0.0",
            ]
        )
        aggregates = load_map_read_aggregates(csv_path)
        self.assertEqual([(item.page, item.subpage) for item in aggregates], [(0x01, 0x00), (0x01, 0x05)])
        self.assertEqual(aggregates[0].dominant.count, 5)
        self.assertEqual(aggregates[1].dominant.projection.trimmed_zero_tail_bytes, 8)

    def test_build_snapshot_reports_conflicting_variants(self) -> None:
        csv_path = self._write_csv(
            [
                "count,request_family,request_len,request_payload_hex,request_payload_preview,response_len,response_payload_hex,response_payload_preview,example_request_frame,example_response_frame,example_delta_ms",
                "5,a00704,7,a00704000100ac,,86,a156040001007fff07ceffff00004d5a5f310000000000030402020100a0a000000000556e6976657273616c000000000000000000000000000000000000000000000000000000000000000000000000000000000089,,0,0,0.0",
                "3,a00704,7,a00704000100ac,,86,a156040001007fff07ceffff00004d5a5f320000000000030402020100a0a000000000556e6976657273616c00000000000000000000000000000000000000000000000000000000000000000000000000000000008a,,0,0,0.0",
            ]
        )
        aggregates = load_map_read_aggregates(csv_path)
        snapshot = build_snapshot(aggregates, image_size=0x200)
        self.assertEqual(len(snapshot.applied_aggregates), 1)
        self.assertEqual(len(snapshot.conflicts), 1)
        self.assertEqual(snapshot.conflicts[0].reason, "multiple_projected_variants")

    def test_build_snapshot_applies_dominant_projection(self) -> None:
        csv_path = self._write_csv(
            [
                "count,request_family,request_len,request_payload_hex,request_payload_preview,response_len,response_payload_hex,response_payload_preview,example_request_frame,example_response_frame,example_delta_ms",
                "5,a00704,7,a00704000000ab,,27,a11b040000000000000000000000000000030000000000000000c3,,0,0,0.0",
                "2,a00704,7,a00704000101ad,,17,a111040001010000000a0000000a0000cc,,0,0,0.0",
            ]
        )
        aggregates = load_map_read_aggregates(csv_path)
        snapshot = build_snapshot(aggregates, image_size=0x200)
        self.assertEqual(len(snapshot.applied_aggregates), 2)
        self.assertEqual(snapshot.image[0x26:0x3A], bytes.fromhex("0000000000000000000000030000000000000000"))
        self.assertEqual(snapshot.image[0xD6:0xE0], bytes.fromhex("00000a0000000a000000"))

    def test_compare_snapshot_image_reports_compact_ranges(self) -> None:
        comparison = compare_snapshot_image(b"\x00\x01\x01\x00\x02", b"\x00\x00\x00\x00\x03")
        self.assertEqual(comparison.differing_bytes, 3)
        self.assertEqual([(diff.start, diff.end) for diff in comparison.differing_ranges], [(1, 3), (4, 5)])
