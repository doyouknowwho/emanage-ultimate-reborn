# Contrat MCP & boucle de correction — E-Manage Ultimate Reborn

Source: handoff du « cerveau tuning » (`notes/handoff_mcp_tuning_requirements.md`) + échelles
confirmées (`notes/handoff_lg2_channel_mapping_fix.md`). Ce document est la **spec autoritaire**
du serveur MCP et des capacités backend qu'il requiert. Implémenté en L5 (outils) mais informe
L1 (reads), L3 (capture/logger), L4 (correction), L6 (write).

## 0. Principe directeur

Le tuning carburation est **empirique, en lambda (λ)**, **par lots (par passe)** — pas en flux
continu. Modèle: **capturer une passe → l'analyser en bloc → proposer une correction → re-passer →
converger**. La wideband est la vérité terrain; on corrige les cellules vers une **cible λ**.

## 1. Surface d'outils MCP

### Lecture — télémétrie (modèle « capture de passe »)
- `capture_start(label?)` → arme l'enregistrement de la télémétrie.
- `capture_stop()` → renvoie **toute la fenêtre** capturée (la passe complète).
- `get_window(duration_s)` → raccourci: les N dernières secondes sans start/stop.

### Lecture — maps & réglages
- `list_maps()` → maps disponibles + **lesquelles actives** (Map Select), `id`, `name`, `type`.
- `get_map(map_id)` → grille complète: **axes (breakpoints régime + breakpoints charge/airflow)**,
  valeurs cellules, unité, **sémantique** (multiplicatif % / additif / cible). Reflète l'état
  **après écriture** (relecture de confirmation).
- `get_settings(group)` → un groupe (Vehicle, I/J, IGN, A/F Target, CH Setting, Front Panel,
  Main Logger…). Champs clés: **tailles injecteurs before/after**, **A/F sensor OTHER min/max**,
  A/F Target Map, rupteur/limites, capteurs réellement configurés.

### Écriture — toujours via approbation
- `propose_map_edit(map_id, changes[], rationale)` → écriture **map entière** en attente → **une**
  popup heatmap diff. `changes[]` = `{row, col, new_value}` (ou deltas). `rationale` = texte humain.
- `propose_settings_edit(group, changes[], rationale)` → **groupe** en attente → une popup liste.
- **Contrat de retour (obligatoire)**: statut final `accepted` / `rejected` /
  `accepted_with_edits`, **avec les valeurs réellement appliquées** (si l'utilisateur modifie à la
  main, l'IA doit connaître l'état réel pour ne pas diverger).

## 2. Forme des données d'une fenêtre capturée (CRITIQUE)

```
Window {
  label: str|null,
  sample_rate_hz: float,
  sample_count: int,
  timestamps_ms: float[],                 // un timestamp par échantillon — INDISPENSABLE (§4.3)
  channels: [
    {
      channel_id: int, label: str, unit: str,
      values: number[],                   // en UNITÉS PHYSIQUES déjà converties
      raw: number[],                       // brut, pour audit
      scale: number, scale_status: str,    // 'confirmed' | 'ground-truth' | 'correlation-partial' | 'raw'
      validity: 'ok' | 'phantom_no_sensor' | 'railed' | 'not_connected' | 'not_logged'
    }, ...
  ],
  engine_state: ('idle'|'cruise'|'accel'|'decel'|'fuel_cut')[]   // par échantillon (ou fournir de quoi le calculer)
}
```

> Toujours **physique ET brut + scale**. Physique seul → impossible de détecter une erreur
> d'échelle. Brut seul → l'IA refait le scaling à chaque tour.

## 3. Métadonnées qui font marcher le raisonnement

### 3.1 Validité des canaux (dériver de la config capteurs)
Marquer explicitement les canaux **fantômes** pour ne jamais les prendre pour vérité. Sur le
véhicule cible (voir §7), sont **fantômes/absents**: Pressure (pas de capteur → flotte ~28 PSI),
Throttle Position/Voltage (pas de TPS), knock, temp eau, temp admission. Exposer la **config
capteurs** (CH Setting / Vehicle / Front Panel) pour dériver `validity` automatiquement.

### 3.2 État moteur (filtrage)
Les meilleures données sont en **charge tenue (cruise/accel steady)**. Distinguer
steady / accel / decel / fuel-cut. **Exclure les coupures en décélération** (λ saturé en limite
haute capteur) de l'analyse de mélange. Calcul à partir de rpm, airflow, duty injection,
rpm_change_rate.

### 3.3 Délai sonde + timestamps
Wideband en retard de **~0,5–1 s** (transport échappement + réponse sonde). Avec timestamps
fiables, l'IA recale λ vs charge (décalage temporel) ou ne garde que les cellules stables. Exposer
le délai si connu/mesurable; sinon fournir le temps par échantillon pour qu'elle l'estime.

