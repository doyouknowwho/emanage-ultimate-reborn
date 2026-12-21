# 20_Transport_Legacy

## Objectif

Delimitter la pile legacy qu'un remplacant moderne doit reproduire ou contourner, tout en fixant ce que la campagne materielle W07 a deja valide sans reouvrir inutilement le sujet kernel.

## Perimetre

- Lots: W01 puis W07
- Claims couverts: TRN-001 a TRN-006
- Inclus: `EmgUsb.dll`, `SiUSBXp.dll`, package driver `emng2usb.inf` / `emng2usb.sys` / `SiLib.sys`, decision de bypass moderne, validation materielle observee du chemin user-mode
- Exclu: reverse complet des `.sys`, firmware, guide final de rebinding hors environnement observe

## Faits etablis

- Confirme: `EmgUsb.dll` est un shim USBXpress et n'heberge ni framing `A0` ni machine d'etat de session.
- Confirme: l'ouverture legacy se fait par enumeration du produit `e-Manage2 USB Device`, puis `open -> flush -> set baud`.
- Confirme: les timeouts USBXpress sont portes par TLS et donc lies au thread appelant.
- Confirme: le chemin moderne observe atteint deja `probe`, handshake, lecture connue, download read-only complet, live monitor et import web read-only sur boitier reel.
- Correlation partielle: le package driver visible ressemble toujours a une pile USBXpress generique, mais la recommandation finale de rebinding moderne reste a comparer explicitement.

## Mecanismes/Structures

| Document | Sujet principal | Claims fermes |
|---|---|---|
| `EmgUsb_Shim_USBXpress.md` | API `EMGUSB_*`, sequence d'ouverture et normalisation des retours | TRN-001, TRN-002 |
| `SiUSBXp_Timeouts_Et_Codes.md` | API `SI_*`, timeouts TLS, codes retour, irregularites de handle | TRN-003 |
| `Package_Driver_Legacy_Et_Bypass_Moderne.md` | package driver, IOCTL visibles, bypass moderne observe et seuil de reouverture du sujet kernel | TRN-004, TRN-005, TRN-006 |
| `Pont_EmgUsb_X64_Vers_Logiciel_Original.md` | architecture finale du bridge x64 pour l'EXE d'origine et preuves runtime courtes | TRN-001, TRN-005, TRN-006 |

## Inconnues

- Correlation partielle: le meilleur rebinding moderne a recommander hors environnement observe reste a fermer.
- Correlation partielle: un prototype peut encore avoir besoin d'un `flush` ou d'un profil de timeout specifique sous un autre binding que celui observe pendant la campagne.

## Implications pratiques

- Le remplacant moderne doit surtout maitriser l'ouverture du bon device, le bulk I/O brut, l'exclusivite USB et une politique de timeout stable.
- Les irregularites legacy utiles au diagnostic restent `EMGUSB_Open` qui peut rendre `0` et `SI_Open` qui peut annoncer le succes tout en laissant un handle invalide pour les appels suivants, mais la priorite de debug remonte maintenant vers alimentation, exclusivite et sequencing user-mode.

## Sources amont

- GHI-006
- GHI-007
- ORIG-003
- DOC-011
- NOTE-009
- REP-001
- REP-002