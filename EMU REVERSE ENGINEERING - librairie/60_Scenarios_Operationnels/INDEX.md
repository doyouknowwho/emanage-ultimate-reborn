# 60_Scenarios_Operationnels

## Objectif

Rattacher les captures USB, les gestes operateur confirms et la campagne materielle moderne a des scenarios reproductibles, tout en gardant explicites les preuves encore manquantes pour `B0/C0` et `Compare`.

## Perimetre

- Lots: W05 puis W07
- Claims couverts: SCN-001, SCN-002, SCN-003, SCN-004, SCN-005
- Claims reutilises: PRO-003, PRO-004, PRO-008, PRO-009, MAP-002, TRN-006
- Inclus: fenetre utile du `2026-03-09`, connexion, `Import`, `Export`, polling, edits locaux, recette de capture `v-manage` puis `f-manage`, echelle materielle moderne du `probe` a l'import web read-only
- Exclu: firmware, bootloader, preuve terrain `B0/C0`, fermeture definitive du workflow `Compare`, details write-side encore ouverts sur `Cmd0 = 0x03`

## Faits etablis

- Confirme: la session utile du `2026-03-09` court de `18:11:34` a `18:18:02` et se lit comme une alternance entre un fond de poll `A0 05 06` et des bursts `A0 07 04` ou `A0 27 03`.
- Confirme: les edits de cartes observes ne declenchent pas, a eux seuls, un burst d'export complet; le transfert massif arrive sur action explicite `Export data to main unit`.
- Confirme: aucun premier octet `B0`, `B1`, `B2`, `C0`, `C1` ou `C2` n'apparait encore dans les captures actuelles, malgre un routage statique deja ferme pour `31..40`.
- Confirme: une echelle materielle sure est maintenant validee sur boitier reel pour `probe`, handshake, lecture `A0 07 04`, download read-only, live monitor et import web read-only.
- Confirme: alimentation du boitier et exclusivite USB font partie des premiers gestes de debug scenario, avant toute conclusion protocolaire.

## Mecanismes/Structures

| Document | Sujet principal | Claims fermes |
|---|---|---|
| `Session_Observee_Connexion_Import_Export.md` | lecture de la session capturee, du branchement a la fermeture | SCN-001 |
| `Edits_Locaux_Et_Validation_Par_Export_Import.md` | frontiere entre mutations UI locales, export explicite et readback | SCN-002 |
| `Capture_Ciblee_B0_C0.md` | acquisition ciblee pour `v-manage` et `f-manage` sans faux positifs de payload | SCN-003 |
| `Validation_Materielle_Moderne_Probe_Live_Import_Web.md` | progression boitier reel du `probe` a l'import web et incidents pratiques | SCN-004, SCN-005 |

## Inconnues

- Correlation partielle: le burst `Compare` n'est pas encore capture dans une session dediee, meme si sa presence logicielle est deja bornee.
- Correlation partielle: le sens canonique de `selector = 1` reste ouvert, meme si son effet live est maintenant observe sur boitier reel.
- Hypothese de travail: une session courte centree sur `v-manage` fermera plus vite la premiere preuve `B0` qu'une capture mixte dominee par `A0`.

## Implications pratiques

- Un parser de trace ou un client moderne peut maintenant classer les gestes utiles en quatre familles scenario: `poll`, `Import/read`, `Export/write`, `validation materielle moderne`.
- Les tests d'integration ne doivent pas supposer un export complet a chaque edition de cellule; la capture montre une separation nette entre etat local et transfert effectif.
- La prochaine acquisition live utile reste une capture courte et ciblee pour `v-manage` puis `f-manage`, mais toute campagne boitier doit passer par l'echelle de validation materielle W07 avant de conclure a une divergence protocolaire.

## Sources amont

- CAP-001
- NOTE-001
- NOTE-002
- NOTE-005
- NOTE-007
- NOTE-008
- NOTE-009
- GHI-004
- DOC-006
- REP-001
- REP-002