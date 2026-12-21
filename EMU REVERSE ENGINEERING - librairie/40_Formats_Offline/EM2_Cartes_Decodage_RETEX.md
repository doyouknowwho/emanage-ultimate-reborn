# RETEX — Décodage des cartes 16x16 dans un fichier EM2

## Objectif

Documenter, pour les sessions futures (Claude inclus), **comment décoder les cartes de calibration 16x16 d'un fichier `.EM2`** côté lecture disque, et fournir le catalogue d'offsets confirmé. Ce RETEX complète [Modele_Binaire_EM2.md](Modele_Binaire_EM2.md) (qui borde la structure de fichier) par le détail interne des pages de carte.

## Périmètre

- Statut : **CONFIRMÉ** par corrélation binaire + vérité terrain (captures d'écran du logiciel d'origine sur `save1.EM2`).
- Inclus : disposition d'une page de carte, échelles, marqueur "non utilisé", catalogue des 7 cartes visibles dans l'UI, méthode de découverte.
- Exclu : cartes de base hors-UI (pages 0x03/0x08/0x09), sémantique fine des paramètres, les deux files persistantes de fin de fichier.
- Livrable associé : l'extension VSCode `vscode-em2-viewer/` (parser autonome en TypeScript, port de ce RETEX).

## Faits établis

### Structure de fichier (rappel)

`0x337C` octets = `0x2730` (snapshot e-manage) + `0x0800` + `0x044C` (deux files persistantes). Les cartes vivent dans le snapshot, à des bases de page fixes (cf. `PAGE_BASES` dans [rebuild_client/src/emu_client/em2.py](../../rebuild_client/src/emu_client/em2.py)).

### Disposition d'une page de carte

Pour une page de carte à `base` :

| Offset relatif | Taille | Contenu |
|---|---|---|
| `+0x00` | 16 × `int16` | **axe colonnes** = rpm (valeur brute = rpm affiché) |
| `+0x20` | 2 × `int16` | padding (0,0) |
| `+0x24` | 16 × `int32` | **axe lignes** = tension ou pression, **valeur / 1000** (ex. `2000` → 2.00 V ; `2800` → 2.8 PSI) |
| `+0x64` | 256 × `int16` | **données 16x16**, row-major `cells[ligne][colonne]`, **valeur affichée = brut / 10** |

- `0x64 = 0x24 (axe colonnes + padding) + 0x40 (axe lignes int32)`.
- Une page de carte occupe donc ≈ `0x264` octets (`0x64` en-tête + `0x200` données).
- **Marqueur "non utilisé"** : cellule `int16 = 0xFFFF` (−1) → affichée `-`. Une carte entièrement à `0xFFFF` est "non utilisée" (ex. A/F Target dans `save1`).
- L'axe colonnes et l'axe lignes sont stockés **dans le fichier**, pas déduits : il faut les lire, pas les coder en dur (ils changent selon la voiture / la sélection d'axe P vs Q).

### Catalogue confirmé (cartes visibles dans l'UI)

| Carte UI | Page | Base | Axe lignes | Unité valeur |
|---|---|---|---|---|
| Airflow Adjustment Map | 0x02 | `0x0244` | tension (V) | % |
| Injector Adjustment Map P (I/J Map1) | 0x06 | `0x07B0` | tension (V) | Duty % |
| Injector Adjustment Map Q (I/J Map2) | 0x07 | `0x0A1C` | pression (PSI) | Duty % |
| A/F Target Map | 0x0A | `0x1018` | tension (V) | A/F |
| Ignition Adjustment Map P (Map1) | 0x10 | `0x1880` | tension (V) | deg |
| Ignition Adjustment Map Q (Map2) | 0x11 | `0x1AEC` | pression (PSI) | deg |
| Data Sampling Map (A/F) | 0x1E | `0x2358` | tension (V) | A/F |

- L'axe lignes "voltage" stocke V×1000 (`2000..5000`), l'axe "pression" stocke PSI×1000 (`0..42000`). On peut auto-détecter l'unité par la magnitude, mais le catalogue ci-dessus la fixe par carte (= sélection P/V vs Q/PSI dans l'UI).
- Les pages P/Q partagent le **même** axe colonnes rpm ; seul l'axe lignes diffère.
- "Data Sampling Map" : données échantillonnées en runtime ; les cellules à `0` y sont traitées comme "non échantillonné" (blanc), pas comme une valeur A/F nulle.

### Piège résolu — axe-template vs vraie carte

