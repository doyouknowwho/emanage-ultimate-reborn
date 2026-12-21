# e-Manage Ultimate Reborn

Open reverse-engineering of the **GReddy e-Manage Ultimate (EMU)** piggyback engine-management unit, and a modern Windows 10/11 x64 replacement for its original PC software.

The original software (`eManagerII.exe`) only runs on 32-bit Windows (98 to 7) because its USB driver is 32-bit only. If you still own an EMU and a modern PC, this repository explains how the box talks, and gives you working code to read maps, write maps and log in real time.

> 🇫🇷 Le projet a été mené en français : la librairie RE et les notes sont en français, le code et ce README en anglais. Résumé : protocole USB du boîtier décodé, lecture et écriture des cartos validées sur le vrai boîtier, datalog live, formats `.EM2`/`.lg2` décodés, et un logiciel PC moderne (Windows x64) qui remplace l'original.

**Not affiliated with GReddy / Trust.** No GReddy file is included: no binary, no driver, no raw decompiled code. Everything here is our own notes, captures and code, written for interoperability with hardware we own.

---

## What works (validated on real hardware)

| Area | Status |
|---|---|
| USB access on Windows x64 | ✅ PyUSB opens the box directly (`VID 0D89 / PID 0301`, bulk EP `0x01` OUT / `0x81` IN, 64-byte packets) — even with the Silicon Labs USBXpress driver still installed, no Zadig needed |
| Handshake | ✅ `connect` frame replayed from capture; box answers model `0233`, firmware `10222` |
| Reading the full calibration | ✅ every map page requested explicitly, projected into a `.EM2` image (`0x337C` bytes) in ~1.7 s |
| Live data | ✅ extended poll, 106 runtime channels (RPM, airflow voltage, λ, duty cycle…) |
| Writing maps (`Cmd0 = 03`) | ✅ 50/50 write frames captured from the original software are **byte-identical** to our builder |
| `.EM2` calibration files | ✅ maps + main scalar parameters decoded, read & write |
| `.lg2` log files | ✅ decoded; experimental export |
| Original software on x64 | ✅ through a drop-in `EmgUsb.dll` shim + Python USB broker (`bridge_emgusb/`) |

Not everything is known: open questions are tracked in
[`EMU REVERSE ENGINEERING - librairie/90_Annexes_Preuve/Inconnues_Actives_Et_Suites_De_Verification.md`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/90_Annexes_Preuve/Inconnues_Actives_Et_Suites_De_Verification.md).

## The protocol in one screen

Every frame, both directions:

```
[Type] [Length] [Cmd0] [Cmd1] [Data ...] [Checksum]
```

- `Type`: `A0` host → box; `A1` box → host (`A2`, `B1`, `B2`, `C1`, `C2` also accepted on receive).
- `Length`: **one byte, total frame length**, checksum included.
- `Checksum`: `sum(frame[0 .. Length-2]) mod 256`.

Example: `A1 05 06 80 2C` → `A1 + 05 + 06 + 80 = 0x12C` → `2C`.

Captured handshake (ground truth):

```
TX a01101004130323332a13200000000008d
RX a11101003032333327ee00000000000090
```

Map write (`Cmd0 = 03`): `A0 len 03 00 page subpage <16 cells, int16 big-endian> checksum`. A 16×16 map row `r` is sent as sub-page `r + 2`.

| Map | Page |
|---|---|
| Airflow adjust | `0x02` |
| Injection (I/J) adjust map 1 / 2 | `0x06` / `0x07` |
| A/F target | `0x0A` |
| Ignition adjust map 1 / 2 | `0x10` / `0x11` |

⚠️ The box only applies a written map after the throttle moves (internal latch). This is not a bug.

**Full English reference: [`PROTOCOL.md`](PROTOCOL.md)**. It covers USB, framing, session, reads, writes, live channels, the `.EM2`/`.lg2` formats and the open questions, with each fact marked Confirmed, Derived or Hypothesis.

The detailed French library with all the evidence is in [`EMU REVERSE ENGINEERING - librairie/`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/).

## Repository map

