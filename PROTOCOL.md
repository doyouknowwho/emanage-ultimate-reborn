# GReddy e-Manage Ultimate (EMU) — USB protocol & file format reference

Technical reference for the USB protocol and file formats of the **GReddy e-Manage Ultimate** piggyback ECU,
as reverse-engineered in this repository. It is written so that you can talk to the box and read/write its files
**without reading the French RE library** in
[`EMU REVERSE ENGINEERING - librairie/`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/INDEX.md).

Evidence labels used throughout:

| Label | Meaning |
|---|---|
| **Confirmed** | Seen in a USB capture of the original software and/or validated on a real box with our own client. |
| **Derived** | Obtained from decompiled code / static RE / our own code, **not** validated on hardware. |
| **Hypothesis** | Plausible interpretation, no direct proof. |

All numbers are hex unless suffixed otherwise. "Wire" = USB bytes; "file" = `.EM2` / `.LG2` on disk.
Endianness differs: **wire words are big-endian, `.EM2`/`.LG2` words are little-endian** (see §8, §9).

## 1. Status at a glance

| Area | Status |
|---|---|
| USB identity, endpoints, vendor init sequence | Confirmed |
| Frame format + additive checksum | Confirmed |
| Connect handshake (`A0 11 01`) | Confirmed (captured bytes replayed on a real box) |
| Short poll / extended poll (`A0 05 06`, `A0 08 06`) | Confirmed |
| Map read (`A0 07 04`), full 264-read download → `.EM2` image | Confirmed (≈1.7 s for the full image) |
| Live runtime stream (106 slots) | Confirmed transport; only ~13 slots mapped and scaled (§7) |
| Map write (`A0 xx 03`) | Confirmed on pages `06`, `07`, `1E` (byte-identical vs original software); pages `02`, `0A`, `10`, `11` Derived |
| Write acknowledgement semantics | Derived / partial |
| Explicit log read (`A0 0A 08`) | Partial: replies are valid but were all-zero in the tested window |
| `.EM2` map pages and ~30 scalar parameters | Confirmed (ground-truthed vs original UI) |
| `.EM2` tail segments (`0x800` + `0x44C` bytes) | Unknown (opaque, must be preserved) |
| `.LG2` v3 header + record layout | Confirmed (field-level scaling partial) |
| `B0` / `C0` frame families (v-manage / f-manage) | Derived from code only; **never seen on the wire** |
| Firmware update / bootloader / map-clear frame | Unknown |

## 2. USB transport

| Item | Value | Status |
|---|---|---|
| VID / PID | `0D89` / `0301` | Confirmed |
| Bridge chip | Silicon Labs **USBXpress** bulk bridge | Confirmed |
| Legacy product string | `e-Manage2 USB Device` (the legacy shim selects the device by this name) | Confirmed |
| Interface / endpoints | interface `0`; bulk **OUT `0x01`**, bulk **IN `0x81`** | Confirmed |
| Packet size | 64 bytes (our client reads `wMaxPacketSize` from the descriptor) | Confirmed |
| Host access | PyUSB talks to the device directly on Windows 10 x64 (no kernel work needed) | Confirmed |
| Driver binding | On the test PC, PyUSB opened the box while Windows still showed the Silicon Labs USBXpress driver ("e-Manage2 USB Device"), no Zadig. PyUSB itself needs a libusb backend DLL (e.g. `pip install libusb-package`). If your machine refuses, rebinding to WinUSB with Zadig is the fallback (open item INC-009) | Confirmed on one PC |

### 2.1 Vendor "init" before any bulk traffic — Confirmed

