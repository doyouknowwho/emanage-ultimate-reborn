# Plan — Échantillonnage A/F + map d'erreur + auto-correction I/J

> **✅ TOUS LES LOTS LIVRÉS (2026-06-03).** Backend `backend/sampling.py` + `core.py` + `server.py`,
> MCP `mcp_server/server.py`, frontend `frontend/src/lib/SamplingView.svelte` (onglet « 📊 Échantillonnage A/F »).
> Tests : `reborn_app/tests/test_sampling.py` (20) + `test_autotune_integration.py` (7) = 27 verts.
> Détail d'implémentation par lot ci-dessous.


Objectif : restaurer la map **Échantillonnage de données (A/F)** (`data_sampling`, axes RPM × tension MAF) et la transformer en cœur du tuning : mesurer le λ par cellule → comparer à une **cible logiciel-only** → générer les corrections de la map I/J (`ij_adj_p`) en 1 clic (avec approbation). Tout en **lambda** (universel), affichage A/F E85 en option.

Pièces existantes à réutiliser : `backend/telemetry.py` (ring buffer + canaux, λ=1141, RPM=1101, MAF V=1104, `engine_state`), `backend/core.py` (working buffer, get_map/edit_map), `backend/server.py` (API), `backend/approvals.py` (propose→popup), `frontend/lib/MapGrid.svelte` (heatmap + `nearestIdx` + trace point de fonctionnement), `ApprovalDialog.svelte` (popup heatmap avant/après), `tuning.ts` (ops), `mcp_server/server.py`.

Maps en jeu : `data_sampling` (mesuré, λ), **`sw_lambda_target`** (cible λ — NOUVELLE map logiciel-only, à créer), `ij_adj_p` (correction appliquée).

---

## ✅ Décisions verrouillées (ne plus rediscuter)
1. **λ stocké en interne**, affichage A/F E85 **en option** (bascule UI λ↔AFR).
2. ⚠️ **Cible = NOUVELLE map logiciel-only `sw_lambda_target`** ("Cible λ (logiciel)"), axes identiques à `data_sampling`/`ij_adj_p` (RPM × tension MAF). **Stockée dans la save** du logiciel mais **JAMAIS exportée vers le boîtier** (exclue de `export-box`). **NE PAS utiliser/repurposer `af_target`** : c'est la map closed-loop du BOÎTIER, inutilisable ici (pas de sonde côté boîtier), hors scope.
3. **Démarrer par le Lot 1** (échantillonneur A/F live).

---

## Les lots

