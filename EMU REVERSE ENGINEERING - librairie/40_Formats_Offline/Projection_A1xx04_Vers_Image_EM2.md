# Projection A1xx04 Vers Image EM2

## Objectif

Fixer la regle de projection read-side qui replace les reponses `A1 xx 04` dans l'image `EM2`, et expliciter le reliquat qui reste hors fermeture a la fin de W02.

## Perimetre

- Lot: W02
- Claim couvert: FMT-002
- Inclus: familles de serializers, transformations de bytes, verification scriptable sur le corpus capture, traitement du reliquat `1E/03..05`
- Exclu: serializer canonique d'upload `Cmd0 = 03`, semantique metier complete des variants runtime `1E/03..05`

## Faits etablis

- Confirme: la projection lecture est fermee pour la grande majorite des pages `A0` observees; la preuve ne repose plus seulement sur des offsets, mais sur une relecture scriptable des reponses capturees.
- Confirme: la reponse utile suit un petit nombre de familles de serialization, principalement des copies brutes, des blocs `rev16`, des blocs `rev32` et des packers dedies pour `page 01`.
- Confirme: `page 01` n'obeit pas a une formule generique unique; ses sous-pages `00..09` passent par des packers specifiques a offsets fixes.
- Confirme: `page 01/05` n'est plus une contradiction structurelle; le payload utile matche la projection attendue et seule une queue de zeros on-wire doit etre retranchee.
- Confirme: les blobs `1E/04` de longueur totale `2581` dans l'agregat `emu_usb_unique_pairs.csv` sont des artefacts de consolidation, pas des frames EMU valides.
- Confirme: le reliquat utile se concentre maintenant sur `1E/03`, `1E/04` et `1E/05`.

## Mecanismes/Structures

Les transformations de base sont bornees:

- les blocs `rev16` inversent chaque mot de `16` bits entre le wire et l'image locale;
- les blocs `rev32` inversent chaque dword de `32` bits;
- certains serializers combinent des spans contigus et des spans discontinus, notamment les cas `subpage = 0x01` des familles generiques.

Les familles utiles en W02 se resument ainsi:

| Famille | Pages principales | Regle pratique |
|---|---|---|
| Bloc brut court | `00` | copie directe d'un bloc unique |
| Packers dedies | `01` | offsets fixes par sous-page, avec melange de bytes bruts et de mots inverses |
| Famille generique | `02 03 06 07 0A 0B 0F 10 11 1E` | `subpage 00` en `rev16`, `subpage 01` en bloc mixte, `subpages 02..11` en lignes `0x20`, `subpage 12` en bloc court brut |
| Bloc `rev16` unitaire | `04 0C 0D 16 1A 1B 1C 1D` | un seul bloc contigu |
| Blocs `0x20` contigus | `08 09 12 13` | suite de sous-pages regulieres |
| Familles composites | `05 0E 14 15 17` | combinaison de spans `rev16`, `rev32` et de copies directes |

La verification du corpus fourni produit un bilan ferme pour W02:

| Mesure | Resultat |
|---|---:|
| Lignes de lecture verifiees | `483` |
| Lignes a match frame complet | `263` |
| Poids cumule des matches exacts | `1264` |
| Variants a queue zero retranchee | `1` ligne, poids `5` |
| Variants lies a des ecritures observees | `48` lignes, poids `76` |
| Artefacts d'agregation exclus | `52` lignes, poids `52` |
| Reliquat non ferme | `119` lignes, poids `472` |

Le reliquat `1E/03..05` n'est plus une masse indistincte:

- `1E/03` reste le noyau principal de runtime drift non ferme;
- `1E/04` melange des variants runtime et des artefacts d'agregation a exclure;
- `1E/05` possede deja au moins un cas direct de write-before-read, ce qui borne mieux sa famille que `1E/03`.

## Inconnues

- Hypothese de travail: la semantique metier exacte de `1E/03` reste ouverte, meme si sa plage disque est maintenant bien localisee.
- Correlation partielle: `1E/04` et `1E/05` sont mieux expliques qu'en debut d'analyse, mais pas encore fermes comme des projections purement statiques de fichier.

## Implications pratiques

- Un client moderne lecture seule peut deja scheduler des `A0 07 04`, decapsuler les `A1 xx 04` et les replacer dans une image `EM2` avec un niveau de confiance suffisant pour l'usage normal `A0`.
- Les payloads captures doivent etre interpretes via leur famille de serializer, pas par simple recherche de sous-chaine dans le fichier.
- Les futurs travaux d'ecriture doivent prendre `1E/03..05` comme frontiere prioritaire, plutot que rouvrir les pages deja fermees en read-side.

## Sources amont

- NOTE-003
- NOTE-004
- SCR-003
- GHI-005
- DOC-004
- CTD-010