The legacy `EmgUsb.dll` does `SI_Open → SI_FlushBuffers(1,1) → SI_SetBaudRate`. On the wire these are four
vendor control transfers (`bmRequestType = 0x40`, `wIndex = 0`, no data). Our client replays them, and the box ignores bulk
packets without them (observed in the original software's USB capture, frames 31–39):

| # | `bRequest` | `wValue` | Meaning (our client's code comments) |
|---:|---:|---:|---|
| 1 | `00` | `FFFF` | IFC_ENABLE / flush |
| 2 | `01` | `2000` | SET_BAUDDIV (pre-phase) |
| 3 | `12` | `000C` | flow control / line parameters |
| 4 | `01` | `0020` | SET_BAUDDIV (operational) |

### 2.2 Stream behaviour — Confirmed

* The box **packs several protocol frames into one USB bulk packet** (e.g. a poll reply followed by an autonomous
  live/log frame), and a frame can span packets. Treat IN as a **byte stream**: resync on a valid type byte, read
  `Length`, validate checksum, drop one byte on failure.
* **Unsolicited frames** (`cmd0 = 08`) appear interleaved with solicited replies once extended polling is active.
  Match replies by `cmd0` and keep (do not discard) the interleaved ones.
* Opening the device alone produces no RX; clean IN timeouts are normal until an OUT frame has been sent.
* **Only one process can own the device.** "Access denied" on restart is almost always a background process still
  holding the handle. A box that is not powered looks like "connect sent, zero bytes back".

## 3. Framing and checksum — Confirmed

```
offset   0      1        2      3      4 .. Length-2     Length-1
       +------+--------+------+------+----------------+----------+
       | Type | Length | Cmd0 | Cmd1 |   Data ...     | Checksum |
       +------+--------+------+------+----------------+----------+
```

* `Length` is **one byte and is the TOTAL frame length including the checksum** (not a payload length).
  Maximum frame = `FF` bytes.
* `Checksum = sum(frame[0 .. Length-2]) mod 256`.
* `Type`: host→box is always **`A0`** in practice; box→host is **`A1`** (solicited) or **`A2`** (observed on live
  runtime frames). The original RX parser also accepts `B1 B2 C1 C2` (see §11).
* Bytes like `49`, `47`, `56` seen after `A0` in `A0 xx 03 …` captures are **frame lengths** of write frames, not opcodes.

### 3.1 Worked examples

| Frame | Check |
|---|---|
| `A0 05 06 00 AB` (short poll) | `A0+05+06+00 = AB` |
| `A1 05 06 80 2C` (short-poll reply) | `A1+05+06+80 = 12C → 2C` |
| `A0 07 04 00 1E 03 CC` (read page `1E` sub `03`) | `A0+07+04+00+1E+03 = CC` |
| `A1 08 06 80 1E 03 04 54` (poll reply: read page `1E` subpages `03..04`) | sum of first 7 bytes = `154 → 54` |
| `A0 08 06 00 40 64 01 53` (extended poll, selector `01`) | `A0+08+06+00+40+64+01 = 153 → 53` |

Connect (captured, replayed verbatim by our client):

```
TX a0 11 01 00 41 30 32 33 32 a1 32 00 00 00 00 00 8d
RX a1 11 01 00 30 32 33 33 27 ee 00 00 00 00 00 00 90
```

The box answered model **`0233`** (ASCII `30 32 33 33`) and firmware version word **`27EE` = 10222**.

## 4. Session

### 4.1 Connect request (`Cmd0 = 01`) — Confirmed

`A0 11 01 <cmd1> 41 <model[4]> <angle> <timeout> 00 00 00 00 00 <ck>`

| Field | Bytes | Value in the capture | Notes |
|---|---|---|---|
| `Cmd1` | `00` | `00` | `2A` = logger-debug flag in our builder (Derived, unused) |
| marker | `41` (`'A'`) | | constant |
| model code | 4 ASCII | `30 32 33 32` (`"0232"`) | request carries `"0232"`; the box replies `"0233"` |
| angle | `A1` | `A1` | default in our builder, taken from the original's capture; meaning unknown |
| timeout | `32` | `32` = 50 ticks × `0x14` = 1000 ms | `ticks = connect_timeout_ms / 0x14`, capped at `FF` |
| padding | 5 × `00` | | |

The original builds this from values in its application profile, so the exact bytes can vary per setup; the captured
frame is the known-good ground truth. Reply: `A1 11 01 00 <model[4]> <version u16 BE> 00…`.

### 4.2 Session state machine (original software, Derived from decompilation; replicated in `session.py`)

1. If the device is present and not open → open it, run §2.1, immediately send **connect**.
2. Valid handshake reply (`cmd0 = 01`) → session "ready"; periodic polling is then allowed.
3. Each in-flight command has a response timeout. After **3 consecutive timeouts** the original drops its session
   state and **re-sends connect** (our `EmuSession.on_timeout()` does the same: 3 retries, then re-handshake).
4. Device removal resets everything.

Our client enforces `expected_cmd0` for each request: a reply with a different `cmd0` is an error in the synchronous
path (only the transport layer swallows interleaved live frames, §2.2).

### 4.3 Polling (`Cmd0 = 06`) — Confirmed

| Mode | TX | Effect |
|---|---|---|
| **Short** | `A0 05 06 00 AB` | Keeps the session alive. **Does not** start the live stream and **does not** offer pages to read on our test box. |
| **Extended** | `A0 08 06 00 40 64 <sel> <ck>` | Starts the runtime stream (`cmd0 = 08` long frames, §7). `40` = marker, `64` = period byte (meaning not fully understood). |

* `<sel>` (selector): the original capture only shows `00`. `01` also works on a real box and is what our live
  monitor uses; **its canonical meaning and the UI path that sets it are open** (INC-001).
* Poll reply `A1 05 06 <status> <ck>`: `cmd1 = 80` is the normal status. Longer reply
  `A1 08 06 80 <page> <sub_first> <sub_last> <ck>` = "read these subpages" (the original schedules one
  `A0 07 04` per subpage in the inclusive range). Page byte `80/81/82` routes to the diagnostic/error table instead
  (Derived).
* **Keepalive must be non-blocking.** A synchronous keepalive inside the RX loop caused periodic freezes of the live
  stream; a burst at activation followed by silence is the symptom of a missing keepalive (Confirmed on hardware).
  Our live loop re-sends the extended poll every **200 ms** and reads with a ≤120 ms timeout (implementation choice, works).
* Cadence of the original: ~2350 short polls (`A0 05 06`) in a 6 min 28 s capture window, i.e. roughly 6 per second
  on average (arithmetic from the capture counts; not a documented period).

### 4.4 Recommended bring-up order (stage discipline) — Confirmed

`0` open USB, send nothing → `1` connect only → `2` one `A0 07 04` read (page `01` sub `00`) → `3` full read-only
download → `4` extended poll live stream → `5` writes (only after read-back plan). Always check box power and exclusive
USB ownership before suspecting the protocol.

## 5. Map / parameter reads (`Cmd0 = 04`) — Confirmed

### 5.1 Request

`A0 07 04 00 <page> <subpage> <ck>` (length `07`, `Cmd1 = 00`).

### 5.2 Reply

`A1 <len> 04 <cmd1> <page> <subpage> <data…> <ck>` — the first two payload bytes echo page/subpage, the rest is data.
Some replies carry a trailing run of zeros beyond the nominal size; trim zero-only tails when projecting (one such
case, page `01` sub `05`).

### 5.3 The box does not offer pages on a short poll

A full import requests every page explicitly. The fixed list (264 requests; identical in the original's static
subpage-count table at `DAT_004dba00` and in our `_DOWNLOAD_PAGES`) is:

| Page | Subpages (count) | Page | Subpages (count) | Page | Subpages (count) |
|---|---|---|---|---|---|
| `00` | 1 | `0A` | 18 | `13` | 7 |
| `01` | 10 | `0B` | 18 | `14` | 3 |
| `02` | 18 | `0C` | 1 | `15` | 3 |
| `03` | 18 | `0D` | 1 | `16` | 1 |
| `04` | 1 | `0E` | 2 | `17` | 1 |
| `05` | 1 | `0F` | 18 | `18`,`19` | 0 (skipped) |
| `06` | 18 | `10` | 18 | `1A`..`1D` | 1 each |
| `07` | 18 | `11` | 18 | `1E` | 19 |
| `08` | 19 | `12` | 19 | | |
| `09` | 9 | | | | |

Subpages are numbered from `00`. Pages `1F..25` (`B0` family, v-manage) and `26..28` (`C0`, f-manage) exist in the
original's write dispatch but were never read on the wire (Derived, §11).

### 5.4 Reply → `.EM2` image projection — Confirmed for almost all pages

Each reply is placed into the `.EM2` snapshot by "family" (`rev16` = swap each 16-bit word wire→file, `rev32` = swap
each 32-bit word). Page base addresses (file offsets, from `emu_client.em2.PAGE_BASES`):

| Page | Base | Page | Base | Page | Base | Page | Base |
|---|---|---|---|---|---|---|---|
| `00` | `0000` | `08` | `0C88` | `10` | `1880` | `17` | `220C` |
| `01` | `0080` | `09` | `0EF0` | `11` | `1AEC` | `1A` | `2246` |
| `02` | `0244` | `0A` | `1018` | `12` | `1D58` | `1B` | `2286` |
| `03` | `04B0` | `0B` | `1284` | `13` | `1FC0` | `1C` | `22C6` |
| `04` | `071C` | `0C` | `14F0` | `14` | `20A8` | `1D` | `230E` |
| `05` | `0764` | `0D` | `1538` | `15` | `2138` | `1E` | `2358` |
| `06` | `07B0` | `0E` | `1580` | `16` | `21C4` | | |
| `07` | `0A1C` | `0F` | `1614` | | | | |

Projection families:

| Family | Pages | Rule |
|---|---|---|
| Single raw block | `00` | copy `0x14` bytes to `base+0x26` |
| Dedicated packers | `01` | subpages `00..09`, fixed offset/length table (`PAGE01_BOUNDS`) mixing raw bytes and swapped words |
| **Generic map page** | `02 03 06 07 0A 0B 0F 10 11 1E` | see below |
| One `rev16` block | `04 0C 0D 16 1A 1B 1C 1D` (`0x40` bytes), `05` (`0x44`) | one contiguous block at `base` |
| Contiguous `0x20` blocks | `08`, `09`, `12`, `13` | subpage `n` → `base + n*0x20`, `rev16`; max subpage `12`/`08`/`12`/`06` |
| Composite | `0E 14 15 17` | combination of `rev16`, `rev32` and raw spans |

**Generic map page** (this is what every tuning map uses), payload sizes are exact:

| Subpage | Payload | File destination | Transform |
|---|---|---|---|
| `00` | `0x20` | `base+0x00` — column axis, 16 × int16 | `rev16` |
| `01` | `0x42` | first 2 bytes → `base+0x20` (padding word); remaining `0x40` → `base+0x24` — row axis, 16 × int32 | `rev16` / `rev32` |
| `02..11` | `0x20` each | `base + 0x24 + subpage*0x20` — data row `subpage-2` (16 × int16) | `rev16` |
| `12` | `0x08` | `base+0x264` | raw (only pages with 19 subpages) |

So data row `r` (0..15) lives in **subpage `r+2`**, at file offset `base + 0x64 + r*0x20`.

Known gap: runtime variants of page `1E` subpages `03..05` do not project cleanly onto a static file image
(runtime drift). Do not treat them as file content (Partial).

## 6. Map writes (`Cmd0 = 03`)

### 6.1 Frame — Confirmed

```
A0 | len | 03 | 00 | page | subpage | cell0_hi cell0_lo … cell15_hi cell15_lo | ck
```

* `len = datalen + 7` (whole frame incl. checksum). A 16-cell map row: `datalen = 0x20` → `len = 0x27` → header
  `A0 27 03 00 …` (the family seen as `A0 27 03` in captures).
* Cells are **int16 big-endian** on the wire. `0xFFFF` = "unused cell".
* `Cmd1` is always `00` (no begin/commit opcode).
* **Row `r` of a map → subpage `r+2`** (same numbering as reads, §5.4). One frame per row.
* **50 of 50 write frames captured from the original software (pages `06` sub 3-5, `07` sub 2-17, `1E` sub 2-18) are byte-identical to our builder's output.**
* Illustrative frame built with our builder (row 0 of page `06`, every cell = `0064` = 10.0 %, not a capture):
  `a0 27 03 00 06 02` + `0064`×16 + `12`.

### 6.2 Which pages are validated

| Map id | Page | Write status |
|---|---|---|
| Injector adjustment P (I/J Map1) | `06` | **Confirmed** byte-identical vs original |
| Injector adjustment Q (I/J Map2) | `07` | **Confirmed** byte-identical vs original |
| Airflow adjustment | `02` | Derived from the read projection (inverse) — read back to verify |
| A/F target | `0A` | Derived — read back to verify |
| Ignition adjustment P / Q | `10` / `11` | Derived — read back to verify |
| Data-sampling map | `1E` | Frame format **confirmed** (the original software writes it), but Reborn never writes it: it holds measured values |

Axis subpages (`00`, `01`) have different payload sizes (`0x20`, `0x42`); `datalen` is not always `0x20`, so the
frame-length signature varies per subpage. Our client only writes data rows `02..11`; axis writes are Derived only.

### 6.3 Behaviour — Confirmed on hardware

* **The box applies a written map only after the throttle moves** (an internal latch). This is not a bug in the frames.
* Our writer pauses the live poll, sends the row frames with ~8 ms between them, then resumes. Writes and the live
  poll share the same bulk pipe, so writing while the poll loop runs can lose a frame.
* The original "Export data to main unit" is an **ACK-driven state machine**: one frame per box acknowledgement.
  RX opcodes `20` (map write OK), `21` (compare OK) and `23` (map clear) are registered in its dispatch table, but
  their exact meaning is inferred from log strings (Derived). Our client does not wait for ACKs; **read the page back**
  to verify.
* The exact `map clear` frame is unknown. Write-side `Cmd0` family: `03` write, `04` read, `05` compare (Derived).

### 6.4 Original write routing (Derived, from decompilation)

| Page range | Frame type | Subsystem |
|---|---|---|
| `00..1E` | `A0` | e-manage (main unit) |
| `1F..25` | `B0` | v-manage |
| `26..28` | `C0` | f-manage |

Per-page subpage counts for `1F..25` are `[18,18,18,18,3,3,3]` and for `26..28` `[18,18,8]`.

## 7. Live runtime data

### 7.1 Frame — Confirmed

After an extended poll the box streams long frames: `A2 DD 08 <cmd1> <payload 216 bytes> <ck>` (`DD` = 221 bytes total).

| Payload offset | Size | Content |
|---|---|---|
| `0..1` | 2 | `sequence_word0` (BE; meaning not established) |
| `2..3` | 2 | `sequence_word1` (BE; meaning not established) |
| `4..215` | 212 | **106 slots × int16, big-endian, signed** |

Invalid/no-data marker in a slot: **`-4096`** (`F000`). Never present it as a real value.

### 7.2 Slot → channel mapping — **partial; read this carefully**

Channel IDs are the logger's IDs `1101..1221` (documented catalog; `1101..1177` and `1182..1210` are the 106 stored
ones, `1178..1181` and `1211..1221` are documented but not in the record). The slot order of the **live** frame is
**not** the fixed documented order. Hardware-confirmed slots (ground-truthed against the original software's on-screen
values on one vehicle configuration):

