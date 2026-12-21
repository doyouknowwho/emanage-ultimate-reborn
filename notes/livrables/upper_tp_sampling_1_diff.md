# Upper T.P. Sampling 1 Diff

- Baseline: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Main_logger_cycle_50_to_100.EM2`
- Candidate: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Upper_TP_Sampling_1.EM2`
- Baseline SHA-256: `c82d130c94610dcc365d0400dfeb77248f2c08cac7790e4c869a3bc21c25346b`
- Candidate SHA-256: `15b883aed426a68486506925c9a9871e14604763502a231da163efcf6df9a59c`

## Summary

- Same file size: `13180` bytes (`0x337C`)
- Total changed bytes: `27`
- Total changed ranges: `17`
- Changed only in `main_a0_snapshot`
- No changes in `v_manage_tail`
- No changes in `f_manage_tail`

## Exact mapped regions

- `page 1E/01`: `26` bytes changed across `16` diff ranges
  - serializer: `FUN_0042f460`
  - file region: `0x2378..0x2379` + `0x237C..0x23BB`
  - runtime region: `0x2448..0x2449` + `0x244C..0x248B`
- `page 1E/12`: `1` byte changed across `1` diff range
  - serializer: `FUN_0042f460`
  - file region: `0x25BC..0x25C3`
  - runtime region: `0x268C..0x2693`

## User-facing anchors

- `page 1E/12` compact control byte:
  - exact offset: `0x25BE`
  - old value: `0x00`
  - new value: `0x01`
- `page 1E/01` load column block:
  - leading word: `0xFFFF -> 0x000D`
  - dwords: all-zero baseline becomes `0, 30, 60, 100, 150, 200, 250, 300, 350, 400, 500, 600, 700, 800, 900, 1000`

## Interpretation

This offline `Upper T.P. Sampling` save does not isolate to `page 1E/12` alone.

It produces a still-clean but two-part mutation inside the `Data Sampling Map` family:

- a one-byte flag flip in compact control page `1E/12`
- a simultaneous initialization or population of the `page 1E/01` load column type/scale block

The result remains much cleaner than the earlier broad page-01 initialization cases:

- no tail segments are touched
- no unrelated `page 01` regions are touched
- the entire delta stays inside the `1E` family

## Consequence

`Upper T.P. Sampling` is now a validated offline probe for the `Data Sampling Map` family, but not a pure `1E/12` field-level closure.

The next rational step, if the user can stay in the same UI family, is a second minimal `Upper T.P. Sampling` adjustment and a diff from `Upper_TP_Sampling_1.EM2` to that second save. That should reveal whether the `1E/01` grid population is a one-time initialization and whether later same-family diffs collapse to `1E/12` alone.