### Lot 0 — Fondations — ✅ FAIT
- [x] λ stocké en interne, affichage A/F E85 / λ au choix (bascule UI).
- [x] `before` du diff : `ApprovalDialog` lit la map courante via `api.map(target)` (robuste même si `diff.before` null).
- [x] `_nearest(axis,v)` côté backend (`sampling._nearest`).
- [x] **Map `sw_lambda_target`** créée : logiciel-only, persistée en **sidecar** `reborn_logs/sw_maps.json` (le .EM2 n'a pas de place — `encode_blob` n'itère que `MAP_SPECS` donc l'id est **auto-exclu** du save/box), re-axisée sur la grille de référence à chaque chargement, marquée `software_only`/`box_exclude` dans `list_maps` et **jamais** comptée dirty / exportée.
- [x] ⚠️ **Axes = `ij_adj_p` en priorité** (PAS `data_sampling`) : breakpoints rpm différents (confirmé sur VER1,2.EM2) — sampler/cible/erreur/correction doivent partager les axes de la map corrigée pour aligner les indices 1:1. Cf. [[reborn-tuning-vehicle-and-mcp]].

### Lot 1 — Échantillonneur live ⭐ (restaure la fonction) — ✅ FAIT
Fichiers : `backend/sampling.py` (nouveau), `core.py`, `server.py`, `mcp_server/server.py`, `frontend/lib/api.ts`, `tests/test_sampling.py` (16 tests verts).
- [x] Binne λ dans la cellule `(col=nearest(colAxis,rpm), row=nearest(rowAxis,MAF_V))` à chaque mesure du flux (`SamplingAccumulator`).
- [x] Par cellule : `count`, moyenne (Welford), `min`/`max`, écart-type, `last_ts`.
- [x] **Gating** (paramétrable via `/api/sampling/config`) : exclut décél/coupure (`engine_state ∈ {decel, fuel_cut}`), λ en butée (`lambda_min`/`lambda_max`, déf. 0,70/1,35), transitoires (`max_rpm_per_s`, déf. 1500), échantillons sans donnée. `totals` compte chaque motif de rejet.
- [x] **Recalage délai sonde** (`sensor_delay_ms`, déf. 0) : aligne λ avec le rpm/MAF d'il y a N ms (historique tournant).
- [x] Contrôles **Start / Stop / Clear** (thread drain abonné au flux télémétrie). La grille λ est **la source de vérité du sampler** (n'écrase PAS la map EM2 `data_sampling`, read-only/`measured`) ; axes lus depuis `data_sampling`→`ij_adj_p`→défaut.
- [x] API : `POST /api/sampling/start|stop|clear|config`, `GET /api/sampling/state` (grille + count + std + couverture %).
- [x] MCP : `get_sampling()` + `sampling_start/stop/clear` pour l'IA.

### Lot 2 — Visualisation live — ✅ FAIT
Fichiers : `frontend/src/lib/SamplingView.svelte`, `api.ts`, intégré dans `App.svelte` (onglet + bouton barre + menu Affichage).
- [x] Remplissage en roulant (poll `/api/sampling/state` @700 ms), heatmap RPM×V.
- [x] Overlays sélectionnables : **valeur λ** (avec hit-count en coin), **hit-count**, **écart-type** ; **couverture %** + compteurs de rejet en bandeau.
- [x] Bascule **λ ↔ AFR E85** (stœchio 9,765).
- [x] Boutons **Démarrer/Arrêter/Vider** + indicateur « ● échantillonnage actif ».

### Lot 3 — Cible λ (logiciel) + Map d'erreur — ✅ FAIT
- [x] `sw_lambda_target` **éditable** (comme une map normale, onglet via « ✎ Éditer la cible ») + helper **`fill_target_standard`** (« Remplir cible standard » : ~λ1,0 bas débit → ~λ0,88 haut débit, par ligne V).
- [x] **Map d'erreur** `error_grid` = `mesuré − cible` par cellule → heatmap divergente (bleu = pauvre, rouge = riche), **uniquement** là où il y a des échantillons.

### Lot 4 — "Générer corrections I/J" ⭐⭐ — ✅ FAIT
Fichiers : `core.generate_ij_corrections`, `server.py` `/api/sampling/correct`, `SamplingView` (bouton, mode Erreur), `mcp_server`.
- [x] Math amortie : `(1+new%/100) = (1+old%/100)·(λ_mes/λ_cible)^gain`, seulement `count ≥ min_count` et cible présente.
- [x] **Clamp ±max_step %/passe** (déf. 5) + **clamp absolu ±50 %**.
- [x] `CellChange[]` sur `ij_adj_p` → `approvals.propose` → **popup heatmap avant/après** (gérée globalement par `App.pollPending`).
- [x] Bouton UI **« ⚙ Générer corrections I/J »** (mode Erreur) + MCP **`propose_corrections_from_sampling(map_id?, target_id?, gain?, min_count?, max_step?)`**.

### Lot 5 — Offline & sessions — ✅ FAIT
- [x] **Rejeu d'un log** (.reblog/.lg2) dans le même binner : `sampling.replay_window` / `core.sample_from_log` / `/api/sampling/from-log` / MCP `sample_from_log` + panneau « Échantillonner depuis un log » dans l'UI.
- [x] **Snapshots** in-session (`snapshot`/`list_snapshots`/`get_snapshot`) + **comparaison** de 2 sessions (`compare` → diff Δλ) ; UI panneau « Snapshots & comparaison ».

### Transverse / options — ✅ FAIT
- [x] **Détection de dérive** : `set_baseline`/`clear_baseline` + `drift` dans `state()` (cellules dépassant `drift_threshold` vs baseline) → bandeau « ⚠ dérive » dans l'UI (aurait attrapé la sur-richesse soudaine).
- [x] **Panneau de config** (gating : λ min/max, transitoire rpm/s, délai sonde, count mini, seuil dérive) → `/api/sampling/config`.

---

## Ordre & dépendances
`Lot 0` → `Lot 1` (sampler) → `Lot 2` (viz). `Lot 3` (cible+erreur) en // après Lot 1. `Lot 4` a besoin de 1+3. `Lot 5` après 1.
Livrables : **(1) sampler + bascule λ**, **(2) viz**, **(3) cible + erreur**, **(4) bouton corrections**, puis 5/options.

## Garde-fous (rappel)
- La cible `sw_lambda_target` est **logiciel-only** : jamais poussée au boîtier (vérifier dans `export-box`).
- **Pas de tuning live tant que le défaut moteur (sur-richesse ralenti) n'est pas réglé** (λ ralenti ~0,9–1,0). Le dev de la feature se fait offline/sim.
- Math de correction **côté backend** (réutilisée par le bouton UI ET le MCP).
- Approbation **par map**, jamais cellule par cellule.
