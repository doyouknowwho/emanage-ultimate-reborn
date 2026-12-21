"""MCP server for E-Manage Ultimate Reborn — the "tuning brain" interface.

A thin stdio MCP server that bridges to the running desktop app's local HTTP backend
(the single source of truth: working buffer, decode, approval gate). An external Claude
client (Desktop/Code) connects here and can read the logger/maps/settings and PROPOSE edits.

Safety: every edit is a PROPOSAL — it triggers an approval popup in the app and BLOCKS until
the human accepts/refuses; the real outcome (accepted / accepted_with_edits / rejected + the
values actually applied) is returned to the AI. Nothing is applied unattended.

Run (with the app open):  python reborn_app/mcp_server/server.py
Config it in Claude Desktop / Code as a stdio MCP server pointing at this file.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

from mcp.server.fastmcp import FastMCP

BASE = os.environ.get("REBORN_BASE_URL", "http://127.0.0.1:8910")

mcp = FastMCP("e-manage-reborn")


def _get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=15) as r:
        return json.load(r)


def _post(path: str, body: dict, timeout: float = 130) -> dict:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        BASE + path, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


@mcp.tool()
def list_maps() -> dict:
    """Liste les maps disponibles (groupes, id, unités, lesquelles sont chargées/modifiées)."""
    return _get("/api/maps")


@mcp.tool()
def get_map(map_id: str) -> dict:
    """Renvoie une map complète : axes (colAxis = rpm, rowAxis = charge V/PSI), unités,
    cellules (cells[row][col], None = vide), min/max. map_id ex.: 'ij_adj_p'."""
    return _get("/api/map?id=" + urllib.parse.quote(map_id))


@mcp.tool()
def get_settings() -> dict:
    """Renvoie les réglages moteur décodés (onglets Parameter Setting : Vehicle, I/J, IGN,
    Front Panel A/F OTHER, A/F Target, Main Logger + canaux, A/T Shift)."""
    return _get("/api/settings")


@mcp.tool()
def propose_map_edit(map_id: str, changes: list[dict], rationale: str) -> dict:
    """Propose une édition de map. changes = [{"row":int,"col":int,"value":number|null}].
    Déclenche UNE popup d'approbation (par map) dans l'app, montrant avant->après + ta
    rationale. BLOQUE jusqu'à la décision humaine et renvoie l'état RÉEL :
    {"status":"accepted"|"accepted_with_edits"|"rejected"|"pending","applied":[...]}.
    Après acceptation, relis la map via get_map pour l'état confirmé."""
    return _post("/api/propose", {
        "kind": "map", "target": map_id, "changes": changes,
        "rationale": rationale, "wait": True, "timeout": 120,
    })


@mcp.tool()
def propose_settings_edit(group: str, changes: list[dict], rationale: str) -> dict:
    """Propose une modification d'un groupe de réglages (ex. group='IGN').
    changes = [{"label":str,"before":any,"value":any}]. Popup d'approbation par groupe,
    bloque jusqu'à décision et renvoie l'état réel."""
    return _post("/api/propose", {
        "kind": "settings", "target": group, "changes": changes,
        "rationale": rationale, "wait": True, "timeout": 120,
    })


@mcp.tool()
def capture_start(label: str = "") -> dict:
    """Commence l'enregistrement de la télémétrie (modèle 'capture de passe')."""
    return _post("/api/capture/start", {"label": label}, timeout=15)


@mcp.tool()
def capture_stop() -> dict:
    """Arrête la capture et renvoie TOUTE la fenêtre enregistrée : canaux en unités physiques
    + raw + scale + validity (ok / phantom_no_sensor / not_connected), timestamps_ms et
    engine_state (idle/accel/cruise/decel/fuel_cut) par échantillon."""
    return _post("/api/capture/stop", {}, timeout=15)


@mcp.tool()
def get_window(seconds: float = 5.0) -> dict:
    """Renvoie les N dernières secondes de télémétrie sans start/stop (même forme que capture_stop)."""
    return _get(f"/api/telemetry/window?seconds={seconds}")


@mcp.tool()
def get_sampling() -> dict:
    """Renvoie la grille d'échantillonnage A/F live (λ par cellule régime×tension débit d'air,
    mêmes axes que la map à corriger). Retour : {active, colAxis(rpm), rowAxis(V), valueUnit:'λ',
    cells (moyenne λ, None = vide), std, min, max, count, last_ts, cells_hit/total, coverage_pct,
    gate (filtres appliqués), totals (échantillons vus/acceptés/rejetés par motif)}. Lis `count`
    pour ne te fier qu'aux cellules bien remplies, et `std` pour repérer les cellules instables."""
    return _get("/api/sampling/state")


@mcp.tool()
def sampling_start(label: str = "") -> dict:
    """Démarre l'échantillonnage A/F live (binne λ par cellule en continu). Renvoie l'état."""
    return _post("/api/sampling/start", {"label": label}, timeout=15)


@mcp.tool()
def sampling_stop() -> dict:
    """Arrête l'échantillonnage A/F live et renvoie la grille finale."""
    return _post("/api/sampling/stop", {}, timeout=15)


@mcp.tool()
def sampling_clear() -> dict:
    """Vide la grille d'échantillonnage (remet tous les compteurs/cellules à zéro)."""
    return _post("/api/sampling/clear", {}, timeout=15)


@mcp.tool()
def get_sampling_error(target: str = "sw_lambda_target") -> dict:
    """Map d'erreur = λ mesuré (échantillonnage) − λ cible, par cellule (Δλ > 0 = pauvre vs cible).
    Cible par défaut = `sw_lambda_target` (map logiciel, jamais envoyée au boîtier)."""
    return _get("/api/sampling/error?target=" + urllib.parse.quote(target))


@mcp.tool()
def propose_corrections_from_sampling(map_id: str = "ij_adj_p",
                                      target_id: str = "sw_lambda_target",
                                      gain: float = 0.6, min_count: int = 5,
                                      max_step: float = 5.0) -> dict:
    """Calcule les corrections I/J depuis la grille d'échantillonnage vers la cible λ et les
    soumet en PROPOSITION (popup heatmap avant/après, bloque jusqu'à décision). Math amortie :
    (1+new%/100)=(1+old%/100)·(λ_mes/λ_cible)^gain, seulement cellules count≥min_count, clamp
    ±max_step %/passe. Renvoie {status, proposal_id, change_count} ou {status:'noop', reason}."""
    return _post("/api/sampling/correct", {
        "map_id": map_id, "target_id": target_id, "gain": gain,
        "min_count": min_count, "max_step": max_step,
    }, timeout=130)


@mcp.tool()
def sample_from_log(path: str, label: str = "") -> dict:
    """Rejoue un log enregistré (.reblog/.lg2) dans le même binner d'échantillonnage (tuning
    hors-ligne). Renvoie la grille λ résultante (même forme que get_sampling)."""
    return _post("/api/sampling/from-log", {"path": path, "label": label}, timeout=30)


if __name__ == "__main__":
    mcp.run()
