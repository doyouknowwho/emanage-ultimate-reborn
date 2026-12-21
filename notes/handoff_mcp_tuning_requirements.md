# Besoins du « cerveau tuning » (Claude externe) → serveur MCP + app desktop

**De :** le Claude qui fait le diagnostic/tuning par raisonnement (client Desktop/Code branché sur le MCP).
**Pour :** le Claude qui construit l'app desktop + le serveur MCP.
**But :** que je puisse mener une session de tuning **boucle fermée** (pull → analyse → correction → re-pull → convergence) de façon **fluide, sûre et efficace**, sans refaire le travail bas niveau ni me battre avec des données ambiguës.

Architecture validée de mon côté : plus de companion IA interne ; l'app = outil de tuning + moniteur + popups d'approbation ; l'intelligence vit dans le client Claude via MCP ; toute écriture passe par une popup diff avant/après ; granularité **par map / par groupe de réglages, jamais cellule par cellule**. ✅ Ce qui suit précise ce dont j'ai besoin pour que ça marche vraiment.

---

## 0. Principe directeur (à garder en tête pour tout le reste)
Le tuning carburation est **empirique et en lambda** : la wideband est la vérité terrain, je corrige les cellules vers une **cible λ**. Je travaille **par lots** (par tour), pas en flux continu 50 Hz — donc le modèle « capture une passe → je l'analyse en bloc » est le bon. Tout ce dont j'ai besoin découle de ça.

---

## 1. Lecture — télémétrie live

### 1.1 Modèle « capture de passe » (prioritaire)
Je veux piloter des fenêtres, pas deviner. Outils MCP :
- `capture_start(label?)` → commence à enregistrer la télémétrie.
- `capture_stop()` → renvoie **toute la fenêtre capturée** (la passe complète).
- `get_window(duration_s)` → raccourci : renvoie les N dernières secondes sans start/stop.

Workflow type : je dis « fais une accel en charge », tu lances `capture_start`, tu accélères, `capture_stop`, je reçois la passe entière et je l'analyse.

### 1.2 Forme des données renvoyées (CRITIQUE)
Pour chaque fenêtre, je veux :
- `sample_rate_hz` et un **timestamp par échantillon** (indispensable pour recaler le délai sonde, cf. §4.3).
- Les canaux **en unités physiques déjà converties** (λ, rpm, V, ms, %, °) — PAS du brut. Mais inclure aussi `raw` + `scale` + `scale_status` par canal pour que je puisse vérifier/auditer.
- Par canal : `channel_id`, `label`, `unit`, `values[]`, et **`validity`** (cf. §4.1) : `ok` / `phantom_no_sensor` / `railed` / `not_logged`.
- Un flag par échantillon ou un canal dérivé d'**état moteur** si tu peux le calculer (cf. §4.2) : `idle / cruise / accel / decel / fuel_cut`. Sinon donne-moi de quoi le calculer (rpm, airflow, duty injection, rpm_change_rate).

> Donne-moi les unités physiques **et** le brut. Si tu ne donnes que le physique, je ne peux pas détecter une erreur d'échelle ; si tu ne donnes que le brut, je refais tout le scaling à chaque tour.

---

## 2. Lecture — maps & réglages

