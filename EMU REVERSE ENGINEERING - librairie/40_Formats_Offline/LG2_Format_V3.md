# LG2 Format V3

## Objectif

Documenter la variante `LG2` version 3 fermee operatoirement dans le workspace, avec separation explicite entre structure on-disk confirmee, classes de scaling recoupees, et inconnues residuelles bornees.

## Perimetre

- Inclus: header `LG2` v3, records `106 x int16`, cadence, tables d'affichage, fermeture du faux `channel_active`, sequence `index -> ID`, cas `1141`, `1219`, `1220`, `1221`, integration utile de `em2_scale.def` et `af.dat`.
- Exclu: variantes `LG2` historiques hors v3, semantique champ-a-champ des paires float des profils d'affichage, chemin UI/TXT exact des canaux calcules hors record.

## Faits etablis

- Confirme: le fichier de reference `14 09 2025 17L100.lg2` est un `LG2` v3 de `0x672000` octets avec un header fixe de `0x14BC` octets, `31869` records et un record de `212` octets.
- Confirme: le prefixe `0x00..0x2B` contient `cycle_ms` a `0x00`, un mot reserve a `0x02`, `sample_count` a `0x04`, la date/heure a `0x08..0x13`, l'octet de version a `0x14`, puis des octets reserves nuls jusqu'a `0x2B`.
- Confirme: la cadence est globale et fixe. La duree utile est `cycle_ms x sample_count`; aucun timestamp par sample n'est stocke dans le record.
- Confirme: la zone `0x2C..0x73` est `code_table[72]`. Un code non nul se lit comme `1100 + code`.
- Confirme: la zone `0x74..0xBB` est `order_table[72]`. Elle contient des indices de slot dans `code_table` et se termine par `0xFF`.
- Confirme: la zone `0x14C..0x54B` est une palette `COLORREF[256]` relue par le code natif pour colorer les courbes.
- Correlation partielle: `0x550..0xD4F` et `0xD50..0x154F` sont deux blocs de profils d'affichage indexes par code canal. Leur typage `float32` par paires est etabli, mais la semantique fine de chaque paire n'est pas encore nommee de facon certaine.
- Confirme: le payload records est `106 x int16 little-endian` avec la sentinelle invalide `-4096`.
- Confirme: la sequence record est exactement `1101..1177` puis `1182..1210`. Les IDs `1178`, `1179`, `1180`, `1181` sont absents du record v3 ferme ici.
- Confirme: `1141` est le seul canal A/F on-disk du record v3 ferme ici. Il occupe l'index `40`.
- Confirme: `1219`, `1220`, `1221` existent dans les ressources US/JP mais ne sont pas stockes dans les `106` slots on-disk du `LG2` v3 ferme ici.
- Correlation partielle: `em2_scale.def` suffit pour fermer les classes de scaling tensions, frequences, pressions et temperatures, mais pas toutes les familles `duration/duty/timing`.

## Mecanismes/Structures

### Layout binaire v3

| Plage | Taille | Role | Etat |
|---|---:|---|---|
| `0x0000..0x002B` | `0x2C` | Prefixe session: cadence, compteur, date/heure, version, reserves | Confirme |
| `0x002C..0x0073` | `0x48` | `code_table[72]` | Confirme |
| `0x0074..0x00BB` | `0x48` | `order_table[72]` | Confirme |
| `0x00BC..0x014B` | `0x90` | Zone reservee nulle dans le fichier v3 de reference | Confirme |
| `0x014C..0x054B` | `0x400` | Palette `COLORREF[256]` | Confirme |
| `0x0550..0x0D4F` | `0x800` | Bloc profils float A | Correlation partielle |
| `0x0D50..0x154F` | `0x800` | Bloc profils float B | Correlation partielle |
| `0x14BC..EOF` | `sample_count x 212` | Records `106 x int16 LE` | Confirme |

### Regle de fermeture des 106 canaux

- Confirme: pour `index 0..76`, `channel_id = 1101 + index`.
- Confirme: pour `index 77..105`, `channel_id = 1182 + (index - 77)`.
- Confirme: cette regle produit `106` IDs exactement et tombe sur les ancres locales `0 -> 1101`, `22 -> 1123`, `24 -> 1125`, `40 -> 1141`, `48 -> 1149`, `50 -> 1151`, `76 -> 1177`, `104 -> 1209`, `105 -> 1210`.
- Confirme: les quatre IDs exclus `1178..1181` expliquent seuls l'ecart entre `1101..1210` et les `106` slots du record.

### Table operationnelle complete

