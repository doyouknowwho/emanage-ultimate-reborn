# 90_Annexes_Preuve

## Objectif

Clore la librairie par une couche d'audit qui centralise les arbitrages de preuve, les inconnues residuelles, le statut des archives, l'etat du client moderne et la synthese QA, y compris la retouche W07 issue de la campagne materielle.

## Perimetre

- Lots: W06 puis W07
- Claims propres au lot: IMP-001, IMP-002
- Registres reutilises: CTD-001 a CTD-011, INC-001 a INC-011
- QA reutilisee: W01 a W06
- Inclus: contradictions tranchees, suites de verification, autorite documentaire, etat implementation-facing, retouche materielle W07 et seuils de reouverture
- Exclu: nouvelle fermeture technique sur `B0/C0`, `Cmd0 = 03`, sens canonique de `selector = 1`, recommandation finale de rebinding

## Faits etablis

- Confirme: W06 fige la facon de relire, d'auditer et de reouvrir les couches `10` a `60`.
- Confirme: W07 ne cree pas une nouvelle couche technique; il met a jour l'etat des preuves et de l'implementation apres lectures, live monitor et import read-only observes sur boitier reel.
- Confirme: l'etat implementation-facing du lot n'est plus limite a `IMP-001`; `IMP-002` documente maintenant le monitor live web et l'import navigateur read-only comme outillage de travail valide.

## Mecanismes/Structures

| Document | Sujet principal | Materiau de preuve dominant |
|---|---|---|
| [Contradictions_Et_Arbitrages_De_Preuve.md](Contradictions_Et_Arbitrages_De_Preuve.md) | tie-breaks stables et regles de reouverture | CTD-001 a CTD-011, GHI, CAP |
| [Inconnues_Actives_Et_Suites_De_Verification.md](Inconnues_Actives_Et_Suites_De_Verification.md) | gaps encore ouverts et acquisitions prioritaires | INC-001 a INC-011, NOTE-005, NOTE-006, NOTE-009 |
| [Claims_Archives_Et_Autorite_Documentaire.md](Claims_Archives_Et_Autorite_Documentaire.md) | statut du corpus archive et autorite des sources | DOC-010, GOV-001 a GOV-003 |
| [Etat_D_Implementation_Du_Client_Moderne.md](Etat_D_Implementation_Du_Client_Moderne.md) | position de `rebuild_client` comme contre-verification implementation et outillage hardware observe | IMP-001, IMP-002, REP-001, REP-002, NOTE-009 |
| [Synthese_QA_Et_Seuils_De_Reouverture.md](Synthese_QA_Et_Seuils_De_Reouverture.md) | cloture QA transversale et gates de reouverture | QA_W01 a QA_W06 |

## Inconnues

- Correlation partielle: la couche `90` ne ferme ni la premiere capture `B0/C0`, ni le serializer canonique `Cmd0 = 03`, ni le sens canonique de `selector = 1`.
- Correlation partielle: la validation live x64 de base est maintenant observee, mais la recommandation finale de rebinding et de deploiement reste a fermer.

## Implications pratiques

- La bibliotheque peut servir de baseline documentaire complete pour le scope courant, a condition de respecter les arbitrages et seuils de reouverture de cette couche.
- Toute preuve nouvelle doit d'abord mettre a jour les registres et les annexes W07 avant de retoucher un chapitre technique deja ferme.

## Sources amont

- Matrice_Claims.md
- Registre_des_Sources.md
- Registre_des_Contradictions.md
- Backlog_Inconnues.md
- QA_W01.md
- QA_W02.md
- QA_W03.md
- QA_W04.md
- QA_W05.md
- QA_W06.md