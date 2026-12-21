# QA MCP `e-manage-reborn` — corrections

> **MàJ 2026-06 — CORRIGÉ directement dans `reborn_app/backend/`** (par le client tuning). Voir « État » ci-dessous. ⚠️ **L'app doit être redémarrée** pour recharger le backend.

## État des corrections
- ✅ **#1 payload / #3 collisions / #7 fantômes** — réglés à la racine : `hardware.py` n'expose plus les 106 canaux du catalogue lg2 (ordre fixe faux) mais une **table LIVE explicite ground-truthée** `LIVE_CHANNELS` (**13 canaux**, bons index/échelles). Payload divisé par ~8.
- ✅ **#2 `-4096`** — filtré dans `_to_app_sample` → `value = None` (jamais exposé comme nombre).
- ✅ **#4 Out Dur (1111)** — était à l'index 10 (= slot d'AdjMap) ; remis à l'index 8. Le modèle d'injection se vérifie (Out 1,1 ms = In 1,6 × 364/550 × 1,10 ✓).
- ✅ **#5 raw≠value/scale (1113)** — ce n'était PAS un bug : c'est l'**offset −5** du codage live (`% = raw·0,1 − 5`). La fenêtre expose maintenant `offset` pour réconcilier.
- ✅ **#6 échelles /10** — uniformisées (durées ms, duty %, adj %).
- ✅ **#8 Airflow Output (1107)** — exclu de la table (lisait 0,03 V parasite).
- ✅ **#9 engine_state** — classifié (`idle/accel/cruise/decel/fuel_cut`) dans `hardware._classify_state`, + histogramme `engine_state_counts` et **`summary` par canal** (min/moy/max/dernier) ajoutés à la fenêtre pour exploitation sans parser tous les échantillons.
- 🔶 **#10 get_settings incomplet** — NON traité (décodage `/api/settings` à enrichir : I/J lag-time, sélection capteur A/F, Map Select, etc.). Les réglages critiques pour le tune (tailles injecteurs, A/F OTHER, rupteur) sont déjà présents.
- 🔶 **À re-valider live** : les index ground-truthés (1101/1104/1141/1123/1113) sont sûrs ; le cluster I/J (1109-1112, ancré par 1113@10) est haute-confiance ; 1117/1120/1102 sont marqués `correlation-partial` (à confirmer au curseur). Pas d'impact tuning (je règle sur λ/airflow/adjmap qui sont sûrs).

Fichiers touchés : `reborn_app/backend/hardware.py`, `reborn_app/backend/telemetry.py`.

---

## (Détail d'origine de l'audit, conservé pour référence)


Audit fait en live (moteur au ralenti ~810 tr/min) sur `get_settings`, `list_maps`, `get_map(ij_adj_p)`, `get_window(5)`. Classé par priorité.

## ✅ Ce qui marche (NE PAS casser)
- Canaux de tuning clés **sains et cohérents** : RPM (1101)=810, **Airflow Input V (1104)=2,17 V** (axe de charge), **A/F→λ (1141)=0,91** (`unit:"λ"`, scale 0,01), **Ignition (1123)=7,8°**, **AdjMap valeur scaled (1113)=10 %**.
- **Cohérence croisée** : à 2,17 V / 810 tr/min la map `ij_adj_p` donne ~10 % et le live AdjMap lit 10 %. 👍
- `get_map(ij_adj_p)` : axes (rpm 400→7000 × airflow 2,0→5,0 V), cells, `valueScale 0.1`, `baseline` — tout bon.
- Mes échelles « ground-truth » sont appliquées sur les bons canaux.

---

## 🔴 P0 — bloquants / intégrité des données

