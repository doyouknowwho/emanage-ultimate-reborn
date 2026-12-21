# Main Logger Cycle 20 to 50 Diff

- Baseline: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Baseline_save.EM2`
- Candidate: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Main_logger_cycle_20_to_50.EM2`
- Baseline SHA-256: `e46646d88a498e48962227201ef0e2bd46dcafd42ccfb6d86630391fcc5b7ef7`
- Candidate SHA-256: `a5b5d7763932e8bb98adc521cb6192cbac7fb15aa6eca50423ca669762ca3cf4`

## Summary

- Same file size: `13180` bytes (`0x337C`)
- Total changed bytes by persisted segment:
  - `main_a0_snapshot`: `31`
  - `v_manage_tail`: `3`
  - `f_manage_tail`: `163`
- Total changed bytes: `197`
- Total changed ranges: `15`

## Exact mapped regions touched in the main snapshot

- `page 01/00`: `3` bytes
- `page 01/02`: `2` bytes
- `page 01/05`: `10` bytes
- `page 01/06`: `15` bytes
- `page 01/08`: `1` byte

## User-facing value anchor

The direct user change is visible at:

- `0x0218` in file space
- `0x02E8` in runtime space
- region: `page 01/08` (`Main Logger`)
- byte change: `0x14 -> 0x32`
- decimal interpretation: `20 -> 50`

## Shared initialization pattern

Compared against `Baseline_save.EM2`, this save shows the same broad initialization signature already seen in the `Anti Engine Stall` experiment:

- `page 01/00`, `01/02`, `01/05`, `01/06` change in the same shape
- both persisted tails are populated in the same way

This means the first edit inside this parameter family is not a clean field-only mutation from the disk point of view.

## Candidate-vs-candidate isolation

The comparison `Anti_engine_stall_param_only_save.EM2` -> `Main_logger_cycle_20_to_50.EM2` leaves only `2` differing bytes:

- `0x0208`: `page 01/07`, `0x08 -> 0x00`
- `0x0218`: `page 01/08`, `0x14 -> 0x32`

Interpretation:

- `0x0218` is the strong field-level anchor for `Main Logger cycle`
- `0x0208` is likely a small companion flag or selector in `page 01/07`
- the huge `197`-byte delta is mostly one-time initialization noise relative to `Baseline_save.EM2`

## Consequence for the next controlled save

For the next page-01 mutation probe, do not go back to `Baseline_save.EM2`.

Use instead:

1. baseline: `Main_logger_cycle_20_to_50.EM2`
2. candidate: same file with one more tiny `Main Logger` edit, ideally `50 -> 60` or `50 -> 51`

Expected outcome: a near-localized diff on `page 01/08`, possibly plus a small companion byte in `page 01/07`.