# 50_Mapping_UI_Runtime_Fichier

## Objectif

Relier les index de map visibles dans l'UI aux sous-pages, serializers, banques runtime et regions `EM2` deja bornees par les lots precedents.

## Perimetre

- Lot: W04
- Claims couverts: MAP-001, MAP-002
- Claims reutilises: FMT-002, FMT-004
- Inclus: resolveurs de libelles, enumeration des couples valides, couplage `A0` vers runtime et `EM2`, routage statique `B0/C0`, cas speciaux `v-manage` et `f-manage`
- Exclu: preuve capture-backed `B0/C0`, parser exhaustif `IDX/DEF`, fermeture definitive des zones `Trace` et `3200`

## Faits etablis

- Confirme: le texte affiche dans l'arbre des maps est reconstruit a l'execution a partir d'un libelle de groupe `3000 + map_index` et d'un resolveur de sous-pages par familles.
- Confirme: l'EXE enumere les couples valides `(map index, subpage)` via trois tables de compte et des flags d'activation `A0/B0/C0`.
- Correlation partielle: pour les groupes `A0` deja fermes, le couple `UI -> serializer -> region runtime/EM2` est suffisamment stable pour documenter des offsets et des ancres field-level utiles.
- Confirme: `31..37` appartiennent a la banque `B0` et `38..40` a la banque `C0`; `37` et `40` utilisent des serializers dedies et exposent aussi des actions UI hors sous-pages normales.
- Correlation partielle: les banques `B0/C0` sont closes statiquement, mais restent sans capture terrain dans le corpus actuel.

## Mecanismes/Structures

| Document | Sujet principal | Claims fermes |
|---|---|---|
| `Resolveurs_De_Libelles_Et_Enumeration.md` | construction des libelles et parcours des couples valides | MAP-001, MAP-002 |
| `Couplage_A0_UI_Runtime_EM2.md` | pages `A0`, familles de serializers et regions `EM2` utiles a l'UI | MAP-001, FMT-002, FMT-004 |
| `Routage_B0_C0_Et_Actions_Hors_Map.md` | banques `B0/C0`, `v-manage`, `f-manage` et limites de preuve | MAP-002 |

## Inconnues

- Hypothese de travail: les premiers echanges `B0/C0` reels doivent encore etre captures pour valider le routage observe statiquement.
- Correlation partielle: le bloc `3200` reste incomplet cote textes UI, avec un trou de ressource probable au-dela de `3207`.
- Correlation partielle: `Trace`, `v-manage` et `f-manage` exposent des actions qui ne passent pas toutes par un sous-page serializer normal.

## Implications pratiques

- Un remplacant moderne peut deja reconstruire un arbre de pages credible sans recopier les ressources PE ni supposer un schema uniforme pour toutes les cartes.
- Les pages `A0` peuvent etre raccordees a des regions `EM2` stables; les pages `B0/C0` doivent rester derriere une reserve de validation hardware.
- W05 peut maintenant decrire des scenarios operatoires en parlant le meme vocabulaire de page, sous-page, banque et region fichier.

## Sources amont

- ORIG-002
- DOC-004
- DOC-005
- DOC-006
- NOTE-005
- NOTE-006
- REP-002