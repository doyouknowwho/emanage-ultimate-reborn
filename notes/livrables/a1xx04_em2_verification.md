# A1 xx 04 EM2 Verification

- EM2 reference: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/mazda 626 e85 550cc VER1,2.EM2`
- Pair source: `notes/archive/usb_analysis_raw/emu_usb_unique_pairs.csv`
- Verified A0 read rows: 483
- Exact full-frame matches: 263 rows / weighted count 1264
- Payload-only matches: 0 rows / weighted count 0
- Zero-padded tail variants: 1 rows / weighted count 5
- Observed write-backed variants: 48 rows / weighted count 76
- Aggregated capture artifacts: 52 rows / weighted count 52
- Remaining unresolved mismatches or unsupported rows: 119 rows / weighted count 472

## High-confidence and explained rows

| Page/Sub | Status | Count | Serializer | Region | Note |
|---|---|---:|---|---|---|
| `0x00/0x00` | `exact_frame` | 5 | `FUN_0042fac0` | `0x0026-0x0039` | Exact full-frame match |
| `0x01/0x00` | `exact_frame` | 5 | `FUN_0042fc10` | `0x0080-0x00CE` | Exact full-frame match |
| `0x01/0x01` | `exact_frame` | 5 | `FUN_0042fd00` | `0x00D6-0x00DF` | Exact full-frame match |
| `0x01/0x02` | `exact_frame` | 5 | `FUN_0042fd70` | `0x00E8-0x0102` | Exact full-frame match |
| `0x01/0x03` | `exact_frame` | 5 | `FUN_0042fe60` | `0x0106-0x0171` | Exact full-frame match |
| `0x01/0x04` | `exact_frame` | 5 | `FUN_0042ff90` | `0x0178-0x0185` | Exact full-frame match |
| `0x01/0x05` | `zero_padded_tail` | 5 | `FUN_00430000` | `0x018A-0x01D3` | Expected payload matches; capture appends 8 trailing zero bytes before checksum |
| `0x01/0x06` | `exact_frame` | 5 | `FUN_004300f0` | `0x01DC-0x0207` | Exact full-frame match |
| `0x01/0x07` | `exact_frame` | 5 | `FUN_004301f0` | `0x0208-0x020F` | Exact full-frame match |
| `0x01/0x08` | `exact_frame` | 5 | `FUN_00430220` | `0x0218-0x0223` | Exact full-frame match |
| `0x01/0x09` | `exact_frame` | 5 | `FUN_00430270` | `0x022C-0x023B` | Exact full-frame match |
| `0x02/0x00` | `exact_frame` | 5 | `FUN_0042f460` | `0x0244-0x0263` | Exact full-frame match |
| `0x02/0x01` | `exact_frame` | 5 | `FUN_0042f460` | `0x0264-0x0265 + 0x0268-0x02A7` | Exact full-frame match |
| `0x02/0x02` | `exact_frame` | 5 | `FUN_0042f460` | `0x02A8-0x02C7` | Exact full-frame match |
| `0x02/0x03` | `exact_frame` | 5 | `FUN_0042f460` | `0x02C8-0x02E7` | Exact full-frame match |
| `0x02/0x04` | `exact_frame` | 5 | `FUN_0042f460` | `0x02E8-0x0307` | Exact full-frame match |
| `0x02/0x05` | `exact_frame` | 5 | `FUN_0042f460` | `0x0308-0x0327` | Exact full-frame match |
| `0x02/0x06` | `exact_frame` | 5 | `FUN_0042f460` | `0x0328-0x0347` | Exact full-frame match |
| `0x02/0x07` | `exact_frame` | 5 | `FUN_0042f460` | `0x0348-0x0367` | Exact full-frame match |
| `0x02/0x08` | `exact_frame` | 5 | `FUN_0042f460` | `0x0368-0x0387` | Exact full-frame match |

## Open mismatches and unsupported rows

| Page/Sub | Status | Count | Serializer | Region | Note |
|---|---|---:|---|---|---|
| `0x1E/0x03` | `payload_mismatch` | 65 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 59 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 39 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x03` | `payload_mismatch` | 35 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x03` | `payload_mismatch` | 33 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 32 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 18 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x05` | `payload_mismatch` | 18 | `FUN_0042f460` | `0x241C-0x243B` | Header matches but payload bytes differ |
| `0x1E/0x03` | `payload_mismatch` | 15 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x05` | `payload_mismatch` | 14 | `FUN_0042f460` | `0x241C-0x243B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 5 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x05` | `payload_mismatch` | 5 | `FUN_0042f460` | `0x241C-0x243B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 4 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 3 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x05` | `payload_mismatch` | 3 | `FUN_0042f460` | `0x241C-0x243B` | Header matches but payload bytes differ |
| `0x1E/0x05` | `payload_mismatch` | 3 | `FUN_0042f460` | `0x241C-0x243B` | Header matches but payload bytes differ |
| `0x1E/0x03` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x03` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x03` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x03` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x03` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23DC-0x23FB` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x04` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x23FC-0x241B` | Header matches but payload bytes differ |
| `0x1E/0x05` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x241C-0x243B` | Header matches but payload bytes differ |
| `0x1E/0x05` | `payload_mismatch` | 2 | `FUN_0042f460` | `0x241C-0x243B` | Header matches but payload bytes differ |

## Observations

- Generic A0 families are now machine-checkable against the sample `.EM2`, including the non-contiguous mixed blocks that skip reserved words before the `rev32` region.
- `0x01/0x05` is now explained as a wire-level tail variant: the useful payload matches the `FUN_00430000` projection and the captured row appends eight zero bytes before checksum.
- Some `0x1E/0x03..0x05` rows are now explained directly by captured `A0 27 03` writes for the same page/subpage; the unresolved remainder still points to runtime calibration drift across the session.
- The 52 weighted `0x1E/0x04` outliers with total length `2581` and leading byte `0x00` are not valid EMU frames at all; they are best treated as aggregation artifacts in `emu_usb_unique_pairs.csv`, not serializer evidence.

