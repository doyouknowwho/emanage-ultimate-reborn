# Handoff — E-Manage Ultimate Reborn (app desktop)

Reprise de session. L'app vit dans `reborn_app/`. Ce doc = état + pièges + ce qui reste.

## ⚠️ À FAIRE EN PREMIER (le « bug complet » actuel)
La fonctionnalité **pan/zoom + bouton Suivre du Logger** a été ajoutée en fin de session et n'est
PAS vérifiée — c'est très probablement la cause du bug actuel.
1. `npm --prefix reborn_app/frontend run build` → lire les erreurs.
2. Fichier concerné : `reborn_app/frontend/src/lib/LoggerView.svelte` — bloc viewport ajouté :
   `viewLen / viewStart / follow / vTotal() / vLen() / vStart() / fitAll() / onWheel() /
   onCanvasDown() / onCanvasMove()` + le `draw()` réécrit avec `start/len/xOf` + le `<canvas>`
   câblé `onwheel/onmousedown/onmousemove` + `<svelte:window onmouseup>` + boutons « Tout » / « Suivi ».
3. Si ça casse : corriger, ou **revert** ce bloc (git/diff) pour revenir au logger qui marchait
   (Live/Revue + scrub + playback + capture + save + open + CSV étaient OK avant).

## Lancer / builder / boucle dev
- Fenêtre dev : `& .\.venv\Scripts\python.exe reborn_app\run_app.py`
- Build front (OBLIGATOIRE après toute modif front, pywebview charge le `dist`) :
  `npm --prefix reborn_app/frontend run build`
- Hot-reload : `npm --prefix reborn_app/frontend run dev` puis `run_app.py --dev`
- Exe : `Push-Location reborn_app; & ..\.venv\Scripts\python.exe -m PyInstaller --noconfirm --distpath dist_exe --workpath build_exe reborn.spec; Pop-Location`
  → `reborn_app/dist_exe/EManageReborn/EManageReborn.exe`

### Pièges (déjà rencontrés)
- L'**exe en cours d'exécution verrouille `dist_exe`** → le rebuild PyInstaller échoue (PermissionError).
  Avant de rebuild : `Get-Process EManageReborn -ErrorAction SilentlyContinue | Stop-Process -Force`.
- **WebView2 cache les fichiers statiques** → `server.py _serve_static` envoie désormais
  `Cache-Control: no-store`. Si l'UI semble « inchangée », c'est un cache / une **ancienne fenêtre exe** restée ouverte.
- **js_api pywebview** : l'objet exposé ne doit avoir **aucun attribut public** (pywebview le sérialise →
  récursion infinie sur l'arbre COM natif). Résoudre la fenêtre via `webview.windows[0]` dans les méthodes
  (voir `shell/main.py` classe `Api`).
- Console Windows ne peut pas afficher `λ` (cp1252) — éviter dans les `print` de test ; les données HTTP sont en UTF-8.

## Architecture
- `reborn_app/backend/` (Python) :
  - `em2_decode.py` : décode `.EM2` → maps 16×16 (axes+cellules) + réglages (11 onglets). `MAP_SPECS`, `PARAM_SPECS`.
  - `em2_encode.py` : réécriture conservatrice (round-trip byte-parfait, seulement les maps modifiées).
  - `core.py` : `RebornBackend` (working buffer, undo/redo/revert, save, recent, `auto_correct`, `export_to_box`, notes, baseline).
  - `approvals.py` : porte d'approbation (propositions MCP → popup → décision → état réel).
  - `telemetry.py` : **simulateur** + buffer de capture (pas de matériel). `CaptureManager`, `CATALOG` (capteurs fantômes Mazda).
  - `frames.py` : builder de trame d'écriture **Cmd0=03** (testé, format `A0 27 03 …`).
  - `logs.py` : save `.reblog` + open (`.reblog` et **`.lg2` boîtier** via `emu_client.lg2`).
  - `server.py` : HTTP + SSE (`/api/*`, `/api/telemetry/live`).
- `reborn_app/shell/main.py` : launcher pywebview + `Api` (dialogues fichiers natifs).
- `reborn_app/frontend/` (Svelte 5 + Vite + TS) : `App.svelte` (éditeur à onglets/splits VS Code + menus + dialogues),
  `lib/MapGrid.svelte` (2D), `lib/MapSurface3D.svelte` (3D + édition), `lib/LoggerView.svelte`, `lib/ParameterDialog.svelte`,
  `lib/ApprovalDialog.svelte`, `lib/api.ts`.
- `reborn_app/mcp_server/server.py` : serveur MCP stdio (pont vers l'API HTTP de l'app). Config :
  `reborn_app/mcp_server/claude_mcp_config.json`.