| Folder | What it is |
|---|---|
| [`EMU REVERSE ENGINEERING - librairie/`](EMU%20REVERSE%20ENGINEERING%20-%20librairie/) | **Start here.** The structured RE documentation: PC app, USB transport, protocol, file formats, UI ↔ runtime ↔ file mapping, step-by-step scenarios, evidence. |
| [`rebuild_client/`](rebuild_client/) | Clean-room Python client (`emu_client`): framing, handshake, polling, map reads, log reads, session state machine, `.EM2` projector, mock + PyUSB transports, tests. |
| [`reborn_app/`](reborn_app/) | The new desktop software: pywebview + Svelte. 2D/3D map editor, live logger, A/F sampling and injection auto-correction, `.EM2` save, direct box read/write, MCP server for AI assistants (every change goes through an approval popup). |
| [`bridge_emgusb/`](bridge_emgusb/) | Run the **original** `eManagerII.exe` on Windows x64: replacement `EmgUsb.dll` (C, built with Zig) forwarding to a Python/PyUSB broker over TCP. Also used to sniff and annotate every frame live. |
| [`captures_usb/`](captures_usb/) | USB capture (Wireshark/USBPcap, filtered on the EMU) of a connect / import / export / map-edit session. The timed narration is in [`notes/transcripts/`](notes/transcripts/). |
| [`scripts/`](scripts/) | Ghidra export scripts, USB capture analysis, timeline correlation, `.EM2` / `.lg2` decoders, live bridge log annotator (`decode_usb_log.py`). |
| [`notes/`](notes/) | Working notes, hardware test reports, deliverables (capture ↔ action correlation tables). |
| [`vscode-em2-viewer/`](vscode-em2-viewer/), [`vscode-lg2-viewer/`](vscode-lg2-viewer/) | VS Code extensions to open `.EM2` and `.lg2` files. |
| [`companion_app/`](companion_app/) | Earlier AI-companion prototype (superseded by the MCP server in `reborn_app/`). |
| [`docs/`](docs/), [`.github/`](.github/), [`SETUP_RE_VSCODE.md`](SETUP_RE_VSCODE.md) | Design docs, agent prompts used during RE, Ghidra + GhidraMCP setup. |

## Quick start

Requirements: Windows 10/11 x64, Python 3.11+, the box on USB.

```powershell
python -m venv .venv
.\.venv\Scripts\pip install pyusb pywebview

# Offline tests (no hardware)
.\.venv\Scripts\python -m unittest discover -s rebuild_client/tests -t rebuild_client

# Least intrusive first: open the device, send nothing
.\.venv\Scripts\python rebuild_client\run_probe_transport.py
# Handshake + poll
.\.venv\Scripts\python rebuild_client\run_probe_session.py
# Live dashboard at http://127.0.0.1:8765/
.\.venv\Scripts\python rebuild_client\run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8765

# The desktop app, from sources (frontend: cd reborn_app/frontend; npm install; npm run build)
cd reborn_app; ..\.venv\Scripts\python run_app.py
```

Logos and icons are not included because they are GReddy / e-Manage branding. Before building the `.exe` (`reborn.spec` expects `reborn_app/assets/icon.ico`) or the bridge launcher (`bridge_emgusb/launcher/app.ico`), put any icon of your own at those paths. The app runs without `frontend/public/brand.png` and `logo.png`.

If PyUSB can't find a backend, install `libusb` (for example `pip install libusb-package`) or switch the device to WinUSB with Zadig.

Only **one** program can own the box at a time: don't run the live monitor and the bridged original software together.

## Safety

This box drives fuel and ignition on a running engine.

- Reading is safe. Writing changes your engine's behaviour immediately (after the throttle latch).
- Keep a `.EM2` backup of your calibration before any write.
- Tune with a wideband λ sensor, by small damped steps, never ignition without knock detection you trust.
- You use this at your own risk. No warranty.

## How it was done

Ghidra 12 + GhidraMCP on `eManagerII.exe`, `EmgUsb.dll` and `SiUSBXp.dll`; Wireshark/USBPcap captures with a spoken, time-stamped narration of every click; correlation of captures against UI actions and `.EM2` diffs; then live validation through the x64 bridge, comparing our frames byte for byte with the original software's.

## License

Our code and documentation: [MIT](LICENSE). GReddy, e-Manage and eManagerII are trademarks of their owners.
