# Baseline Save vs Historical Sample

- Reference sample: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/mazda 626 e85 550cc VER1,2.EM2`
- First saved baseline: `original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/Baseline_save.EM2`
- Sample SHA-256: `418ec2610a26295c75eab9be72e6fd8cd6768726ef95f19280638b32864b93a5`
- Baseline SHA-256: `e46646d88a498e48962227201ef0e2bd46dcafd42ccfb6d86630391fcc5b7ef7`

## Summary

- Same file size: `13180` bytes (`0x337C`)
- Total changed bytes: `888`
- Changed only in `main_a0_snapshot` (`0x0000..0x272F`)
- No changes in `v_manage_tail` (`0x2730..0x2F2F`)
- No changes in `f_manage_tail` (`0x2F30..0x337B`)

## High-value interpretation

The first real save produced by the legacy software already normalizes the main A0 snapshot relative to the historical sample. It is therefore not correct to use the historical sample as the baseline for future one-field mutation experiments.

For controlled save-diff work, the correct comparison root is now:

- baseline: `Baseline_save.EM2`
- candidate: one new save with exactly one intentional edit

## Regions touched by the first save

- `page 00/00`: `1` changed byte
- `page 01/00..08`: widespread normalization across the dedicated page-01 packers
- `page 02/01`: `34` changed bytes
- `page 06/00..11`: broad row/axis normalization
- `page 07/00..01`: localized normalization
- `page 0A/00..01`: localized normalization
- `page 10/00..01`: localized normalization
- `page 11/00..01`: localized normalization
- `page 1E/00..12`: broad normalization, including the still-sensitive `1E/03..05` cluster

## Consequence for the next step

The next controlled experiment should diff a new one-field save against `Baseline_save.EM2`, not against the historical sample. Recommended order:

1. One single-field `page 01` edit.
2. One isolated `page 1E/03` XX-family edit.