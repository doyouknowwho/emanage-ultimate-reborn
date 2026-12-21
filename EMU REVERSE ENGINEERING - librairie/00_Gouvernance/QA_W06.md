# QA W06

## Objectif

Verifier que W06 clot la bibliotheque avec une couche `90_Annexes_Preuve` exploitable, sans requalifier artificiellement des gaps encore ouverts et sans promouvoir les archives ou le code au rang de preuve primaire.

## Perimetre

- Lot controle: W06
- Dossier controle: `90_Annexes_Preuve`
- Claim vise: IMP-001
- Registres consolides: CTD-001 a CTD-011, INC-001 a INC-010
- Exclusions imposees: pas de nouveaux faits techniques hors preuves fermees, pas de validation live inventee, pas de recyclage narratif du dossier `docs`

## Faits etablis

- Confirme: W06 cree une couche `90` distincte du coeur technique et l'alimente depuis la gouvernance, les QA precedentes et l'etat observable de `rebuild_client`.
- Confirme: les annexes separent bien arbitrages de preuve, inconnues actives, corpus archive, etat implementation et synthese QA.
- Confirme: les reserves majeures restent visibles: `B0/C0` non captures, `Cmd0 = 03` non ferme, `selector = 1` non capture-backed, validation materielle x64 non effectuee.

## Controles QA

- Confirme: `90_Annexes_Preuve/INDEX.md` expose le role d'audit et les documents de cloture sans rouvrir les couches `10` a `60`.
- Confirme: `Contradictions_Et_Arbitrages_De_Preuve.md` transforme le registre `CTD` en regles operatoires de relecture, avec seuils de reouverture explicites.
- Confirme: `Inconnues_Actives_Et_Suites_De_Verification.md` convertit le backlog en ordre d'acquisition concret, sans masquer la priorite de `INC-004`, `INC-002`, `INC-001` et `INC-009`.
- Confirme: `Claims_Archives_Et_Autorite_Documentaire.md` borne correctement `DOC-010`, les sujets firmware/kernel et les dossiers inspectes mais vides.
- Confirme: `Etat_D_Implementation_Du_Client_Moderne.md` s'appuie sur le README, le code et les tests de `rebuild_client`, tout en maintenant le client moderne au rang de contre-verification implementation.
- Confirme: `Synthese_QA_Et_Seuils_De_Reouverture.md` consolide W01 a W05 sans ecraser les QA de lot existantes.

## Inconnues

- Correlation partielle: la bibliotheque reste suspendue a quelques acquisitions haute priorite pour toute fermeture supplementaire utile.
- Hypothese de travail: la prochaine passe sera plus productive en phase `read` ciblee qu'en poursuivant une phase `write` generale.

## Implications pratiques

- L'arborescence documentaire est maintenant complete pour le scope actuel et peut servir de baseline de travail et d'audit.
- Toute suite doit commencer par acquisition de preuve, puis mise a jour des registres et enfin retouche selective des chapitres techniques impactes.

## Sources amont

- 90_Annexes_Preuve/INDEX.md
- Plan_de_Lots.md
- Matrice_Claims.md
- Registre_des_Sources.md
- Registre_des_Contradictions.md
- Backlog_Inconnues.md
- QA_W01.md
- QA_W02.md
- QA_W03.md
- QA_W04.md
- QA_W05.md
- REP-001
- REP-002