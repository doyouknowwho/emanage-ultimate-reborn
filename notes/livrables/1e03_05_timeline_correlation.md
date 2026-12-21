# 1E/03..05 Timeline Correlation

- Timeline source: `notes/archive/usb_analysis_raw/emu_usb_timeline.csv`
- Useful activity window: `notes/archive/usb_analysis_raw/emu_usb_timeline_activity_window.csv`
- User action timeline: `notes/livrables/notes_timeline_ai.csv`
- Verifier source: `notes/livrables/a1xx04_em2_verification.csv`

## Summary

| Subpage | Read variants | Write variants | Exact sample weight | Write-backed weight | Aggregated-artifact weight | Remaining payload-mismatch weight |
|---|---:|---:|---:|---:|---:|---:|
| `0x03` | 37 | 2 | 4 | 0 | 0 | 185 |
| `0x04` | 56 | 3 | 3 | 8 | 52 | 214 |
| `0x05` | 29 | 3 | 3 | 23 | 0 | 70 |

## Key Windows

- `1E/03` `sample_em2`: write frame `10976` at `2026-03-09 18:15:24.064` -> read frame `12242` at `2026-03-09 18:15:35.192` (sample state reasserted, delta `11128.000` ms). Context: after #20 export: Fin d'export / before #21 import: Appuie sur "Import data from main unit".
- `1E/04` `sample_em2`: write frame `10980` at `2026-03-09 18:15:24.080` -> read frame `12246` at `2026-03-09 18:15:35.216` (sample state reasserted, delta `11136.000` ms). Context: after #20 export: Fin d'export / before #21 import: Appuie sur "Import data from main unit".
- `1E/05` `sample_em2`: write frame `10984` at `2026-03-09 18:15:24.109` -> read frame `12250` at `2026-03-09 18:15:35.239` (sample state reasserted, delta `11130.000` ms). Context: after #20 export: Fin d'export / before #21 import: Appuie sur "Import data from main unit".
- `1E/05` `N'V`: write frame `13832` at `2026-03-09 18:15:56.521` -> read frame `15546` at `2026-03-09 18:16:07.587` (direct write-before-read, delta `11066.000` ms). Context: after #22 import: Fin d'import / before #23 close: Fermeture du logiciel.
- `1E/04` `MDILGHJ`: write frame `19252` at `2026-03-09 18:17:05.832` -> read frame `17438` at `2026-03-09 18:16:27.133` (later write corroboration, delta `` ms). Context: after #22 import: Fin d'import / before #23 close: Fermeture du logiciel.
- `1E/05` `DILGV`: write frame `19256` at `2026-03-09 18:17:05.847` -> read frame `17550` at `2026-03-09 18:16:28.381` (later write corroboration, delta `` ms). Context: after #22 import: Fin d'import / before #23 close: Fermeture du logiciel.

## Variant Tables

### 1E/03

