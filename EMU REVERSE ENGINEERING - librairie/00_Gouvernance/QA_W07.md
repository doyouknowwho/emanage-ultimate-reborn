# QA W07

## Objectif

Verifier que W07 integre proprement la campagne materielle `001..024` dans la librairie, sans rouvrir artificiellement des couches encore ouvertes et sans promouvoir le code au rang de preuve primaire.

## Perimetre

- Lot controle: W07
- Dossiers controles: `20_Transport_Legacy`, `30_Protocole_EMU`, `60_Scenarios_Operationnels`, `90_Annexes_Preuve`, `00_Gouvernance`
- Claims vises: TRN-006, PRO-008, PRO-009, SCN-004, SCN-005, IMP-002
- Exclusions imposees: pas de fermeture artificielle de `B0/C0`, pas de cloture du writer `Cmd0 = 03`, pas de recyclage narratif depuis `docs/`, pas de promotion du code comme preuve unique

## Faits etablis

- Confirme: W07 n'introduit pas de nouveau protocole speculatif; le lot documente une validation materielle et une facon de faire.
- Confirme: les nouveaux claims sont routes vers les bonnes couches: transport, protocole, scenarios et annexes implementation.
- Confirme: les reserves majeures restent visibles: sens canonique de `selector = 1`, fenetre utile de `A0 08`, recommandation finale de rebinding, preuve terrain `B0/C0`, serializer `Cmd0 = 03`.

## Controles QA

- Confirme: `20_Transport_Legacy/Package_Driver_Legacy_Et_Bypass_Moderne.md` documente la viabilite observee du bypass moderne sans transformer cette observation en recommandation finale de binding.
- Confirme: `30_Protocole_EMU/Polling_Et_Scheduling_Des_Lectures.md` separe nettement la lecture explicite `A0 08` et le flux live `A2 08` active par poll etendu.
- Confirme: `60_Scenarios_Operationnels/Validation_Materielle_Moderne_Probe_Live_Import_Web.md` fixe une echelle de validation reproductible et des incidents pratiques utiles aux prochaines campagnes.
- Confirme: `90_Annexes_Preuve/Etat_D_Implementation_Du_Client_Moderne.md` garde `rebuild_client` au rang de contre-verification implementation, tout en reconnaissant la portee hardware observee du monitor live et de l'import web read-only.
- Confirme: `Registre_des_Sources.md` ajoute la campagne materielle comme source distincte et `Matrice_Claims.md` cree des claims W07 atomiques plutot qu'un bloc transverse unique.
- Confirme: `Backlog_Inconnues.md` et `Inconnues_Actives_Et_Suites_De_Verification.md` resserrent `INC-001` et `INC-009` au lieu de les supprimer.

## Inconnues

- Correlation partielle: W07 depend toujours d'une capture dediee pour refermer `selector = 1` cote UI et pour produire la premiere preuve terrain `B0/C0`.
- Hypothese de travail: la prochaine passe utile doit repartir d'acquisitions ciblees, pas d'une reouverture large de la bibliotheque.

## Implications pratiques

- La campagne materielle `001..024` est maintenant routable et maintenable dans la taxonomie cible de la librairie.
- Toute suite doit commencer par les rapports hardware et les registres de gouvernance avant de retoucher a nouveau les chapitres techniques.

## Sources amont

- NOTE-009
- REP-001
- REP-002
- Matrice_Claims.md
- Registre_des_Sources.md
- Backlog_Inconnues.md
- QA_W06.md