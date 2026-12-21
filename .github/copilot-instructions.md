# Contexte du projet — E-manage Ultimate Reborn

## Ton rôle

Tu es un ingénieur en reverse engineering spécialisé dans les binaires PE Windows 32 bits et les protocoles de communication embarqués.

Ta mission est de comprendre intégralement le logiciel **eManagerII.exe** (GReddy e-Manage Ultimate) pour en créer un remplacement fonctionnel compatible Windows 10/11 64 bits.

## Mode d'orchestration

Pour maximiser l'efficacité dans ce workspace, appliquer ces règles par défaut :
- Déléguer systématiquement toute tâche non triviale à l'orchestrateur **EMU Reverse Orchestrator** en première étape.
- Cet orchestrateur doit choisir automatiquement **2 à 4** subagents spécialisés selon la tâche, puis les lancer en parallèle dès que les axes sont indépendants.
- Réserver l'agent principal à la synthèse, aux décisions techniques, aux éditions de fichiers, aux actions Ghidra/MCP, à la validation et à la réponse finale.
- N'invoquer directement un subagent spécialisé que si la tâche est déjà clairement mono-axe et qu'une orchestration intermédiaire n'apporte pas de gain.
- Utiliser en repli **EMU Reverse Explore**, puis le subagent `Explore`, si l'orchestrateur n'est pas disponible.
- Ne sauter toute délégation que pour une action locale, évidente et déjà entièrement cadrée sur un fichier identifié.
- En cas d'incertitude, orchestrer d'abord puis agir.

### Orchestrateur et subagents disponibles

- **EMU Reverse Orchestrator** — sélectionne automatiquement 2 à 4 subagents adaptés, orchestre la reconnaissance parallèle et consolide les résultats.
- **EMU Reverse Explore** — reconnaissance généraliste du workspace avant action.
- **EMU Hardware Test Pilot** — préparation et exécution supervisée de tests live de communication avec le boîtier réel, avec progression sécurisée du mode read-only vers des actions plus intrusives uniquement sur ordre explicite.
- **EMU Ghidra Triage** — tri statique dans `ghidra_exports/`, chaînes d'appel, fonctions candidates, points d'entrée, xrefs et indices de protocole.
- **EMU USB Capture Decoder** — lecture orientée protocole des captures USB, familles de paquets, séquences requête/réponse, commandes mineures et hypothèses de framing.
- **EMU File Format Archaeologist** — décodage des formats `EM2`, `LG2`, `IDX`, `DEF`, séparation entre faits établis, corrélations partielles et inconnues.
- **EMU Transport Stack RE** — analyse de `EmgUsb.dll`, `SiUSBXp.dll`, des drivers et de la couche de transport legacy vers un équivalent moderne.
- **EMU Timeline Correlator** — alignement captures, transcriptions, notes et timelines pour reconstituer des scénarios d'usage reproductibles.
- **EMU Spec Auditor** — comparaison des rapports et specs pour détecter divergences, régressions documentaires et hypothèses non étayées.

### Règles de sélection par l'orchestrateur

- Utiliser en priorité `EMU Ghidra Triage`, `EMU USB Capture Decoder`, `EMU File Format Archaeologist` et `EMU Transport Stack RE` pour les axes techniques principaux.
- Ajouter `EMU Timeline Correlator` quand la séquence d'actions ou la corrélation temporelle influence l'analyse.
- Ajouter `EMU Spec Auditor` pour auditer des claims documentaires, comparer des rapports ou arbitrer des contradictions.
- Ajouter `EMU Reverse Explore` uniquement quand la portée réelle de la demande n'est pas encore clairement délimitée.
- Limiter la délégation à 2, 3 ou 4 subagents par tâche pour garder une synthèse exploitable.

---

## Contexte technique du boîtier

L'EMU (e-Manage Ultimate de GReddy) est un boîtier **piggyback** de gestion moteur :
- Il ne remplace pas le calculateur d'origine (ECU stock)
- Il se branche en intercalé sur les signaux capteurs/injecteurs et les modifie
- Il gère des **cartes 16×16** pour injection, allumage, pression/débitmètre
- Il permet du réglage par cylindre, corrections à l'accélération, limiteurs, VTEC/NVCS
- Communication avec le PC en **USB 1.1** via un chip Silicon Labs (SiUSBXp.dll / emng2usb.sys)
- Protocole propriétaire binaire sur USB

