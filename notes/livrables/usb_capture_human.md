# USB Capture Human Summary

## Activity Window

- Useful EMU activity starts at 2026-03-09 18:11:34.
- Useful EMU activity ends at 2026-03-09 18:18:02.
- Everything after that is treated as residual post-close traffic and is not part of the main user workflow.

## What This File Means

- This is the human-readable summary of the USB exchanges for the useful activity window only.
- The AI-readable companion file is usb_capture_ai.csv.

## Key Counts

- Logical exchanges in useful window: 5179
- USB packets in useful window: 20679
- Non-empty USB packets in useful window: 10339
- Control request/response exchanges: 20
- Bulk request/response exchanges: 5146
- Unsolicited bulk IN exchanges: 13

## Protocol Families

- a0 07 04: best match for read/import activity from the main unit.
- a0 27 03: best match for write/export activity to the main unit.
- a0 05 06: recurring polling/status traffic, present almost everywhere.
- a0 08 06 and a few other 0x03 families: secondary exchanges seen around export and status handling.

## Top Families In Useful Window

| Count | Family |
| ---: | --- |
| 2350 | a0 05 06 |
| 1605 | a0 07 04 |
| 916 | a0 27 03 |
| 126 | a0 08 06 |
| 52 | a0 49 03 |
| 32 | a0 47 03 |
| 8 | a0 0f 03 |
| 4 | a0 1b 03 |
| 4 | a0 56 03 |
| 4 | a0 11 03 |
| 4 | a0 22 03 |
| 4 | a0 73 03 |

## Action Correlation

- Import actions in the notes correlate with heavy a0 07 04 bursts.
- Export actions in the notes correlate with heavy a0 27 03 bursts.
- Map edits usually do not produce a full write burst immediately; they mostly sit on top of regular a0 05 06 polling until export.
- Closure of the software matches the end of the useful window and the final control exchange.

## Packet Mix In Useful Window

| Count | Packet kind |
| ---: | --- |
| 5174 | bulk_poll |
| 5146 | bulk_request |
| 5146 | bulk_ack |
| 5146 | bulk_response |
| 20 | control_request |
| 20 | control_response |
| 14 | other |
| 13 | bulk_unsolicited |

## Main Takeaway

- Use usb_capture_ai.csv if you want a compact structured exchange log for reverse engineering.
- Ignore post-close residual traffic for normal action correlation.
