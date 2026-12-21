# pyright: reportMissingImports=false

from __future__ import annotations

import sys
from pathlib import Path
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from emu_client.lg2 import (  # noqa: E402
    LG2_V3_EXCLUDED_CHANNEL_IDS,
    LG2_V3_RECORD_CHANNEL_IDS,
    build_channel_catalog_by_id,
    build_default_channel_catalog,
    build_documented_logger_catalog,
    load_af_sensor_definitions,
    load_lg2,
    load_lg2_with_header_order,
    load_scale_definitions,
    resolve_logged_channels,
)


WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
ORIGINAL_SOFTWARE_DIR = WORKSPACE_ROOT / "original_software GReddy e-manage Ultimate"
REFERENCE_LG2_PATH = ORIGINAL_SOFTWARE_DIR / "Fichier log EMU2" / "14 09 2025 17L100.lg2"
US_RESOURCE_PATH = ORIGINAL_SOFTWARE_DIR / "e-manage2US.txt"
SCALE_DEF_PATH = ORIGINAL_SOFTWARE_DIR / "em2_scale.def"
AF_DEF_PATH = ORIGINAL_SOFTWARE_DIR / "af.dat"


class Lg2Tests(unittest.TestCase):
    def test_scale_and_af_definitions_load(self) -> None:
        scale_defs = load_scale_definitions(SCALE_DEF_PATH)
        af_defs = load_af_sensor_definitions(AF_DEF_PATH)
        self.assertEqual(len(scale_defs), 18)
        self.assertEqual(scale_defs[0].divisor, 1000)
        self.assertEqual(scale_defs[13].display_factor, 0.1)
        self.assertEqual(scale_defs[16].display_factor, 1.0)
        self.assertEqual(len(af_defs), 9)
        self.assertEqual(af_defs[0].name, "NGK AF BOOST")
        self.assertEqual(af_defs[0].min_raw, 1000)
        self.assertEqual(af_defs[0].max_raw, 3000)

    def test_default_catalog_closes_106_slot_sequence(self) -> None:
        catalog = build_default_channel_catalog(US_RESOURCE_PATH, SCALE_DEF_PATH)
        self.assertEqual(len(catalog), 106)
        self.assertEqual(catalog[0].channel_id, 1101)
        self.assertEqual(catalog[-1].channel_id, 1210)
        self.assertEqual(catalog[40].channel_id, 1141)
        self.assertEqual(catalog[40].display_unit, "V")
        self.assertAlmostEqual(catalog[40].scale_factor, 0.001)
        self.assertEqual(LG2_V3_RECORD_CHANNEL_IDS[104], 1209)
        self.assertEqual(LG2_V3_RECORD_CHANNEL_IDS[105], 1210)
        for missing_id in LG2_V3_EXCLUDED_CHANNEL_IDS:
            self.assertNotIn(missing_id, LG2_V3_RECORD_CHANNEL_IDS)

    def test_reference_lg2_header_and_display_tables(self) -> None:
        catalog = build_default_channel_catalog(US_RESOURCE_PATH, SCALE_DEF_PATH)
        lg2 = load_lg2(REFERENCE_LG2_PATH, channel_catalog=catalog)
        self.assertEqual(lg2.header.cycle_ms, 20)
        self.assertEqual(lg2.header.sample_count, 31869)
        self.assertEqual((lg2.header.year, lg2.header.month, lg2.header.day), (2025, 9, 14))
        self.assertEqual((lg2.header.hour, lg2.header.minute, lg2.header.second), (2, 13, 25))
        self.assertEqual(lg2.header.version, 3)
        self.assertEqual(tuple(lg2.header.visible_order), (29,))
        self.assertEqual(lg2.header.code_table[0], 1)
        self.assertEqual(lg2.header.color_for_code(1), 0x00FFFF00)
        entries = lg2.display_profile_entries()
        visible = [entry for entry in entries if entry.order_position is not None]
        self.assertEqual(len(visible), 1)
        self.assertEqual(visible[0].channel_id, 1123)
        self.assertEqual(visible[0].slot_index, 29)

    def test_af_measured_channels_are_out_of_record(self) -> None:
        catalog = build_default_channel_catalog(US_RESOURCE_PATH, SCALE_DEF_PATH)
        channel_ids = {channel.channel_id for channel in catalog}
        self.assertIn(1141, channel_ids)
        self.assertNotIn(1219, channel_ids)
        self.assertNotIn(1220, channel_ids)
        self.assertNotIn(1221, channel_ids)

    def test_documented_logger_catalog_distinguishes_live_and_non_live_ids(self) -> None:
        catalog = build_documented_logger_catalog(US_RESOURCE_PATH)
        self.assertEqual(len(catalog), 121)
        self.assertEqual(catalog[0].channel_id, 1101)
        self.assertEqual(catalog[-1].channel_id, 1221)
        self.assertEqual(catalog[0].live_status, "live-106-slot")
        self.assertEqual(catalog[0].live_record_index, 0)
        non_live = {channel.channel_id for channel in catalog if channel.live_record_index is None}
        self.assertEqual(non_live, {1178, 1179, 1180, 1181, 1211, 1212, 1213, 1214, 1215, 1216, 1217, 1218, 1219, 1220, 1221})


    def test_channel_catalog_by_id_applies_confirmed_overrides(self) -> None:
        catalog = build_channel_catalog_by_id(US_RESOURCE_PATH, SCALE_DEF_PATH)
        # Documented channel-id universe 1101..1221.
        self.assertEqual(len(catalog), 121)
        self.assertIn(1101, catalog)
        self.assertIn(1221, catalog)
        # Confirmed ground-truth overrides.
        self.assertEqual(catalog[1141].label, "A/F Meter")
        self.assertAlmostEqual(catalog[1141].scale_factor, 0.1)
        self.assertEqual(catalog[1141].display_unit, "A/F")
        self.assertEqual(catalog[1141].scale_status, "ground-truth")
        self.assertEqual(catalog[1123].label, "Ignition Timing")
        self.assertAlmostEqual(catalog[1123].scale_factor, 0.1)
        self.assertEqual(catalog[1123].display_unit, "deg")

    def test_header_driven_mapping_resolves_af_and_ignition(self) -> None:
        # The record has NO fixed order: slot -> 1100 + code_table[slot].
        catalog = build_channel_catalog_by_id(US_RESOURCE_PATH, SCALE_DEF_PATH)
        lg2 = load_lg2_with_header_order(REFERENCE_LG2_PATH, catalog_by_id=catalog)
        by_slot = {channel.record_index: channel for channel in lg2.channels}
        # slot 22 holds A/F (code 41 -> 1141), NOT Ignition as the fixed table claimed.
        self.assertEqual(by_slot[22].channel_id, 1141)
        self.assertEqual(by_slot[22].label, "A/F Meter")
        self.assertAlmostEqual(by_slot[22].scale_factor, 0.1)
        # slot 29 holds Ignition (code 23 -> 1123), NOT Vehicle Speed.
        self.assertEqual(by_slot[29].channel_id, 1123)
        self.assertEqual(by_slot[29].label, "Ignition Timing")
        self.assertAlmostEqual(by_slot[29].scale_factor, 0.1)
        # Engine Speed anchor stays at slot 0 (code 1 -> 1101).
        self.assertEqual(by_slot[0].channel_id, 1101)

    def test_resolve_logged_channels_only_returns_coded_slots(self) -> None:
        catalog = build_channel_catalog_by_id(US_RESOURCE_PATH, SCALE_DEF_PATH)
        lg2 = load_lg2(REFERENCE_LG2_PATH, channel_catalog=build_default_channel_catalog(US_RESOURCE_PATH, SCALE_DEF_PATH))
        logged = resolve_logged_channels(lg2.header, catalog)
        coded_slots = [slot for slot, code in enumerate(lg2.header.code_table) if code > 0]
        self.assertEqual(len(logged), len(coded_slots))
        self.assertEqual([channel.record_index for channel in logged], coded_slots)


if __name__ == "__main__":
    unittest.main()