| Channel | ID | Live slot | Scale | Unit | Status |
|---|---:|---:|---|---|---|
| Engine speed | 1101 | 0 | ×1 | rpm | Confirmed |
| Airflow adjustment | 1102 | 1 | ×0.1 | % | Partial (correlation) |
| Throttle position | 1103 | 2 | ×0.1 | % | slot present; flagged "no sensor wired" on the test car, do not trust |
| Airflow input (MAF/MAP voltage) | 1104 | 3 | ×0.01 | V | Confirmed (**not** ×0.001) |
| Injector input duration | 1109 | 6 | ×0.1 | ms | Confirmed |
| Injector input duty | 1110 | 7 | ×0.1 | % | Confirmed |
| Injector output duration | 1111 | 8 | ×0.1 | ms | Confirmed |
| Injector output duty | 1112 | 9 | ×0.1 | % | Confirmed |
| I/J adjustment map (applied) | 1113 | 10 | `% = raw×0.1 − 5.0` | % | Confirmed on one setup |
| Ignition adjustment (map) | 1117 | 14 | ×0.1 | deg | Partial |
| Charge efficiency | 1120 | 15 | ×1 | % | Partial |
| A/F meter (wideband 0–5 V input) | 1141 | 22 | ×0.01 | λ | Confirmed on one setup (raw ≈109 → 1.09 λ) |
| Ignition timing | 1123 | 29 | ×0.1 | deg | Confirmed (negative = retard) |