## Fait & fonctionnel (avant les edits logger de cette session)
- **Lecture .EM2** : maps + 11 onglets de réglages réels (auto-charge l'échantillon Mazda).
- **Éditeur 2D** : sélection (cellule/bloc/ligne/colonne/tout), maths `= + − ×%`, interpolation, lissage,
  édition inline, **taper-une-valeur remplit la sélection** (Excel), commit au clic (pas que Entrée),
  undo/redo/revert, copier/coller TSV, heatmap centrée zéro, **Comparer** (vs original), **Limites** (hors-bande), **Note** par map.
- **Vue 3D** (`MapSurface3D`) : Naviguer (orbit ; Ctrl=pan ; molette=zoom), **Sélection** (cadre marquee + Ctrl+clic →
  `=`, ±, ×%), **Sculpt** (pinceau rayon `[`/`]`, falloff, glisser ↕ = raise/lower, 1 undo), chiffres sur cellules +
  axes RPM/charge. **2D/3D par panneau** (pas global).
- **Logger** : Live (SSE sim), Capture de passe, **Revue** (scrub + playback ▶), **Enregistrer la passe** (`.reblog`),
  **Ouvrir un log** (`.reblog` + `.lg2` boîtier), jauges (alerte A/F), sélecteur de canaux, CSV.
  *(Pan/zoom + Suivre = en cours, à fiabiliser, cf. haut.)*
- **Layout VS Code** : onglets dans une **grille de splits récursive** ; glisser un onglet sur un **bord**
  (gauche/droite/haut/bas) = scinde dans ce sens, **centre** = déplace ; séparateurs redimensionnables ; dock redimensionnable ;
  groupe vide se referme.
- **MCP (L5)** : 7 outils (`list_maps, get_map, get_settings, capture_start/stop, get_window, propose_map_edit, propose_settings_edit`)
  + **popup d'approbation** (diff par map/groupe, accepter/refuser, renvoie l'état réel ; bloquant).
- **auto-correct λ** (binning capture → proposition gardée), **save `.EM2`** round-trip, **récents** + **explorateur natif** (📁 Parcourir).
- **Cmd0=03** : builder testé ; **export boîtier gardé/expérimental** (jamais d'envoi non validé).

## RESTE À FAIRE (ordre conseillé)
1. **Fiabiliser le pan/zoom Logger** (le bug courant — voir tout en haut).
2. **Barre de titre intégrée** (demande user : « le haut doit se blend dans l'app, pas style Windows ») :
   - `shell/main.py` : `webview.create_window(..., frameless=True)` (garder `js_api=Api()`).
     Ajouter à `Api` : `minimize()`, `maximize()`, `restore()`, `close()` via `webview.windows[0]`
     (`win.minimize()`, `win.maximize()`, `win.restore()`, `win.destroy()`).
   - `App.svelte` `.titlebar` : ajouter la classe **`pywebview-drag-region`** (déplacement de la fenêtre)
     et des boutons fenêtre (─ ▢ ✕) appelant `window.pywebview.api.minimize()/maximize()/close()`, stylés sombres.
   - Tester le **resize aux bords** en frameless (resizable=True par défaut ; ajuster si besoin).
3. **Data Sampling map (spéciale)** — demande user :
   - **Étudier la map « Data Sampling » dans le logiciel EMU d'origine** (`original_software GReddy e-manage Ultimate/`,
     captures, + `EMU REVERSE ENGINEERING - librairie/40_Formats_Offline/`).
   - **Concept (user)** : elle **enregistre l'AFR / lambda en fonction de la VITESSE véhicule et du MAF (débit d'air)**.
     Donc ce n'est PAS une grille de correction normale : c'est une table d'**échantillonnage A/F mesuré** sur axes
     vitesse × MAF (probablement lecture/affichage, pas édition de correction).
   - Actuellement décodée en map 16×16 générique : `id='data_sampling'`, base `0x2358`, `rowUnit='V'`, `blank_zeros=True`
     (em2_decode.py `MAP_SPECS`). **Re-étudier ses vrais axes (vitesse, MAF) et sa sémantique** et adapter l'UI en conséquence.
   - Réfs : `notes/handoff_lg2_channel_mapping_fix.md`, mémoire `em2-lg2-decode-facts`.

## Faits de décodage (à réutiliser)
- `.EM2` = `0x337C` octets. Maps via `MAP_SPECS` : axe col 16×int16 (rpm) @base+0x00 ; axe ligne 16×int32/1000 (V|PSI) @+0x24 ;
  data 256×int16/10 @+0x64 ; `0xFFFF`=vide ; `data_sampling` : `0`=blanc. Réglages : `PARAM_SPECS` (offsets page 0x01 ground-truthés :
  I/J before/after @0x1C4/0x1CC, A/F OTHER min/max @0x10C/0x10E, Engine size @0x82, Main Logger cycle @0x218 + 8 codes canaux à 0x21B, etc.).
- `.lg2` : header `0x14BC` + records de 212 o ; canal du slot = `1100 + code_table[slot]`. `logs.open_log` réutilise `emu_client.lg2` (validé sur 17L100.lg2).
- Docs : `docs/reborn_app/PLAN_V1.md`, `docs/reborn_app/MCP_CONTRACT.md`. Mémoires : `reborn-app-architecture`, `reborn-tuning-vehicle-and-mcp`, `em2-lg2-decode-facts`.

## Invariants de sûreté
- Un seul propriétaire USB. **Télémétrie simulée** (aucun boîtier). **Écriture matérielle Cmd0=03 gardée/expérimentale**
  tant qu'une capture write/readback ne l'a pas validée. Toute écriture via MCP passe par la **popup d'approbation**.
