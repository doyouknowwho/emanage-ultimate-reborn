# Registre des sources

## Regle d'usage

- Ce registre decrit les sources utilisees pour la comprehension et leur statut de preuve.
- Une source Archive peut servir a l'audit, jamais a imposer seule une verite documentaire.
- Les IDs ci-dessous sont references par Matrice_Claims.md, Registre_des_Contradictions.md et Backlog_Inconnues.md.

## Gouvernance et taxonomie

| ID | Statut | Nature | Support | Couche dominante | Usage dans cette phase |
|---|---|---|---|---|---|
| GOV-001 | Confirme | instruction | .github/instructions/emu-re-library-authoring.instructions.md | gouvernance | Contraint la redaction evidence-first et interdit le recyclage de prose depuis docs |
| GOV-002 | Confirme | workflow agent | .github/agents/emu-reverse-orchestrator.agent.md | gouvernance | Sert de modele pour la decomposition manuelle de la lecture |
| GOV-003 | Confirme | taxonomie cible | EMU REVERSE ENGINEERING - librairie/README.md | gouvernance | Definite les dossiers cibles et la separation read versus write |

## Docs de synthese et d'audit

| ID | Statut | Nature | Support | Couche dominante | Usage dans cette phase |
|---|---|---|---|---|---|
| DOC-001 | Correlation partielle | audit transversal | docs/AUDIT_RAPPORT.md | transverse | Tri initial des claims, corrections deja appliquees, orphelins, gaps encore ouverts |
| DOC-002 | Correlation partielle | synthese binaire EXE | docs/RE_Analysis_eManagerII.md | application PC | Resume application, protocole, imports et architecture de communication |
| DOC-003 | Correlation partielle | note protocole A0 | docs/EMU_A0_Functional_Automaton.md | protocole | Cadre minimal de l'automate A0 et du polling utile au remplacant |
| DOC-004 | Correlation partielle | note format lecture | docs/EMU_A1xx04_EM2_Correlation.md | formats offline | Ferme la projection read-side A1 xx 04 vers EM2 |
| DOC-005 | Correlation partielle | note persistance locale | docs/EMU_EM2_Write_Safe_Model.md | formats offline | Ferme le layout EM2 et les premiers anchors write-safe |
| DOC-006 | Correlation partielle | mapping UI runtime | docs/EMU_Map_Index_Subpage_Mapping.md | mapping | Lie map index, subpages, serializers et signatures de longueur |
| DOC-007 | Correlation partielle | note transport EmgUsb | docs/EMU_EmgUsb_DLL_RE.md | transport legacy | Ferme le role reel du shim EMGUSB |
| DOC-008 | Correlation partielle | note transport SiUSBXp | docs/EMU_SiUSBXp_DLL_RE.md | transport legacy | Ferme les codes retour et les timeouts TLS USBXpress |
| DOC-009 | Correlation partielle | synthese implementation-facing | docs/EMU_Canonical_RE_Library.md | transverse | Sert de liste de fermetures actuelles et de priorites implementation |
| DOC-010 | Archive | corpus comparatif | docs/EMU_Dossier_Technique_Consolide.md; docs/EMU_Spec_Retroconception_ChatGPT.md; docs/EMU_Spec_Retroconception_Claude.md; docs/EMU_Synthese_Comparaison_Spec.md | transverse | Corpus historique utile pour auditer des croyances, mais non autoritaire sur le packet model et le checksum |
| DOC-011 | Correlation partielle | note couche kernel legacy | docs/EMU_Kernel_Driver_Layer.md | transport legacy | Borne emng2usb.sys / SiLib.sys, les IOCTL visibles cote user-mode et le seuil de reouverture du sujet kernel |

## Preuves binaires et exports Ghidra

