"""Reborn backend core — single source of truth for the desktop app and (later) MCP.

Holds the currently-loaded calibration plus a mutable WORKING BUFFER of its maps so
edits (from the UI or, later, from MCP proposals) accumulate with undo/redo before
being persisted/exported. Read decode is delegated to em2_decode. Hardware session +
gated writes arrive in later lots.
"""
from __future__ import annotations

import copy
import glob
import json
import os
import sys

from . import em2_decode, em2_encode, frames, logs
from .approvals import ApprovalManager
from .hardware import HardwareLink
from .sampling import SamplingManager
from .telemetry import CaptureManager

_PREFERRED_SAMPLE_HINT = "mazda 626 e85 550cc"
_MAX_HISTORY = 100

# Software-only maps: live in the working buffer and are fully editable, but are NEVER written
# to the .EM2 file or the box (em2_encode/_MAP_PAGE only know MAP_SPECS ids, so they are skipped
# automatically). They are persisted in a sidecar (reborn_logs/sw_maps.json) keyed by id, and
# re-axised onto the current sampling reference grid each time. `sw_lambda_target` is the custom
# λ target the auto-tuner compares the measured sampling grid against — distinct from the box's
# `af_target` closed-loop map (which is out of scope for this no-sensor car).
_SW_MAP_SPECS = {
    "sw_lambda_target": {
        "name": "Cible λ (logiciel)", "group": "Échantillonnage",
        "row_unit": "V", "value_unit": "λ", "value_scale": 0.01,
    },
}


def _recompute(m: dict) -> None:
    vmin = None
    vmax = None
    filled = 0
    for row in m["cells"]:
        for v in row:
            if v is None:
                continue
            filled += 1
            vmin = v if vmin is None else min(vmin, v)
            vmax = v if vmax is None else max(vmax, v)
    m["min"] = vmin
    m["max"] = vmax
    m["filledCount"] = filled


