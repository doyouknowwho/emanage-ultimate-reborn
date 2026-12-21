# SiUSBXp_Timeouts_Et_Codes

## Objectif

Fixer le modele d'execution de `SiUSBXp.dll`, en particulier les timeouts, les codes retour et les irregularites qui remontent ensuite dans `EmgUsb.dll`.

## Perimetre

- Fonctions ciblees: `SI_Open`, `SI_Read`, `SI_Write`, `SI_CheckRXQueue`, `SI_SetTimeouts`, `SI_GetTimeouts`, `SI_SetBaudRate`, `SI_SetBaudDivisor`
- Hors perimetre: reverse complet des IOCTL dans les `.sys`, protocole EMU, couche UI

## Faits etablis

- Confirme: `SiUSBXp.dll` reste une couche user-mode USBXpress classique, basee sur `SetupDi*`, `CreateFileA`, `DeviceIoControl` et `WriteFile`.
- Confirme: les timeouts ne sont ni attaches au handle ni stockes dans un global process-wide; ils vivent dans un bloc TLS du thread appelant.
- Confirme: `SI_SetTimeouts(read, write)` ecrit `read` en `TLS[1]` et `write` en `TLS[0]`.
- Confirme: `SI_Open(index, &handle)` peut retourner `0` tant que le pointeur de sortie est non nul, meme si le handle obtenu plus bas vaut deja `INVALID_HANDLE_VALUE`.
- Confirme: le build etudie borne les codes utiles `0`, `1`, `2`, `3`, `4`, `6`, `7`, `8`, `9` et `0xFF`; aucun chemin exporte etudie n'a montre le code `5`.

## Mecanismes/Structures

### Etat TLS

| Element | Observation |
|---|---|
| Allocation | bloc de `0x18` octets cree a la demande |
| Slot `TLS[0]` | write timeout |
| Slot `TLS[1]` | read timeout |
| Valeur par defaut | `0 / 0` tant qu'aucun appel `SI_SetTimeouts` n'a initialise le thread |

### Comportement des API utiles

| API | Comportement utile |
|---|---|
| `SI_Open` | enumere le device, ouvre via `CreateFileA`, ecrit le handle brut dans la sortie |
| `SI_Read` | peut boucler sur `SI_CheckRXQueue` jusqu'au timeout de lecture |
| `SI_Write` | peut retenter `WriteFile` jusqu'au timeout d'ecriture |
| `SI_CheckRXQueue` | recupere la longueur RX et un mot de statut via `DeviceIoControl` |
| `SI_SetBaudRate` | derive un diviseur depuis le baudrate puis delegue a `SI_SetBaudDivisor` |

### Table des codes retour observes

| Code | Sens pratique |
|---:|---|
| `0` | succes |
| `1` | handle invalide ou contrat d'appel invalide |
| `2` | echec du read IOCTL final |
| `3` | timeout de lecture |
| `4` | echec ou timeout d'ecriture |
| `6` | precondition ou validation generique |
| `7` | longueur de transfert invalide |
| `8` | TLS indisponible ou `DeviceIoControl` en echec |
| `9` | baudrate ou divisor invalide |
| `0xFF` | enumeration ou requete descriptive sans resultat |

## Inconnues

- Correlation partielle: le code `5` n'est pas observe sur les exports etudies; W01 ne lui attribue donc aucune semantique.
- Hypothese de travail: un prototype moderne n'aura peut-etre pas besoin de reproduire a l'identique tous les codes numeriques, mais il devra reproduire leurs cas fonctionnels utiles pour le diagnostic.

## Implications pratiques

- Si un client moderne veut garder des diagnostics comparables au legacy, il doit raisonner en timeouts par thread, pas seulement par connection logique.
- Le chemin `SI_Open -> handle invalide stocke -> erreur `1` plus tard` explique pourquoi le shim legacy peut sembler ouvrir correctement puis echouer a la premiere lecture ou ecriture.

## Sources amont

- GHI-007
- DOC-008