# Analyse de l'UI originale — eManagerII.exe

Source double: (A) captures d'ecran fournies par l'utilisateur (deposer les PNG dans ce dossier:
`main_workspace.png`, `toolbar.png`, `parameter_setting_ign.png`, `data_logger.png`), et
(B) ressources extraites des binaires via `scripts/extract_ui_resources.py`
(`e_manage2US.dll` = 40 dialogues, 3 menus, 18 bitmaps, 255 chaines; dumps bruts dans
`dialogs_e_manage2US.txt`, `menus_e_manage2US.txt`, `strings_e_manage2US.txt`).

But: servir de modele de reference pour le frontend reconstruit (fenetre .exe pywebview +
framework leger, portee tuning/monitor d'abord). Ce document decrit l'existant; les choix de
modernisation sont a decider avec l'utilisateur.

## Pile technique de l'original

- Application MFC native Win32, modele **MDI** (fenetres-filles multiples flottantes dans une zone grise).
- Theme commutable (menu Help/View): Office XP, Office 2000, Office 2003, Windows XP.
- Locale OS observee: francais (boutons `OK / Annuler / Appliquer`), libelles applicatifs en anglais.
- Ressources UI dupliquees US/JP (`e_manage2US.dll` / `e_manage2JP.dll`), memes IDs.

## Fenetre principale (capture 1)

- Titre: `GReddy e-manage Ultimate - <fichier>.EM2`.
- **Barre de menus**: File(F) Edit(E) View(V) Unit Logger(O) Communication Help(H).
- **Barre d'outils**: new/open/save/print, cut/copy/paste/undo/redo, puis icones specifiques
  (grille/map, font size, icone "voiture", graphiques), toggles d'affichage.
- **Panneau dock gauche "Map Tree"**: arbre de navigation des maps, regroupe par famille:
  - Airflow -> Airflow Adjustment Map
  - Injector -> I/J Adj. Map1, I/J Adj. Map2, A/F Target Map
  - Ignition -> Ignition Adj. Map1, Ignition Adj. Map2
- **Zone MDI centrale**: chaque map ouverte est une fenetre-fille distincte
  (ex. `Injector Adjustment Map,P`, `Airflow Adjustment Map`, `Ignition Adjustment Map,P`, `,Q`).
- **Barre d'etat bas**: indicateur d'axes (`rpm 50increment`), mode pression (`Absolute`),
  etat lien (`OFFLINE` / online), `NUM`. Status bar MFC classique.

### Fenetre de map (le coeur de l'edition)

- En-tete: liste deroulante d'axe (ex. `Airflow Hot Wire(V)`, `Absolute Pressure(PSI)`) + bouton **Change Scale**.
- Texte d'echelle: `Column:Voltage(V) 0.05 Increment`, `Row:rpm 50increment`, et la nature de la
  valeur editee (`Duty Cycle(%) 0.5 increment`, `Adj.value(%) 0.5 increment`).
- **Grille 16x16**:
  - colonnes = RPM (400..7000, 16 colonnes), en-tetes bleus;
  - lignes = axe de charge (Voltage 2.00..5.00, ou Pressure PSI), en-tetes bleus;
  - cellules numeriques denses, **aucune coloration de type heatmap** (juste des chiffres);
  - une cellule selectionnee surlignee en vert.
- Outils d'edition de grille (depuis les chaines 40119-40121): **interpolation/lissage**
  "egaliser 4 coins", "egaliser ligne", "egaliser colonne" sur la selection.
- Taille de police des maps reglable: petite / moyenne / grande / tres grande (32813-32816).

## Dialogue "Parameter Setting" (capture 3, dialogues 131-134/201-204/209...)

Dialogue modal a **deux rangees d'onglets** (11 onglets serres):
`Vehicle | Throttle | CH Setting | Front Panel | A/F Target | I/J` puis
`IGN | Trace | Map Select | Main Logger | A/T Shift`.

Contenus identifies par dialogue extrait:
- **IGN** (203): Input CH / Output CH (listes), Pull-UP, HONDA Distributor, table CH-1..CH-6 (Map1/Map2),
  groupe "IGN Cut Setting" (Start rpm, IGN cut rpm, Shift Up rpm, cases Adj.), Switch Select,
  Throttle Position %, IGN adjustment, Start->Normal # of V.S. pulse.
- **A/F Target** (133): Input A/F select, f-manage, Input select, A/F 0-5v, rpm, "Ultimate".
- **CH Setting** (132): CH, Level, VTEC, IN2/IN/OUT, CH1/CH2, kHz, ON/OFF.
- **Front Panel / switch** (134): AND/OR, OPTION1/OPTION2, DIP SWITCH 1..4.
- **A/T Shift** (201): seuils rpm, rpm/50ms, ms.
- **I/J** (202): CH, cc/min, msec, primary/secondary.
- **Map Select** (204): 16 slots de selection de map.
- Boutons standard: OK / Annuler / Appliquer.

## Data Logger (capture 4, dialogue 97 + commandes 32788/40026)

- Fenetre dediee titre `e-manage Ultimate Data Logger : <fichier>.lg2`.
- **Grand graphe** "Engine Speed(rpm)" multi-traces superposees (couleurs distinctes), axe Y rpm
  0..9000, axe X temps (ms..s), curseur vertical rouge (lecture a un instant `A=...`).
- Controle `1DIV= <ms>` (echelle de temps), zoom +/-, bouton **start**.
- **Panneau droit "Contents"**: table des canaux (`Ignition Timing`, `A/F Meter(0-5v)`,
  `Engine Speed(rpm)`, `Throttle Position(%)`, `Airflow Adjustment(%)`, `Airflow Input/Output(v)`,
  `Charge Efficiency`, `Pressure PSI`, `Throttle Opening Rate`, `RPM Change Rate`, `REMOTE SWITCH`,
  `I/J Input/Output Duration & Duty cycle`, `I/J Adjustment Map(%)`, `Ignition Adjustment Map`),
  avec valeur instantanee, unite, et pastille de couleur de la trace.
- Barre d'icones bas-droite (open/save/print/export...).

## Inventaire fonctionnel complet (extrait des ressources)

### Menu principal (MENU 128)
- File: New(Ctrl+N), Open(Ctrl+O), Save(Ctrl+S), Save As, Print(Ctrl+P), Print setup, Exit.
- Edit: Undo(Ctrl+Z), Redo(Ctrl+Y), Cut/Copy/Paste, "B".
- View, Unit (sous-menu unites de pression: x100kPa / kg/cm2 / mmHg / PSI, en relatif et absolu), Trace, Map, Status, Window.
- Logger(O) (avec sous-element MAP), Communication(M): Read(Ctrl+R), Write(Ctrl+W), Help(H): About.

### Commandes barre d'outils / actions (chaines 327xx-401xx, traduites du JP)
- Toggle communication temps reel (live link).
- **Read** = "obtenir les donnees de reglage depuis l'unite principale" (Import).
- **Compare** = "comparer avec les reglages de l'unite" (dialogue COMPARE DATA + progress).
- **Write/Export** = "envoyer les reglages vers l'unite principale" (dialogue EXPORT DATA).
- **Confirm Data** = "confirmer les reglages dans l'unite, valides au prochain demarrage" (COMFIRM DATA + progress).
- **Main Unit Update** = mise a jour firmware (MAIN UNIT UPDATE + progress).
- Vues: realtime display, data analysis (logger), MAP trace.
- Maps nommees: Airflow correction, Boost limiter cut, Engine stall prevention, VTEC, Injector enrichment,
  Ignition timing correction, Additional injector.
- Outils grille: interpolation 4 coins / ligne / colonne; edition donnees temp. d'admission; edition temp. d'eau.
- Toggles: Map Tree show/hide, Toolbar show/hide, Indicator show/hide, MAP SELECT show/hide.
- Reglages: Security/Protect setting, Displacement (cylindree), unites de pression, temp C/F.

### Dialogues notables (au-dela des onglets Parameter)
- 100: Version info (e-manage / v-manage / f-manage: F/W + Update File Version) -> confirme les 3 gammes A0/B0/C0.
- 143: SECURITY SETTING.
- 153 / 165 / 167: progress dialogs CONFIRM / COMPARE / MAIN UNIT UPDATE.
- 174: EXPORT DATA.
- 199: "e-manage ONLINE" (OK/CANCEL).
- 204: MAP SELECT (16 slots).
- 209: "Read Dialog" (Read/Exit, start page/end page, information, Map Type).
- 9013: "Arrange Windows" (Cascade, Tile Horizontally/Vertically, Minimize) -> gestion MDI.
- 9018: "Tip of the Day".
- 9019/9020: personnalisation des couleurs (Standard/Custom, Hue/Sat/Lum, RGB) + grande palette nommee.

## Points de friction de l'original (a discuter pour la refonte)

Observations factuelles, candidates a modernisation (decision utilisateur requise):

1. **MDI a fenetres flottantes**: les maps s'ouvrent en fenetres qui se chevauchent et se gerent a la main
   ("Arrange Windows"). Encombrant des qu'on ouvre plusieurs maps.
2. **Grilles sans heatmap**: les cellules sont des chiffres bruts; aucune coloration par valeur. Un editeur
   de tuning moderne colore les cellules (gradient) pour lire une map d'un coup d'oeil.
3. **Onglets Parameter serres sur deux rangees** (11 onglets): navigation peu lisible.
4. **Densite visuelle Win32**: police petite, contrastes faibles, look 2003.
5. **Pas de vue 3D / surface** des maps (standard aujourd'hui en complement de la grille).
6. **Localisation melangee** (boutons FR, libelles EN, ressources JP) -> a unifier.
7. **Logger = mur de traces superposees**: lisible mais dense; pas de selection/zoom moderne fluide.
8. **Edition par increments fixes** (0.05V, 50rpm) figee; un editeur moderne permet axes/pas configurables.

## Dialogue « Parameter Setting » — champs exacts par onglet (captures utilisateur)

Acces: **bouton de barre d'outils** « Parameter Setting » (dialogue modal), PAS dans l'arbre de
navigation des maps. 11 onglets. Boutons OK / Annuler / Appliquer. C'est LA configuration moteur
qui adapte l'EMU au moteur.

- **Vehicle**: Engine Code (ex. Universal), # of Cylinders (4), Engine Size (cc, ex. 1998),
  Airflow Meter Type (Hotwire), Airflow Meter Spec (ex. MZ_HW-1), RPM Signal Type (Crank Angle),
  Crank Angle Type (ex. MZ_1), Off Set Angle, Vehicle Speed Pulse, Vehicle Speed Adj (%),
  Speed Limiter Cut (Activate/Deactivate).
- **Throttle**: NORMAL/REVERSE, NOW/MIN/MAX en V et %, cases Manual, bouton Clear (calibration TPS).
- **CH Setting**: Water Temp (Sensor Type, Relay ON/OFF over C, Anti Engine Stall ON over C),
  Intake Temp (idem), Knock Signal (Used/Not, Sensor Type Non-Resonant, Frequency kHz),
  Airflow Input 2 (Not Used / Aux Output / Airflow Signal), Analog Input (Not Used / Pressure /
  Accelerator, modele ex. K6A DENSO), Analog Output (Not Used / Pressure / Accelerator / Throttle).
- **Front Panel**: OPTION1 (ex. A/F Meter, **OTHER min-max ex. 6.80-13.60** = calibration lambda),
  OPTION2, Serial, Warning (and/or, RPM seuil Above/Below), DIP SWITCH 1-4.
- **A/F Target** (Ultimate): Affected Map, Rpm Start, Water Temp range (C), Throttle Position (%),
  Start Time (s), Feedback Cycle (ms), Feedback Amount (%), Input A/F Select (OPTION1);
  f-manage Output: Sensor Select, A/F Conversion range.
- **I/J**: # of Input, # of Output, table CH-1..CH-B (Type +/-, Map1, Map2, Type, Timing),
  **I/J Size Before/After (ex. 364->550 cc/min)**, I/J Lag Time (msec). <- injecteurs (correction).
- **IGN**: Input CH, Output CH, Pull-UP, HONDA Distributor, table CH-1..CH-6 (Map1/Map2),
  IGN Cut Setting (Start rpm, IGN cut rpm, Shift Up rpm, cases Adj.), Switch Select,
  Throttle Position % above, IGN adjustment, Start->Normal # of V.S. pulse.
- **Trace**: Cursor (1cell/4cell), sec, table couleurs (Color1/Color2/Log Trace A/B x Main/Sub/Line).
  [plutot affichage logiciel que reglage moteur, mais present dans le dialogue d'origine]
- **Map Select**: cases des maps actives/visibles (Airflow Adj/Output, Boost Limiter, Anti Stall,
  Ignition Adj 1/2, Accel/Indiv/Water/Intake IGN, I/J Adj 1/2, Accel/Indiv I/J, A/F Target,
  Vehicle/Water/Intake Adj, Rev Limiter, Idle, Sub I/J, Auxiliary/NVCS/Analog Output, v-manage,
  f-manage) + verrous + bouton Password. <- c'est le Map Select natif (etat hors .EM2).
- **Main Logger**: Cycle (ms, ex. 20), Rec. Time (min), Switch Select (REMOTE), liste des 8 canaux
  logges (Engine Speed, I/J Input Duty, I/J Output Duration, Airflow Input, A/F Meter, Ignition
  Timing, Ignition Adjustment Map, I/J Adjustment Map).
- **A/T Shift**: rpm Condition (above rpm), T.P. Condition (above %), Shift-up Condition (rpm/50ms)
  + Adj value + Time (ms), Shift-down idem.
