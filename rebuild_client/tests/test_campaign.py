# pyright: reportMissingImports=false

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.campaign import RxFrameAssembler, _next_test_number, default_handshake_campaign_variants  # noqa: E402


class CampaignTests(unittest.TestCase):
    def test_rx_frame_assembler_reassembles_chunked_handshake(self) -> None:
        assembler = RxFrameAssembler()

        self.assertEqual(assembler.feed(bytes.fromhex("a11101003032")), [])
        frames = assembler.feed(bytes.fromhex("333327ee00000000000090"))

        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].to_bytes().hex(), "a11101003032333327ee00000000000090")

    def test_next_test_number_follows_existing_reports(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            report_dir = Path(temp_dir)
            (report_dir / "2026-03-11_test_001_alpha.md").write_text("x", encoding="utf-8")
            (report_dir / "2026-03-11_test_009_beta.md").write_text("x", encoding="utf-8")

            self.assertEqual(_next_test_number(report_dir), 10)

    def test_default_variants_are_ordered(self) -> None:
        variants = default_handshake_campaign_variants()

        self.assertEqual(len(variants), 3)
        self.assertEqual(variants[0].slug, "exact_connect_rx_loop_64b_10ms_100ms")
        self.assertEqual(variants[1].predrain_reads, 3)
        self.assertTrue(variants[2].reopen_between_attempts)


if __name__ == "__main__":
    unittest.main()