L'axe colonnes Airflow (`500,1000,…,8000`) apparaît **dupliqué** à plusieurs bases (`0x0244`, `0x04B0`, `0x071C`, `0x0C88`, `0x0EF0`). Seule **une** de ces bases (`0x0244`) porte un axe lignes `int32` tension valide à `+0x24` **et** un bloc de 512 octets de données : c'est la vraie carte. Les autres sont des templates d'axe ou des pages courtes (ex. page 0x04 ne fait que `0x48` octets avant la page 0x05). **Critère de validation d'une page de carte : axe colonnes plausible + axe lignes monotone à `+0x24` + 512 octets de données à `+0x64`.**

### Catalogue des paramètres scalaires (page 0x01, snapshot)

Confirmés contre les captures UI de `save1.EM2`. Offsets en espace fichier. `int16` little-endian sauf indication.

| Onglet | Champ | Offset | Encodage | save1 |
|---|---|---|---|---|
| Vehicle | Engine Code | `0x9D` | string | "Universal" |
| Vehicle | Engine Size | `0x82` | int16 cc | 1998 |
| Vehicle | # of Cylinders | `0x92` | uint8 | 4 |
| Vehicle | Crank Angle Type | `0x88` | string | "MZ_1" |
| Throttle | Throttle MIN | `0xD8` | int16 ÷100 V | 0.10 |
| Throttle | Throttle MAX | `0xDC` | int16 ÷100 V | 0.10 |
| CH Setting | Anti Engine Stall ON | `0x100` | int16 ÷10 °C | −20.0 |
| Front Panel | OPTION1 range low | `0x10C` | int16 ÷100 | 6.80 |
| Front Panel | OPTION1 range high | `0x10E` | int16 ÷100 | 13.60 |
| Front Panel | Warning RPM | `0x168` | int16 rpm | 6500 |
| A/F Target | Rpm Start | `0x184` | int16 rpm | 750 |
| A/F Target | Water Temp high | `0x17A` | int16 °C | 100 |
| A/F Target | Start Time | `0x17C` | int16 s | 120 |
| A/F Target | Feedback Cycle | `0x17E` | int16 ms | 200 |
| A/F Target | Feedback Amount | `0x180` | int16 ÷10 % | 0.5 |
| I/J | I/J Size Before | `0x1C4` | int16 cc/min | 364 |
| I/J | I/J Size After | `0x1CC` | int16 cc/min | 550 |
| IGN | IGN Cut Start | `0x1EA` | int16 rpm | 310 |
| IGN | IGN cut rpm | `0x1EC` | int16 rpm | 7000 |
| IGN | Shift Up | `0x1EE` | int16 rpm | 3500 |
| IGN | Throttle Position | `0x1FA` | int16 % | 50 |
| Main Logger | Cycle | `0x218` | int16 ms | 20 |
| A/T Shift | rpm Condition | `0x22C` | int16 rpm | 5000 |
| A/T Shift | Shift-up Condition | `0x22E` | int16 rpm/50ms | 500 |
| A/T Shift | Shift-up Time | `0x230` | int16 ms | 20 |
| A/T Shift | Shift-down Condition | `0x234` | int16 rpm/50ms | 500 |
| A/T Shift | Shift-down Time | `0x236` | int16 ms | 20 |
| A/T Shift | T.P. Condition | `0x23A` | int16 % | 90 |

- La page 0x01 (`0x0080..0x023C`) concentre les paramètres ; ses sous-pages `01/00..09` (cf. `PAGE01_BOUNDS` dans `em2.py`) délimitent les blocs.
- I/J channel map (CH-1..4 Map1/Map2) : paires packées à `0x0190..0x019F` (`0x0201`,`0x0403` = maps 1,2,3,4).
- Main Logger 8 canaux : octets de codes à ≈ `0x021A` (même schéma `code` que `code_table` LG2).
- **Champs enum/dropdown non décodés** (Airflow Meter Type/Spec, RPM Signal Type, sensor analogique K6A(DENSO)…) : stockés en index vers des tables internes de l'exe ; les nommer nécessite ces tables. Présents mais non interprétés.

### Champs enum / dropdown et leurs tables (.dat)

Les dropdowns des onglets Parameter Setting sont, selon le champ, stockés soit en **chaîne**, soit en **index/id** renvoyant à un fichier `.dat` de la racine `original_software`. Tables décodées :

