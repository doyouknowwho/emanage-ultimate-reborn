# INDEX - Phase 1 lecture organisation

- Phase demandee: read
- Scope: all
- Destination: EMU REVERSE ENGINEERING - librairie
- Date de cadrage: 2026-03-11
- Derniere phase executee: write
- Dernier batch redige: W07
- Etat: bundle de gouvernance present; W01 a W06 sont maintenant rediges pour 10_Application_PC, 20_Transport_Legacy, 30_Protocole_EMU, 40_Formats_Offline, 50_Mapping_UI_Runtime_Fichier, 60_Scenarios_Operationnels et 90_Annexes_Preuve, avec consolidation ciblee de `LG2` v3 integree a la couche `40`

## Brief d'orchestration de depart

Objectif: cadrer une reconstruction documentaire evidence-backed sur l'ensemble du workspace avant toute redaction finale.

Axes de lecture retenus, alignes sur le contrat de l'orchestrateur:

- Axe 1: application PC et coeur protocolaire A0 depuis ghidra_exports, RE_Analysis, AUDIT_RAPPORT et EMU_A0_Functional_Automaton.
- Axe 2: transport legacy depuis ghidra_exports_emgusb, ghidra_exports_siusbxp, EMU_EmgUsb_DLL_RE, EMU_SiUSBXp_DLL_RE et EMU_Kernel_Driver_Layer.
- Axe 3: captures USB, timeline et transcripts depuis captures_usb, notes/archive, notes/livrables et notes/transcripts.
- Axe 4: formats offline et write-safe depuis EMU_A1xx04_EM2_Correlation, EMU_EM2_Write_Safe_Model, les save-diffs, original_software et rebuild_client.

Limite d'execution: aucun outil subagent EMU Reverse Orchestrator n'etait directement invocable dans cette session. La decomposition ci-dessus a donc ete appliquee manuellement, en respectant ses axes et son ordre de priorite.

## Couverture de perimetre constatee

- Les dossiers docs, ghidra_exports, ghidra_exports_emgusb, ghidra_exports_siusbxp, captures_usb, notes, original_software GReddy e-manage Ultimate, rebuild_client, scripts et .github ont alimente ce bundle de phase 1.
- Les dossiers captures_api et captures_procmon ont ete inspectes au 2026-03-11 mais sont vides; ils ne contribuent donc a aucun claim ni a aucune contradiction dans ce lot.

## Artefacts de phase 1 presents

- INDEX.md: point d'entree du bundle et readiness par dossier cible.
- Methode_Documentaire.md: methode de lecture, hierarchie des preuves et regles de passage vers la phase write.
- Registre_des_Sources.md: corpus normalise par famille de preuve, statut et usage.
- Matrice_Claims.md: claims atomiques routes vers la taxonomie cible.
- Registre_des_Contradictions.md: croyances remplacees, claims archives et tie-breaks retenus.
- Backlog_Inconnues.md: inconnues restantes, priorites et acquisitions recommandees.
- Plan_de_Lots.md: ordre de redaction recommande pour la phase write.

## Sorties write finalisees