| ID | Statut | Nature | Support | Couche dominante | Usage dans cette phase |
|---|---|---|---|---|---|
| GHI-001 | Confirme | imports EXE | ghidra_exports/imports.json | application PC | Verifie DLLs chargees et les 6 imports EMGUSB utilises par eManagerII.exe |
| GHI-002 | Confirme | fonctions et graphe d'appel EXE | ghidra_exports/functions.json; ghidra_exports/call_graph.json | application PC | Ferme l'architecture timer open TX RX et les routes de communication |
| GHI-003 | Confirme | chaines EXE | ghidra_exports/strings.json | protocole | Verrouille les labels Tx/Rx, le bootloader archive et les branches RX nommees |
| GHI-004 | Confirme | decompilation coeur protocole EXE | ghidra_exports/decompiled/FUN_0042c7f0__0042c7f0.c; ghidra_exports/decompiled/FUN_0042c1d0__0042c1d0.c; ghidra_exports/decompiled/FUN_0042d270__0042d270.c | protocole | Preuve primaire du framing, checksum, polling et scheduling des lectures |
| GHI-005 | Confirme | decompilation load save EM2 | ghidra_exports/decompiled/FUN_0043a0d0__0043a0d0.c; ghidra_exports/decompiled/FUN_0043a3a0__0043a3a0.c | formats offline | Preuve primaire du layout EM2 et des tranches runtime persistees |
| GHI-006 | Confirme | exports et decompilation EmgUsb | ghidra_exports_emgusb/exports.json; ghidra_exports_emgusb/decompiled/EMGUSB_Open__10001010.c | transport legacy | Preuve primaire du shim EmgUsb et de sa logique d'ouverture |
| GHI-007 | Confirme | exports et decompilation SiUSBXp | ghidra_exports_siusbxp/exports.json; ghidra_exports_siusbxp/decompiled/SI_Open__10001390.c; ghidra_exports_siusbxp/decompiled/SI_SetTimeouts__10001840.c | transport legacy | Preuve primaire des codes retour, de l'ouverture USBXpress et du stockage TLS |
| GHI-008 | Confirme | decompilation write/export EXE | ghidra_exports/decompiled/FUN_0042f410__0042f410.c; ghidra_exports/decompiled/FUN_004318d0__004318d0.c; ghidra_exports/decompiled/FUN_00432090__00432090.c; ghidra_exports/decompiled/FUN_0042dda0__0042dda0.c; ghidra_exports/decompiled/FUN_0042f020__0042f020.c; ghidra_exports/decompiled/FUN_00430490__00430490.c; ghidra_exports/decompiled/FUN_004316f0__004316f0.c; ghidra_exports/decompiled/FUN_0042be20__0042be20.c; ghidra_exports/decompiled/FUN_0042e8f0__0042e8f0.c; ghidra_exports/decompiled/FUN_0042ca90__0042ca90.c; ghidra_exports/decompiled/FUN_0042c4f0__0042c4f0.c; ghidra_exports/decompiled/FUN_0042c660__0042c660.c | protocole | Preuve primaire du builder write Cmd0 03, du dispatch A0/B0/C0 par plage de page, de l'endianness partagee read/write et de la machine a etats d'export |

## Captures, derives et transcripts

| ID | Statut | Nature | Support | Couche dominante | Usage dans cette phase |
|---|---|---|---|---|---|
| CAP-001 | Confirme | captures USB | captures_usb/Capture_USB_09032026_emu_only.pcapng; captures_usb/Capture_USB_09032026.pcapng | scenarios | Source de terrain pour les familles A0 observees, la fenetre utile et l'absence actuelle de B0 C0 |
| NOTE-001 | Confirme | derives bruts de capture | notes/archive/usb_analysis_raw/emu_usb_exchanges.csv; notes/archive/usb_analysis_raw/emu_usb_packets.csv; notes/archive/usb_analysis_raw/emu_usb_unique_pairs.csv; notes/archive/usb_analysis_raw/emu_usb_timeline.csv; notes/archive/usb_analysis_raw/emu_usb_report.md | scenarios | Base exploitable pour verifier les paquets, le timeline et les projections read-side |
| NOTE-002 | Correlation partielle | synthese humaine capture | notes/livrables/usb_capture_human.md | scenarios | Resume lisible de la fenetre utile, des comptes et des familles majeures |
| NOTE-003 | Confirme | verification A1 vers EM2 | notes/livrables/a1xx04_em2_verification.md; notes/livrables/a1xx04_em2_verification.csv | formats offline | Ferme la majorite des pages A0 cote lecture et isole le reliquat 1E 03..05 |
| NOTE-004 | Confirme | correlation timeline 1E | notes/livrables/1e03_05_timeline_correlation.md; notes/livrables/1e03_05_timeline_correlation.csv | formats offline | Distingue sample reasserted, direct prior write, later corroboration et runtime drift |
| NOTE-005 | Hypothese de travail | recette de capture | notes/livrables/B0_C0_capture_recipe.md | scenarios | Definit la prochaine acquisition necessaire pour fermer B0 C0 cote terrain |
| NOTE-006 | Confirme | save-diffs EM2 | notes/livrables/upper_tp_sampling_1_diff.md; notes/livrables/upper_tp_sampling_2_diff.md; notes/livrables/main_logger_cycle_20_to_50_diff.md; notes/livrables/main_logger_cycle_50_to_100_diff.md; notes/livrables/baseline_save_vs_sample.md; notes/livrables/anti_engine_stall_param_only_diff.md | formats offline | Verifie le write-safe local, les initialisations one-shot et les anchors field-level |
| NOTE-007 | Correlation partielle | transcript aligne | notes/transcripts/Capture_USB_09032026.phrases.absolute.md; notes/transcripts/Capture_USB_09032026.phrases.md | scenarios | Relie les actions verbales a la chronologie USB sans servir seul de tie-break |
| NOTE-008 | Correlation partielle | timeline operateur et correlats derives | notes/livrables/notes_timeline_human.md; notes/livrables/notes_timeline_ai.csv; notes/livrables/notes_usb_correlation.csv; notes/livrables/usb_capture_ai.csv | scenarios | Recale les actions video, les ancres absolues et les bursts USB sans servir seul de tie-break protocolaire |
| NOTE-009 | Confirme | validation materielle | notes/hardware_tests/2026-03-11_test_001_probe_transport_read_only.md ... notes/hardware_tests/2026-03-11_test_024_live_monitor_web_import_maps_params.md | scenarios | Fonde la progression materielle moderne du probe USB read-only au monitor web et a l'import navigateur read-only |