**1. Payload trop gros.** `capture_stop` = **2,6 M caractères** pour quelques secondes ; `get_window(5)` = 296 k. Ça inclut `values`+`raw` pour les **106 canaux**. → satures le contexte client à chaque appel.
  - Correctif : **ne renvoyer que les canaux réellement loggés** (les 8 du Main Logger / ceux de l'en-tête `code_table`), pas 106. + option `channels=[...]` (filtre) + mode agrégé/sous-échantillonné (ex. renvoyer min/mean/max par cellule, ou 1 point sur N).

**2. Marqueur invalide `-4096` renvoyé comme vraie valeur.** Canaux concernés : 1183 (Throttle Opening Rate), 1185 (Remote), 1186 (AAC Duty), 1187/1188/1189 (Relays), 1192 (Sub I/J Adj), et 1197 (I/J P In Dur)=20480 aberrant. Tous en `validity:"ok"`.
  - Correctif : détecter `-4096` (et valeurs hors plage) → `validity:"not_logged"` ou `null`. **Jamais** passer `-4096` comme nombre.

**3. Collisions de mapping canal→colonne.** Plusieurs `channel_id` renvoient des données IDENTIQUES (même slot record) :
  - `I/J Output Duration (1111)` raw 149-150 **== `I/J Adjustment Map (1113)` raw 149-150**
  - `Auxiliary Output (1182)`=19 **== `Sub I/J Adjustment (1191)`=19**
  - `RPM Change Rate (1184)`=35-531 **== `Valve Timing (1190)`=35-531**
  - Cause : le mapping record→canal n'est PAS strictement tiré de l'en-tête `code_table`. → Correctif : **mapper exclusivement via `code_table` (slot→1100+code) et n'exposer que les slots présents** ; marquer le reste `not_logged`. (Ça règle #1, #2 et #3 d'un coup.)

**4. `I/J Output Duration (1111)` physiquement faux.** Au ralenti il affiche **15 ms** (raw 149) alors qu'il devrait être ~**1,5 ms** (In Dur≈2,0 ms × 0,662 × 1,10 ≈ 1,46 ms). Conséquence de #3 (lit la colonne d'AdjMap). À re-mapper.

---

## 🟠 P1 — échelles / validité

**5. `raw` ≠ `value/scale` sur 1113.** AdjMap : `raw=149` mais `value=9,9` (=99×0,1). La valeur scaled est correcte (10 %) mais le champ `raw` est faux/croisé. → garantir l'invariant `value == raw*scale (+offset)`.

**6. Échelles /10 pas appliquées uniformément.** Restés en `raw` alors qu'ils ont une échelle connue : `1109 I/J Input Duration` (→ms), `1112 I/J Output Duty` (→%), `1116 Sub I/J Duty` (→%). À aligner sur 1110/1111/1113 (tout en /10).

**7. Canaux fantômes pas marqués.** Aucun capteur branché mais renvoient des valeurs en `validity:"ok"` :
  - Pression : 1124-1128, 1131-1134, 1144-1147, **1193-1196 (=-4,10)**, 1160-1163 → `phantom_no_sensor`.
  - FUEL/OIL PRESS : 1170-1177 (1173=0,29-0,79 ; 1175/1176=-4,10 ; 1177=0,04-0,53) → fantômes.
  - Températures : 1135-1140, 1149-1152, 1164-1169 → pas de capteur.
  - Throttle : 1103, 1122 (pas de TPS).
  - (Réglé en grande partie par #3 si on n'expose que les canaux loggés.)

**8. `Airflow Output V (1107)` = 0,03 V** alors que `Airflow Input V (1104)` = 2,17 V. Le débitmètre Mazda hotwire sort probablement un signal **Hz** (1108=17 Hz vs 1105 In=23 Hz), pas une tension → vérifier l'échelle/pertinence de 1107 (ou le marquer correlation-partial/N.A.). Non bloquant (l'axe de charge = Input V).

---

## 🟡 P2 — état moteur + complétude réglages

**9. `engine_state` vide** — tous les échantillons à `''`. À remplir : `idle/accel/cruise/decel/fuel_cut` (j'en ai besoin pour exclure les décél ; sinon je le calcule côté client à partir de rpm/airflow/rpm_change_rate).

**10. `get_settings` incomplet.** Tabs très partiels. Ajouter ce qui sert au tuning :
  - **I/J Lag Time / dead-time injecteur** (important avec les 550 cc).
  - Sélection capteur A/F (le dropdown OTHER), pas seulement la plage 6,80–13,60.
  - États **Map Select** (quelles maps actives).
  - IGN : input/output CH, HONDA Distributor, IGN adjustment.
  - CH Setting : activations knock / temp eau / temp adm / Airflow Input 2 / Analog Input.

---

## Note de fond
La racine de #1/#2/#3/#7 est la même : **le record n'a pas 106 canaux en ordre fixe — il a les ~8 canaux choisis (Main Logger) aux slots de l'en-tête `code_table`.** Si le MCP n'expose que ces canaux-là (et marque le reste `not_logged`), le payload chute, les `-4096` disparaissent, les doublons disparaissent, et les fantômes disparaissent. C'est LE correctif à prioriser. Réf : `notes/handoff_lg2_channel_mapping_fix.md`.
