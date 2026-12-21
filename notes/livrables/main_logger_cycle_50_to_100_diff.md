# Main Logger Cycle 50 to 100 Diff

- Baseline: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Main_logger_cycle_20_to_50.EM2`
- Candidate: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Main_logger_cycle_50_to_100.EM2`
- Baseline SHA-256: `a5b5d7763932e8bb98adc521cb6192cbac7fb15aa6eca50423ca669762ca3cf4`
- Candidate SHA-256: `c82d130c94610dcc365d0400dfeb77248f2c08cac7790e4c869a3bc21c25346b`

## Summary

- Same file size: `13180` bytes (`0x337C`)
- Total changed bytes: `1`
- Total changed ranges: `1`
- Changed only in `main_a0_snapshot`
- No changes in `v_manage_tail`
- No changes in `f_manage_tail`

## Exact mapped region

- `page 01/08` (`Main Logger`)
- serializer: `FUN_00430220`
- file region: `0x0218..0x0223`
- runtime region: `0x02E8..0x02F3`

## User-facing byte anchor

- exact offset: `0x0218`
- old value: `0x32`
- new value: `0x64`
- decimal interpretation: `50 -> 100`

## Interpretation

This is the first clean field-level disk mutation confirmed in the current save-diff campaign:

- no one-time initialization noise remains
- no tail segments are touched
- no companion byte changes remain in `page 01/07`
- the `Main Logger cycle` field behaves as a direct persisted byte in `page 01/08`

## Consequence

The methodology is now validated for page-01 field closure:

1. start from an already initialized save inside the same UI family
2. make one tiny edit
3. diff against that initialized save

This result can now serve as the template for the next target, ideally `page 1E/03`.