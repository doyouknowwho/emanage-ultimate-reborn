# Handoff — correction du mapping canaux `.lg2` (pour l'extension de lecture VSCode)

**Date :** 2026-06-01
**Statut :** **CONFIRMÉ** (preuve d'en-tête + vérité terrain logiciel d'origine + corrélation plein log). Ce n'est plus une hypothèse.
**Fichier de référence :** `14 09 2025 17L100.lg2` (31869 samples, 50 Hz, 637 s)

---

## TL;DR pour l'autre Claude

Ta correction proposée (figer `index 22 → A/F`, `index 29 → Ignition`, `index 40 → inutilisé` dans `catalog.json`) **marche pour CE fichier mais cassera sur tout `.lg2` ayant une autre sélection de canaux.** La cause racine n'est pas un mauvais scale par canal : **c'est que le record `.lg2` n'a PAS un ordre fixe de 106 canaux.** L'ordre est défini *par fichier* dans l'en-tête (`code_table`).

**Le correctif propre, en une phrase :** `record_index → channel_id = 1100 + header.code_table[record_index]` (uniquement pour les slots où `code > 0`). À implémenter dans `lg2.py` (la source RE), puis régénérer `catalog.json`.

---

## Le bug

`lg2.py` utilise une table d'ordre **fixe** (`LG2_V3_RECORD_CHANNEL_IDS`, 1101..1210) en supposant que le record stocke les 106 canaux toujours dans le même ordre. **C'est faux.**

Vérité terrain : sur une capture du logger d'origine de `17L100` au curseur t = 243,06 s, le logiciel affiche **A/F Meter = 9,8** et **Ignition Timing = 29,6**. En cherchant ces valeurs dans le record :

| Donnée affichée | trouvée à record_index | brut au curseur | conversion |
|---|---|---|---|
| A/F Meter = 9,8 | **22** | 99,8 | ÷10 = 9,98 ✓ |
| Ignition = 29,6 | **29** | 295,3 | ÷10 = 29,5 ✓ |

Or la table **fixe** dit : index 22 = Ignition (1123), index 29 = Vehicle Speed (1130), A/F (1141) = index 40 (qui lit **0** → d'où le faux « pas de signal A/F »).

## La preuve (en-tête du fichier lui-même)

`header.code_table` + `visible_order` de `17L100` :

```
visible_order: [29, 22]              # les 2 traces affichées (Ignition primaire, A/F secondaire)
slot 22 -> code 41 -> channel_id 1141   (A/F Meter)
slot 29 -> code 23 -> channel_id 1123   (Ignition Timing)
```

`slot index == record_index`. L'en-tête dit explicitement que le slot 22 contient l'A/F et le slot 29 l'allumage — et les données du record le confirment. **Le record suit l'en-tête, pas l'ordre fixe.**

Corrélation plein log (confirme au-delà du curseur) :
- **index 22** (A/F) : plage brute 70..137 → ÷100 = **λ 0,70..1,37** = span Bosch LSU exact ; jamais négatif.
- **index 29** (allumage) : plage brute −52..344 → ÷10 = **−5,2°..+34,4°** ; 563 samples négatifs (retard en décél) — forme cohérente avec la trace jaune.

## Mapping complet de l'en-tête pour `17L100` (slot → channel_id)

```
0→1101  1→1102  2→1103  3→1104  5→1107  6→1109  7→1110  8→1111  9→1112
10→1113  14→1117  15→1120  18→1183  19→1122  20→1129  21→1130  22→1141
26→1196  29→1123  31→1184  32→1185
```
Les autres slots (sans code) ne sont pas des canaux loggés dans ce fichier — ne pas les afficher.

---

## Corrections de scaling confirmées (pour ce profil logger / cette voiture)

Deux canaux ont aussi un scale faux dans le catalogue actuel (ils étaient en « raw ») :

| channel_id | label | scale_factor | offset | unité | note |
|---|---|---|---|---|---|
| **1141** | A/F Meter | **0.1** | 0 | `A/F` (= λ×10) | reproduit l'affichage d'origine. Pour du **lambda pur**, utiliser **0.01** + unité `λ`. **Dépend de la config** : l'utilisateur a réglé l'EMU sur *A/F Meter → OTHER 6.80–13.60*, qu'il lit comme λ×10. Le record stocke `display×10`. |
| **1123** | Ignition Timing | **0.1** | 0 | `deg` | brut/10 = degrés ; négatif = retard. |
| **1109** | I/J Input Duration | **0.1** | 0 | `ms` | brut/10 = ms. |
| **1111** | I/J Output Duration | **0.1** | 0 | `ms` | brut/10 = ms. |
| **1110** | I/J Input Duty cycle | **0.1** | 0 | `%` | brut/10 = %. |
| **1112** | I/J Output Duty cycle | **0.1** | 0 | `%` | brut/10 = %. |
| **1113** | I/J Adjustment Map | **0.1** | 0 | `%` | brut/10 = % (correction carburant utilisateur). |

**Règle générale confirmée :** ces canaux du logger EMU sont tous stockés comme *valeur affichée ×10* → **physique = brut/10**. (Charge Efficiency 1120 est l'exception : brut directement en %.) Validé à la milliseconde via relevés curseur du logiciel d'origine + le modèle injection : `Output = Input × (inj_before/inj_after) × (1 + I/J_Adj_Map%)`, ex. 8,2 ms × (364/550) × 1,22 = 6,6 ms.

⚠️ **Important sur l'A/F :** le scale A/F est **dépendant de la configuration** (les min/max du capteur *OTHER* réglés dans l'EMU, stockés dans le `.EM2` de réglages — c'est pour ça que l'A/F « n'apparaît qu'après chargement de la sauvegarde carto »). `0.1` reproduit l'affichage du logiciel d'origine de façon générique (le stocké = `display×10` quel que soit OTHER). La conversion en λ (÷100) n'est valable que parce que cet utilisateur lit son affichage comme λ×10. Idéalement, dériver le scale A/F des min/max OTHER du fichier de réglages plutôt que de le coder en dur.

---

## Plan de correctif recommandé (par ordre de propreté)

1. **Source de vérité — `lg2.py` :** remplacer l'usage de l'ordre fixe par une lecture de `header.code_table` :
   `record_index → channel_id = 1100 + code_table[record_index]` pour `code > 0`. Puis tirer label/scale/offset/unité du catalogue **par `channel_id`** (pas par index). Régénérer `catalog.json` depuis là.
2. **Scaling :** appliquer scale `0.1` aux channel_id 1141 et 1123 (cf. tableau). Marquer leur statut « ground-truth / config-dependent » plutôt que « raw ».
3. **Stopgap acceptable seulement si l'extension ne lit QUE des logs de cette voiture avec la même sélection :** figer index 22→1141, 29→1123. Mais documenter que c'est fragile et faux pour toute autre sélection logger.

## Comment revérifier de ton côté
Ouvre n'importe quel `.lg2`, lis `code_table`, et compare une valeur affichée par le logiciel d'origine (curseur) à `record[slot]` du slot correspondant. RPM (slot 0 = code 1 = 1101) est l'ancre triviale ; A/F et allumage sont les deux qui démasquent le bug.
