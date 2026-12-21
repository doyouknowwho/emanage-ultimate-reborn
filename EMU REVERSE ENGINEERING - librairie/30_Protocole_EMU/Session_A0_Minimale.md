# Session_A0_Minimale

## Objectif

Decrire la plus petite machine d'etat A0 qu'un remplacant moderne doit reproduire pour detecter le boitier, etablir la session et survivre aux timeouts courants.

## Perimetre

- Fonctions et chemins cibles: boucle periodique de communication, ouverture, emission du connect, validation de handshake, recovery apres timeout
- Hors perimetre: details MFC, bootloader, workflows B0 C0, log download complet

## Faits etablis

- Confirme: la boucle de communication commence par `EMGUSB_IsConnected()`, ouvre la liaison si besoin, puis enfile immediatement un `Tx: connect`.
- Confirme: le connect A0 appartient a la famille `A0 11 01`; sa forme exacte depend de valeurs lues dans le profil applicatif, pas d'un simple paquet constant en dur.
- Confirme: la session maintient un timeout de reponse et un compteur de retries; apres trois echecs consecutifs elle purge l'etat utile puis relance un connect.
- Confirme: un retrait du device remet a zero l'etat de session, le timeout, les compteurs de retry, le poll en vol et le bitfield de familles actives.
- Confirme: une fois le handshake valide, la couche runtime marque la session A0 comme prete et autorise le polling periodique.

## Mecanismes/Structures

### Etats minimaux utiles

| Etat logique | Indicateurs utiles | Transition sortante |
|---|---|---|
| Detecte mais non ouvert | `+0x70 = 0`, `+0x4C = 0` | si `EMGUSB_IsConnected() != 0`, tenter l'ouverture |
| Transport ouvert | `+0x70 = 1` | enfile `Tx: connect` |
| Session A0 prete | `+0x4C = 1`, bit A0 pose dans `+0x380` | autorise poll et lectures |
| Recovery timeout | `+0x8C` arrive a `0`, `+0x98` incremente | retry, puis reset partiel et nouveau connect |

### Champs runtime utiles a conserver

| Offset | Usage W01 |
|---:|---|
| `+0x70` | etat ouverture ou presence d'un lien actif |
| `+0x4C` | session prete pour la couche haute |
| `+0x8C` | compteur de timeout reponse |
| `+0x98` | compteur de retries |
| `+0xA0` | diviseur periodique avant poll |
| `+0xA4` | flag poll en vol |
| `+0x380` | bitfield des familles de session actives |

### Recovery observe

- Confirme: tant que le timeout n'est pas epuise, la boucle decremente `+0x8C` a chaque passage.
- Confirme: si `+0x8C` atteint `0`, la commande en vol est reessayee jusqu'a trois fois.
- Confirme: au-dela, la branche non loader efface l'etat de session utile puis reenfile un nouveau connect A0.

## Inconnues

- Correlation partielle: plusieurs champs runtime restent utiles mais non indispensables a W01, en particulier les flags de reentrance et de replay autour de `+0x74`, `+0x78` et `+0x378`.

## Implications pratiques

- Le plus petit client moderne viable ne se resume pas a envoyer des paquets A0; il doit garder un etat de session, un timeout et une strategie de rehandshake.
- La reconstruction des couches applicatives W03 pourra s'appuyer sur cet automate sans requalifier la communication bas niveau.

## Sources amont

- GHI-004
- CAP-001
- DOC-003