Notes:

* **I/J adjustment (1113)**: with a uniform map, 33 → raw 380, 22 → 270, 15 → 200, i.e. `raw = map% × 10 + 50`. The
  constant `+50` was observed on a car whose injector size setting differs from the stock value; whether it depends
  on that setting is **Hypothesis**. The `.LG2` file stores the same channel as `raw/10` with **no** offset.
* **A/F (1141)**: its scale depends on the A/F-meter configuration stored in the `.EM2` (custom-sensor min/max). The
  `.LG2` ground-truth override is ×0.1 ("A/F ×10"), the live frame on the test setup was ×0.01 (λ). Always derive from
  the box's sensor setup rather than hard-coding.
* **Slot layout**: every confirmed live slot above (0,1,2,3,6,7,8,9,10,14,15,22,29) coincides with the per-file
  `code_table` of the reference `.LG2` (§9), and **not** with the fixed ID order (which would put the A/F meter at slot 40,
  where it reads 0). **Hypothesis**: the live record is laid out according to the logger channel selection configured
  in the box. Verify on your own setup by dumping all 106 raw slots while changing one input.
* Slots 4, 5 and the rest are unmapped here.

## 8. `.EM2` calibration file

`.EM2` is a **fixed-size, headerless** concatenation: total **`0x337C` bytes** (Confirmed, decompiled load/save).

