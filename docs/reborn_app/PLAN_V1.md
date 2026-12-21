# E-Manage Ultimate Reborn — Plan de conception (v1)

Statut: proposition (2026-06-01). Issu de: analyse UI originale (`notes/ui_reference/`),
contrat backend + modèle de données (extraits du code), et recherche industrie multi-agents
(10 produits + 7 dimensions: HP Tuners, EFILive, COBB, ECUTEK, MoTeC, Link, Haltech, Hondata,
RomRaider, TunerStudio). Décisions déjà prises avec l'utilisateur: voir mémoire
`reborn-app-architecture`.

## 1. Vision et principes

- Outil de tuning desktop **au standard industrie**, à l'allure EMU mais moderne et modulable.
- **Piloté aussi par IA via MCP** (plus de companion intégré). L'intelligence vit dans un client
  Claude externe; l'appli expose un serveur MCP et affiche les approbations.
- **Philosophie piggyback**: chaque map est une **correction** (delta / offset / multiplicateur)
  appliquée à un signal capteur/injecteur, PAS une valeur ECU absolue. **Zéro = neutre** →
  heatmap et diff **divergents centrés sur zéro** par défaut (pas min→max).
- **Sûreté d'abord**: moteur en marche, le boîtier est dans le chemin du signal. Un seul process
  possède l'USB. Discipline étagée `probe → read → write`. Toute écriture est gardée.

## 2. Architecture

```
                         ┌─────────────────────────────────────────────┐
                         │  Cœur Python (emu_client)                    │
                         │  transport USB · protocole A0/A1 · maps EM2  │
                         │  logger 106 ch · write serializer Cmd0=03    │
                         │  service Approbation/Sûreté (repris)         │
                         └───────┬───────────────────────┬─────────────┘
                                 │                        │
              ┌──────────────────┴──────┐      ┌──────────┴───────────────┐
              │ Serveur HTTP local + SSE│      │ Serveur MCP (stdio)      │
              │ (existant, étendu)      │      │ tools + resources        │
              └──────────┬──────────────┘      └──────────┬───────────────┘
                         │                                │
          ┌──────────────┴───────────────┐     ┌──────────┴───────────────┐
          │ Fenêtre pywebview (WebView2)  │     │ Clients Claude externes  │
          │  = l'appli desktop Svelte     │     │ (Desktop / Code)         │
          │  tuning · logger · APPROBATION │◀────┤ demandent des écritures  │
          └───────────────────────────────┘     └──────────────────────────┘
```

- **Coque .exe**: `pywebview` (fenêtre native WebView2, pas de navigateur) + `PyInstaller`.
- **Frontend**: Svelte + Vite + TypeScript (composants modulaires).
- **Backend**: cœur `emu_client`; on **reprend** le sous-système `approval/` + `state/` de
  `companion_app` et on **retire** son runtime `ai/` + chat.
- **MCP**: serveur stdio exposant lectures (logger/maps/réglages) et écritures (tout faire),
  empaquetable avec l'appli. Consommé par des clients Claude externes.
- **Exclusivité USB**: l'appli desktop possède la session USB. Le MCP passe par le même cœur,
  pas un second propriétaire USB.

### 2.1 Mécanique d'approbation (exigence forte de l'utilisateur)

- Un outil MCP d'écriture ne modifie jamais directement: il crée un **change set en attente**,
  **groupé par map** ou **par groupe de réglages**.
- L'appli desktop affiche une **popup de diff façon VSCode**: comparaison **avant → après**,
  boutons **Accepter / Refuser**.
- **Granularité = map / groupe de réglages, JAMAIS cellule par cellule.** Pour une map: aperçu
  heatmap avec cellules changées surlignées + résumé (« N cellules, +x à +y % vers telle zone »),
  détail au survol; UNE décision pour toute la map. Pour un groupe de réglages: liste
  « champ: avant → après »; UNE décision pour le groupe. 3 maps changées = 3 popups.
- L'appel MCP attend la décision (ou renvoie « pending » et le client re-vérifie). **Audit trail**
  conservé (repris de `approval/`).
- À l'exécution: write serializer `Cmd0=03` → **readback-verify** (relecture + diff, échec dur si
  divergence ou NAK/checksum).

## 3. Modèle de données (déjà extrait du code)

- Pages `0x00..0x1E` → maps nommées (Airflow Adj., Injector 1/2, A/F Target, Ignition 1/2,
  Additional Injector, Data Sampling, …). Sous-pages = ROM scale / axe de charge / lignes de
  grille / contrôle.