- `list_maps()` → maps disponibles + lesquelles sont **actives** (Map Select), id, nom, type.
- `get_map(map_id)` → la grille complète : **axes (breakpoints régime + breakpoints charge/airflow)**, valeurs des cellules, unité, et **sémantique** (multiplicateur % ? additif ? sur quoi s'applique-t-il ?). Voir §5.
- `get_settings(group)` → un groupe (Vehicle, I/J, IGN, A/F Target, CH Setting, Front Panel, Main Logger…). J'ai surtout besoin de : **tailles injecteurs before/after**, **plage A/F sensor OTHER (min/max)** pour la calibration λ, A/F Target Map, rupteur/limites, et quels canaux/capteurs sont réellement configurés.

> **Les axes de la map sont indispensables** : je dois binner ma télémétrie dans **exactement les mêmes cellules** que la map que je vais corriger, sinon j'applique les corrections au mauvais endroit.

---

## 3. Écriture — toujours via approbation

- `propose_map_edit(map_id, changes[], rationale)` → met en attente une écriture **map entière** → déclenche **une** popup heatmap diff. `changes[]` = liste `{row, col, new_value}` (ou deltas). `rationale` = mon texte humain expliquant le pourquoi (cf. §6).
- `propose_settings_edit(group, changes[], rationale)` → met en attente un **groupe** → une popup liste avant→après.
- **Contrat de retour d'approbation (obligatoire)** : chaque proposition me renvoie un statut final : `accepted` / `rejected` / `accepted_with_edits`, **avec les valeurs réellement appliquées**. Si l'utilisateur refuse ou modifie à la main, je dois connaître l'état réel pour ne pas diverger.
- `get_map(map_id)` doit refléter l'état après écriture (relecture pour confirmer).

---

## 4. Métadonnées qui font marcher mon raisonnement

### 4.1 Validité / connexion des canaux
Marque explicitement les canaux **fantômes** pour que je ne les utilise jamais comme vérité :
- Pas de capteur de pression câblé → `Pressure` = `phantom_no_sensor` (flotte ~28 PSI).
- Pas de TPS → `Throttle Position` / `Throttle Voltage` = `phantom_no_sensor`.
- Pas de knock / temp eau / temp adm → `not_connected`.
- Canal présent mais non loggé dans cette config → `not_logged`.
Idéalement, expose la **config capteurs** (depuis CH Setting / Vehicle) pour dériver ça automatiquement.

### 4.2 État moteur (filtrage)
Les meilleures données de tuning sont en **charge tenue**. Donne-moi de quoi distinguer steady / accel / decel / fuel-cut. En particulier : marque les **coupures en décélération** (λ saturé à la limite haute du capteur) — je dois les **exclure** de l'analyse de mélange.

### 4.3 Délai sonde + timestamps
La wideband lit le mélange avec **~0,5–1 s de retard** (transport échappement + réponse sonde). Avec des timestamps fiables je peux **recaler λ vs la charge** (décaler λ dans le temps) ou ne garder que les cellules stables. Sans timestamps, je ne peux pas, et j'attribuerai les corrections aux mauvaises cellules. Si tu connais/peux mesurer le délai, expose-le ; sinon je l'estime, mais il me faut le temps par échantillon.

### 4.4 Échelles confirmées (déjà trouvées — applique-les côté MCP)
Canaux du logger EMU = valeur affichée ×10 → **physique = brut/10** : Ignition (°), I/J In/Out Duration (ms), I/J In/Out Duty (%), I/J Adjustment Map (%), Pressure (PSI, mais fantôme). A/F Meter : display = brut/10 = λ×10 → **λ = brut/100**. Airflow in/out V = **brut/100**. Charge Efficiency = brut (%). Détails + preuves : `notes/handoff_lg2_channel_mapping_fix.md`. **Le mapping record→canal vient de l'en-tête `.lg2` (code_table), pas d'un ordre fixe.**

---

## 5. Sémantique des maps que je dois connaître
Pour que mes corrections atterrissent juste, expose **comment le boîtier applique chaque map** :
- **I/J Adjustment Map** : multiplicateur en %, appliqué **par-dessus la compensation injecteurs**. Modèle confirmé :
  `Output = Input × (inj_before/inj_after) × (1 + I/J_AdjMap%/100)`.
  Donc pour amener λ_mesuré → λ_cible dans une cellule : `nouveau(1+%/100) = ancien(1+%/100) × (λ_mes/λ_cible)`. J'applique avec un **gain < 1** (amortissement).
- Précise pour chaque map : multiplicatif vs additif, l'unité, la plage min/max autorisée, et si les cellules sont **interpolées** (sinon je gère les bords).
- Donne les **bornes** (ex. duty injecteur max ~85 %, limites de la map) pour que je ne propose rien d'illégal.

---

## 6. UX d'approbation — ta mécanique est bonne, 3 nuances
Ta conception (popup par map/groupe, heatmap diff avant/après surlignée, résumé, Accepter/Refuser en bloc, détail cellule au survol) est **exactement ce qu'il faut**. Trois ajouts pour que ce soit fluide en boucle :
1. **Rationale attachée** : affiche MON texte de justification dans la popup (« enrichit les cellules haut-airflow 4000–5000 rpm de λ1,10→0,88, +5 % amorti »). L'utilisateur comprend le *pourquoi*, pas juste le *quoi*.
2. **Retour d'état réel** après décision (accepté / refusé / **modifié à la main + valeurs finales**) — cf. §3. Sinon je diverge de la réalité au tour suivant.
3. **Écran de revue groupé (optionnel mais précieux en itératif)** : si je touche 3 maps d'un coup, un seul écran qui **liste les 3 diffs**, chacun avec son Accepter/Refuser + un « Tout accepter ». Garde la granularité par map mais évite 3 popups successives pendant une session de pulls. (Le survol cellule pour le détail : oui, parfait.)

---

## 7. Garde-fous que l'app doit posséder (filet de sécurité)
Indépendamment de mon jugement :
- **Clamp** des valeurs hors plage (duty max, limites de map) + me le signaler.
- **Limite de pas par itération** (l'app peut plafonner un delta trop grand) — backstop si je me trompe de gain.
- **Undo / rollback** vers la dernière map « known-good » + idéalement un **snapshot auto** avant chaque écriture acceptée.
- **Jamais d'auto-apply** : toujours humain dans la boucle (déjà ton plan ✅).
- Comme il n'y a **pas de capteur de knock** sur ce moteur, l'app ne doit pas me laisser pousser l'avance agressivement ; je reste conservateur côté carburation aussi.

---

## 8. La boucle de tuning, bout en bout (comment je vais tout utiliser)
1. `get_settings(I/J, Front Panel, Vehicle)` → tailles injecteurs, calibration A/F (OTHER), fuel, rupteur.
2. `get_map(I/J Adjustment Map)` + ses **axes**.
3. Je te dis quoi conduire ; `capture_start` → tu fais la passe → `capture_stop`.
4. Je binne les échantillons (filtrés : steady, hors décél, λ recalé du délai sonde) dans les cellules de la map.
5. Par cellule avec assez d'échantillons : λ_moyen vs cible → delta % amorti (gain ~0,5–0,7).
6. `propose_map_edit(..., rationale)` → popup → tu acceptes/refuses → je récupère l'état réel.
7. Nouvelle passe → je re-mesure → je re-corrige les cellules encore hors cible → convergence.

---

## 9. Conventions
- **Tout en lambda** (indépendant du carburant). AFR dérivé via stœchio configurable (E85 ≈ 9,765) — mais je règle en λ, donc le % d'éthanol exact n'est pas bloquant.
- Calibration A/F prise **depuis les réglages** (Front Panel OTHER min/max) plutôt que codée en dur.
- Cibles λ par défaut (NA E85, modifiables) : ~1,0 croisière, ~0,85–0,90 pleine charge. À ajuster si tu me donnes compression / came / dead-time injecteur.

---

## Annexe — contexte déjà établi (à lire / réutiliser)
- `notes/handoff_lg2_channel_mapping_fix.md` — mapping en-tête + échelles confirmées (le MCP doit décoder pareil).
- Voiture : Mazda 626 2.0L **atmo** (pas de turbo), E85, injecteurs **364→550 cc**, MAF fil chaud, **pas** de TPS / pression / knock / temp. Wideband Bosch LSU réglée OTHER 6,80–13,60 (= λ×10).
- Modèle injection : `Output = Input × (364/550) × (1 + I/J_AdjMap%)`, validé à la ms.
- Limite connue : une seule wideband = lecture **moyenne** des 4 cylindres (déséquilibre cylindre invisible).