| File range | Size | Content |
|---|---|---|
| `0000..272F` | `0x2730` | e-manage snapshot (everything the A0 pages project into) |
| `2730..2F2F` | `0x0800` | tail 1 (v-manage persistence, magic `vcon` at `2730`), opaque |
| `2F30..337B` | `0x044C` | tail 2 (f-manage persistence, magic `gfc@` at `2F30`), opaque |

Rules: a writer must emit the full `0x337C` bytes and **preserve undecoded regions byte for byte**. Do not build a
`.EM2` by concatenating raw USB payloads: the file is the app's local image, the USB writer applies its own transform.
Map-select checkboxes and trace colours are **not** stored in the file (Confirmed negative).

### 8.1 16×16 map page layout (little-endian in the file) — Confirmed

| Offset from `base` | Size | Content |
|---|---|---|
| `+0x00` | 16 × int16 | **column axis** = rpm (raw = rpm) |
| `+0x20` | 2 × int16 | padding (0, 0) |
| `+0x24` | 16 × int32 | **row axis**, value / 1000 (e.g. `2000` = 2.00 V, `2800` = 2.8 PSI) |
| `+0x64` | 256 × int16 | **data**, row-major `cells[row][col]`, **displayed = raw / 10** |

* `0xFFFF` (int16 = −1) = unused cell. A map of all `FFFF` is unused.
* Axes are stored in the file and vary with the car and the P/Q selection: **read them, do not hard-code them.**
* P and Q map pairs share the rpm column axis; only the row axis differs (P = voltage, Q = pressure).
* A map page spans `0x264` bytes (`0x64` header + `0x200` data).

### 8.2 Map catalogue (the 7 maps visible in the original UI)

| Map | Page | Base | Row axis | Value unit |
|---|---|---|---|---|
| Airflow Adjustment | `02` | `0244` | volts | % |
| Injector Adjustment P (I/J Map1) | `06` | `07B0` | volts | duty % |
| Injector Adjustment Q (I/J Map2) | `07` | `0A1C` | PSI | duty % |
| A/F Target | `0A` | `1018` | volts | A/F |
| Ignition Adjustment P (Map1) | `10` | `1880` | volts | deg |
| Ignition Adjustment Q (Map2) | `11` | `1AEC` | PSI | deg |
| Data Sampling (A/F) | `1E` | `2358` | volts | A/F — **measured**, cell `0` = "not sampled" |

Traps: the rpm axis `500, 1000 … 8000` is duplicated at other bases (`04B0`, `071C`, `0C88`, `0EF0`) as templates;
only the bases above carry a valid row axis **and** a `0x200`-byte data block. Pages `03`/`09` are axis templates with
no data. Page `08` (`0C88`) is a real 16×16 **but a different layout** ("contiguous `0x20`"): column axis int16 at
`+0x00` (rpm), row axis int16 at `+0x20` (raw, load/throttle %, no ÷1000), data int16 at `+0x40`; it is empty in every
sample and its value scale is unconfirmed. Do not read it with the generic reader.

