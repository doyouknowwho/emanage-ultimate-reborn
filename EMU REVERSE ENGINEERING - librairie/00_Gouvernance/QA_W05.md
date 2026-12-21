# QA W05

## Objectif

Verifier que W05 livre une couche `60_Scenarios_Operationnels` exploitable, en reliant la chronologie USB aux gestes operateur sans transformer des correlations temporelles en verites protocole hors preuve.

## Perimetre

- Lot controle: W05
- Dossier controle: 60_Scenarios_Operationnels
- Claims vises: SCN-001, SCN-002, SCN-003
- Claims reutilises: PRO-003, PRO-004, MAP-002
- Exclusions imposees: pas de trafic `B0/C0` invente, pas de burst `Compare` pretendu capture-backed, pas de requalification du packet model ou des serializers write-side encore ouverts

## Faits etablis

- Confirme: les documents W05 repartent des captures, derives de timeline, transcripts et claims de gouvernance, sans reprendre la narration du dossier `docs`.
- Confirme: la couche `60_Scenarios_Operationnels` est separee en trois sujets dominants: session observee, frontiere edits locaux versus export explicite, recette de capture `B0/C0`.
- Confirme: les reserves du lot restent visibles, en particulier l'absence de premier octet `B0/C0` en capture terrain et l'absence d'un `Compare` explicitement isole dans la session du 2026-03-09.

## Controles QA

- Confirme: `INDEX.md` expose le vocabulaire scenario, les claims couverts et les limites de preuve sans melanger transport, protocole et mapping dans un seul chapitre.
- Confirme: `Session_Observee_Connexion_Import_Export.md` borne la fenetre utile `18:11:34 -> 18:18:02`, les familles dominantes et la lecture operatoire des sequences `connect`, `Import`, `Export` et `close`.
- Confirme: `Edits_Locaux_Et_Validation_Par_Export_Import.md` distingue les edits de cartes, qui restent majoritairement portes par `A0 05 06`, des bursts `A0 27 03` emis sur action `Export data to main unit`, puis du readback `A0 07 04`.
- Confirme: `Capture_Ciblee_B0_C0.md` pose un critere de succes centre sur le premier octet de transport, separe `v-manage` et `f-manage`, et garde les actions risquant de polluer ou de muter fortement la session hors premiere passe.

## Inconnues

- Correlation partielle: le workflow `Compare` existe dans la surface logicielle, mais son rythme USB n'est pas encore capture dans une session dediee.
- Correlation partielle: aucune session live du workspace ne ferme encore `B0/C0` cote transport.
- Hypothese de travail: une acquisition courte, centree sur `v-manage`, fermera plus vite `INC-004` qu'une session mixte bruitee par `A0`.

## Implications pratiques

- W06 peut maintenant ranger QA, contradictions et preuves secondaires en s'appuyant sur une couche scenario deja stabilisee.
- Un plan de test pour le remplacant moderne peut reutiliser W05 comme playbook de capture, de validation de bursts et de distinction entre etat local et transfert effectif.

## Sources amont

- Plan_de_Lots.md
- Matrice_Claims.md
- Registre_des_Sources.md
- Registre_des_Contradictions.md
- Backlog_Inconnues.md