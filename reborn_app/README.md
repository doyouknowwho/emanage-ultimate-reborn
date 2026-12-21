# E-Manage Ultimate Reborn — desktop app

Outil de tuning desktop moderne pour le boîtier piggyback GReddy e-Manage Ultimate. Remplace
l'ancien frontend (navigateur). Fenêtre native `.exe` (pywebview / WebView2, **pas de navigateur**),
UI Svelte, backend Python. Accès IA via **serveur MCP** (clients Claude externes), avec
**popup d'approbation** pour toute modification. Voir `docs/reborn_app/PLAN_V1.md` et
`docs/reborn_app/MCP_CONTRACT.md`.

## Architecture

```
Backend Python (un seul propriétaire de la vérité)
  em2_decode/encode · core (working buffer + undo) · approvals · telemetry(sim) · frames(Cmd0=03)
  └── serveur HTTP+SSE local (port 8910) : sert l'UI Svelte + l'API JSON
        ├── Fenêtre pywebview (WebView2)  = l'appli desktop
        └── Serveur MCP (stdio)           ← Claude Desktop/Code (pont vers l'API)
```

```
reborn_app/
  frontend/      Svelte 5 + Vite + TS (UI)
  backend/       décodage EM2, cœur, approbation, télémétrie, frames Cmd0=03, serveur
  shell/         coque pywebview
  mcp_server/    serveur MCP (outils tuning) + config
  run_app.py     launcher
  reborn.spec    packaging PyInstaller
```

## Fonctionnalités

- **Lecture .EM2** : décodage prouvé (maps 16×16 avec axes RPM/charge, 11 onglets de réglages).
- **Éditeur de map** : sélection (cellule/bloc/ligne/colonne/tout), maths `= + − ×%`, interpolation
  H/V/4-coins, lissage, édition inline, **undo/redo/revert**, copier-coller TSV, **heatmap centrée
  zéro**, **vue 3D** orbitable.
- **Configuration moteur** : dialogue « Parameter Setting » (11 onglets) rempli avec les vraies
  valeurs (injecteurs, A/F OTHER, IGN cut, logger…), comme l'original.
- **Logger** : télémétrie live (SSE), graphes empilés à curseur synchronisé, jauges avec alerte
  A/F, sélecteur de canaux (capteurs fantômes signalés), **capture de passe**, export CSV.
- **Boucle de correction** : binne la dernière capture (λ vs RPM×airflow) sur les axes exacts de
  la map et propose une correction amortie (gain) — **toujours via approbation**.
- **Sauvegarde .EM2** : round-trip non destructif (n'écrit que les maps modifiées, byte-parfait).
- **Écriture boîtier** : builder de trame `Cmd0=03` (format dérivé, testé) — envoi réel **gardé**
  (expérimental jusqu'à validation par capture).
- **Accès IA (MCP)** : outils `list_maps, get_map, get_settings, capture_start/stop, get_window,
  propose_map_edit, propose_settings_edit`. Toute proposition d'écriture ouvre une **popup
  d'approbation** (diff avant→après, par map / groupe), bloque jusqu'à décision, renvoie l'état réel.

## Développement

```powershell
# UI en mode dev (hot reload) — proxy /api vers le backend
cd reborn_app\frontend; npm run dev
# autre terminal : fenêtre native pointant sur Vite (qui proxie l'API)
& .\.venv\Scripts\python.exe reborn_app\run_app.py --dev
```

## Lancer (UI compilée)

```powershell
cd reborn_app\frontend; npm run build
& .\.venv\Scripts\python.exe reborn_app\run_app.py     # fenêtre native, .EM2 d'exemple auto-chargé
```

## Build .exe

```powershell
cd reborn_app\frontend; npm run build                  # 1) compiler l'UI
cd ..; & ..\.venv\Scripts\python.exe -m PyInstaller --noconfirm reborn.spec
# -> reborn_app\dist\EManageReborn\EManageReborn.exe
```

## Brancher l'IA (MCP)

1. Lance l'app desktop (le backend écoute sur `http://127.0.0.1:8910`).
2. Ajoute le serveur MCP à Claude Desktop / Code — voir `mcp_server/claude_mcp_config.json`.
3. Le Claude externe peut alors lire logger/maps/réglages et **proposer** des éditions ; chaque
   proposition ouvre la popup d'approbation dans l'app.

## Sûreté

- Un seul process possède la liaison (ici la télémétrie est simulée, pas de boîtier réel).
- Aucune écriture matérielle non gardée : `Cmd0=03` est implémenté et testé, mais l'envoi reste
  bloqué tant qu'une capture write/readback ne l'a pas validé.
- Toute modif venant du MCP passe par la popup d'approbation (humain dans la boucle).