- Grille 16×16: **axe colonnes = 16× int16 rpm**, **axe lignes = 16× int32 /1000 (V ou PSI selon
  config capteur)**, **données = 256× int16 /10**. Échelles via `em2_scale.def`.
- **Map Select** = capacité native de bascule de maps de l'EMU, stockée côté **registre/app, PAS
  dans le .EM2** → à modéliser et persister hors fichier.
- **Scaling capteur**: Airflow Meter Spec @0x97, Engine Code @0x9D, A/F min/max, tables temp,
  type crank → écran dédié (détermine l'unité de l'axe de charge V vs PSI et les bandes de validité).
- 106 canaux live + 15 constantes documentées. Table diagnostic déjà parsée (`DiagnosticTable`).
- Écriture = projection EM2 inverse (miroir de la lecture) + serializer `Cmd0=03` dérivé.

## 4. Ensemble de fonctionnalités (priorisé d'après la recherche)

### MUST-HAVE (table stakes d'un vrai outil de tuning)
- **Éditeur de table**: modèle de **sélection** (cellule / bloc / ligne / colonne / tout);
  **maths par lot** (Set/Add/Sub/Mul, absolu et **%**, opérateurs inline « 10+ », « 0.5* »);
  **interpolation** (H/V/complète, depuis coins/bords); **lissage** (H/V/pondéré);
  **presse-papier TSV** round-trip Excel + **Paste-Special** (Add / Mult-% / Mult-%-Half / Avg);
  **heatmap** divergente **centrée zéro** (recolor manuel, schémas séparés édité/diff);
  **annuler/refaire** multi-niveaux sur toutes les tables + revert-to-save;
  **clavier d'abord** (flèches, pas d'incrément étagés, type-to-set, jump-to-active-cell);
  **limites par champ** en unités ingénieur (hors-bande surligné).
- **Vue map**: bascule **2D grille / 2D courbe / 3D surface** (un seul modèle de données,
  orbit/zoom/reset; rotation seulement hors du maillage).
- **Axes éditables** (breakpoints) avec ré-interpolation au rebin, en respectant les encodages
  par map (int16 rpm vs int32 V/PSI).
- **Logger**: graphes temporels empilés à **curseur vertical synchronisé** unique, multi-canaux
  par panneau, Y indépendants, couleur par canal; **lecture/scrub** (play/pause, vitesse, pas
  fin/gros) pilotant curseur + jauges + **trace cellule active** sur la map;
  **sélecteur de canaux** cherchable groupé, auto-filtré aux canaux réellement présents;
  **jauges configurables** avec bandes warning/critical + alertes flash/son;
  **export CSV** (canaux + unités + horodatage).
- **Trace cellule active** sur la map en live et en lecture (cellule courante + traînée).
- **Histogramme/heatmap des données loggées** binnées sur les axes exacts de la map (moyenne +
  hit-count par cellule, filtres transitoires/min-count) → moteur de correction mesurée.
