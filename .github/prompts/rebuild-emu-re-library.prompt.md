---
name: "Rebuild EMU RE Library"
description: "Launch the EMU RE Library Builder to reconstruct the reverse engineering library in two phases without reusing the wording or structure of the current docs."
agent: "EMU RE Library Builder"
argument-hint: "phase=read|write|full ; scope=application|transport|protocole|formats|mapping|scenarios|all ; batch=... ; destination=EMU REVERSE ENGINEERING - librairie"
---
Reconstruis la bibliotheque documentaire de reverse engineering du workspace courant.

Parametres d'entree:
- `phase`: `read`, `write` ou `full`. `full` execute d'abord `lecture/organisation`, puis `ecriture/rangement`.
- `scope`: `application`, `transport`, `protocole`, `formats`, `mapping`, `scenarios` ou `all`.
- `batch`: un lot concret de chapitres, de dossiers ou d'artefacts; si absent, proposer puis executer le lot prioritaire compatible avec la phase.
- `destination`: par defaut `EMU REVERSE ENGINEERING - librairie`.

Exigences non negociables:
- Lire et comprendre le dossier `docs/` avant toute redaction sur le scope vise.
- Utiliser `docs/`, `ghidra_exports/`, `ghidra_exports_emgusb/`, `ghidra_exports_siusbxp/`, `captures_usb/` et les autres preuves du workspace comme corpus de comprehension et de verification.
- Ne jamais reutiliser la prose, le plan, les titres ou les transitions du dossier `docs/`.
- Reecrire toute la bibliotheque depuis zero dans `EMU REVERSE ENGINEERING - librairie`.
- Ranger les documents par parties du logiciel et fonctionnement interne, avec un niveau de qualite documentaire de societe de reverse engineering.

Regles par phase:
- `read`: produire uniquement les artefacts de cadrage, de tri, de taxonomie, de mapping des claims et des contradictions.
- `write`: rediger la prose finale uniquement a partir des artefacts de phase 1 deja etablis pour le scope demande.
- Ne pas lancer `write` pour un scope tant que le bundle de phase 1 est insuffisant.

Criteres de sortie:
- Aucun recyclage de paragraphe du dossier `docs/`.
- Separation explicite entre `Confirme`, `Correlation partielle`, `Hypothese de travail` et `Archive` quand le sujet le demande.
- Mini rapport QA en fin de lot: documents crees, documents mis a jour, gaps et prochain lot recommande.
