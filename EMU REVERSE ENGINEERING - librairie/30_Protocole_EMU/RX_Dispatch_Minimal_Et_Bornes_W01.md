# RX_Dispatch_Minimal_Et_Bornes_W01

## Objectif

Fixer ce que W01 sait du dispatch RX sans pretendre fermer tous les workflows du logiciel original.

## Perimetre

- Champ couvert: branches RX nommees par le binaire, utilite immediate pour le remplacant, frontieres explicites du lot
- Hors perimetre: description exhaustive du write-side, bootloader, log download detaille, familles B0 C0 en capture reelle

## Faits etablis

- Confirme: les labels RX exposes par le binaire couvrent au minimum `map write`, `map read`, `map compare OK`, `error req`, `log`, `download`, `map clear`, `password req`, `password NG` et `Engine running status`.
- Confirme: la branche de poll etendu alimente le scheduling des `map read`, ce qui suffit a W01 pour fermer le read-side dynamique A0.
- Confirme: l'existence de branches nommees interdit de reduire le RX a un simple duo `poll` / `map read`; le logiciel original transporte deja plusieurs workflows paralleles.
- Correlation partielle: W01 borne ces branches pour la navigation et la partition du futur travail, sans rouvrir leur prose complete tant qu'elles ne sont pas necessaires a la lecture A0.

## Mecanismes/Structures

### Branches RX visibles en W01

| Branche | Statut W01 | Usage immediat |
|---|---|---|
| `Rx: map read` | Confirme | progression des lectures map A0 |
| `Rx: map write` | Confirme | frontiere du write-side, reporte hors W01 |
| `Rx: map compare OK` | Confirme | utile au workflow d'ecriture, reporte hors W01 |
| `Rx: error req` | Confirme | reponse diagnostique distincte du recovery transport |
| `Rx: log` | Confirme | telechargement logger, hors chemin minimal A0 |
| `Rx: download` | Confirme | workflow loader, hors lot |
| `Rx: map clear` | Confirme | branche nommee, hors lot |
| `Rx: password req` / `password NG` | Confirme | securite ou etat annexe, hors lot |
| `Rx: Engine running status` | Confirme | statut runtime annexe, hors lot |

### Ce que W01 ferme vraiment

- Confirme: le chemin minimal du remplacant s'arrete a `handshake -> poll -> map read`.
- Confirme: les autres branches sont deja suffisament bornees pour eviter les confusions de vocabulary et organiser les lots suivants.

## Inconnues

- Hypothese de travail: la forme canonique du write-side `Cmd0 = 03` reste a rediger plus tard avec ses serializers et ses ACKs.
- Hypothese de travail: les branches `log`, `download` et `map clear` devront etre reouvertes seulement si un besoin produit impose ces workflows.

## Implications pratiques

- Le remplacant moderne peut livrer une premiere lecture A0 sans reproduire tout le dispatcher RX d'origine.
- Les lots futurs disposent deja d'une partition nominale stable pour eviter de melanger lecture map, upload, logger et loader dans un meme chapitre.

## Sources amont

- GHI-003
- GHI-004
- DOC-001
- DOC-002