- 10_Application_PC/INDEX.md
- 10_Application_PC/Frontiere_EXE_Et_Objet_De_Communication.md
- 10_Application_PC/Boucle_Periodique_TX_RX_Et_Parseur.md
- 10_Application_PC/Remontee_UI_Et_Etats_Runtime.md
- 20_Transport_Legacy/INDEX.md
- 20_Transport_Legacy/EmgUsb_Shim_USBXpress.md
- 20_Transport_Legacy/SiUSBXp_Timeouts_Et_Codes.md
- 20_Transport_Legacy/Package_Driver_Legacy_Et_Bypass_Moderne.md
- 30_Protocole_EMU/INDEX.md
- 30_Protocole_EMU/Format_De_Trame_Et_Checksum.md
- 30_Protocole_EMU/Session_A0_Minimale.md
- 30_Protocole_EMU/Polling_Et_Scheduling_Des_Lectures.md
- 30_Protocole_EMU/RX_Dispatch_Minimal_Et_Bornes_W01.md
- 00_Gouvernance/QA_W01.md
- 40_Formats_Offline/INDEX.md
- 40_Formats_Offline/Modele_Binaire_EM2.md
- 40_Formats_Offline/Projection_A1xx04_Vers_Image_EM2.md
- 40_Formats_Offline/Regles_Write_Safe_Locales.md
- 40_Formats_Offline/LG2_Format_V3.md
- 40_Formats_Offline/LG2_IDX_DEF_Etat_De_Preuve.md
- 00_Gouvernance/QA_W02.md
- 00_Gouvernance/QA_W03.md
- 50_Mapping_UI_Runtime_Fichier/INDEX.md
- 50_Mapping_UI_Runtime_Fichier/Resolveurs_De_Libelles_Et_Enumeration.md
- 50_Mapping_UI_Runtime_Fichier/Couplage_A0_UI_Runtime_EM2.md
- 50_Mapping_UI_Runtime_Fichier/Routage_B0_C0_Et_Actions_Hors_Map.md
- 00_Gouvernance/QA_W04.md
- 60_Scenarios_Operationnels/INDEX.md
- 60_Scenarios_Operationnels/Session_Observee_Connexion_Import_Export.md
- 60_Scenarios_Operationnels/Edits_Locaux_Et_Validation_Par_Export_Import.md
- 60_Scenarios_Operationnels/Capture_Ciblee_B0_C0.md
- 00_Gouvernance/QA_W05.md
- 90_Annexes_Preuve/INDEX.md
- 90_Annexes_Preuve/Contradictions_Et_Arbitrages_De_Preuve.md
- 90_Annexes_Preuve/Inconnues_Actives_Et_Suites_De_Verification.md
- 90_Annexes_Preuve/Claims_Archives_Et_Autorite_Documentaire.md
- 90_Annexes_Preuve/Etat_D_Implementation_Du_Client_Moderne.md
- 90_Annexes_Preuve/Synthese_QA_Et_Seuils_De_Reouverture.md
- 00_Gouvernance/QA_W06.md

## Retouche W07 finalisee

- 20_Transport_Legacy/Package_Driver_Legacy_Et_Bypass_Moderne.md
- 30_Protocole_EMU/Polling_Et_Scheduling_Des_Lectures.md
- 60_Scenarios_Operationnels/Validation_Materielle_Moderne_Probe_Live_Import_Web.md
- 90_Annexes_Preuve/Etat_D_Implementation_Du_Client_Moderne.md
- 20_Transport_Legacy/INDEX.md
- 30_Protocole_EMU/INDEX.md
- 60_Scenarios_Operationnels/INDEX.md
- 90_Annexes_Preuve/INDEX.md
- 00_Gouvernance/Registre_des_Sources.md
- 00_Gouvernance/Matrice_Claims.md
- 00_Gouvernance/Backlog_Inconnues.md
- 00_Gouvernance/QA_W07.md
## Readiness par dossier cible

| Dossier cible | Scope documentaire | Niveau de preuve disponible | Statut de readiness |
|---|---|---|---|
| 00_Gouvernance | methode, index, sources, contradictions, inconnues, lots | Confirme | Pret |
| 10_Application_PC | eManagerII.exe, architecture MFC, threads, dispatch, points d'entree UI | Correlation partielle forte | W03 redige |
| 20_Transport_Legacy | EmgUsb.dll, SiUSBXp.dll, drivers legacy, perimetre de bypass moderne | Confirme | W01 redige |
| 30_Protocole_EMU | framing, checksum, automate A0, scheduling des lectures, RX dispatch | Confirme sur A0, Correlation partielle hors A0 | W01 redige |
| 40_Formats_Offline | EM2, LG2, IDX, DEF, write-safe local | Confirme sur EM2 coeur et `LG2` v3, Correlation partielle sur `IDX/DEF` et reliquats offline | W02 redige puis consolide |
| 50_Mapping_UI_Runtime_Fichier | map index, subpages, serializers, projection UI runtime fichier | Correlation partielle | W04 redige; reserves explicites maintenues |
| 60_Scenarios_Operationnels | connexion, import, export, polling, log, captures cibles | Correlation partielle forte | W05 redige |
| 90_Annexes_Preuve | annexes de preuve, claims archives, QA, suites de verification | Confirme | W06 redige |

## Regles de sortie vers la phase write

- Un lot write n'est ouvert que si ses claims de base existent deja dans Matrice_Claims.md avec au moins une preuve primaire.
- Les contradictions qui touchent le lot doivent etre deja consignees dans Registre_des_Contradictions.md.
- Les inconnues restantes doivent etre visibles dans Backlog_Inconnues.md plutot que masquees dans la prose.
- Le front W06 a range QA, contradictions, preuves secondaires et suites de verification sans rouvrir les couches techniques deja redigees.
- La taxonomie cible est maintenant redigee pour le scope courant. La suite recommandee sort de la phase write generale et revient a des acquisitions `read` ciblees sur `INC-004`, `INC-002`, `INC-001` et `INC-009`, puis a des retouches selectives des couches impactees.