- Confirme: la table complete des `106` canaux, avec `index`, `ID`, `nom`, `unite retenue`, `facteur`, `offset`, `mapping_status`, `scale_status`, est produite par `scripts/extract_lg2_log.py` dans `channel_catalog.csv`.
- Confirme: cette sortie machine-lisible est derivee de `e-manage2US.txt` pour les labels et de `em2_scale.def` pour les classes de scaling fermees.
- Correlation partielle: les lignes restees en `raw` dans `channel_catalog.csv` ne masquent pas une structure inconnue du fichier; elles indiquent seulement que la conversion d'affichage n'est pas encore fermee canal par canal.

### Classes de scaling deja utilisables

| Classe | Regle appliquee | Etat |
|---|---|---|
| `Engine Speed` | facteur `1.0`, offset `0.0`, unite `rpm` | Confirme |
| Tensions `V` | facteur `0.001`, offset `0.0` | Correlation partielle |
| Frequences `Hz` | facteur `1.0`, offset `0.0` | Confirme |
| Pressions `kPa/kg/cm2/mmHg/PSI` | facteur `0.001`, offset `0.0` | Confirme |
| Temperatures `C/F` | facteur `1.0`, offset `0.0` | Confirme |
| `Throttle Position` | facteur `0.1`, offset `0.0` | Confirme |
| `Charge Efficiency` / `Volumentric Efficiency` | facteur `1.0`, offset `0.0` | Correlation partielle |
| Familles `duration`, `duty`, `timing`, `switch/state` non closes | conservees en `raw` | Hypothese de travail |

### Cloture A/F

| ID | Presence record v3 | Lecture retenue | Etat |
|---:|---|---|---|
| `1141` | Oui, index `40` | entree `A/F Meter(0-5v)` avec facteur `0.001`, mais signal nul sur `17L100` | Confirme sur la presence, Correlation partielle sur le scaling metier |
| `1219` | Non | canal calcule UI/TXT hors record `106 x int16` | Confirme |
| `1220` | Non | canal calcule UI/TXT hors record `106 x int16` | Confirme |
| `1221` | Non | canal calcule UI/TXT hors record `106 x int16` | Confirme |

- Confirme: la contrainte metier `lambda x 10` ne peut pas etre validee sur `17L100`, car `1141` est plat a zero et aucun canal `1219..1221` n'est stocke dans le record v3.
- Correlation partielle: `af.dat` ferme le catalogue de capteurs A/F supportes et leurs bornes brutes, ce qui confirme l'existence d'une conversion logicielle additionnelle hors record.

## Inconnues

- Correlation partielle: la semantique exacte des paires float des blocs `0x550` et `0xD50` reste ouverte. Les preuves actuelles bornent un profil d'affichage indexe par code canal, sans fermer le nom de chaque champ.
- Correlation partielle: le chemin natif des canaux calcules `1219..1221` reste hors du record `LG2` v3 ferme ici. L'hypothese de travail la plus economique est un calcul UI/TXT alimente par `1141` et par la configuration capteur A/F.

## Implications pratiques

- Le parser du workspace relit `17L100.lg2` sans erreur de taille ni de structure et exporte maintenant un header v3 exact, un catalogue `106` canaux, des profils d'affichage et un statut A/F explicite.
- Les graphes produits sont cales sur le temps reel a `50 Hz`, pas sur un index arbitraire.
- Les canaux qui ne sont pas fermes en conversion restent traces en `raw` avec un etiquetage explicite. Cela evite de surinterpreter les valeurs.
- La fermeture restante n'est plus un probleme de format disque principal. Elle se limite a deux sujets: nommage fin des profils float et chemin des canaux A/F calcules hors record.

## Sources amont

- `original_software GReddy e-manage Ultimate/Fichier log EMU2/14 09 2025 17L100.lg2`
- `original_software GReddy e-manage Ultimate/e-manage2US.txt`
- `original_software GReddy e-manage Ultimate/e-manage2JP.txt`
- `original_software GReddy e-manage Ultimate/em2_scale.def`
- `original_software GReddy e-manage Ultimate/af.dat`
- `ghidra_exports/decompiled/FUN_00404990__00404990.c`
- `ghidra_exports/decompiled/FUN_00405260__00405260.c`
- `ghidra_exports/decompiled/FUN_00406140__00406140.c`
- `ghidra_exports/decompiled/FUN_00406450__00406450.c`
- `ghidra_exports/decompiled/FUN_00406790__00406790.c`
- `ghidra_exports/decompiled/FUN_00407a40__00407a40.c`
- `ghidra_exports/decompiled/FUN_00408290__00408290.c`
- `ghidra_exports/decompiled/FUN_00405bf0__00405bf0.c`
- `ghidra_exports/decompiled/FUN_004362f0__004362f0.c`
- `scripts/extract_lg2_log.py`
