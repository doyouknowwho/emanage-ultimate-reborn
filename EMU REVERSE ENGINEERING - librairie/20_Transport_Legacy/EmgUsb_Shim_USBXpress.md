# EmgUsb_Shim_USBXpress

## Objectif

Documenter le role exact de `EmgUsb.dll` pour fixer ce que la couche `EMGUSB_*` apporte vraiment au-dessus de `SiUSBXp.dll`.

## Perimetre

- Fonctions ciblees: `EMGUSB_Open`, `EMGUSB_FlushBuffer`, `EMGUSB_SetTimeouts`, `EMGUSB_SetBaudrate`, et la normalisation generale des retours `EMGUSB_*`
- Hors perimetre: logique applicative de `eManagerII.exe`, details du parser A0, validation hardware moderne

## Faits etablis

- Confirme: `EmgUsb.dll` est un wrapper mince autour des appels `SI_*`; elle n'assemble pas les paquets EMU et ne porte pas la session A0.
- Confirme: `EMGUSB_Open` ignore tout choix riche de device et cherche seulement un produit nomme `e-Manage2 USB Device`.
- Confirme: sur un match produit, l'ordre de travail est `SI_Open` puis `SI_FlushBuffers(handle, 1, 1)` puis `SI_SetBaudRate(handle, DAT_10007030)`.
- Confirme: `EMGUSB_SetBaudrate` ne parle pas au device; la fonction met seulement a jour la valeur cachee reappliquee au prochain `Open`.
- Confirme: les wrappers `EMGUSB_*` convertissent en general la convention `SI_* == 0` vers un succes booleen, avec une exception notable sur `EMGUSB_Open`.

## Mecanismes/Structures

### Sequence d'ouverture

| Etape | Appel | Effet utile |
|---|---|---|
| 1 | `SI_GetNumDevices(&count)` | determine si une enumeration est possible |
| 2 | `SI_GetProductString(index, buf, 1)` | lit la chaine descriptive du device |
| 3 | comparaison a `e-Manage2 USB Device` | selectionne le premier device compatible |
| 4 | `SI_Open(index, &handle)` | obtient le handle USBXpress |
| 5 | `SI_FlushBuffers(handle, 1, 1)` | vide RX et TX avant usage |
| 6 | `SI_SetBaudRate(handle, DAT_10007030)` | reapplique le baudrate memorise dans la DLL |

### Valeurs de retour de `EMGUSB_Open`

| Valeur | Condition observee |
|---|---|
| `handle` | ouverture, flush et baudrate reussis |
| `0xFFFFFFFF` | aucun device compatible detecte, ou enumeration sans match exploitable |
| `0` | echec `SI_Open`, `SI_FlushBuffers` ou `SI_SetBaudRate` apres match produit |

### Surface minimale de la DLL

| API | Observation utile |
|---|---|
| `EMGUSB_Open` | selection par nom de produit, pas de logique protocolaire |
| `EMGUSB_FlushBuffer` | simple relais vers `SI_FlushBuffers` |
| `EMGUSB_SetTimeouts` | simple relais vers `SI_SetTimeouts` |
| `EMGUSB_SetBaudrate` | mise a jour d'un cache interne, pas de trafic device immediat |
| `EMGUSB_Read` / `EMGUSB_Write` / `EMGUSB_CheckInQue` | lecture, ecriture et sondage de file sans framing EMU |

## Inconnues

- Correlation partielle: la raison historique pour laquelle le code appelant traite surtout `-1` comme echec reste non documentee. La branche `return 0` doit donc rester visible comme fragilite legacy et non comme detail cosmetique.

## Implications pratiques

- Un port moderne n'a pas besoin de reproduire `EmgUsb.dll` a l'identique pour parler au boitier; il doit surtout reproduire l'enumeration du bon device et le raw I/O.
- Les outils de diagnostic modernes ont interet a distinguer `0xFFFFFFFF` de `0`, car le shim legacy ne confond pas l'absence de device et un echec bas niveau apres match produit.

## Sources amont

- GHI-006
- GHI-007
- DOC-007