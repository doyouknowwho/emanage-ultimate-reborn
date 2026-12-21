# Modele Binaire EM2

## Objectif

Border le layout disque `EM2` tel qu'il est charge et sauve par `eManagerII.exe`, puis separer proprement ce snapshot local du chemin d'upload USB.

## Perimetre

- Lot: W02
- Claims couverts: FMT-001, FMT-003
- Inclus: fonctions de load/save `FUN_0043a0d0` et `FUN_0043a3a0`, taille de fichier observee, ordre des segments persistants, distinction avec `Cmd0 = 03`
- Exclu: semantique exhaustive des segments avances, writer canonique cote upload USB

## Faits etablis

- Confirme: `FUN_0043a3a0` ecrit exactement trois tranches runtime fixes de `0x2730`, `0x0800` et `0x044C` octets.
- Confirme: `FUN_0043a0d0` relit ces trois memes tranches dans le meme ordre et les recharge directement dans l'objet runtime.
- Confirme: la somme `0x2730 + 0x0800 + 0x044C = 0x337C` explique exactement la taille du fichier exemple `EM2` observe dans le corpus.
- Confirme: aucun header ou metadata supplementaire n'apparait dans ce chemin de persistance locale; le format utile de W02 est une concatenation fixe de segments.
- Confirme: le chemin d'upload USB `Cmd0 = 03` ne doit pas etre traite comme un dump canonique de `EM2`.
- Correlation partielle: les branches de lecture courte montrent un mode de compatibilite legacy ou de regeneration de defauts, pas un format disque a taille variable officiellement supporte.

## Mecanismes/Structures

| File offsets | Taille | Runtime source | Role pratique en W02 |
|---|---:|---|---|
| `0x0000..0x272F` | `0x2730` | `object + 0x0D0` | snapshot principal e-manage, incluant les zones deja lues via `A0/A1` |
| `0x2730..0x2F2F` | `0x0800` | `object + 0x4F30` | queue persistante a preserver telle quelle tant qu'aucune edition ne la vise explicitement |
| `0x2F30..0x337B` | `0x044C` | `object + 0x5F44` | seconde queue persistante, egalement a traiter comme opaque en W02 |

Le couple load/save observe en decompilation suffit a fermer le modele disque minimal:

- `FUN_0043a3a0` ouvre un `CFile`, ecrit les trois segments fixes, ferme le fichier, puis remet a jour les chemins memorises dans l'application.
- `FUN_0043a0d0` relit les trois segments, execute ensuite des remises en etat d'interface et des routines de normalisation runtime.
- Si les deux queues de fin sont lues trop court, le binaire active des chemins de remise a zero ou de defauts. W02 les interprete comme un filet de compatibilite, pas comme une invitation a produire des fichiers partiels.

La separation avec l'upload USB est une contrainte structurante du lot:

- le disque sauvegarde une image locale stable de taille fixe;
- l'upload USB applique sa propre couche de transformation au runtime avant emission;
- un diff ou une capture `Cmd0 = 03` ne suffit donc pas a definir seul le format `EM2`.

## Inconnues

- Correlation partielle: la semantique exacte des deux queues de fin n'est pas encore redigee page par page dans la librairie.
- Hypothese de travail: certaines zones hors coeur `A0` pourront recevoir une redaction plus fine quand W04 fermera davantage le mapping UI/runtime/fichier.

## Implications pratiques

- Tout writer moderne doit produire un fichier complet de `0x337C` octets.
- Toute edition locale doit preserver a l'octet pres les deux queues non encore decodees, sauf preuve contraire liee a un champ explicitement gere.
- Il ne faut pas reconstruire `EM2` en concatenant des payloads USB captures; la preuve ferme est le chemin de persistance locale, pas le writer reseau.

## Sources amont

- GHI-005
- ORIG-001
- DOC-005
- CTD-008