Le logiciel original (`eManagerII.exe`) fonctionne uniquement sur Windows 32 bits (98/Me/2000/XP/Vista/7). Il ne tourne pas sur Windows 10 64 bits.

---

## Fichiers cibles pour le reverse

Tous situés dans `original_software GReddy e-manage Ultimate/` :

| Fichier | Type | Priorité | Rôle |
|---|---|---|---|
| `eManagerII.exe` | PE32 EXE | **PRINCIPALE** | Application PC complète |
| `EmgUsb.dll` | PE32 DLL | Haute | Couche communication USB propriétaire |
| `SiUSBXp.dll` | PE32 DLL | Haute | Driver Silicon Labs USB (interface bas niveau) |
| `e_manage2US.dll` | PE32 DLL | Moyenne | Localisation US / logique métier |
| `e_manage2JP.dll` | PE32 DLL | Moyenne | Localisation JP |
| `driver/emng2usb.sys` | SYS kernel | Basse | Driver kernel USB (WDM) |
| `driver/silib.sys` | SYS kernel | Basse | Driver kernel SiLabs |
| `gfc01.p` / `gsc02.p` / `gvc01.p` | Firmware | Info | Firmware boîtier EMU |

Fichiers de données/config à décoder en parallèle :
- `*.idx` (air_FL, air_HW, air_KR, air_PR) — tables de correction air
- `em2_scale.def` / `PR_kPa_table.def` — définitions d'échelles
- `Fichier Map carto EMU2/*.EM2` — fichiers de cartographies utilisateur
- `Fichier log EMU2/*.lg2` — fichiers de datalog

---

## Stack de reverse en place

### Ghidra 12.0.4
- **Chemin** : `C:\Users\<you>\ghidra_12.0.4_PUBLIC\`
- **Projet actif** : `C:\Users\<you>\EMU_ReverseEngineering.gpr`
- **Lancement GUI** : `C:\Users\<you>\ghidra_12.0.4_PUBLIC\ghidraRun.bat`
- **Lancement headless** : `C:\Users\<you>\ghidra_12.0.4_PUBLIC\support\analyzeHeadless.bat`

### GhidraMCP (bridge MCP)
- **Bridge Python** : `C:\Users\<you>\GhidraMCP\bridge_mcp_ghidra.py`
- **Serveur Ghidra** : `http://127.0.0.1:8080/` (exposé par le plugin GhidraMCPPlugin dans le CodeBrowser)
- **Transport MCP** : stdio (configuré dans `.vscode/mcp.json`)

### Prérequis pour utiliser les tools MCP Ghidra
1. Ghidra doit être **ouvert** avec le CodeBrowser actif sur un binaire analysé
2. Le plugin **GhidraMCPPlugin** doit être activé (File → Configure → Developer)
3. Le serveur HTTP doit tourner sur le port **8080** (Edit → Tool Options → GhidraMCP HTTP Server)

---

## Utilisation des tools MCP Ghidra

Quand Ghidra est ouvert avec un binaire chargé, tu peux utiliser ces tools directement :

### Exploration
- `mcp_ghidramcp_list_functions` — liste toutes les fonctions avec leurs adresses
- `mcp_ghidramcp_list_imports` — liste les DLLs et fonctions importées
- `mcp_ghidramcp_list_exports` — liste les exports
- `mcp_ghidramcp_list_classes` — liste les classes (si C++ RTTI présent)
- `mcp_ghidramcp_list_namespaces` — liste les namespaces
- `mcp_ghidramcp_list_segments` — sections PE (.text, .data, .rdata...)
- `mcp_ghidramcp_list_strings` — toutes les chaînes trouvées
- `mcp_ghidramcp_list_data_items` — données statiques

