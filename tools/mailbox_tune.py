"""Cote PC de la boucle de tuning telephone.

Le telephone depose dans la boite aux lettres une passe (.reblog.gz) et l'image brute
des pages de calibration lues dans le boitier (maps_*.json.gz). Ce module reconstitue
un blob .EM2 a partir de ces pages, charge la calibration reelle du boitier, rejoue la
passe dans le binner deja valide, et encode une correction au format patch.

Rien ici ne parle a la voiture : c'est le telephone qui ecrit, apres confirmation, et
qui renvoie un accuse de relecture.
"""
from __future__ import annotations

import gzip
import io
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for _p in (_ROOT, os.path.join(_ROOT, "rebuild_client", "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from reborn_app.backend import em2_decode                      # noqa: E402
from reborn_app.backend.core import RebornBackend              # noqa: E402
from reborn_app.backend.frames import raw_word                 # noqa: E402
from emu_client.em2 import apply_projection, project_map_read_reply_to_em2  # noqa: E402
from emu_client.models import MapReadReply             # noqa: E402

MAILBOX = os.path.join(_ROOT, "mailbox")
VALUE_SCALE = 0.1          # toutes les MAP_SPECS partagent cette echelle
WRITE_PAGE = {"airflow_adj": 0x02, "ij_adj_p": 0x06, "ij_adj_q": 0x07,
              "af_target": 0x0A, "ign_adj_p": 0x10, "ign_adj_q": 0x11}


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        blob = f.read()
    return gzip.decompress(blob) if path.endswith(".gz") else blob


def newest(kind: str) -> str:
    """Chemin du dernier fichier depose par le telephone ('passes' ou 'maps')."""
    d = os.path.join(MAILBOX, kind)
    names = sorted(n for n in os.listdir(d) if not n.startswith("."))
    if not names:
        raise LookupError(f"rien dans {kind}/")
    return os.path.join(d, names[-1])


def rebuild_em2(maps_path: str) -> bytes:
    """Pages brutes du boitier -> image .EM2, via le projecteur deja valide."""
    doc = json.loads(_read(maps_path).decode("utf-8"))
    image = bytearray(em2_decode.EM2_FILE_SIZE)
    applied = 0
    for key, hexdata in doc["pages"].items():
        page, sub = (int(x) for x in key.split("_"))
        try:
            proj = project_map_read_reply_to_em2(
                MapReadReply(page=page, subpage=sub, data=bytes.fromhex(hexdata)))
            apply_projection(image, proj)
            applied += 1
        except Exception:          # page que le projecteur ne place pas : on ignore
            pass
    print(f"  {applied}/{len(doc['pages'])} pages projetees")
    return bytes(image)


def sanitize_window(window: dict) -> dict:
    """Reclasse l'etat moteur a partir des donnees, sans faire confiance a l'etiquette recue.

    La coupure d'injecteurs (rapport cyclique ~0 alors que le moteur tourne) fait partir lambda
    au pauvre sans qu'il y ait de melange a mesurer : ces points doivent etre exclus, sinon la
    cellule parait pauvre et on l'enrichit a tort. Le seuil de pente est exprime par SECONDE,
    donc independant de la cadence d'echantillonnage (20 Hz cote PC, 50 Hz cote telephone).
    """
    ch = {c["channel_id"]: c for c in window.get("channels", [])}
    rpm = (ch.get(1101) or {}).get("values") or []
    duty = (ch.get(1110) or {}).get("values") or []
    ts = window.get("timestamps_ms") or []
    n = int(window.get("sample_count", 0) or 0)
    old = list(window.get("engine_state") or [""] * n)
    states, prev = [], None
    for i in range(n):
        r = rpm[i] if i < len(rpm) and rpm[i] is not None else 0.0
        d = duty[i] if i < len(duty) else None
        dt = ((ts[i] - ts[i - 1]) / 1000.0) if 0 < i < len(ts) else 0.05
        slope = ((r - prev) / dt) if (prev is not None and dt > 0) else 0.0
        prev = r
        if d is not None and d < 0.5 and r > 1200:
            states.append("fuel_cut")
        elif slope < -900.0:
            states.append("decel")
        elif slope > 900.0:
            states.append("accel")
        elif r < 1100:
            states.append("idle")
        else:
            states.append("cruise")
    changed = sum(1 for a, b in zip(old, states) if a != b)
    cut = states.count("fuel_cut")
    if changed:
        print(f"  etats recalcules : {changed} corriges, {cut} en coupure d'injecteurs exclus")
    window["engine_state"] = states
    return window


def load_session(pass_path: str | None = None, maps_path: str | None = None):
    """Backend charge avec la calibration REELLE du boitier + la passe rejouee."""
    pass_path = pass_path or newest("passes")
    maps_path = maps_path or newest("maps")
    print(f"passe  : {os.path.basename(pass_path)}")
    print(f"cartos : {os.path.basename(maps_path)}")

    be = RebornBackend()
    be.load_blob(rebuild_em2(maps_path), os.path.basename(maps_path))

    window = sanitize_window(json.loads(_read(pass_path).decode("utf-8")))
    res = be.sampling.replay_window(window, os.path.basename(pass_path))
    t = res["totals"]
    print(f"  {t['accepted']}/{t['seen']} echantillons retenus "
          f"(transitoire {t['dropped_transient']}, etat {t['dropped_state']}, "
          f"lambda {t['dropped_lambda']}), couverture {res['coverage_pct']:.0f} %")
    return be, res


def encode_row(values: list[float | None]) -> list[int]:
    """Ligne de carto en valeurs affichees -> 16 mots 16 bits pour le patch."""
    return [raw_word(v, VALUE_SCALE) for v in values]


def write_patch(patch_id: str, note: str, summary: list[str],
                writes: list[dict]) -> str:
    """Ecrit patches/<id>.json dans la boite aux lettres. `writes` : {map, row, values}."""
    out = []
    for w in writes:
        map_id = w["map"]
        out.append({
            "map": map_id,
            "page": WRITE_PAGE[map_id],
            "row": int(w["row"]),
            "words": encode_row(w["values"]),
        })
    doc = {"id": patch_id, "note": note, "summary": summary, "writes": out}
    path = os.path.join(MAILBOX, "patches", f"{patch_id}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f"patch ecrit : {path}  ({len(out)} ligne(s))")
    return path


if __name__ == "__main__":
    be, res = load_session()
    cells, count = res["cells"], res["count"]
    col, row = res["colAxis"], res["rowAxis"]
    print("\nlambda mesure (ligne = tension debitmetre, colonne = regime)")
    print("        " + " ".join(f"{c:>5.0f}" for c in col))
    for r, rv in enumerate(row):
        line = " ".join(
            (f"{cells[r][c]:>5.2f}" if cells[r][c] is not None and count[r][c] >= 3 else "    .")
            for c in range(len(col)))
        print(f"{rv:>6.2f}V {line}")