- **Compare/diff deux fichiers** (coloration des cellules changées, modes valeur/delta/%, liste
  de sauts vers la cellule, marqueurs d'arbre).
- **Layouts d'espace de travail** nommés/partageables (panneaux + canaux + échelles + jauges) +
  presets; **panneaux ancrables/onglets/détachables** (fini le MDI) + multi-écran.
- **Thème clair/sombre**, chrome moderne haut contraste, densité/cellule ajustable (autosize).

### SHOULD-HAVE
- **Vérification par readback** après écriture; **frontière de commit** explicite (buffer de
  travail vivant vs « écrire dans le boîtier ») avec changements non-commités visibles;
  **réconciliation à la connexion** (diff map du boîtier vs copie de travail → garder/jeter).
- **Verrouillage de cellules** « tuned » (interpolation/lissage/lot les sautent).
- **Overlay lambda / erreur A/F par cellule** projeté sur la map + apply-correction (Paste
  Mult-%-half), pondéré par hit-count, **toujours proposé jamais auto-appliqué**.
- **Compensation du retard capteur** (décalage ms/records de la lecture A/F avant binning).
- **Canaux dérivés/maths** (formules) utilisables en jauge, trace, axe d'histogramme.
- **Overlay multi-logs** avec alignement temporel (A/B avant/après).
- **Notes par réglage** + changelog de révision dans le .EM2 (ou sidecar), portés au partage.
- **Points de restauration** auto / historique léger (toute version devient le côté droit du diff).
- **Zoom-région**, double-clic-fit, pan, stats min/max/avg de région sur le graphe.
- **Profil de correction « sûr »** conservateur applicable instantanément (levier de sûreté
  runtime, analogue à la bascule de map).
- **Éditeur de courbe (1D)** pour les tables/paramètres 1D (vs temp, vs rpm) avec données superposées.

### ADAPTATIONS EMU-SPÉCIFIQUES (révélées par la critique — haute valeur)
- **Configuration moteur complète** (équivalent du « Parameter Setting » d'origine, 11 écrans):
  adapter l'EMU au moteur — cylindrée, **tailles injecteurs (before/after)**, allumage, papillon,
  **capteurs & échelles (A/F OTHER min/max, Airflow spec)**, cible A/F, façade, sélection de map,
  logger, A/T, trace. Zone first-class (pas un sous-menu), **requise tôt** car elle alimente la
  correction. Lecture + édition gardée (même pipeline d'approbation que les maps).
- **Aperçu « signal résultant »** base + correction = ce que l'ECU d'origine verra réellement,
  par cellule/overlay, **flaggé hors-bande** contre la plage capteur configurée. ← sûreté #1.
- **Heatmap/diff centrés zéro par défaut** (corrections), pas min→max.
- **Map Select natif** exposé comme contrôle runtime + édition de chaque jeu de maps (état hors .EM2).
- **Écran scaling capteur** (Airflow Meter Spec, A/F min/max, tables temp, crank) — base ingénieur
  des limites et de l'unité d'axe.
- **Overlay des trims OEM (LTFT/STFT) + knock** projetés sur la grille comme signal de correction
  primaire — **gated sur la présence réelle de ces canaux** dans le flux.
- **Round-trip .EM2 / .lg2** first-class: ouvrir/éditer/sauver sans perte (préserver les octets
  non modélisés: queues, deltas d'init one-shot).
- **Bibliothèque de base maps** (cals de départ near-zero par combo moteur/capteur).
- **Lecture/effacement DTC** + table diagnostic (structures déjà présentes).
- **Capture live → disque** avec état armé/enregistrement clair, triggers, choix des canaux/débit.
- **UI du cycle de vie du lien** (connect/disconnect, discipline étagée visible, garde
  d'exclusivité USB).

### NICE-TO-HAVE (plus tard)
Trace en points configurable + durée de traînée; box d'interpolation pondérée visible; scatter/XY
+ régression; overlay de couverture de données; chords clavier rebindables; auto-raise de la vue
liée; aide contextuelle F1; mode plein écran grandes jauges; marqueurs de timeline live.

## 5. Découpage en lots (roadmap d'implémentation)

| Lot | Contenu | Sortie démontrable |
|---|---|---|
| **L0** | Scaffold: structure projet, Vite+Svelte+TS, coque pywebview, build PyInstaller minimal, wiring au serveur Python existant | fenêtre .exe qui ouvre l'UI vide |
| **L1** | Connexion + cycle de vie du lien + import read-only + arbre de maps + affichage grille 16×16 (read) + thème clair/sombre + panneaux ancrables | voir les maps du boîtier/fichier |
| **L1b** | **Configuration moteur** (= « Parameter Setting » d'origine, 11 écrans): Véhicule/cylindrée, Injection (I/J: **injecteurs before/after**), Allumage, Papillon, **Capteurs & échelles (A/F OTHER min/max)**, Cible A/F, Façade, Sélection de map, Logger principal, A/T, Trace — **dialogue dédié « Parameter Setting » ouvert depuis la barre d'outils (sous-menu, comme l'original), PAS dans l'arbre des maps**; lecture + édition gardée. **Requis tôt**: injecteurs + calibration A/F alimentent la correction (cf. MCP_CONTRACT §2). | adapter l'EMU au moteur, comme l'original |
| **L2** | Éditeur: sélection, maths par lot (%), interpolation, lissage, clipboard TSV/Paste-Special, undo/redo, heatmap centrée zéro, clavier, limites/hors-bande, **vue 3D** | éditer une map comme un pro |
| **L3** | Logger moderne: graphes empilés curseur synchro, playback, jauges+alertes, sélecteur de canaux, capture→disque, export CSV, **trace cellule active** | logger + monitor au standard |
| **L4** | Boucle de correction mesurée: histogramme binné sur axes, overlay erreur A/F + trims OEM, compensation retard, apply-correction proposé | tuning piloté par la data |
| **L5** | **Serveur MCP + popup d'approbation** (map/groupe), audit, élicitation | piloter l'EMU depuis Claude, gardé |
| **L6** | Écriture sûre: serializer Cmd0=03, frontière de commit, readback-verify, réconciliation à la connexion, profil sûr | écrire dans le boîtier en sécurité |
| **L7** | Compare/diff, historique/restauration, notes, round-trip .EM2 propre | itérer en sécurité |
| **L8** | Scaling capteur, Map Select, aperçu signal résultant + hors-bande, DTC, base maps | spécificités EMU complètes |
| **L9** | Packaging .exe final, presets de layout, polish, doc | livrable |

Ordre ajustable. L5 (MCP+approbation) peut remonter si prioritaire, dès que read (L1) et un
chemin d'écriture minimal (début L6) existent.

## 6. Risques et points ouverts

- **Write serializer non encore validé matériellement** (dérivé du code) → garder l'écriture
  derrière approbation + readback + drapeau « expérimental » jusqu'à une capture write/readback.
- **Présence des canaux trims OEM/knock** dans le flux 106 canaux: à vérifier; gater les features
  qui en dépendent.
- **SSE dans WebView2**: valider tôt (probablement OK).
- **Élicitation MCP ↔ popup desktop**: définir le protocole d'attente/résolution (bloquant vs
  polling) en L5.
- **Unité d'axe de charge V vs PSI** pilotée par la config capteur → dépend de L8 pour être
  exacte; en attendant, afficher l'unité brute.

## 7. Stack et conventions

- Frontend: Svelte 5 + Vite + TS. Pas de framework lourd. Composants: `MapGrid`, `MapSurface3D`,
  `MapTree`, `ParamPanel`, `LoggerChart`, `GaugeBoard`, `ChannelPicker`, `ApprovalDialog`,
  `DiffView`, `ConnectionBar`.
- Backend: Python venv existant; nouveaux modules sous un package dédié (`reborn_app/` ou
  intégration dans `companion_app`), réutilisant `emu_client` et `approval/`.
- MCP: serveur Python (SDK MCP) stdio; outils nommés `emu_read_*`, `emu_propose_*`, ressources
  `emu://logger`, `emu://map/<page>`, `emu://settings/<group>`.
- Sûreté: invariant projet maintenu — écriture toujours prévisualisée/gardée; un seul propriétaire USB.
- Langue: UI unifiée (FR par défaut, EN possible); code + docstrings en anglais.

## 8. Contrat MCP & boucle de correction (intégré du handoff)

Le « cerveau tuning » (Claude externe) a fourni ses besoins → spec autoritaire dans
`docs/reborn_app/MCP_CONTRACT.md`. Raffinements à reporter dans les lots:

- **L3** doit fournir un **buffer de capture horodaté** (`capture_start/stop`, `get_window`) en
  plus du flux SSE live — modèle « capture de passe », pas flux continu. Et marquer la **validity**
  des canaux (fantômes: ce véhicule n'a ni TPS, ni pression, ni knock, ni temp).
- **L4** binne la fenêtre (filtrée steady/hors-décél, λ recalé du délai sonde ~0,5–1 s) sur les
  **axes exacts de la map**; correction amortie (gain ~0,5–0,7) via la formule I/J confirmée.
- **L5** outils MCP `list_maps / get_map / get_settings / capture_* / propose_map_edit /
  propose_settings_edit`; la popup d'approbation **affiche la rationale** et **retourne l'état réel
  appliqué** (`accepted / rejected / accepted_with_edits` + valeurs); **écran de revue groupé**
  optionnel (plusieurs maps, « Tout accepter », granularité par map conservée).
- **L6/garde-fous**: clamp hors-plage, **limite de pas par itération**, **snapshot auto avant
  chaque écriture acceptée**, rollback known-good, jamais d'auto-apply, conservateur (pas de knock).
- **EMU-spécifique**: aperçu « signal résultant » base+correction vs plage capteur; heatmap/diff
  **centrés zéro**; Map Select; écran scaling capteur (détermine unité d'axe V/PSI).

Contexte véhicule + échelles confirmées: mémoire `reborn-tuning-vehicle-and-mcp`,
`notes/handoff_lg2_channel_mapping_fix.md`.
