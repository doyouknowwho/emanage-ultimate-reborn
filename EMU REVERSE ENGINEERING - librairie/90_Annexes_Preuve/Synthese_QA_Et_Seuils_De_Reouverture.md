# Synthese_QA_Et_Seuils_De_Reouverture

## Objectif

Clore la phase write en montrant ce que chaque lot a ferme, ce qu'il a volontairement exclu, et dans quels cas un lot doit etre rouvert.

## Perimetre

- Lot: W06
- QA consolidee: W01 a W05, plus cloture W06
- Dossiers couverts: `10`, `20`, `30`, `40`, `50`, `60`, `90`
- Inclus: synthese QA transversale, gates de reouverture, statut global de la librairie
- Exclu: relance immediate d'un batch write sans preuve nouvelle

## Faits etablis

- Confirme: chaque lot W01 a W05 a livre une couche dominante distincte et a laisse visibles ses exclusions.
- Confirme: W06 ajoute la couche d'audit qui centralise contradictions, inconnues, archives, implementation et QA, sans modifier les faits techniques deja fermes.
- Confirme: aucune couche finale n'affirme aujourd'hui un `B0/C0` capture-backed, un writer `Cmd0 = 03` ferme ou une validation live x64 achevee.
- Confirme: la couche `40` ne maintient plus `LG2` v3 au statut partiel. Les reliquats offline sont maintenant bornes aux profils float logger, a `IDX/DEF`, au cluster `1E/03..05` et au chemin des canaux `1219..1221`.
- Confirme: les points de reouverture sont maintenant explicites et concentres dans un nombre reduit de gaps haute priorite.

## Mecanismes/Structures

| Lot | Dossier principal | Ce que le lot ferme | Ce qui reste hors lot | Seuil de reouverture |
|---|---|---|---|---|
| W01 | transport legacy + protocole | shim `EmgUsb`, USBXpress, packet model, automate `A0`, RX minimal | `B0/C0` terrain, `selector = 1`, writer `Cmd0 = 03` | capture ou decompilation primaire qui contredit le framing, le checksum ou le scheduling |
| W02 | formats offline | layout `EM2`, projection read-side, premiers anchors write-safe, puis fermeture ciblee de `LG2` v3 dans la librairie consolidee | `IDX`, `DEF`, reliquat `1E/03..05`, variantes `LG2` hors v3 et semantique fine des profils float | diff disque ou projection script-backee qui invalide une region fermee |
| W03 | application PC | frontiere EXE/DLL, boucle TX/RX, remontee UI runtime | inventaire MFC exhaustif, table complete des consumers `0x415` | nouvelle decompilation qui deplace la logique hors de l'EXE ou revele un consumer critique absent |
| W04 | mapping UI/runtime/fichier | resolveurs de libelles, couplage `A0`, routage statique `B0/C0` | capture terrain `B0/C0`, zones `Trace` et bloc `3200` | premiere capture propre `B0/C0` ou preuve UI/fichier contradictoire |
| W05 | scenarios operationnels | session utile du 2026-03-09, frontiere edits locaux/export, recette `B0/C0` | scenario `Compare` capture-backed, variantes live manquantes | nouvelle capture ciblee modifiant la lecture actuelle des gestes operateur |
| W06 | annexes preuve | arbitrages, backlog actif, autorite documentaire, etat implementation, cloture QA | aucune fermeture technique nouvelle sans preuve additionnelle | preuve primaire nouvelle imposant la mise a jour d'un registre puis d'un lot technique |

## Inconnues

- Correlation partielle: les reouvertures les plus probables concernent W01, W04 et W05, car elles dependent de captures ou validations live encore absentes.
- Hypothese de travail: W02 pourra aussi etre retouche si une ecriture `Cmd0 = 03` ferme proprement une nouvelle region `EM2`.
- Correlation partielle: W02 n'a plus a reouvrir la structure principale de `LG2` v3; les retouches probables y sont des fermetures de semantique secondaire ou de tables locales.
- Correlation partielle: W03 est actuellement le lot le plus stable; ses gaps restants sont surtout de couverture et non de modele central.

## Implications pratiques

- La phase write de la librairie peut etre consideree comme complete pour le scope courant.
- Le prochain travail recommande n'est pas un lot documentaire supplementaire, mais un cycle `read` d'acquisitions ciblees puis de mise a jour selective des registres et des chapitres touches.

## Sources amont

- QA_W01.md
- QA_W02.md
- QA_W03.md
- QA_W04.md
- QA_W05.md
- Plan_de_Lots.md
- Matrice_Claims.md
- Backlog_Inconnues.md