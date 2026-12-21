# Test 024 - Live monitor web import maps et params

## Statut
- Validation live sur boitier reel via le serveur HTML.
- Resultat final: `ok`.

## Objectif
- Verifier que l'interface HTML expose un second menu dedie a l'import direct des maps et parametres depuis le boitier.
- Verifier que l'import lance un replay read-only complet du chemin `download-map`, publie ses artefacts HTTP, puis relance le flux live sans collision USB.

## Safety mode
- `read-only`

## Preconditions
- Le monitor web multi-canaux etait deja valide sur boitier reel.
- Le serveur actif integre la nouvelle orchestration `live pause -> import -> live resume`.
- L'import doit rester strictement read-only et reutiliser le plan de lecture capture-backed deja valide au test 012.

## Script / logiciel de test
- Serveur actif: `python rebuild_client/run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8766`
- Verification page: lecture de `http://127.0.0.1:8766/` et recherche des marqueurs du nouvel onglet d'import.
- Declenchement import: `POST http://127.0.0.1:8766/import/start`
- Suivi import: `GET http://127.0.0.1:8766/import/state`
- Verification resultat: `GET http://127.0.0.1:8766/import/result` et `GET http://127.0.0.1:8766/import/result.em2`
- Verification reprise live: `GET http://127.0.0.1:8766/state`

## Observations
- La page servie expose bien le second menu d'import et l'action `POST /import/start` est disponible.
- L'import hardware complete s'est termine avec les valeurs suivantes:
- `phase = completed`
- `pages_expected = 264`
- `pages_read = 264`
- `pages_failed = 0`
- `projection_applied = 264`
- `duration_ms = 1419`
- `live_resume_requested = true`
- `handshake.model_code = 0233`
- `handshake.version_word = 10`
- Le resultat HTTP publie bien 264 blocs importes et 264 projections.
- L'artefact `GET /import/result.em2` est telechargeable et mesure `13180` octets, soit la taille attendue `0x337C` de l'image EM2 projetee.
- Le flux live a repris apres l'import: `sample_count` est passe de `15949` a `15992` sur deux lectures successives de `/state` apres la fin du job.

## Conclusion
- Le monitor web integre maintenant un second onglet permettant d'importer en direct les maps et parametres actuels du boitier sans ecriture sur l'EMU.
- L'import HTML reutilise correctement le chemin read-only capture-backed de `download-map`, expose ses artefacts JSON et EM2, et relance ensuite le streaming live sans regression visible.
- Cette passe valide l'enchainement complet navigateur -> backend HTTP -> boitier reel -> artefacts -> reprise runtime.

## Compte rendu de test
- Validation hardware complete du nouvel onglet d'import: import integral des 264 pages attendu, zero echec, projection EM2 complete, artefact telechargeable, et reprise correcte du monitor live apres liberation puis reacquisition du transport USB.