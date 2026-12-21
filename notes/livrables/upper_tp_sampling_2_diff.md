# Upper T.P. Sampling 2 Diff

- Baseline: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Upper_TP_Sampling_1.EM2`
- Candidate: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Upper_TP_Sampling_2.EM2`
- Baseline SHA-256: `15b883aed426a68486506925c9a9871e14604763502a231da163efcf6df9a59c`
- Candidate SHA-256: `43a1fe4cfa23926cb7ba5d4f9ab02a8b973de6029fc292b0795b38bc4abb548d`

## Summary

- Same file size: `13180` bytes (`0x337C`)
- Total changed bytes: `1`
- Total changed ranges: `1`
- Changed only in `main_a0_snapshot`
- No changes in `v_manage_tail`
- No changes in `f_manage_tail`

## Exact mapped region

- `page 1E/12` (`Other control information`)
- serializer: `FUN_0042f460`
- file region: `0x25BC..0x25C3`
- runtime region: `0x268C..0x2693`

## User-facing byte anchor

- exact offset: `0x25BE`
- old value: `0x01`
- new value: `0x02`

## Interpretation

This second same-family diff closes the offline `Upper T.P. Sampling` probe at field level:

- the earlier `page 1E/01` population does not move anymore
- only the compact `page 1E/12` block changes
- the effective control byte is now anchored as `0x25BE`, with observed progression `0x00 -> 0x01 -> 0x02`

## Consequence

The current evidence supports the following model:

1. the first offline `Upper T.P. Sampling` edit performs a one-shot initialization of `page 1E/01`
2. subsequent same-family edits collapse to `page 1E/12` only
3. `Upper T.P. Sampling` is now considered field-level closed for local `.EM2` persistence at offset `0x25BE`