### 8.3 Scalar parameters (page `01`, file range `0080..023C`) — Confirmed vs original UI

int16 little-endian unless noted. Selection:

| Field | Offset | Encoding |
|---|---|---|
| Engine size | `0082` | int16, cc |
| Crank angle type | `0088` | ASCII string (name from `crank.dat`) |
| Airflow meter type | `0090` | u8 enum: 0 hot-wire, 1 pressure, 2 flap, 3 Karman (Partial) |
| Number of cylinders | `0092` | u8 |
| Airflow meter spec | `0097` | u8 **id** into `afc_sw.dat` (ids sparse, e.g. `A0` = MZ_HW-1) |
| Engine code | `009D` | ASCII string (preset name) |
| Throttle MIN / MAX | `00D8` / `00DC` | int16 / 100 → V |
| Anti-stall ON temperature | `0100` | int16 / 10 → °C |
| A/F option range low / high | `010C` / `010E` | int16 / 100 |
| Warning rpm | `0168` | int16, rpm |
| A/F-target: water temp high / start time / feedback cycle / feedback amount | `017A` / `017C` / `017E` / `0180` | int16: °C / s / ms / (÷10 → %) |
| A/F-target: rpm start | `0184` | int16, rpm |
| Injector size before / after | `01C4` / `01CC` | int16, cc/min |
| Ignition cut start / rpm / shift-up | `01EA` / `01EC` / `01EE` | int16 |
| Main-logger cycle | `0218` | int16, ms (`20` = 50 Hz) |
| Main-logger channel codes | `021B..0222` | 8 × u8, channel ID = `1100 + code` |
| A/T shift block | `022C..023A` | int16 rpm / ms / % |
| Upper T.P. sampling | `25BE` | u8 (isolated by A/B diff) |

The full list (and the `.dat` enum tables) is in the French RETEX; further fields (RPM signal type, analog-input
mode, knock, off-set angle) are **Hypothesis / undecoded**. The "K6A (DENSO)" pressure-sensor preset is hard-coded in
the original executable and exists in no data file.

## 9. `.LG2` datalog file (v3)

Reference file: 50 Hz, 31 869 samples. All multi-byte fields little-endian. Confirmed unless stated.

| Range | Size | Content |
|---|---|---|
| `0000..0001` | u16 | `cycle_ms` (global fixed period; `20` = 50 Hz). **No per-sample timestamps**: duration = `cycle_ms × sample_count` |
| `0002..0003` | u16 | reserved |
| `0004..0007` | u32 | `sample_count` |
| `0008..0013` | 6 × u16 | date/time (year, month, day, hour, minute, second) |
| `0014` | u8 | format version (`3`) |
| `0015..002B` | | reserved (zero) |
| `002C..0073` | 72 bytes | `code_table[72]`: slot → channel; **channel ID = `1100 + code`** for `code > 0` |
| `0074..00BB` | 72 bytes | `order_table[72]`: display order (slot indices, `FF`-terminated) |
| `00BC..014B` | | reserved (zero) |
| `014C..054B` | 256 × u32 | `COLORREF` palette for trace colours |
| `0550..0D4F`, `0D50..154F` | `0x800` each | display-profile blocks, `float32` pairs indexed by channel code (field meaning Partial) |
| `14BC..EOF` | `sample_count × 212` | records: **106 × int16 little-endian**, invalid = `-4096` |

* Header size is `0x14BC`; expected file size = `0x14BC + sample_count × 212`.
* **The record has no fixed channel order**: slot `i` holds channel `1100 + code_table[i]`. Always resolve through the
  header. (The French library page `LG2_Format_V3.md` still describes a fixed `1101..1177, 1182..1210` order — see §13.)
* Known scalings (displayed = raw × factor): rpm ×1; throttle position ×0.1; I/J durations/duty ×0.1; ignition timing
  ×0.1 (deg); I/J adjustment map ×0.1 (%); charge efficiency ×1; A/F meter ×0.1 on the reference setup (config
  dependent); voltages/pressures nominally ×0.001 (Partial); temperatures/frequencies ×1. Unconfirmed channel families stay raw.
* Channels `1219..1221` (computed A/F values) exist in UI resources but are **not** in the record.
* Side tables of the PC software: `em2_scale.def` (18 records × `0x120` bytes, scaling classes), `af.dat`
  (9 A/F sensor presets, 3 × u16 each: selector, min, max), `air_*.idx`, `PR_kPa_table.def` (not decoded).

## 10. Log reads (`Cmd0 = 08`) — Partial

Explicit log request (our builder): `A0 0A 08 00 <kind u16 BE> <index u16 BE> <reserved 00> <ck>`.

Reply parsing in our client (Derived): payload `0..1` record kind, `4..5` current index, `6..7` total, `8..15` eight
channel IDs, `16..23` eight raw bytes, `24..39` eight scaled u16 (BE).