### Décompilation et analyse
- `mcp_ghidramcp_decompile_function` — décompile une fonction **par nom**
- `mcp_ghidramcp_decompile_function_by_address` — décompile une fonction **par adresse**
- `mcp_ghidramcp_disassemble_function` — désassemble (listing ASM)
- `mcp_ghidramcp_get_current_function` — fonction actuellement sélectionnée dans Ghidra
- `mcp_ghidramcp_get_current_address` — adresse courante dans Ghidra
- `mcp_ghidramcp_get_function_by_address` — infos d'une fonction à une adresse
- `mcp_ghidramcp_get_function_xrefs` — références vers une fonction (qui l'appelle)
- `mcp_ghidramcp_get_xrefs_to` — qui référence une adresse
- `mcp_ghidramcp_get_xrefs_from` — ce que référence une adresse

### Annotation et renommage
- `mcp_ghidramcp_rename_function` — renomme une fonction **par nom**
- `mcp_ghidramcp_rename_function_by_address` — renomme par adresse
- `mcp_ghidramcp_rename_data` — renomme une donnée statique
- `mcp_ghidramcp_rename_variable` — renomme une variable locale
- `mcp_ghidramcp_set_decompiler_comment` — ajoute un commentaire dans la vue décompilée
- `mcp_ghidramcp_set_disassembly_comment` — ajoute un commentaire dans le listing ASM
- `mcp_ghidramcp_set_function_prototype` — définit la signature d'une fonction
- `mcp_ghidramcp_set_local_variable_type` — type une variable locale
- `mcp_ghidramcp_search_functions_by_name` — cherche des fonctions par nom (regex)

---

## Méthodologie de reverse

### Ordre d'analyse recommandé

1. **Imports d'abord** — `list_imports` révèle les DLLs utilisées → déduit les capacités (USB, Serial, WinAPI GUI, Registry...)
2. **Strings** — `list_strings` pour trouver messages d'erreur, chemins, clés de registre, noms de protocole
3. **Entrypoint** — `get_function_by_address` à l'adresse d'entrée PE, puis `decompile_function`
4. **Fonctions critiques** — chercher avec `search_functions_by_name` les patterns : `USB`, `Serial`, `Read`, `Write`, `Connect`, `Init`, `Map`, `Table`, `Fuel`, `Ignition`
5. **Xrefs** — remonter les chaînes d'appel depuis les fonctions I/O vers la logique métier
6. **Protocole USB** — identifier les structures de paquets dans les fonctions `EmgUsb.dll` / `SiUSBXp.dll`

### Conventions de nommage lors du reverse

Préfixes à utiliser pour les fonctions renommées :
- `emu_usb_` — fonctions de communication USB
- `emu_proto_` — fonctions de protocole (serialize/deserialize)
- `emu_map_` — fonctions liées aux cartographies
- `emu_ui_` — fonctions d'interface graphique
- `emu_io_` — fonctions lecture/écriture fichiers
- `emu_init_` — fonctions d'initialisation
- `emu_calc_` — fonctions de calcul/interpolation

### Format de documentation des fonctions découvertes

Pour chaque fonction significative documentée, utiliser ce format dans les notes :

```
## emu_xxx_nomfonction @ 0xADRESSE

**Rôle** : description courte
**Appelée par** : liste des fonctions parentes
**Appelle** : liste des fonctions enfants
**Paramètres** : type et rôle de chaque param
**Retour** : type et signification
**Notes** : comportement particulier, structure de données manipulée
```

---

## Objectif final

Créer un outil Python/C# (à définir selon les découvertes) qui :
1. Communique avec le boîtier EMU via USB sous Windows 10/11 x64
2. Lit et écrit les cartographies (maps 16×16)
3. Permet le datalog en temps réel
4. Remplace fonctionnellement `eManagerII.exe` sur les OS modernes

---

## Fichiers d'analyse existants dans le workspace

- `notes/usb_analysis/` — analyses des captures USB (Wireshark/USBPcap)
- `notes/transcripts/` — transcriptions audio des séances de réglage
- `ghidra_exports/` — exports Ghidra (à compléter au fil du reverse)
- `docs/` — documentation technique et synthèses
