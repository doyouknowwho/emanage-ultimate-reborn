# Resolveurs De Libelles Et Enumeration

## Objectif

Fixer comment `eManagerII.exe` construit le nom d'une page de map et decide quels couples `(map index, subpage)` sont parcourables dans l'arbre runtime.

## Perimetre

- Lot: W04
- Claims couverts: MAP-001, MAP-002
- Inclus: resolveur de groupe, resolveur de sous-page, concatenation des libelles, parcours des couples valides, cas hybrides `37` et `40`
- Exclu: details des serializers, offsets `EM2`, preuve USB live `B0/C0`

## Faits etablis

- Confirme: le libelle de groupe provient de la ressource `3000 + map_index` pour les index visibles `1..40`.
- Confirme: le libelle de sous-page n'est pas plat; il depend d'une famille de base choisie par `map index`, avec un routage special pour `v-manage` et `f-manage`.
- Confirme: le texte final de l'arbre n'est pas stocke tel quel dans les ressources; il est compose a l'execution par concatenation du groupe et de la sous-page.
- Confirme: l'iterateur de couples valides s'appuie sur trois tables de compte distinctes et sur un mot de flags qui active ou non les familles `A0`, `B0` et `C0`.
- Correlation partielle: certaines chaines UI visibles ne correspondent pas a des sous-pages de map normales, notamment `Trace`, `63..65` pour `v-manage` et une partie de `136..145` pour `f-manage`.

## Mecanismes/Structures

### Construction du libelle final

Le chemin minimal observe est stable:

1. `FUN_00439f80` charge le nom de groupe via `3000 + map_index`.
2. `FUN_00436eb0` choisit une base de sous-pages, puis ajoute `subpage` a cette base.
3. `FUN_00437120` concatene les deux chaines pour produire le texte de l'arbre.

La consequence pratique est simple: le logiciel ne transporte pas une table unique de textes deja resolves. Il combine un meme bloc de sous-pages avec plusieurs familles de cartes.

### Familles de libelles de sous-pages

| Famille d'index | Base de ressource | Bloc UI dominant | Notes |
|---|---:|---|---|
| `1` | `3100` | `Vehicle` .. `Trace` | `Trace` reste UI-visible sans fermeture serializer en W04 |
| `2, 3, 6, 7, 10, 11, 15, 16, 17, 30, 31, 32, 33, 34, 38, 39` | `3130` | `ROM Scale` .. `Other control information` | meme bloc reuse entre `A0`, `B0` et `C0` |
| `4` | `3160` | `RPM Clamp Value` | mono sous-page |
| `5` | `3170` | `T.P. / Time / RPM / C.P.` | mono sous-page |
| `8` | `3180` | `RPM Scale` .. `Return Rate` | bloc `19` sous-pages |
| `9, 19` | `3200` | `RPM Scale` .. `Map Data 07` | trou de ressources probable au-dela de `3207` |
| `12, 13, 28, 29` | `3210` | `Temp Adj. Value` | famille temperature partagee |
| `14` | `3220` | `RPM Map Data T.P.` / `Load Column type/scale` | deux sous-pages |
| `20` | `3240` | `RPM Scale` / `Load Column type/scale` / `Map Data Adj. Value` | trois sous-pages |
| `21, 35, 36` | `3250` | `RPM Scale` / `Load Column type/scale` / `Map Data` | `NVCS`, `VVTL`, `VTEC` |
| `22` | `3260` | `Input Output` | mono sous-page |
| `23` | `3270` | `T.P. / Duty / Increase Rate` | mono sous-page |
| `26, 27` | `3280` | `Sensor Intake Temp` | `27` reste ambigu car le texte `3290` existe aussi |
| `37` | `60` | `vehicle` / `throttle` / `MAP SELECT` | `63..65` restent des actions hors sous-pages normales |
| `40` | hybride | `60..62`, `3104`, `142`, `143` | mixe pages communes et tables `f-manage` |

Deux reserves doivent rester visibles:

- `3024` et `3025` existent comme groupes (`Water Temp Table`, `Intake Temp Table`), mais W04 ne force pas ces labels dans le meme schema de sous-pages que les cartes closes cote runtime et `EM2`.
- le bloc `3200` est incomplet dans les textes US/JP observes. La presence d'un `subpage = 8` cote runtime suggere une ressource manquante, pas une neuvieme ligne deja fermee.

### Regle speciale `map index = 40`

Le cas `40` ne choisit pas une base unique. Le resolveur route selon `subpage`:

| Subpage | Resource ID | Libelle obtenu |
|---|---:|---|
| `0` | `60` | `vehicle` |
| `1` | `61` | `throttle` |
| `2` | `62` | `MAP SELECT` |
| `3` | `3104` | `A/F Target` |
| `4` | `142` | `A/F Sensor Table` |
| `5` | `142` | `A/F Sensor Table` |
| `6` | `142` | `A/F Sensor Table` |
| `7` | `143` | `O2 Sensor Table` |

Les textes `136..145` restent donc a separer en deux ensembles: ceux qui servent au workflow `f-manage`, et ceux qui correspondent aux sous-pages transportees en `C0`.

### Enumeration des couples valides

L'iterateur `FUN_0042e8f0` ne parcourt pas une simple plage `1..40`.

- si le bit `0x01` du mot de flags est actif, il parcourt la table `A0` a partir de `004DBA00`;
- si le bit `0x02` est actif, il bascule ensuite vers la table `B0` `004DBA7C`, reservee a `31..37`;
- si le bit `0x04` est actif, il saute vers `38` puis parcourt la table `C0` `004DBA98` pour `38..40`.

Le resultat est un arbre a trois banques, pas une liste lineaire uniforme. Les pages `B0/C0` peuvent donc etre absentes du parcours tant que leur famille n'est pas active dans le runtime.

## Inconnues

- Correlation partielle: les valeurs exactes des trois tables de compte ne sont pas redeversees ici; W04 documente la structure du parcours, pas un dump brut de chaque compteur.
- Hypothese de travail: une ressource `3208 = Map Data 08` est probable, mais non encore fermee dans les corpus texte actuels.
- Correlation partielle: les groupes `3024` et `3025` restent visibles cote textes sans etre recolles a une projection runtime/fichier assez solide pour la prose finale de W04.

## Implications pratiques

- Un client moderne peut reconstruire l'arbre de pages a partir des ressources texte et de quelques regles de famille, sans figer a la main une table monolithique.
- Le meme bloc de sous-pages peut servir a plusieurs banques; il faut donc separer le libelle UI du choix effectif du serializer ou de la famille transport.
- Les textes d'action comme `Locking`, `Unlocking` ou `Deleting` ne doivent pas etre pris pour des sous-pages de lecture/ecriture normales tant qu'aucune preuve supplementaire ne les rattache a un chemin map.

## Sources amont

- ORIG-002
- DOC-002
- DOC-006