class RebornBackend:
    def __init__(self, workspace_root: str | None = None) -> None:
        self.workspace_root = workspace_root or self._guess_root()
        self.current: dict | None = None          # original decode (immutable reference)
        self.source_label: str | None = None
        self.source_path: str | None = None
        self.blob: bytes | None = None             # source bytes, for lossless round-trip save
        self.working: dict[str, dict] = {}         # id -> editable map dict
        self._history: dict[str, list] = {}        # id -> [cells snapshots]
        self._redo: dict[str, list] = {}
        self.notes: dict[str, str] = {}            # per-map free-text notes (L7b)
        self.recent: list[str] = self._load_recent()
        self.approvals = ApprovalManager(self)     # gate for out-of-band (MCP) edits
        self.telemetry = CaptureManager()          # live sim + capture-of-pass buffer
        self.telemetry.start_live()
        self.sampling = SamplingManager(self)      # live A/F (λ) sampler (data-sampling core)
        self.hw = HardwareLink()                   # optional real-box link (USB)
        self.param_edits: dict[int, tuple] = {}    # offset -> (ParamSpec, value); settings overlay
        self._sw_cells: dict[str, list] = self._load_sw_maps()  # software-only map grids (sidecar)
        self._inject_sw_maps()                     # make sw maps available even with no file loaded
        self._load_code_lists()                    # engine.dat / crank.dat preset lists

    def _load_code_lists(self) -> None:
        def find(name: str) -> str | None:
            hits = glob.glob(os.path.join(self.workspace_root, "original_software*", "**", name),
                             recursive=True)
            return hits[0] if hits else None

        def names(path: str | None, rec: int, span: int) -> list[str]:
            if not path:
                return []
            try:
                d = open(path, "rb").read()
            except OSError:
                return []
            out = []
            for i in range(len(d) // rec):
                nm = d[i * rec:i * rec + span].split(b"\x00")[0].decode("latin-1", "replace").strip()
                if nm:
                    out.append(nm)
            return out

        em2_decode.set_code_lists(names(find("engine.dat"), 0x74, 16), names(find("crank.dat"), 0x10, 16))

    @staticmethod
    def _guess_root() -> str:
        # Frozen (PyInstaller): __file__ is inside the bundle; walk up from the exe to
        # the dir that holds original_software* (the real workspace), matching logs._ROOT.
        if getattr(sys, "frozen", False):
            d = os.path.dirname(sys.executable)
            for _ in range(8):
                if glob.glob(os.path.join(d, "original_software*")):
                    return d
                parent = os.path.dirname(d)
                if parent == d:
                    break
                d = parent
            return os.path.dirname(sys.executable)
        return os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))

    # --- loading ---------------------------------------------------------
    def open_file(self, path: str) -> dict:
        with open(path, "rb") as f:
            blob = f.read()
        data = em2_decode.decode_em2(blob)
        data["source"] = path
        self.blob = blob
        self.source_path = path
        self.current = data
        self.source_label = os.path.basename(path)
        self._init_working()
        self._add_recent(path)
        return self.status()

    def load_blob(self, blob: bytes, label: str) -> dict:
        data = em2_decode.decode_em2(blob)
        data["source"] = label
        self.blob = bytes(blob)
        self.source_path = None
        self.current = data
        self.source_label = label
        self._init_working()
        return self.status()

    def save(self, path: str | None = None) -> dict:
        if self.blob is None or not self.current:
            raise LookupError("aucun fichier chargé")
        new_blob = em2_encode.encode_blob(self.blob, self.working, only_dirty=True)
        if self.param_edits:  # write the settings overlay into the saved file
            buf = bytearray(new_blob)
            for spec, value in self.param_edits.values():
                em2_decode.encode_param(buf, spec, value)
            new_blob = bytes(buf)
        target = path or self._default_save_path()
        with open(target, "wb") as f:
            f.write(new_blob)
        # the saved state becomes the new baseline (edits cleared, undo history reset)
        self.blob = new_blob
        self.current = em2_decode.decode_em2(new_blob)
        self.current["source"] = target
        self.source_path = target
        self.source_label = os.path.basename(target)
        self._init_working()
        return {"saved": target, "size": len(new_blob)}

    def export_to_box(self) -> dict:
        """GATED write-to-box. Builds the (tested) Cmd0=03 frame format but does NOT send:
        the serializer is derived-from-code and not yet capture-validated, and no device is
        connected. Returns a sample frame to show the format works; real send stays blocked."""
        if not self.current:
            raise LookupError("aucun fichier chargé")
        dirty = [mid for mid, m in self.working.items()
                 if m.get("dirty") and not m.get("software_only")]  # sw maps never export
        if not dirty:
            return {"status": "noop", "reason": "aucune modification à exporter"}
        m = self.working[dirty[0]]
        row = next((r for r in m["cells"] if any(c is not None for c in r)), m["cells"][0])
        sample = frames.build_map_row_frame(0x00, 0x02, row, m["valueScale"])
        return {
            "status": "gated",
            "connection": "offline",
            "reason": ("Écriture boîtier expérimentale : le serializer Cmd0=03 est dérivé du code "
                       "et pas encore validé par capture, et aucun boîtier n'est connecté. Envoi bloqué."),
            "dirty_maps": dirty,
            "sample_frame_hex": sample.hex(),
            "note": "Le format de trame est implémenté et testé ; l'envoi réel reste gardé (sûreté).",
        }

    # --- real box link (USB) ---------------------------------------------
    def box_status(self) -> dict:
        st = self.hw.status()
        # auto-heal: connected but the live thread died (transient glitch) -> restart streaming so
        # the Logger never stays frozen while the box is still plugged in. start_live is idempotent
        # and bails if the link is actually gone (self.connected False).
        if st.get("connected") and not st.get("live"):
            try:
                self.hw.start_live(self.telemetry.push_external)
            except Exception:  # noqa: BLE001
                pass
            st = self.hw.status()
        # box link gone (unplugged / sustained USB failure) but telemetry still parked on the box
        # source -> release it. The stream then goes silent (NOT sim) unless the user enabled Démo,
        # so the Logger shows an explicit "no live source" state instead of fake data.
        if not st.get("connected") and self.telemetry._hw_active:
            self.telemetry.clear_hardware()
        st["telemetry_source"] = "box" if st.get("connected") else "sim"
        return st

    def connect_box(self, timeout_ms: int = 1000) -> dict:
        """Connect to the real box, import its calibration directly, and stream live telemetry.
        Read-only: importing loads the box config into the working buffer; nothing is written back
        until the user explicitly Exports."""
        self.hw.connect(timeout_ms=timeout_ms)
        try:
            blob = self.hw.import_calibration(timeout_ms=timeout_ms)
            self.load_blob(blob, "boîtier (live)")
        except Exception as exc:  # noqa: BLE001
            # connected but calibration read failed — keep the link for live telemetry
            self.hw.info["import_error"] = str(exc)
        catalog = self.hw.build_catalog()
        self.telemetry.set_hardware(catalog)
        self.hw.start_live(self.telemetry.push_external)
        return {**self.box_status(), **self.status()}

    def disconnect_box(self) -> dict:
        self.hw.stop_live()
        self.telemetry.clear_hardware()
        self.hw.disconnect()
        return {**self.box_status(), **self.status()}

    def import_from_box(self, timeout_ms: int = 1000) -> dict:
        """Re-read the box calibration into the working buffer (live re-import)."""
        if not self.hw.connected:
            raise LookupError("boîtier non connecté")
        self.hw.stop_live()
        blob = self.hw.import_calibration(timeout_ms=timeout_ms)
        self.load_blob(blob, "boîtier (live)")
        self.hw.start_live(self.telemetry.push_external)
        return {**self.box_status(), **self.status()}

    def auto_correct(self, map_id: str, target_lambda: float = 0.9,
                     gain: float = 0.6, min_hits: int = 3) -> dict:
        """Bin the last captured pass (λ vs rpm×airflow) onto the map's exact axes and compute a
        damped per-cell fuel correction toward target λ. Returns it as an APPROVAL PROPOSAL
        (popup), never auto-applied. Model: (1+new/100) = (1+old/100)·(λ_meas/λ_target)^gain."""
        m = self.working.get(map_id)
        if m is None:
            raise LookupError(f"map inconnue: {map_id}")
        w = self.telemetry.last_window
        if not w or w["sample_count"] == 0:
            raise LookupError("aucune capture disponible — capture une passe d'abord")
        chans = {c["channel_id"]: c for c in w["channels"]}
        af, rpmc, airc = chans.get(1141), chans.get(1101), chans.get(1104)
        if not (af and rpmc and airc):
            raise LookupError("canaux λ / rpm / airflow absents de la capture")
        col, row = m["colAxis"], m["rowAxis"]

        def nearest(axis, v):
            return min(range(len(axis)), key=lambda i: abs(axis[i] - v))

        acc: dict[tuple[int, int], list[float]] = {}
        states = w["engine_state"]
        for i in range(w["sample_count"]):
            if states[i] in ("decel", "fuel_cut"):
                continue
            c = nearest(col, rpmc["values"][i])
            r = nearest(row, airc["values"][i])
            a = acc.setdefault((r, c), [0.0, 0])
            a[0] += af["values"][i]
            a[1] += 1
        changes = []
        for (r, c), (s, n) in acc.items():
            if n < min_hits:
                continue
            old = m["cells"][r][c]
            if old is None:
                continue
            lam_avg = s / n
            factor = (lam_avg / target_lambda) ** gain
            new = round(((1 + old / 100) * factor - 1) * 100, 1)
            if abs(new - old) >= 0.1:
                changes.append({"row": r, "col": c, "value": new})
        if not changes:
            return {"status": "noop", "reason": "aucune cellule avec assez d'échantillons à corriger"}
        pid = self.approvals.propose(
            "map", map_id, changes,
            f"Auto-correction λ depuis la capture : {len(changes)} cellules, "
            f"cible λ {target_lambda}, gain {gain} (amorti).")
        return {"status": "proposed", "proposal_id": pid, "change_count": len(changes)}

    # --- logs (save / list / open passes) -------------------------------
    def save_pass(self, label: str | None = None, path: str | None = None) -> dict:
        w = self.telemetry.last_window
        if not w or w.get("sample_count", 0) == 0:
            raise LookupError("aucune passe capturée à enregistrer")
        return logs.save_window(w, label, path)

    def list_logs(self) -> list[dict]:
        return logs.list_logs()

    def open_log(self, path: str) -> dict:
        return logs.open_log(path)

    def replay_load_log(self, path: str) -> dict:
        """Decode a log and arm the telemetry replay player with it (Logger drives play/pause/seek).
        Returns the decoded window (for the Logger's chart); the stream is now fed from this log so
        the live marker and the sampler consume it like live telemetry."""
        window = self.open_log(path)
        self.telemetry.replay_load(window)
        return window

    def _default_save_path(self) -> str:
        if self.source_path:
            d = os.path.dirname(self.source_path)
            base = os.path.splitext(os.path.basename(self.source_path))[0]
            if base.endswith("_reborn"):
                return os.path.join(d, base + ".EM2")
            return os.path.join(d, base + "_reborn.EM2")
        return os.path.join(self.workspace_root, "reborn_export.EM2")

    def _init_working(self) -> None:
        self.working = {m["id"]: copy.deepcopy(m) for m in self.current["maps"]} if self.current else {}
        for m in self.working.values():
            m["dirty"] = False
        self._history = {mid: [] for mid in self.working}
        self._redo = {mid: [] for mid in self.working}
        self.notes = {}
        self.param_edits = {}   # settings overlay is per-loaded-file
        self._inject_sw_maps()  # software-only maps survive file (re)load, re-axised to the new grid

    # --- software-only maps (sw_lambda_target …) -------------------------
    def _sw_path(self) -> str:
        return os.path.join(self.workspace_root, "reborn_logs", "sw_maps.json")

    def _load_sw_maps(self) -> dict[str, list]:
        try:
            with open(self._sw_path(), encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return {}
        out: dict[str, list] = {}
        for mid, cells in (data or {}).items():
            if mid in _SW_MAP_SPECS and isinstance(cells, list):
                out[mid] = cells
        return out

    def _save_sw_maps(self) -> None:
        try:
            os.makedirs(os.path.dirname(self._sw_path()), exist_ok=True)
            with open(self._sw_path(), "w", encoding="utf-8") as f:
                json.dump(self._sw_cells, f)
        except Exception:
            pass

    def _reference_axes(self) -> tuple[list, list, str]:
        """Axes the sampler/target/error grids all share (data_sampling → ij_adj_p → default)."""
        return self.sampling._resolve_axes()

    def _inject_sw_maps(self) -> None:
        """(Re)build each software-only map into the working buffer on the current reference axes,
        carrying over any stored cells. Their ids are absent from MAP_SPECS so save/export skip them."""
        col, row, _ = self._reference_axes()
        rows, cols = len(row), len(col)
        for mid, spec in _SW_MAP_SPECS.items():
            stored = self._sw_cells.get(mid)
            cells = [[None] * cols for _ in range(rows)]
            if stored:
                for r in range(min(rows, len(stored))):
                    srow = stored[r] or []
                    for c in range(min(cols, len(srow))):
                        cells[r][c] = srow[c]
            m = {
                "id": mid, "name": spec["name"], "group": spec["group"], "base": 0,
                "page_hex": "LOGICIEL", "rowUnit": spec["row_unit"], "valueUnit": spec["value_unit"],
                "valueScale": spec["value_scale"], "colAxis": list(col), "rowAxis": list(row),
                "cells": cells, "rows": rows, "cols": cols,
                "measured": False, "software_only": True, "box_exclude": True, "dirty": False,
            }
            _recompute(m)
            self.working[mid] = m
            self._history.setdefault(mid, [])
            self._redo.setdefault(mid, [])

    def _persist_sw_map(self, map_id: str) -> None:
        m = self.working.get(map_id)
        if m is not None:
            self._sw_cells[map_id] = copy.deepcopy(m["cells"])
            self._save_sw_maps()

    def fill_target_standard(self, map_id: str = "sw_lambda_target",
                             low_load: float = 1.0, high_load: float = 0.88) -> dict:
        """Fill the λ target with a sane NA gradient: ~`low_load` λ at low airflow grading to
        ~`high_load` λ at high airflow (richer under load). Per-row (airflow V), flat across rpm."""
        m = self.working.get(map_id)
        if m is None or not m.get("software_only"):
            raise LookupError(f"map logiciel inconnue: {map_id}")
        rows, cols = m["rows"], m["cols"]
        self._snapshot(map_id)
        for r in range(rows):
            t = r / (rows - 1) if rows > 1 else 0.0          # 0 at lowest airflow row -> 1 at highest
            lam = round(low_load + (high_load - low_load) * t, 2)
            for c in range(cols):
                m["cells"][r][c] = lam
        m["dirty"] = True
        _recompute(m)
        self._persist_sw_map(map_id)
        return self._map_view(map_id, m)

    # --- sampling: offline replay + corrections (Lots 4 & 5) -------------
    def sample_from_log(self, path: str, label: str | None = None) -> dict:
        """Replay a recorded log (.reblog/.lg2) through the sampler's binner (offline tuning)."""
        window = self.open_log(path)
        return self.sampling.replay_window(window, label or os.path.basename(path))

    def generate_ij_corrections(self, map_id: str = "ij_adj_p",
                                target_id: str = "sw_lambda_target", gain: float = 0.6,
                                min_count: int = 5, max_step: float = 5.0,
                                clamp_abs: float = 50.0) -> dict:
        """Turn the measured sampling grid + the λ target map into a damped per-cell I/J %
        correction and submit it as an APPROVAL PROPOSAL (heatmap popup). Never auto-applied.

        Per cell with enough hits and a target: (1+new%/100) = (1+old%/100)·(λ_meas/λ_target)^gain,
        then clamp to ±max_step per pass and to ±clamp_abs absolute. Indices align because the
        sampler, the target and `ij_adj_p` all sit on the same 16×16 reference axes for this car."""
        ij = self.working.get(map_id)
        if ij is None:
            raise LookupError(f"map de correction inconnue: {map_id} (charge une calibration)")
        target = self.working.get(target_id)
        if target is None or not target.get("software_only"):
            raise LookupError(f"map cible logiciel inconnue: {target_id}")
        st = self.sampling.state()
        meas, count = st["cells"], st["count"]
        tcells = target["cells"]
        changes: list[dict] = []
        skipped = {"low_count": 0, "no_target": 0, "no_old": 0, "tiny": 0}
        for r in range(min(len(meas), ij["rows"])):
            for c in range(min(len(meas[r]), ij["cols"])):
                lam = meas[r][c]
                if lam is None or count[r][c] < min_count:
                    skipped["low_count"] += 1
                    continue
                tgt = tcells[r][c] if r < len(tcells) and c < len(tcells[r]) else None
                if tgt is None or tgt <= 0:
                    skipped["no_target"] += 1
                    continue
                old = ij["cells"][r][c]
                if old is None:
                    skipped["no_old"] += 1
                    continue
                factor = (lam / tgt) ** gain
                new = ((1 + old / 100.0) * factor - 1) * 100.0
                new = max(old - max_step, min(old + max_step, new))      # step limit per pass
                new = max(-clamp_abs, min(clamp_abs, new))               # absolute safety clamp
                new = round(new, 1)
                if abs(new - old) >= 0.1:
                    changes.append({"row": r, "col": c, "value": new})
                else:
                    skipped["tiny"] += 1
        if not changes:
            return {"status": "noop",
                    "reason": "aucune cellule bien échantillonnée à corriger (vérifie count ≥ "
                              f"{min_count} et la cible)",
                    "skipped": skipped}
        pid = self.approvals.propose(
            "map", map_id, changes,
            f"Corrections I/J depuis l'échantillonnage : {len(changes)} cellules vers la cible λ "
            f"'{target['name']}', gain {gain} (amorti), pas max ±{max_step}%.")
        return {"status": "proposed", "proposal_id": pid, "change_count": len(changes),
                "skipped": skipped}

    def error_grid(self, target_id: str = "sw_lambda_target") -> dict:
        """Measured λ (sampling) − target λ, per cell, where both exist. Positive = lean vs target."""
        target = self.working.get(target_id)
        if target is None:
            raise LookupError(f"map cible logiciel inconnue: {target_id}")
        st = self.sampling.state()
        meas, count = st["cells"], st["count"]
        tcells = target["cells"]
        err: list[list[float | None]] = []
        for r in range(len(meas)):
            erow: list[float | None] = []
            for c in range(len(meas[r])):
                m_ = meas[r][c]
                t_ = tcells[r][c] if r < len(tcells) and c < len(tcells[r]) else None
                erow.append(round(m_ - t_, 3) if (m_ is not None and t_ is not None) else None)
            err.append(erow)
        return {"colAxis": st["colAxis"], "rowAxis": st["rowAxis"], "valueUnit": "Δλ",
                "cells": err, "count": count, "target": target["name"]}

    def autoload_default(self) -> bool:
        valid = [s for s in self.list_samples() if s["valid"]]
        if not valid:
            return False
        preferred = next((s for s in valid if _PREFERRED_SAMPLE_HINT in s["name"].lower()), valid[0])
        try:
            self.open_file(preferred["path"])
            return True
        except Exception:
            return False

    # --- queries ---------------------------------------------------------
    def status(self) -> dict:
        # software-only maps never count toward "dirty" (they don't go to the .EM2 / box)
        dirty_maps = [mid for mid, m in self.working.items()
                      if m.get("dirty") and not m.get("software_only")]
        return {
            "loaded": self.current is not None,
            "source": self.source_label,
            "connection": "box" if self.hw.connected else "offline",
            "box": self.hw.status(),
            "file_size": self.current["file_size"] if self.current else None,
            "map_count": len(self.current["maps"]) if self.current else len(em2_decode.MAP_SPECS),
            "dirty": bool(dirty_maps) or bool(self.param_edits),
            "dirty_maps": dirty_maps,
            "dirty_settings": bool(self.param_edits),
            "capture": self.telemetry.capture_state(),  # AI/MCP recording in progress?
            "demo": self.telemetry.demo,                # simulator (fake data) explicitly enabled?
            "prefs": logs.get_ui_state(),
        }

    def set_pref(self, key: str, value) -> dict:
        logs.set_ui_pref(key, value)
        return {"ok": True}

    def maps_tree(self) -> dict:
        groups: dict[str, list[dict]] = {}
        for spec in em2_decode.MAP_SPECS:
            m = self.working.get(spec.id)
            groups.setdefault(spec.group, []).append({
                "id": spec.id, "name": spec.name, "group": spec.group,
                "page_hex": f"0x{spec.base:04X}", "rowUnit": spec.row_unit,
                "valueUnit": spec.value_unit, "loaded": m is not None,
                "filledCount": m["filledCount"] if m else None,
                "dirty": bool(m.get("dirty")) if m else False,
            })
        for mid, spec in _SW_MAP_SPECS.items():       # software-only maps (always available)
            m = self.working.get(mid)
            groups.setdefault(spec["group"], []).append({
                "id": mid, "name": spec["name"], "group": spec["group"],
                "page_hex": "LOGICIEL", "rowUnit": spec["row_unit"],
                "valueUnit": spec["value_unit"], "loaded": m is not None,
                "filledCount": m["filledCount"] if m else None,
                "dirty": bool(m.get("dirty")) if m else False,
                "software_only": True,
            })
        return {"groups": [{"group": g, "items": items} for g, items in groups.items()]}

    def get_map(self, map_id: str) -> dict:
        m = self.working.get(map_id)
        if m is None:
            if not self.current:
                raise LookupError("aucun fichier chargé")
            raise LookupError(f"map inconnue: {map_id}")
        return self._map_view(map_id, m)

    def _map_view(self, map_id: str, m: dict) -> dict:
        view = dict(m)
        view["canUndo"] = bool(self._history.get(map_id))
        view["canRedo"] = bool(self._redo.get(map_id))
        orig = next((mm for mm in self.current["maps"] if mm["id"] == map_id), None) if self.current else None
        view["baseline"] = orig["cells"] if orig else None   # for compare-vs-original (L7b)
        view["note"] = self.notes.get(map_id, "")
        return view

    def set_note(self, map_id: str, text: str) -> dict:
        self.notes[map_id] = text
        return self.get_map(map_id)

    def _edited_blob(self) -> bytes:
        """self.blob with the pending settings overlay applied (for display + save)."""
        if not self.blob:
            return self.blob or b""
        if not self.param_edits:
            return self.blob
        buf = bytearray(self.blob)
        for spec, value in self.param_edits.values():
            em2_decode.encode_param(buf, spec, value)
        return bytes(buf)

    def get_settings(self) -> dict:
        if not self.current:
            return {"tabs": {}, "main_logger_channels": [], "loaded": False}
        # decode from the edited blob so the dialog reflects pending edits
        out = em2_decode.decode_settings(self._edited_blob()) if self.param_edits \
            else dict(self.current["settings"])
        out["loaded"] = True
        out["dirty"] = bool(self.param_edits)
        return out

    def set_setting(self, tab: str, label: str, value) -> dict:
        if not self.current:
            raise LookupError("aucun fichier chargé")
        spec = em2_decode.find_param_spec(tab, label)
        if spec is None:
            raise LookupError(f"réglage inconnu: {tab}/{label}")
        # validate by round-tripping through the encoder (raises on bad input)
        probe = bytearray(self.blob or b"\x00" * (spec.offset + spec.maxlen + 2))
        em2_decode.encode_param(probe, spec, value)
        self.param_edits[spec.offset] = (spec, value)
        return self.get_settings()

    def revert_settings(self) -> dict:
        self.param_edits = {}
        return self.get_settings()

    # --- editing (working buffer) ---------------------------------------
    def edit_map(self, map_id: str, changes: list[dict]) -> dict:
        m = self.working.get(map_id)
        if m is None:
            raise LookupError(f"map inconnue: {map_id}")
        if m.get("measured"):
            raise ValueError(f"map '{map_id}' en lecture seule (données mesurées, non éditables)")
        self._snapshot(map_id)
        rows, cols = m["rows"], m["cols"]
        for ch in changes:
            r, c = int(ch["row"]), int(ch["col"])
            if not (0 <= r < rows and 0 <= c < cols):
                continue
            v = ch.get("value")
            m["cells"][r][c] = None if v is None else round(float(v), 6)
        m["dirty"] = True
        _recompute(m)
        if m.get("software_only"):
            self._persist_sw_map(map_id)        # sidecar persistence; never touches .EM2/box
            return self._map_view(map_id, m)
        # LIVE write to the box (like the original software): each changed row is sent
        # immediately as a Cmd0=03 frame. Format validated byte-identical vs original software.
        view = self._map_view(map_id, m)
        if self.hw.can_write_map(map_id):
            view["box_write"] = self._live_write_rows(
                map_id, m, {int(ch["row"]) for ch in changes if 0 <= int(ch["row"]) < rows})
        return view

    def _live_write_rows(self, map_id: str, m: dict, rows: set) -> dict:
        """Push the changed rows to the box and report the outcome (surfaced in the UI so a
        live edit is never silently dropped)."""
        scale = m.get("valueScale") or 1.0
        batch = {
            r: [0 if v is None else int(round(v / scale)) for v in m["cells"][r]]
            for r in sorted(rows)
        }
        try:
            sent = self.hw.write_map_rows(map_id, batch)
            return {"ok": True, "rows": len(batch), "frames_sent": sent}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "rows": len(batch), "frames_sent": 0, "error": str(exc)}

    def _snapshot(self, map_id: str) -> None:
        hist = self._history.setdefault(map_id, [])
        hist.append(copy.deepcopy(self.working[map_id]["cells"]))
        if len(hist) > _MAX_HISTORY:
            hist.pop(0)
        self._redo[map_id] = []

    def _view_after_restore(self, map_id: str, m: dict, old_cells: list) -> dict:
        """Build the map view AND push to the box the rows that changed vs `old_cells`. Used by
        undo/redo/revert so they behave like an edit (the box mirrors the UI, no retype needed)."""
        if m.get("software_only"):
            self._persist_sw_map(map_id)
            return self._map_view(map_id, m)
        view = self._map_view(map_id, m)
        if self.hw.can_write_map(map_id):
            new = m["cells"]
            rows = {r for r in range(m["rows"]) if old_cells[r] != new[r]}
            if rows:
                view["box_write"] = self._live_write_rows(map_id, m, rows)
        return view

    def undo(self, map_id: str) -> dict:
        hist = self._history.get(map_id) or []
        if not hist:
            return self.get_map(map_id)
        m = self.working[map_id]
        old = m["cells"]
        self._redo.setdefault(map_id, []).append(copy.deepcopy(old))
        m["cells"] = hist.pop()
        m["dirty"] = self._differs_from_original(map_id)
        _recompute(m)
        return self._view_after_restore(map_id, m, old)

    def redo(self, map_id: str) -> dict:
        redo = self._redo.get(map_id) or []
        if not redo:
            return self.get_map(map_id)
        m = self.working[map_id]
        old = m["cells"]
        self._history.setdefault(map_id, []).append(copy.deepcopy(old))
        m["cells"] = redo.pop()
        m["dirty"] = self._differs_from_original(map_id)
        _recompute(m)
        return self._view_after_restore(map_id, m, old)

    def revert(self, map_id: str) -> dict:
        sw = self.working.get(map_id)
        if sw is not None and sw.get("software_only"):
            self._snapshot(map_id)
            old = sw["cells"]
            sw["cells"] = [[None] * sw["cols"] for _ in range(sw["rows"])]  # no box original -> blank
            sw["dirty"] = False
            _recompute(sw)
            return self._view_after_restore(map_id, sw, old)
        if not self.current:
            raise LookupError("aucun fichier chargé")
        orig = next((mm for mm in self.current["maps"] if mm["id"] == map_id), None)
        if orig is None:
            raise LookupError(f"map inconnue: {map_id}")
        self._snapshot(map_id)
        m = self.working[map_id]
        old = m["cells"]
        m["cells"] = copy.deepcopy(orig["cells"])
        m["dirty"] = False
        _recompute(m)
        return self._view_after_restore(map_id, m, old)

    def _differs_from_original(self, map_id: str) -> bool:
        orig = next((mm for mm in self.current["maps"] if mm["id"] == map_id), None)
        return orig is not None and orig["cells"] != self.working[map_id]["cells"]

    # --- samples ---------------------------------------------------------
    # --- recent files (Ableton-style) -----------------------------------
    def _recent_path(self) -> str:
        return os.path.join(self.workspace_root, "reborn_logs", "recent.json")

    def _load_recent(self) -> list[str]:
        try:
            with open(self._recent_path(), encoding="utf-8") as f:
                data = json.load(f)
            return [p for p in data if isinstance(p, str)][:12]
        except Exception:
            return []

    def _add_recent(self, path: str) -> None:
        path = os.path.abspath(path)
        self.recent = [path] + [p for p in self.recent if os.path.normcase(p) != os.path.normcase(path)]
        self.recent = self.recent[:12]
        try:
            os.makedirs(os.path.dirname(self._recent_path()), exist_ok=True)
            with open(self._recent_path(), "w", encoding="utf-8") as f:
                json.dump(self.recent, f)
        except Exception:
            pass

    def recent_list(self) -> list[dict]:
        out = []
        for p in self.recent:
            out.append({"path": p, "name": os.path.basename(p), "exists": os.path.exists(p)})
        return out

    def list_samples(self) -> list[dict]:
        out: list[dict] = []
        seen: set[str] = set()
        for ext in ("*.EM2", "*.em2"):
            pattern = os.path.join(self.workspace_root, "original_software*", "**", ext)
            for p in glob.glob(pattern, recursive=True):
                key = os.path.normcase(p)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    size = os.path.getsize(p)
                except OSError:
                    continue
                out.append({"path": p, "name": os.path.basename(p), "size": size,
                            "valid": size == em2_decode.EM2_FILE_SIZE})
        return sorted(out, key=lambda s: s["name"].lower())
