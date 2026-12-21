# Frontiere EXE et objet de communication

## Objectif

Fixer ce que eManagerII.exe garde sous son controle direct, afin de separer nettement l'application PC du simple transport legacy.

## Perimetre

- Lot: W03
- Claims couverts: APP-001
- Inclus: imports EMGUSB reels, allocation de l'objet de communication, liaison a la fenetre principale, demarrage et arret du timer interne
- Exclu: detail interne de EmgUsb.dll et SiUSBXp.dll, machine d'etat protocolaire fine, catalogue exhaustif des classes MFC

## Faits etablis

- Confirme: eManagerII.exe n'importe que 6 symboles depuis EMGUSB.DLL: Open, Close, IsConnected, Write, Read et CheckInQue.
- Confirme: FUN_004388f0 alloue l'objet de communication, le range dans main_frame+0x6dd0, y attache la fenetre principale via +0x64 et le message custom 0x415 via +0x68.
- Confirme: FUN_0042b960 arme un timer de 50 ms sur la meme fenetre et memorise son identifiant dans l'objet a +0x188.
- Confirme: FUN_0042b9a0 arrete le timer, ferme la communication et remet +0x188 a zero.
- Confirme: le handle device, les threads TX RX et le parseur RX vivent dans l'EXE; EmgUsb.dll reste a la frontiere du read write raw.

## Mecanismes/Structures

### Contrat minimal entre l'EXE et EMGUSB.DLL

| Import | Usage cote EXE |
|---|---|
| EMGUSB_Open | obtention du handle raw, ensuite range a +0x6C |
| EMGUSB_Close | fermeture du handle courant lors du stop ou du retrait device |
| EMGUSB_IsConnected | sondage de presence depuis la boucle periodique |
| EMGUSB_Write | emission brute depuis le thread TX |
| EMGUSB_Read | lecture brute depuis le thread RX |
| EMGUSB_CheckInQue | poll de disponibilite cote RX avant lecture |

### Champs runtime utiles a W03

| Offset | Usage |
|---:|---|
| +0x64 | hwnd cible des remontees UI |
| +0x68 | identifiant du message custom |
| +0x6C | handle transport courant |
| +0x17C | objet CWinThread du TX |
| +0x180 | objet CWinThread du RX |
| +0x188 | identifiant du timer interne |

### Cycle de vie borne

1. L'initialisation du main frame cree l'objet de communication et le stocke dans main_frame+0x6dd0.
2. La meme initialisation rattache la fenetre principale et le message 0x415 a cet objet.
3. Le timer interne de 50 ms est arme depuis cet objet, sans deleguer cette responsabilite a EMGUSB.DLL.
4. Le stop applicatif passe par FUN_0042b9a0, qui ferme la communication puis detruit le timer avant retour a l'UI.

## Inconnues

- Correlation partielle: le nom de classe MFC exact du main frame et celui de l'objet de communication ne sont pas encore stabilises dans la librairie.
- Correlation partielle: W03 ne catalogue pas le thunk MFC precis qui achemine WM_TIMER vers le driver periodique; la frontiere objet timer, elle, est deja fermee.

## Implications pratiques

- Un remplacant moderne n'a pas a reproduire EMGUSB.DLL comme couche logique. Il doit surtout reprendre le contrat d'objet runtime que l'EXE appliquait au-dessus du transport.
- La separation correcte pour le port moderne est donc: transport raw remplacable, logique de session et d'orchestration a garder dans le client.

## Sources amont

- GHI-001
- GHI-002
- DOC-002
- DOC-007