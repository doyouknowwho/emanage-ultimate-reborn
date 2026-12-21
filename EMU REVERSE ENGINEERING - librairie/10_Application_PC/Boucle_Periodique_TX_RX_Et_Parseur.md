# Boucle periodique TX RX et parseur

## Objectif

Decrire le pipeline runtime qui relie le timer interne, l'ouverture du device, les deux threads USB et l'assemblage des paquets RX.

## Perimetre

- Lot: W03
- Claims couverts: APP-002
- Inclus: driver periodique FUN_0042c1d0, ouverture FUN_0042b9d0, fermeture FUN_0042bb00, TX FUN_0042c5d0, RX FUN_0042c6d0
- Exclu: detail du framing, checksum et dispatch protocolaire deja fermes en W01

## Faits etablis

- Confirme: FUN_0042c1d0 porte le cycle utile detect open close retry poll de l'objet de communication.
- Confirme: en presence device, FUN_0042c1d0 appelle FUN_0042b9d0, qui ouvre EMGUSB, stocke le handle a +0x6C, cree les threads TX RX, nettoie les queues et les resume.
- Confirme: en retrait device, la meme boucle ferme EMGUSB, remet a zero les champs de session utiles et notifie l'UI si une session etait active.
- Confirme: le thread TX attend un evenement, depile la prochaine commande jusqu'a 0x104 octets, ecrit en raw puis signale l'activite TX a l'UI.
- Confirme: le thread RX poll EMGUSB_CheckInQue, dort 10 ms si rien n'est disponible, lit jusqu'a 0x104 octets, puis pousse chaque octet dans le parseur FUN_0042c7f0.
- Confirme: la boucle periodique decremente le timeout +0x8C, compte les retries dans +0x98 et relance un connect A0 si la session ne se retablit pas.
- Correlation partielle: le thunk WM_TIMER MFC qui appelle ce driver n'est pas inventorie ici, mais l'objet arme explicitement le timer de 50 ms et aucun autre corps de boucle n'agrege autant de transitions de communication.

## Mecanismes/Structures

### Chemin runtime utile

1. Le timer interne reveille le driver periodique de l'objet.
2. Le driver sonde EMGUSB_IsConnected.
3. Si le boitier vient d'apparaitre, il ouvre le transport puis enfile le connect A0.
4. Si le boitier disparait, il ferme le handle, stoppe les threads et purge l'etat de session.
5. Si la session est deja ouverte, il gere timeout, retries et emission du poll.
6. Le TX vide la FIFO sortante.
7. Le RX reconstitue les paquets complets, qui seront ensuite dispatches par la couche protocolaire.

### Etats et compteurs utiles

| Offset | Role W03 |
|---:|---|
| +0x70 | lien ouvert ou non |
| +0x4C | session prete pour la couche haute |
| +0x8C | timeout de reponse en cours |
| +0x98 | compteur de retries |
| +0xA0 | diviseur periodique avant poll |
| +0xA4 | poll deja en vol |
| +0xA8 | workflow special actif |
| +0x184 | demande d'arret des threads |
| +0x380 | bitfield des familles de session actives |

### Repartition du travail par thread

| Composant | Travail principal |
|---|---|
| FUN_0042c1d0 | detection device, open close, timeout, retries et poll |
| FUN_0042b9d0 | ouverture transport et creation des threads |
| FUN_0042bb00 | fermeture transport et attente de terminaison des threads |
| FUN_0042c5d0 | attente evenementielle, dequeue TX et write raw |
| FUN_0042c6d0 | check queue IN, read raw et parseur octet par octet |
| FUN_0042c7f0 | assemblage et verification des paquets RX |

## Inconnues

- Correlation partielle: le mode raw qui bascule RX vers FUN_0041f000 quand +0x358 != 0 reste hors perimetre de W03.
- Correlation partielle: les noms de classes des FIFO et du ring buffer restent secondaires ici; seul leur role dans le pipeline est borne.

## Implications pratiques

- Le remplacant ne doit pas faire un simple read write synchrone sur USB. Il lui faut au minimum un scheduler periodique, une file TX, un assembleur RX et une strategie de retry.
- La logique d'ouverture et de recovery doit rester dans la couche applicative, pas etre enfouie dans le transport moderne.

## Sources amont

- GHI-002
- GHI-004
- DOC-002
- DOC-003