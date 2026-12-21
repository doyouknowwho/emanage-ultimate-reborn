# Methode documentaire

## Objectif

Transformer le workspace complet en corpus de preuves classees, normalisees et routables vers la taxonomie cible, sans recycler la prose historique du dossier docs.

## Perimetre de cette phase

- Phase executee: lecture organisation uniquement.
- Sorties autorisees: index, sources, claims, contradictions, inconnues, lots.
- Sorties interdites: chapitres finaux des couches 10 a 90, synthese narrative definitive, reprise de structure depuis docs.
- Les zones inspectees mais vides ou sans evidence exploitable doivent etre notees explicitement dans l'index, afin que le scope all reste tracable.

## Orchestration appliquee a la lecture

L'orchestrateur demande par le workspace n'etait pas appelable comme outil direct. La lecture a donc ete menee selon sa decomposition attendue, en quatre axes independants puis recoupes:

| Axe | Equivalent de specialisation | Corpus principal | Effet sur la phase 1 |
|---|---|---|---|
| A1 | Ghidra Triage | GHI-001 a GHI-007, DOC-002 a DOC-008, DOC-011 | Fermer les claims application, protocole, transport et EM2 fondes sur le binaire |
| A2 | USB Capture Decoder | CAP-001, NOTE-001, NOTE-002, NOTE-005, NOTE-007, NOTE-008, SCR-002, SCR-004 | Fermer les familles de paquets, la fenetre utile, les scenarios et les gaps de capture |
| A3 | File Format Archaeologist | ORIG-001 a ORIG-003, NOTE-003, NOTE-004, NOTE-006, DOC-004, DOC-005, SCR-003 | Fermer la persistance EM2 et borner les formats offline encore ouverts |
| A4 | Spec Auditor | DOC-001, DOC-009, corpus comparatif archive, REP-001, REP-002 | Trier les claims reutilisables, archiver les croyances et noter les contradictions |

## Hierarchie de preuve retenue

1. Preuve primaire brute
   - pcapng, exports Ghidra JSON, decompilations ciblees, binaries et fichiers originaux.
2. Preuve primaire derivee et scriptable
   - CSV, HTML et markdown produits par scripts ou compares de sauvegarde quand la chaine d'acquisition est explicite.
3. Preuve secondaire de synthese
   - notes et documents techniques du dossier docs qui recoupent des sources primaires identifiables.
4. Preuve implementation
   - rebuild_client et ses tests; utile pour verifier la coherence d'une hypothese, insuffisant seul pour creer la verite documentaire.
5. Archive
   - specs comparatives, croyances historiques, textes de synthese non relies directement a une preuve primaire.

En cas de conflit, le tie-break est strict:

- Ghidra ou capture brute > note script-backee > synthese docs > implementation > archive.

## Statuts utilises dans les registres

- Confirme: le claim tient sur au moins une preuve primaire et aucune contradiction ouverte de meme niveau.
- Correlation partielle: le claim est utilisable, mais il depend encore d'un recoupement ou d'une reserve explicite.
- Hypothese de travail: direction plausible, utile au backlog ou au plan de capture, non encore ferme.
- Archive: claim ou source a conserver pour audit historique, sans autorite pour la redaction finale.

## Normalisation d'un claim

Chaque claim qui entre dans la matrice doit respecter ce parcours:

1. Enonce atomique, limite a une seule couche dominante.
2. Sources primaires et secondaires identifiees par ID.
3. Statut de preuve assigne sans vocabulaire flou.
4. Dossier cible unique dans la librairie.
5. Lot write pressenti.
6. Contradiction associee ou inconnue associee si necessaire.

## Regles de rangement vers la taxonomie cible

- 10_Application_PC: architecture MFC, threads, timers, dispatch, ressources et logique EXE.
- 20_Transport_Legacy: wrappers EmgUsb, USBXpress, drivers legacy et equivalence moderne.
- 30_Protocole_EMU: paquets, checksum, sequence de session, scheduling, RX/TX, erreurs et statuts.
- 40_Formats_Offline: EM2, LG2, IDX, DEF et contraintes de persistance locale.
- 50_Mapping_UI_Runtime_Fichier: correspondances map index, serializers, labels UI, offsets runtime et regions fichier.
- 60_Scenarios_Operationnels: fenetres de capture, imports, exports, datalog, recettes de reproduction.
- 90_Annexes_Preuve: claims archives, suites de verification, journaux de QA, decisions de tie-break.

## Gate de passage vers la phase write

Un lot peut passer en write seulement si:

- ses claims directeurs sont deja presents dans Matrice_Claims.md;
- ses sources dominantes sont deja repertoriees dans Registre_des_Sources.md;
- ses contradictions sont visibles et tranchees ou explicitement laissees ouvertes;
- ses inconnues sont exprimees a part, et non diluees dans une prose finale;
- la redaction peut repartir d'une page blanche sans copier la structure narrative de docs.