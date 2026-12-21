# Anti Engine Stall Param Only Save Diff

- Baseline: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Baseline_save.EM2`
- Candidate: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Anti_engine_stall_param_only_save.EM2`
- Baseline SHA-256: `e46646d88a498e48962227201ef0e2bd46dcafd42ccfb6d86630391fcc5b7ef7`
- Candidate SHA-256: `bac4bb8341cba9532f030646f821c8a485f4828d3a9d2c0de93b4da9e5312da2`

## Summary

- Same file size: `13180` bytes (`0x337C`)
- Total changed bytes by persisted segment:
  - `main_a0_snapshot`: `31`
  - `v_manage_tail`: `3`
  - `f_manage_tail`: `163`
- Total changed bytes: `197`
- Total changed ranges: `15`

## Page-level findings

Touched exact mapped regions inside the main snapshot:

- `page 01/00`: `3` bytes
- `page 01/02`: `2` bytes
- `page 01/05`: `10` bytes
- `page 01/06`: `15` bytes
- `page 01/07`: `1` byte

Notably absent:

- no detected mutation on `page 05/00`
- no isolated single-page write pattern matching a clean `Anti Engine Stall setting` page-only edit

## Representative changed ranges

Main snapshot:

- `0x0093..0x0095`: `FF 00 00 -> 00 02 01` (`page 01/00`)
- `0x00F8..0x00F9`: `00 00 -> FF FF` (`page 01/02`)
- `0x018A..0x018B`: `FF FF -> 04 04` (`page 01/05`)
- `0x01AC..0x01B3`: `FF..FF -> 00..00` (`page 01/05`)
- `0x01DC..0x01E9`: `FF..FF -> 00..00` (`page 01/06`)
- `0x01FA`: `00 -> 32` (`page 01/06`)
- `0x0208`: `00 -> 08` (`page 01/07`)

Tail segments:

- `0x2749..0x274B`: `FF 00 00 -> 00 02 01`
- `0x2F49..0x2F4B`: `FF 00 00 -> 00 02 01`
- `0x2F84`: `00 -> 02`
- `0x2F8A..0x2F8B`: `00 00 -> 08 03`
- `0x3278..0x329F`: `40` bytes zero-filled in baseline, now populated with descending non-zero values
- `0x32A2..0x32FF`: `94` bytes zero-filled in baseline, now populated with structured `16-bit` values
- `0x3308`: `00 -> 5A`
- `0x330A..0x331F`: `22` bytes zero-filled in baseline, now populated with structured values

## Interpretation

This experiment is useful because it shows what not to use as a first fine-grained probe:

- activating `Anti Engine Stall Setting` fans out into several `page 01` structures and both persisted tails
- the action is therefore not a clean page-local mutation experiment
- it should not be used to infer a simple `map index = 5 -> one disk slice` rule

## Consequence for the next controlled save

For the next page-01-focused experiment, prefer a smaller and more local UI action:

1. `Parameter Setting -> Map Select`
2. fallback: `Parameter Setting -> Main Logger`

The comparison root should remain `Baseline_save.EM2`.