| Fichier .dat | Record | Contenu | Stockage dans l'EM2 |
|---|---|---|---|
| `crank.dat` | 16 o : name[16] | Crank Angle Type (29 entrées NS_1…SB_3) | **string** @0x88 (le nom, pas l'index) |
| `afc_sw.dat` | 20 o : id(u8)+name[19] | Airflow Meter Spec (43 entrées, ids **épars non séquentiels**) | **id u8** @0x97 (l'id, ex. 160=MZ_HW-1) |
| `af.dat` | 22 o : name[16]+3×u16 | A/F sensor presets (9 : NGK AF BOOST…INNOVATE) | index (cf. `load_af_sensor_definitions`) |
| `temp.dat` / `temp_water.dat` | header(count u16 + 16×i16 axe −200..1300°C) + 48 o : name[16]+16×i16 courbe | Intake / Water Temp sensor (10 / 9 entrées) | index 0-based |
| `engine.dat` | 116 o : name[16]+params | Engine Code presets (126) | **string** @0x9D (le nom ; "Universal" n'y est pas → picker seul) |

Champs enum/numériques EM2 confirmés/probables (en plus du tableau scalaire) :

| Onglet | Champ | Offset | Encodage | save1 | Confiance |
|---|---|---|---|---|---|
| Vehicle | Airflow Meter Type | `0x90` | u8 enum (0=Hotwire,1=Pressure,2=Flap,3=Karman) | Hotwire | probable (offset non isolé) |
| Vehicle | Airflow Meter Spec | `0x97` | u8 id → afc_sw.dat | MZ_HW-1 | confirmé |
| Vehicle | Vehicle Speed Pulse | `0x94` | u8 | 2 | probable |
| Vehicle | Vehicle Speed Adj. | `0x95` | u8 % | 1 | probable |
| Data Sampling | Upper T.P. Sampling | `0x25BE` | u8 | 0 | confirmé (A/B Upper_TP_Sampling_1 vs _2 = 1 vs 2) |

- **Non décodables depuis les fichiers** : le preset `K6A(DENSO)` (Analog Input pressure) n'apparaît dans aucun `.dat`/`.def`/ressource — il est **hardcodé dans `eManagerII.exe`**. RPM Signal Type (`@0x93`?), Off Set Angle (`@0x86`?, vaut 0 → indistinct du padding), Analog Input mode (`@0xf5`?) et Knock (`@0xfb`?) restent des **hypothèses** (aucun fichier A/B ne les isole ; `Baseline_save.EM2` est un fichier blanc rempli de 0x00/0xFF, pas un A/B à un champ).
- `aosns.dat` n'est PAS une table de noms (courbes de scaling capteur analogique). `em2_scale.def`, `PR_kPa_table.def`, `GSC_USRSET.DEF` = tables de calibration, pas d'énumération de libellés.

### Cartes de base / pages internes 0x03, 0x08, 0x09

Vérifié sur les 8 fichiers EM2 (toutes statiques, jamais peuplées, y compris le vrai tune mazda 626 e85) :

- **0x03** (base 0x04B0) et **0x09** (base 0x0EF0) : **simples templates d'axe** (axe colonnes rpm 500..8000), pas de carte (axe lignes nul, data nulle, ou page trop courte). 0x03 est le candidat « Airflow Output Map » (radio opposé à Airflow Adjustment) mais ne contient aucune donnée.
- **0x08** (base 0x0C88) : **vraie carte 16×16 mais layout `CONTIG_0X20`**, PAS le layout générique. Disposition : axe colonnes int16 @+0x00 (rpm 500..8000) ; axe lignes int16 @+0x20 **brut** (charge/TP 1,3,6,10,…,100, sans ÷1000) ; **données 16×16 int16 @+0x40** (file 0x0CC8). Vide (0x0000) partout → échelle valeur non confirmée (convention ÷10). ⚠️ NE PAS la lire avec le reader générique +0x24/+0x64.

Conclusion : **aucune nouvelle carte UI** ; l'ensemble fermé reste Airflow 0x02, InjP 0x06, InjQ 0x07, AFtarget 0x0A, IgnP 0x10, IgnQ 0x11, DataSampling 0x1E. 0x08 est ajoutée au viewer comme « Base Map (interne) » avec le reader CONTIG.

### Map Select et Trace (couleurs) — RÉSULTAT NÉGATIF

**Ni l'état des cases Map Select, ni la palette de couleurs Trace ne sont persistés dans le `.EM2`.** Ce sont des **défauts de l'application** (registre/INI), pas du contenu fichier. Preuves :
- Aucun bitfield ne reproduit l'ensemble coché (6 cartes) ; le run 0/1 candidat (0x01DC) ne donne que 4 flags et est identique entre save1 et le tune mazda (deux configs réelles).
- Aucune table COLORREF contiguë de 12 entrées. Les seuls dwords « couleur » (jaune `0x0000FFFF`) sont dans les en-têtes de queue (0x2736/0x273A/0x2F36/0x2F3A) et sont **constants dans les 8 fichiers, y compris le Baseline blanc** → constantes d'en-tête, pas la palette utilisateur.
- save1 et mazda sont **byte-identiques** sur tout l'en-tête/paramètres (0x0000..0x0243) et les deux queues ; leurs 448 différences sont uniquement dans les données de carte.

→ Ne PAS ajouter de décodeur Map-Select/Trace : il n'y a rien à lire dans le fichier.

### Files persistantes de fin (tail1 v_manage, tail2 f_manage)

| Segment | Magic @début | Structure | État |
|---|---|---|---|
| tail1 `v_manage` 0x2730..0x2F2F | **`vcon`** (76 63 6F 6E) + `01 00 FF FF 00 00 FF FF` | 5 slots de record (stride 0x164) = en-tête axe rpm 500..8000 (16×i16 + FFFF) + corps 322 o **vide** | corps toujours nuls |
| tail2 `f_manage` 0x2F30..0x337B | **`gfc@`** (67 66 63 40) + même motif | 2 blocs axe rpm (stride 0x168) + **grille 256 o à 0x93** @0x300C (16×16 défaut) + courbes « seed » State-B @0x3278..0x331F | grille = template d'init |

- Le magic `gfc` correspond aux fichiers firmware `gfc01.p` / `gfc_u.bin` de la racine → partition de persistance f-manage.
- **Découverte clé** : les deltas « 163 o (f_manage) + 3 o (v_manage) » des livrables de diff sont une **initialisation one-time identique sur tous les saves édités**, PAS du contenu par-save. Le réglage testé (cycle logger, etc.) ne laisse **aucune trace dans les queues** — il vit dans le snapshot principal. Deux états seulement : State A (Baseline/save1/mazda, zone seed nulle) et State B (5 saves édités, zone seed peuplée d'un jeu de courbes fixe).
- Sémantique fine des en-têtes (12 o), de la grille 0x93 et des courbes seed = **inconnue** (cohérent avec Modele_Binaire_EM2.md : queues opaques à préserver byte-à-byte).

## Méthode de découverte (réutilisable pour d'autres formats binaires)

1. **Fermer la structure macro d'abord** : taille de fichier, segments (ici via les fonctions load/save décompilées → [Modele_Binaire_EM2.md](Modele_Binaire_EM2.md)).
2. **Récupérer une vérité terrain** : captures d'écran du logiciel d'origine pour le fichier exact (valeurs de cellules, axes, unités, increments affichés).
3. **Scanner les zones uniformes** : runs d'octets puis de **mots 16 bits** identiques (`len ≥ 12`). Une carte avec des lignes constantes (ex. 16 cellules à 24.0) saute aux yeux. Astuce clé : si le scan d'octets ne trouve rien mais que des valeurs constantes existent à l'écran, **rescanner en int16** (240 = `0xF0 0x00`, invisible en run d'octets).
4. **Caler l'échelle sur la vérité terrain** : 24.0 affiché ↔ `240` stocké → ÷10. 2.00 V ↔ `2000` → ÷1000.
5. **Trouver la base de carte** par soustraction : si la ligne d'index 7 est à l'offset `O`, base données = `O − 7×16×2`.
6. **Localiser les axes** par recherche de séquence connue (la liste rpm `400,700,800,1000…`, la rampe tension `2000,2200,…`).
7. **Valider sur plusieurs cartes** et reconfirmer chaque cellule contre la capture (row0, row1) avant de figer.
8. **Exploiter les fichiers A/B** (`Baseline_save`, `Main_logger_cycle_*`, `Upper_TP_Sampling_*`) : un diff isole le champ modifié par un seul réglage — voir `scripts/diff_em2_segments.py` et `notes/livrables/*_diff.md`.

## Inconnues / Reste à fermer

- Cartes de **base** (carburant/allumage de base) probablement en pages 0x03 / 0x08 / 0x09 (axe colonnes `500..8000` présent, layout interne à confirmer — pages 0x08/0x09 sont `CONTIG_0X20`).
- Sémantique des **paramètres** (onglets Parameter Setting). Indices déjà repérés : I/J Size before/after en `int16` à `0x01C4` (=364) et `0x01CC` (=550) dans `save1`.
- Les deux **files persistantes** de fin (`0x2730+`) restent opaques (cf. Modele_Binaire_EM2).
- Le marqueur de blanc exact de la Data Sampling Map (0 vs autre) mérite confirmation sur un fichier avec sampling partiel.

## Implications pratiques

- Un viewer/diff doit **lire les axes depuis le fichier**, pas les supposer.
- Échelle valeur ÷10, échelle axe lignes ÷1000, blanc = `0xFFFF` : ces trois règles couvrent les 7 cartes UI.
- Tout writer EM2 doit préserver à l'octet près les zones non décodées (cf. règles write-safe).

## Sources amont

- Vérité terrain : captures UI `save1.EM2` (corpus utilisateur, 2026-06-01).
- `PAGE_BASES` : [rebuild_client/src/emu_client/em2.py](../../rebuild_client/src/emu_client/em2.py).
- Structure fichier : [Modele_Binaire_EM2.md](Modele_Binaire_EM2.md) (FMT-001, FMT-003).
- Livrable : extension `vscode-em2-viewer/`.
