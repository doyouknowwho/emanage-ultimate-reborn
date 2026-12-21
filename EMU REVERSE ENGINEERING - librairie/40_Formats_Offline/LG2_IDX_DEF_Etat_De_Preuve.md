# LG2 IDX DEF Etat De Preuve

## Objectif

Ranger l'etat de preuve des formats offline restants en separant ce qui est ferme operatoirement dans le workspace de ce qui reste borne ou ouvert.

## Perimetre

- Inclus: `LG2` v3, `air_*.idx`, `em2_scale.def`, `af.dat`, `PR_kPa_table.def`
- Exclu: variantes `LG2` legacy hors v3 de reference, parite UI complete du logger, decodage exhaustif des `IDX/DEF`

## Faits etablis

- Confirme: le workspace contient des exemples `LG2`, `IDX`, `DEF` et `DAT` suffisants pour fermer la variante `LG2` v3 du logger sans nouvelle capture hardware.
- Confirme: `LG2` v3 n'est plus un format offline partiel. Le parser relit `17L100.lg2`, ferme le header `0x14BC`, la cadence fixe, le payload `106 x int16` et le remplacement du faux `channel_active` par `code_table[72]` + `order_table[72]`.
- Confirme: la sequence record `106` canaux est `1101..1177` puis `1182..1210`, avec exclusion explicite de `1178..1181`.
- Confirme: `1141` est le seul canal A/F on-disk du record v3 ferme ici. `1219..1221` existent dans les ressources UI mais pas dans le record `106` slots.
- Confirme: `em2_scale.def` contient `18` records fixes de `0x120` octets et fournit les classes de scaling deja integrees dans le parser pour tensions, frequences, pressions et temperatures.
- Confirme: `af.dat` contient `9` definitions de capteurs A/F avec trois mots utiles par entree (`selector_raw`, `min_raw`, `max_raw`).
- Correlation partielle: `air_*.idx` et `PR_kPa_table.def` restent des tables offline utiles mais non fermees champ par champ.

## Mecanismes/Structures

| Format | Ce qui est borne dans la librairie | Ce qui reste ouvert |
|---|---|---|
| `LG2` v3 | header ferme, cadence fermee, `106 x int16`, `code_table`, `order_table`, palette `COLORREF`, sequence `index -> ID`, statut A/F borne | semantique champ-a-champ des deux blocs float d'affichage, variantes legacy hors v3 |
| `air_FL.idx` `air_HW.idx` `air_KR.idx` `air_PR.idx` | presence dans le corpus et regularites de tailles relevees localement | signification exacte des champs et branchement final vers l'UI setup |
| `em2_scale.def` | `18 x 0x120`, labels Shift-JIS, classes de scaling deja exploitees dans le parser | fermeture fine des familles `duration/duty/timing` |
| `af.dat` | `9` definitions A/F avec bornes brutes fermees | lien runtime vers le capteur actif du logger |
| `PR_kPa_table.def` | presence et role probable de table de conversion pression | semantique exacte des paires et regles d'usage runtime |

Les bornes pratiques utiles apres fermeture `LG2` v3 sont les suivantes:

- `LG2` et `EM2` restent deux familles offline distinctes et ne doivent pas etre fusionnees dans un meme modele de persistance.
- `LG2` v3 est maintenant exploitable en lecture, en export machine-lisible et en visualisation temporelle.
- `IDX` et `DEF` servent toujours de tables locales complementaires du logiciel PC; ils restent en lecture prudente tant que leurs champs ne sont pas fermes.

## Inconnues

- Correlation partielle: la semantique fine des deux blocs float de profils logger `LG2` reste ouverte.
- Correlation partielle: le chemin exact des canaux calcules `1219..1221` reste hors record `LG2` v3.
- Correlation partielle: la semantique fine des records `IDX` n'est pas encore reliee proprement aux noms UI et aux choix moteur.
- Correlation partielle: `PR_kPa_table.def` reste une table importante mais encore incomplete du point de vue de la librairie finale.

## Implications pratiques

- Le workspace dispose maintenant d'un parseur `LG2` v3 exploitable, d'un dashboard temporel, d'un catalogue `106` canaux et d'un statut A/F explicite.
- Les prochains travaux offline n'ont plus a reouvrir la structure principale du fichier `LG2`; ils se concentrent sur les profils d'affichage, `IDX`, `PR_kPa_table.def` et le chemin UI/TXT des canaux calcules.
- Les formats encore partiels doivent rester en lecture prudente et en statut documentaire explicite tant que leurs champs ne sont pas fermes par preuve binaire ou diff controle.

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
- `scripts/extract_lg2_log.py`