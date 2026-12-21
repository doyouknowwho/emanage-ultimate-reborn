# EMU REVERSE ENGINEERING - librairie

Cette arborescence est la cible documentaire reconstruite du workspace. Elle doit etre ecrite a neuf a partir des preuves du projet et ne doit pas etre une copie ou un simple remaniement du dossier `docs/`.

## Workflow obligatoire

1. `lecture/organisation`
   - lire et classer les sources
   - construire la taxonomie cible, la matrice des claims, le registre des contradictions et le backlog des inconnues
   - ne produire aucune prose finale de bibliotheque
2. `ecriture/rangement`
   - rediger les documents finaux a partir des artefacts de phase 1
   - ranger les chapitres par couche logicielle et fonctionnement interne
   - mettre a jour l'index global et la QA de lot

## Taxonomie cible

- `00_Gouvernance` : methode, index, sources, contradictions, backlog, lots de redaction
- `10_Application_PC` : `eManagerII.exe`, UI/runtime, MFC, logique applicative, dispatch
- `20_Transport_Legacy` : `EmgUsb.dll`, `SiUSBXp.dll`, drivers, ABI, migration moderne
- `30_Protocole_EMU` : framing, handshake, polling, lecture, ecriture, erreurs, status
- `40_Formats_Offline` : `EM2`, `LG2`, `IDX`, `DEF`, projection runtime-fichier
- `50_Mapping_UI_Runtime_Fichier` : correspondances UI, structures runtime, messages USB, fichiers
- `60_Scenarios_Operationnels` : connexion, lecture maps, ecriture, datalog, scenarios reproductibles
- `90_Annexes_Preuve` : inconnues, journaux QA, preuves secondaires, pistes de verification

## Contrat documentaire

- `docs/` est un corpus de comprehension et de verification, pas une source de prose.
- Chaque document doit distinguer les faits confirmes, les correlations partielles, les hypotheses et les elements archives.
- Les documents finaux doivent etre ranges par domaine logiciel et non par heritage des anciens rapports.