Hardware result: the box answers synchronously and validly, **but every reply was zero in the tested window**;
non-zero `cmd0 = 08` traffic only appeared as the long live frames after an extended poll (§7). Do not equate the
explicit `A0 0A 08` request with the live stream. The semantic of other `kind/index` pairs is open. Note that
`cmd0 = 08` therefore means two things: the explicit log request/reply (`A0 0A 08 …`) and the 221-byte live
runtime frame (`A2 DD 08 …`).

## 11. Frame families `B0` / `C0` (v-manage / f-manage) — Derived only

The decompiled original has complete builders for type `B0` (pages `1F..25`, v-manage) and `C0` (pages `26..28`,
f-manage), structurally identical to `A0` (only type and source buffer differ), and its RX parser accepts
`B1/B2/C1/C2`. **No capture of any `B0`/`C0`/`B1`/`B2`/`C1`/`C2` frame exists.** Apparent `b0`/`c0` bytes in
traces are payload or checksum bytes. Treat this family as unverified; the planned minimal capture is described in
`60_Scenarios_Operationnels/Capture_Ciblee_B0_C0.md`.

## 12. Legacy Windows stack and the x64 bridge

Original stack: `eManagerII.exe` (32-bit MFC) → `EmgUsb.dll` (thin wrapper, `EMGUSB_*`) → `SiUSBXp.dll`
(USBXpress user-mode API, `SI_*`) → `emng2usb.sys` / `SiLib.sys` (kernel driver, INF binds `USB\VID_0D89&PID_0301`,
service `EMNG2USB`). The only supported OSes are 32-bit Windows (98 … 7).

* `EmgUsb.dll` does **no EMU framing**: it finds the device by product string `e-Manage2 USB Device`,
  `SI_Open → SI_FlushBuffers(1,1) → SI_SetBaudRate`, then relays raw read/write/queue calls. `EMGUSB_SetBaudrate` only
  updates a cached value re-applied at next open. `EMGUSB_Open` returns `0xFFFFFFFF` for "no device" but `0` for a
  failure after a product match — a legacy fragility.
* `SiUSBXp.dll` keeps read/write timeouts **per thread (TLS)**, not per handle. Return codes: `0` ok, `1` bad handle,
  `2` read IOCTL failed, `3` read timeout, `4` write failure/timeout, `6` precondition, `7` bad length, `8` TLS /
  `DeviceIoControl` failure, `9` bad baud/divisor, `FF` enumeration empty.
* Kernel IOCTLs seen from user mode: `222080` read, `222084` RX queue depth, `222088` flush, `22208F` reset.
* **Bridge** (`bridge_emgusb/`): a drop-in 32-bit `EmgUsb.dll` (Zig-built) exporting the `EMGUSB_*` calls and forwarding
  them over `127.0.0.1:28031` to a Python+PyUSB broker that exposes a FIFO RX queue. The original EXE then runs on
  Windows 10/11 x64 against the real box: it sends `A0 11 01`, polls, and issues `A0 07 04` reads (Confirmed). The
  original's installer self-repair key path must be kept published, or repair pop-ups appear when opening some map views.
  The bridge and the Python client cannot own the box simultaneously.

## 13. Open questions and doc/code discrepancies

Open protocol questions (priority order from the RE backlog):

1. Canonical meaning of poll selector `01` and the UI path that sets it (INC-001).
2. Write acknowledgement semantics (`20/21/23`), map-clear frame, and the page `1E` subpages `03..05` (INC-002/003).
3. First wire capture of `B0` / `C0` frames (INC-004).
4. Best driver rebinding for a modern host (INC-009).
5. Live slot layout in general (Hypothesis in §7.2), meaning of the live frame's two sequence words, period byte `64`
   and the connect `angle` byte.
6. Content of explicit `A0 0A 08` log reads with other `kind/index` values.
7. `.EM2`: opaque tails, remaining parameter fields, page `08` scale, full semantic of page `01` blocks.
8. `.LG2`: float display-profile blocks, `air_*.idx`, `PR_kPa_table.def`.
9. Firmware / bootloader protocol (not investigated).

Discrepancies found between the French docs and the code/hardware results (code and hardware win in this file):

| Topic | French doc | Code / hardware | Used here |
|---|---|---|---|
| `.LG2` record channel order | `LG2_Format_V3.md`: fixed `1101..1177, 1182..1210` | `lg2.py` comments + handoff: order comes from the header `code_table` | header-driven |
| "Idx live" table in `Catalogue_Constantes_Logger.md` | lists fixed indices (e.g. ignition `22`, A/F `40`) | live hardware: A/F at slot `22`, ignition at `29` | hardware |
| A/F (1141) scale | factor `0.001`, "partial" | `.LG2` ×0.1, live ×0.01 (config dependent) | code/hardware |
| Write frame validation | W08 doc: byte-identity "not yet validated", write kept previewed | 50/50 original write frames identical to builder (pages `06`, `07`, `1E`) | hardware |
| `frames.py` docstring | says write frames are "NOT yet capture-validated" | `hardware.py` says validated byte-identical | confirmed for `06`, `07`, `1E` |
| Pages byte-confirmed | — | `hardware.py`: `06`, `07`, `1E` | `06`, `07`, `1E` (Reborn never writes `1E`) |
| Connect model code | request carries `0232` (default in code) | box replies `0233` | both reported |
| Reference `.LG2` size | doc quotes `0x672000` | `0x14BC + 31869 × 212 = 0x672C40` | formula |
| Max packet size | — | client default `512`, overwritten by descriptor (`64` on this device) | 64 |