## Scripts et outillage

| ID | Statut | Nature | Support | Couche dominante | Usage dans cette phase |
|---|---|---|---|---|---|
| SCR-001 | Confirme | export Ghidra | scripts/GhidraExportAll.java; scripts/GhidraExportAll.py | gouvernance technique | Explique la production des exports JSON et des decompilations headless |
| SCR-002 | Confirme | decode capture et timeline | scripts/analyze_emu_usb.py; scripts/build_emu_timeline.py | scenarios | Ferme la chaine de derivation pcapng vers CSV et timeline utile |
| SCR-003 | Confirme | verification format et correlation 1E | scripts/verify_a1xx04_em2.py; scripts/correlate_1e03_05_timeline.py | formats offline | Rend reproductibles les claims sur la projection EM2 et le cluster 1E |
| SCR-004 | Confirme | diff save et transcript timeline | scripts/diff_em2_segments.py; scripts/build_transcript_phrase_timeline.py; scripts/transcribe_whisper_gpu.py | formats offline | Supporte les comparaisons de saves et la construction des timelines verbales |

## Corpus original et evidence de repo

| ID | Statut | Nature | Support | Couche dominante | Usage dans cette phase |
|---|---|---|---|---|---|
| ORIG-001 | Confirme | echantillons EM2 et logs | original_software GReddy e-manage Ultimate/Fichier Map carto EMU2/*.EM2; original_software GReddy e-manage Ultimate/Fichier log EMU2/*.lg2 | formats offline | Fournit les fichiers de reference utilises par les verifications et futurs parseurs |
| ORIG-002 | Correlation partielle | tables locales et textes UI | original_software GReddy e-manage Ultimate/*.idx; original_software GReddy e-manage Ultimate/*.def; original_software GReddy e-manage Ultimate/e-manage2US.txt; original_software GReddy e-manage Ultimate/e-manage2JP.txt | mapping | Sert de support aux noms UI et a la fermeture future des formats IDX DEF |
| ORIG-003 | Correlation partielle | drivers et firmwares | original_software GReddy e-manage Ultimate/driver/*; original_software GReddy e-manage Ultimate/*.p | transport legacy | Borne le perimetre legacy, le binding driver et les travaux hors chemin A0 critique |
| REP-001 | Correlation partielle | synthese implementation | rebuild_client/README.md | transverse | Montre quelles couches sont deja encodees dans le client moderne et lesquelles restent ouvertes |
| REP-002 | Correlation partielle | implementation et tests | rebuild_client/src/emu_client/**/*.py; rebuild_client/src/emu_client/static/live_monitor.html; rebuild_client/run_*.py; rebuild_client/tests/**/*.py | transverse | Sert de contre-verification implementation du monitor live, de l'import read-only et des tests; jamais de preuve primaire unique |