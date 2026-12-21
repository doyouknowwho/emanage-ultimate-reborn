r"""Live USB-frame annotator for the EmgUsb bridge log.

The bridge broker (rebuild_client/run_emgusb_bridge.py) sits between the original
eManagerII.exe and the box and logs every USB write/read as raw hex to
  notes/hardware_tests/emgusb_bridge_runtime.log
This script reads that log, decodes each frame against our known protocol, and writes a
human-readable annotated stream — so when you drive the original software (read maps, write
a cell, change a setting), we can SEE in real time what each action is on the wire and CONFIRM
the WRITE (Cmd0=03) encoding (the last unvalidated piece).

Usage (in a second terminal, while the bridge + original software run):
    & .\.venv\Scripts\python.exe scripts\decode_usb_log.py --follow
    & .\.venv\Scripts\python.exe scripts\decode_usb_log.py path\to\log         # one-shot
Options:
    --follow / -f     tail the log live
    --out FILE        also write the annotated stream to FILE (default: notes/hardware_tests/decoded_session.md)
    --writes-only     only print Cmd0=03 writes (the validation target)
"""
from __future__ import annotations

import argparse
import os
import re
import struct
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_ROOT / "rebuild_client" / "src"))

try:
    from emu_client.protocol import EmuFrame  # type: ignore
    from emu_client import em2 as _em2        # type: ignore
    _PAGE_BASES = getattr(_em2, "PAGE_BASES", {})
except Exception as exc:  # noqa: BLE001
    print(f"[!] impossible d'importer emu_client: {exc}", file=sys.stderr)
    EmuFrame = None  # type: ignore
    _PAGE_BASES = {}

_DEFAULT_LOG = _ROOT / "notes" / "hardware_tests" / "emgusb_bridge_runtime.log"
_DEFAULT_OUT = _ROOT / "notes" / "hardware_tests" / "decoded_session.md"

# matches the broker's log lines: "... tx len=39 hex=a027..." / "read len=8 hex=.." / "rx len=.. queue=.. hex=.."
_LINE_RE = re.compile(r"\b(tx|read|rx)\b.*?\blen=(\d+)\b.*?\bhex=([0-9a-fA-F]+)")

_CMD0 = {
    0x01: "CONNECT/handshake",
    0x03: "MAP WRITE",
    0x04: "MAP READ",
    0x06: "POLL",
    0x08: "LOG/telemetry",
}


def _dir_label(op: str) -> str:
    return "→ BOITIER" if op == "tx" else "← BOITIER"


def _region_for_page(page: int) -> str:
    base = _PAGE_BASES.get(page)
    return f"EM2 base 0x{base:04X}" if base is not None else "EM2 base ?"


def _decode_write(frame) -> str:
    """Cmd0=03 — the validation target. Decode page/subpage + 16-bit big-endian cells."""
    p = frame.payload
    if len(p) < 2:
        return "WRITE (payload trop court)"
    page, subpage = p[0], p[1]
    data = p[2:]
    cells = [int.from_bytes(data[i:i + 2], "big", signed=True) for i in range(0, len(data) - 1, 2)]
    cells_txt = " ".join(str(c) for c in cells[:16])
    return (f"**MAP WRITE** page=0x{page:02X} subpage=0x{subpage:02X} ({_region_for_page(page)}) "
            f"· {len(cells)} cellules: [{cells_txt}]  ← À CONFIRMER vs ton action")


def annotate(op: str, raw: bytes) -> str:
    head = " ".join(f"{b:02x}" for b in raw[:4])
    if EmuFrame is None:
        return f"{_dir_label(op)}  {head}…  (decodeur indispo)"
    try:
        frame = EmuFrame.from_bytes(raw)
    except Exception:
        # not a clean single frame (chunked read / partial) — show head only
        return f"{_dir_label(op)}  type=0x{raw[0]:02x} len={len(raw)}  {head}…  (trame non décodée)"
    name = _CMD0.get(frame.cmd0, f"cmd0=0x{frame.cmd0:02X}")
    base = f"{_dir_label(op)}  type=0x{frame.type_byte:02X} cmd0=0x{frame.cmd0:02X} cmd1=0x{frame.cmd1:02X} — {name}"
    if frame.cmd0 == 0x03:
        return base + "\n      " + _decode_write(frame)
    if frame.cmd0 == 0x04 and len(frame.payload) >= 2:
        return base + f" · page=0x{frame.payload[0]:02X} subpage=0x{frame.payload[1]:02X}"
    if frame.payload:
        return base + f" · payload[{len(frame.payload)}]={frame.payload[:12].hex()}…"
    return base


def _emit(out, text: str) -> None:
    print(text)
    if out is not None:
        out.write(text + "\n")
        out.flush()


def _process_line(line: str, out, writes_only: bool, counts: dict) -> None:
    mt = _LINE_RE.search(line)
    if not mt:
        return
    op, _length, hexs = mt.group(1), mt.group(2), mt.group(3)
    try:
        raw = bytes.fromhex(hexs)
    except ValueError:
        return
    cmd0 = raw[2] if len(raw) >= 3 else None
    if writes_only and cmd0 != 0x03:
        return
    counts[cmd0] = counts.get(cmd0, 0) + 1
    ts = line.split(" ", 1)[0] if " " in line else ""
    _emit(out, f"[{ts}] {annotate(op, raw)}")
    if cmd0 == 0x03:
        _emit(out, "")  # blank line after each write for readability


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Annotateur live des trames USB du bridge EmgUsb")
    ap.add_argument("log", nargs="?", default=str(_DEFAULT_LOG), help="fichier log du broker")
    ap.add_argument("-f", "--follow", action="store_true", help="suivre le log en direct")
    ap.add_argument("--out", default=str(_DEFAULT_OUT), help="fichier annoté en sortie")
    ap.add_argument("--writes-only", action="store_true", help="n'afficher que les écritures (Cmd0=03)")
    args = ap.parse_args(argv)

    try:  # the Windows console is cp1252; the arrows/accents below need UTF-8
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass

    log_path = Path(args.log)
    out = open(args.out, "w", encoding="utf-8") if args.out else None
    counts: dict = {}
    _emit(out, f"# Session USB décodée — {log_path}\n")
    if not log_path.exists():
        _emit(out, f"[i] en attente du fichier log… ({log_path})")

    try:
        if args.follow:
            pos = 0
            while True:
                if log_path.exists():
                    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                        f.seek(pos)
                        for line in f:
                            _process_line(line, out, args.writes_only, counts)
                        pos = f.tell()
                time.sleep(0.3)
        else:
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    _process_line(line, out, args.writes_only, counts)
            _emit(out, "\n## Résumé")
            for c0, n in sorted(counts.items(), key=lambda kv: -kv[1]):
                label = _CMD0.get(c0, f"0x{c0:02X}" if c0 is not None else "?")
                _emit(out, f"  - {label}: {n} trames")
    except KeyboardInterrupt:
        _emit(out, "\n[arrêt]")
    finally:
        if out is not None:
            out.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
