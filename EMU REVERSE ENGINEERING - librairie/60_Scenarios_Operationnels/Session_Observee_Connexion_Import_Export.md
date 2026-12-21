# Session Observee Connexion Import Export

## Objectif

Documenter la session operatoire effectivement observee dans la capture du 2026-03-09, depuis le branchement USB jusqu'a la fermeture du logiciel, avec son alternance de polling, d'imports et d'exports `A0`.

## Perimetre

- Claim couvert: SCN-001
- Claims reutilises: PRO-003, PRO-004
- Fenetre utile retenue: `2026-03-09 18:11:34 -> 18:18:02`
- Inclus: branchement, enumeration USB, ouverture de session, `Import data from main unit`, `Export data to main unit`, fermeture du logiciel
- Exclu: trafic residuel apres fermeture, preuve `B0/C0`, scenario `Compare`, details write-side hors lecture operatoire

## Faits etablis

- Confirme: la fenetre utile dure `6 min 28 s` et concentre `5179` echanges logiques, `20679` paquets USB, `10339` paquets non vides et `20` echanges de controle.
- Confirme: les familles dominantes de cette fenetre sont `A0 05 06` (`2350` occurrences), `A0 07 04` (`1605`), `A0 27 03` (`916`) et `A0 08 06` (`126`).
- Confirme: le debut de session combine enumeration USB standard, quelques requetes vendor-specifiques, un `A0 11 01` de connexion, puis un fond de poll `A0 05 06` qui reste present quasiment partout.
- Confirme: les actions `Import` observees dans la timeline tombent sur des bursts `A0 07 04`, alors que les actions `Export` tombent sur des bursts `A0 27 03`.
- Confirme: la fermeture du logiciel coincide avec la fin de la fenetre utile et un dernier echange de controle qui clot la session visible.

## Mecanismes/Structures

### Lecture de la session par segments

| Segment | Horodatage absolu | Action operateur | Signature USB dominante | Lecture operatoire |
|---|---|---|---|---|
| Demarrage | `18:11:34 -> 18:11:41` | branchement du boitier et debut du sniff | enumeration USB, requetes vendor, `A0 11 01`, puis `A0 05 06` | ouverture transport puis entree dans la boucle normale de session |
| Import prompt | `18:11:42 -> 18:11:47` | validation du prompt d'import initial | `76`, puis `188` paires `A0 07 04` dans les fenetres corrigees | lecture initiale depuis l'unite principale |
| Import manuel | `18:12:07` | clic `Import data from main unit` | `111` paires `A0 07 04` sur la fenetre de `5 s` | relecture explicite de l'etat device |
| Export initial | `18:12:16 -> 18:12:21` | clic `Export data to main unit` | `44`, puis `183` paires `A0 27 03` | ecriture explicite vers l'unite principale |
| Regime etabli | `18:12:21 -> 18:15:18` | navigation et editions locales | fond `A0 05 06`, avec peu d'echanges write-style isoles | session maintenue vivante sans re-emission massive continue |
| Export de validation | `18:15:19 -> 18:15:24` | second clic `Export data to main unit` | `82`, puis `145` paires `A0 27 03` | second burst d'ecriture massif, distinct des edits locaux |
| Readback | `18:15:30 -> 18:15:35` | clic `Import data from main unit` | `100`, puis `164` paires `A0 07 04` | recharge du runtime depuis le boitier apres export |
| Cloture | `18:18:01 -> 18:18:02` | fermeture du logiciel | `A0 05 06`, puis echange de controle final | fin de session logique avant le retrait USB |

### Grammaire scenario minimale

| Famille | Role scenario W05 | Indice operatoire |
|---|---|---|
| `A0 05 06` | fond de poll et de maintien de session | presente avant, entre et apres les actions utilisateur majeures |
| `A0 07 04` | lecture ou import depuis le boitier | bursts alignes sur les actions `Import` |
| `A0 27 03` | ecriture ou export vers le boitier | bursts alignes sur les actions `Export` |
| `A0 08 06` | statut ou poll etendu secondaire | trafic d'appoint, pas la colonne vertebrale du scenario observe |

## Inconnues

- Correlation partielle: le prompt initial mentionne aussi `v-manage`, mais la seule capture utile observee reste entierement dans la famille `A0`; ce texte UI ne suffit donc pas a prouver une activite `B0`.
- Correlation partielle: le detail complet du poll etendu `A0 08 06`, en particulier sa variante `selector = 1`, n'est pas ferme par cette session.
- Correlation partielle: la session observee n'isole pas un clic `Compare`; W05 ne doit donc pas requalifier un burst `Compare` a partir de cette seule chronologie.

## Implications pratiques

- Un remplacant moderne peut rejouer ce scenario nominal sans support `B0/C0`, a condition de maitriser `connect`, `poll`, `Import/read` et `Export/write` sur `A0`.
- Une lecture humaine ou automatique des traces doit d'abord decouper la session en fond de poll et bursts, plutot que traiter la capture comme un flux uniforme.
- Les futures validations hardware doivent etre courtes et ciblees, en cherchant des transitions de famille nettes plutot qu'une capture longue du meme chemin `A0`.

## Sources amont

- CAP-001
- NOTE-001
- NOTE-002
- NOTE-007
- NOTE-008