### 3.4 Échelles confirmées (à appliquer CÔTÉ MCP)
Logger EMU = valeur affichée ×10 → **physique = brut/10** pour: Ignition (°), I/J In/Out Duration
(ms), I/J In/Out Duty (%), I/J Adjustment Map (%), Pressure (PSI, fantôme). **A/F Meter: λ =
brut/100** (display = brut/10 = λ×10). **Airflow in/out V = brut/100**. Charge Efficiency = brut (%).
Le mapping **record→canal vient de l'en-tête `.lg2` (`code_table`)**, pas d'un ordre fixe.
(Preuves: `notes/handoff_lg2_channel_mapping_fix.md`, mémoire `em2-lg2-decode-facts`.)

## 4. Sémantique des maps (pour des corrections justes)

Exposer, par map: **multiplicatif vs additif**, l'unité, la **plage min/max autorisée**, et si les
cellules sont **interpolées**.

**I/J Adjustment Map** (modèle confirmé, validé à la ms): multiplicateur en %, par-dessus la
compensation injecteurs:
```
Output = Input × (inj_before / inj_after) × (1 + I/J_AdjMap% / 100)
```
Pour amener λ_mesuré → λ_cible dans une cellule:
```
nouveau(1 + %/100) = ancien(1 + %/100) × (λ_mesuré / λ_cible)
```
Appliquer avec un **gain < 1** (amortissement, ~0,5–0,7). Fournir les **bornes** (duty injecteur
max ~85 %, limites de map) pour ne jamais proposer d'illégal.

## 5. UX d'approbation — 3 ajouts (sur la base déjà validée)

La popup par map/groupe, heatmap diff avant/après surlignée, résumé, Accepter/Refuser en bloc,
détail cellule au survol = validé. Ajouts:
1. **Rationale affichée**: montrer le texte de justification de l'IA dans la popup (le *pourquoi*).
2. **Retour d'état réel** après décision (`accepted` / `rejected` / `accepted_with_edits` +
   valeurs finales) — cf. §1.
3. **Écran de revue groupé** (optionnel, précieux en itératif): si l'IA touche 3 maps, **un seul
   écran** listant les 3 diffs, chacun avec Accepter/Refuser + un « Tout accepter ». Granularité
   par map conservée, mais évite 3 popups successives pendant une session de pulls.

## 6. Garde-fous de l'app (filet, indépendant du jugement de l'IA)

- **Clamp** des valeurs hors plage (duty max, limites de map) + le signaler.
- **Limite de pas par itération** (plafonner un delta trop grand) — backstop anti-gain erroné.
- **Undo / rollback** vers la dernière map « known-good » + **snapshot auto avant chaque écriture
  acceptée**.
- **Jamais d'auto-apply** — humain toujours dans la boucle.
- **Pas de capteur de knock** sur le moteur cible → l'app ne doit pas laisser pousser l'avance
  agressivement; rester conservateur côté carburation.

## 7. Contexte véhicule cible

Mazda 626 **2.0L atmo** (pas de turbo), **E85**, injecteurs **364 → 550 cc**, **MAF fil chaud**,
**PAS** de TPS / capteur de pression / knock / temp. Wideband Bosch LSU réglée OTHER **6,80–13,60**
(= λ×10). Modèle injection: `Output = Input × (364/550) × (1 + I/J_AdjMap%)`. Limite: une seule
wideband = lecture **moyenne** des 4 cylindres (déséquilibre cylindre invisible). Cibles λ par
défaut (NA E85, modifiables): ~1,0 croisière, ~0,85–0,90 pleine charge. Tout se règle **en λ**
(AFR dérivé via stœchio configurable, E85 ≈ 9,765).

## 8. Boucle de tuning bout-en-bout

1. `get_settings(I/J, Front Panel, Vehicle)` → injecteurs, calibration A/F (OTHER), rupteur.
2. `get_map(I/J Adjustment Map)` + **axes**.
3. IA demande la conduite; `capture_start` → passe → `capture_stop`.
4. IA binne les échantillons (filtrés: steady, hors décél, λ recalé du délai sonde) dans les
   cellules de la map (mêmes axes).
5. Par cellule avec assez d'échantillons: λ_moyen vs cible → delta % amorti (gain ~0,5–0,7).
6. `propose_map_edit(..., rationale)` → popup → décision → IA récupère l'état réel.
7. Nouvelle passe → re-mesure → re-corrige les cellules hors cible → convergence.

## 9. Implications pour le backend (ce que ces outils exigent)

- **Buffer de capture** côté cœur: enregistrer la télémétrie horodatée en RAM entre start/stop;
  renvoyer la fenêtre complète (≠ flux SSE temps réel, qui reste pour le moniteur live).
- **Décodage canal** au standard `handoff_lg2` (code_table → canal, échelles, validity dérivée de
  la config capteurs lue dans les réglages).
- **Service d'approbation** (repris de `companion_app/approval/`): change set en attente groupé
  map/groupe, popup, retour d'état réel, audit + **snapshot auto** avant exécution.
- **Modèle de sémantique de map**: table déclarant par map {mult/add, unité, min/max, interpolé,
  formule}. L'aperçu « signal résultant » (PLAN §4 EMU-spécifique) en découle.
- **Map Select** persistant hors `.EM2` (registre/app).