| Payload | Reads | Reads in useful window | Writes | Writes in useful window | First read frame | Direct-pair write | First later write | Evidence | Verifier status |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `sample_em2` | 4 | 3 | 3 | 3 | 1526 | 10976 | 4440 | `sample_state_reasserted` | `exact_frame` |
| `KOXXNHJ` | 65 | 65 | 0 | 0 | 13894 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KPXXNHJ` | 15 | 15 | 0 | 0 | 13906 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KMXXNHJ` | 35 | 35 | 0 | 0 | 13942 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KNXXNHJ` | 33 | 33 | 0 | 0 | 13954 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KLXXNHJ` | 2 | 2 | 0 | 0 | 13978 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KQXXNHJ` | 1 | 1 | 0 | 0 | 16110 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOXXRHJ` | 1 | 1 | 0 | 0 | 16818 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOXXJHJ` | 1 | 1 | 0 | 0 | 16846 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOXJKHJ` | 2 | 2 | 0 | 0 | 16858 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOXIKHJ` | 1 | 1 | 0 | 0 | 16870 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOXGKHJ` | 1 | 1 | 0 | 0 | 16882 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOKKKHJ` | 1 | 1 | 0 | 0 | 16906 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOIKKHJ` | 1 | 1 | 0 | 0 | 16918 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOJKKHJ` | 2 | 2 | 0 | 0 | 16930 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOJKPHJ` | 1 | 1 | 0 | 0 | 17030 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOJKNHJ` | 1 | 1 | 0 | 0 | 17042 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOJKLHJ` | 1 | 1 | 0 | 0 | 17054 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOJKIHJ` | 1 | 1 | 0 | 0 | 17062 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOJGHHJ` | 1 | 1 | 0 | 0 | 17070 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOJKHHJ` | 1 | 1 | 0 | 0 | 17082 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOJLHHJ` | 1 | 1 | 0 | 0 | 17094 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KONLHHJ` | 1 | 1 | 0 | 0 | 17106 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOKLHHJ` | 1 | 1 | 0 | 0 | 17118 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOMLHHJ` | 2 | 2 | 0 | 0 | 17130 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KOQLHHJ` | 1 | 1 | 0 | 0 | 17154 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KUQLHHJ` | 1 | 1 | 0 | 0 | 17166 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KYQLHHJ` | 1 | 1 | 0 | 0 | 17178 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KWQLHHJ` | 1 | 1 | 0 | 0 | 17190 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KVQLHHJ` | 1 | 1 | 0 | 0 | 17202 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KRQLHHJ` | 1 | 1 | 0 | 0 | 17214 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KLQLHHJ` | 1 | 1 | 0 | 0 | 17226 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KIQLHHJ` | 1 | 1 | 0 | 0 | 17238 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KHQLHHJ` | 1 | 1 | 0 | 0 | 17250 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KFQLHHJ` | 2 | 2 | 0 | 0 | 17262 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KEQLHHJ` | 1 | 1 | 0 | 0 | 17270 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KDQLHHJ` | 1 | 1 | 0 | 0 | 17294 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `KzXXNHJ` | 0 | 0 | 1 | 1 |  |  |  | `write_only_variant` | `-` |

### 1E/04

| Payload | Reads | Reads in useful window | Writes | Writes in useful window | First read frame | Direct-pair write | First later write | Evidence | Verifier status |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `sample_em2` | 3 | 3 | 2 | 2 | 1530 | 10980 | 4444 | `sample_state_reasserted` | `exact_frame` |
| `MOXXQHJ` | 59 | 59 | 0 | 0 | 13898 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MNXXQHJ` | 32 | 32 | 0 | 0 | 13910 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MPXXQHJ` | 18 | 18 | 0 | 0 | 13934 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMXXQHJ` | 39 | 39 | 0 | 0 | 13946 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MLXXQHJ` | 2 | 2 | 0 | 0 | 13982 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MQXXQHJ` | 1 | 1 | 0 | 0 | 16114 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMMXQHJ` | 1 | 1 | 0 | 0 | 16758 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOOQHJ` | 1 | 1 | 0 | 0 | 16770 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOTQHJ` | 1 | 1 | 0 | 0 | 16782 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOZQHJ` | 1 | 1 | 0 | 0 | 16794 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMO[WHJ` | 1 | 1 | 0 | 0 | 16806 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMO[QHJ` | 1 | 1 | 0 | 0 | 16822 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMO[OHJ` | 1 | 1 | 0 | 0 | 16838 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMO[JHJ` | 1 | 1 | 0 | 0 | 16850 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOJKHJ` | 1 | 1 | 0 | 0 | 16862 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOIKHJ` | 2 | 2 | 0 | 0 | 16874 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOHKHJ` | 1 | 1 | 0 | 0 | 16898 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMKKKHJ` | 1 | 1 | 0 | 0 | 16910 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMJKKHJ` | 1 | 1 | 0 | 0 | 16922 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMLKKHJ` | 1 | 1 | 0 | 0 | 16934 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMQKKHJ` | 1 | 1 | 0 | 0 | 16946 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOKKHJ` | 1 | 1 | 0 | 0 | 16958 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOKUHJ` | 1 | 1 | 0 | 0 | 17014 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOKPHJ` | 1 | 1 | 0 | 0 | 17034 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOKQHJ` | 1 | 1 | 0 | 0 | 17046 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOIQHJ` | 2 | 2 | 0 | 0 | 17074 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMOLQHJ` | 2 | 2 | 0 | 0 | 17098 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMKLQHJ` | 1 | 1 | 0 | 0 | 17122 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMMLQHJ` | 1 | 1 | 0 | 0 | 17134 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMPLQHJ` | 1 | 1 | 0 | 0 | 17146 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MMQLQHJ` | 1 | 1 | 0 | 0 | 17158 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MTQLQHJ` | 1 | 1 | 0 | 0 | 17170 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MWQLQHJ` | 2 | 2 | 0 | 0 | 17182 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MVQLQHJ` | 1 | 1 | 0 | 0 | 17206 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MRQLQHJ` | 1 | 1 | 0 | 0 | 17218 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MOQLQHJ` | 1 | 1 | 0 | 0 | 17230 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MKQLQHJ` | 1 | 1 | 0 | 0 | 17242 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MFQLQHJ` | 3 | 3 | 0 | 0 | 17254 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MEQLQHJ` | 1 | 1 | 0 | 0 | 17274 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDQLQHJ` | 1 | 1 | 0 | 0 | 17306 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDHLQHJ` | 1 | 1 | 0 | 0 | 17318 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDILQHJ` | 1 | 1 | 0 | 0 | 17330 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDIKQHJ` | 1 | 1 | 0 | 0 | 17342 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDIQQHJ` | 1 | 1 | 0 | 0 | 17354 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDIRQHJ` | 1 | 1 | 0 | 0 | 17366 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDIOQHJ` | 1 | 1 | 0 | 0 | 17378 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDINQHJ` | 1 | 1 | 0 | 0 | 17390 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDILNHJ` | 1 | 1 | 0 | 0 | 17402 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDILJHJ` | 1 | 1 | 0 | 0 | 17414 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDILIHJ` | 2 | 2 | 0 | 0 | 17426 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDILGHJ` | 8 | 8 | 1 | 1 | 17438 |  | 19252 | `later_write_corroborated` | `observed_write_variant` |
| `MDILFHJ` | 4 | 4 | 0 | 0 | 17462 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDILHHJ` | 2 | 2 | 0 | 0 | 17482 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDILEHJ` | 5 | 5 | 0 | 0 | 17522 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MDILKHJ` | 1 | 0 | 0 | 0 | 21790 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `MzXXQHJ` | 0 | 0 | 1 | 1 |  |  |  | `write_only_variant` | `-` |

### 1E/05

| Payload | Reads | Reads in useful window | Writes | Writes in useful window | First read frame | Direct-pair write | First later write | Evidence | Verifier status |
|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `sample_em2` | 3 | 3 | 2 | 2 | 1534 | 10984 | 4448 | `sample_state_reasserted` | `exact_frame` |
| `N'V` | 1 | 1 | 1 | 1 | 15546 | 13832 |  | `direct_prior_write` | `observed_write_variant` |
| `OON'V` | 2 | 2 | 0 | 0 | 16750 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OMN'V` | 1 | 1 | 0 | 0 | 16762 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OOU'V` | 1 | 1 | 0 | 0 | 16786 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OO['V` | 1 | 1 | 0 | 0 | 16798 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OO[UV` | 1 | 1 | 0 | 0 | 16810 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OO[SV` | 2 | 2 | 0 | 0 | 16826 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OU[SV` | 1 | 1 | 0 | 0 | 16962 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OV[SV` | 1 | 1 | 0 | 0 | 16970 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OUOSV` | 1 | 1 | 0 | 0 | 16978 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OURSV` | 1 | 1 | 0 | 0 | 16986 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OUTVV` | 1 | 1 | 0 | 0 | 16994 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OUTUV` | 1 | 1 | 0 | 0 | 17002 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `OUTTV` | 1 | 1 | 0 | 0 | 17018 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DUTTV` | 1 | 1 | 0 | 0 | 17310 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DHTTV` | 1 | 1 | 0 | 0 | 17322 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DITTV` | 1 | 1 | 0 | 0 | 17334 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DILTV` | 2 | 2 | 0 | 0 | 17346 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DIOTV` | 2 | 2 | 0 | 0 | 17358 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DIPTV` | 1 | 1 | 0 | 0 | 17370 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DILMV` | 3 | 2 | 0 | 0 | 17406 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DILJV` | 2 | 2 | 0 | 0 | 17418 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DILIV` | 2 | 2 | 0 | 0 | 17442 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DILHV` | 3 | 3 | 0 | 0 | 17466 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DILFV` | 14 | 14 | 0 | 0 | 17514 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DILEV` | 18 | 18 | 0 | 0 | 17526 |  |  | `read_only_runtime_variant` | `payload_mismatch` |
| `DILGV` | 22 | 22 | 1 | 1 | 17550 |  | 19256 | `later_write_corroborated` | `observed_write_variant` |
| `DILDV` | 5 | 5 | 0 | 0 | 17822 |  |  | `read_only_runtime_variant` | `payload_mismatch` |

## Notes

- `1E/04` still has `52` weighted verifier rows classified as `aggregated_capture_blob`; they are not valid RX frames on the timeline and are therefore excluded from the variant tables above.