## 14. Pointers

French source documents (relative links):

| Topic | Document |
|---|---|
| Library index | [`INDEX.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/INDEX.md) |
| Frame + checksum | [`Format_De_Trame_Et_Checksum.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/30_Protocole_EMU/Format_De_Trame_Et_Checksum.md) |
| Session / state machine | [`Session_A0_Minimale.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/30_Protocole_EMU/Session_A0_Minimale.md) |
| Polling and read scheduling | [`Polling_Et_Scheduling_Des_Lectures.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/30_Protocole_EMU/Polling_Et_Scheduling_Des_Lectures.md) |
| Write serializer (`Cmd0 = 03`) | [`Serializer_Write_Cmd0_03_Et_Dispatch_A0_B0_C0.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/30_Protocole_EMU/Serializer_Write_Cmd0_03_Et_Dispatch_A0_B0_C0.md) |
| RX dispatch | [`RX_Dispatch_Minimal_Et_Bornes_W01.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/30_Protocole_EMU/RX_Dispatch_Minimal_Et_Bornes_W01.md) |
| USBXpress shim / timeouts / driver / bridge | [`EmgUsb_Shim_USBXpress.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/20_Transport_Legacy/EmgUsb_Shim_USBXpress.md), [`SiUSBXp_Timeouts_Et_Codes.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/20_Transport_Legacy/SiUSBXp_Timeouts_Et_Codes.md), [`Package_Driver_Legacy_Et_Bypass_Moderne.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/20_Transport_Legacy/Package_Driver_Legacy_Et_Bypass_Moderne.md), [`Pont_EmgUsb_X64_Vers_Logiciel_Original.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/20_Transport_Legacy/Pont_EmgUsb_X64_Vers_Logiciel_Original.md) |
| `.EM2` binary model / map decoding / read projection | [`Modele_Binaire_EM2.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/40_Formats_Offline/Modele_Binaire_EM2.md), [`EM2_Cartes_Decodage_RETEX.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/40_Formats_Offline/EM2_Cartes_Decodage_RETEX.md), [`Projection_A1xx04_Vers_Image_EM2.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/40_Formats_Offline/Projection_A1xx04_Vers_Image_EM2.md) |
| `.LG2` / logger constants | [`LG2_Format_V3.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/40_Formats_Offline/LG2_Format_V3.md), [`Catalogue_Constantes_Logger.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/40_Formats_Offline/Catalogue_Constantes_Logger.md) |
| Observed original session, hardware validation ladder, `B0/C0` capture plan | [`Session_Observee_Connexion_Import_Export.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/60_Scenarios_Operationnels/Session_Observee_Connexion_Import_Export.md), [`Validation_Materielle_Moderne_Probe_Live_Import_Web.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/60_Scenarios_Operationnels/Validation_Materielle_Moderne_Probe_Live_Import_Web.md), [`Capture_Ciblee_B0_C0.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/60_Scenarios_Operationnels/Capture_Ciblee_B0_C0.md) |
| Active unknowns | [`Inconnues_Actives_Et_Suites_De_Verification.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/90_Annexes_Preuve/Inconnues_Actives_Et_Suites_De_Verification.md) |
| `.LG2` channel-order correction | [`handoff_lg2_channel_mapping_fix.md`](notes/handoff_lg2_channel_mapping_fix.md) |

Code (constants in the code win over prose):

| Topic | File |
|---|---|
| Framing, builders, connect/poll/read/log constants | [`rebuild_client/src/emu_client/protocol.py`](rebuild_client/src/emu_client/protocol.py) |
| Session state machine | [`rebuild_client/src/emu_client/session.py`](rebuild_client/src/emu_client/session.py) |
| PyUSB transport, vendor init, stream reassembly | [`rebuild_client/src/emu_client/transport.py`](rebuild_client/src/emu_client/transport.py) |
| Read-reply → `.EM2` projection, `PAGE_BASES` | [`rebuild_client/src/emu_client/em2.py`](rebuild_client/src/emu_client/em2.py) |
| `.LG2` parser | [`rebuild_client/src/emu_client/lg2.py`](rebuild_client/src/emu_client/lg2.py) |
| Live frame parser | [`rebuild_client/src/emu_client/realtime.py`](rebuild_client/src/emu_client/realtime.py) |
| Write-frame builder | [`reborn_app/backend/frames.py`](reborn_app/backend/frames.py) |
| Hardware link: download list, write pages, live slot map | [`reborn_app/backend/hardware.py`](reborn_app/backend/hardware.py) |
| `.EM2` decoder: map specs, scalar parameters | [`reborn_app/backend/em2_decode.py`](reborn_app/backend/em2_decode.py) |
| x64 bridge | [`bridge_emgusb/`](bridge_emgusb/README.md) |
