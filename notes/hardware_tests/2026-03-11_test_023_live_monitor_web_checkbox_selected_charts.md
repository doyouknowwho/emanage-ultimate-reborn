# Test 023 - Live monitor web checkbox selected charts

## Statut
- Validation live sur serveur HTML deja connecte au boitier reel.
- Resultat final: `ok`.

## Objectif
- Verifier que l'interface HTML expose bien une selection par cases a cocher pour les constantes live.
- Verifier que cette refonte UI ne casse ni la page servie, ni le flux runtime live deja en streaming.

## Safety mode
- `guarded-write`

## Preconditions
- Le backend du monitor live etait deja valide en multi-canaux au test 022.
- La refonte de cette passe est strictement front-end: cases a cocher dans le tableau live, historique client-side par canal, cartes de grands graphiques pour les constantes selectionnees.

## Script / logiciel de test
- Serveur actif: `python rebuild_client/run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8766`
- Verification HTTP page: lecture de `http://127.0.0.1:8766/` et recherche des marqueurs `Graphiques selectionnes`, `selected-chart-count`, `channel-checkbox`.
- Verification etat live: lecture de `http://127.0.0.1:8766/state`.

## Observations
- La page servie contient bien les nouveaux elements UI attendus pour la selection par checkbox et la zone de graphiques dedies.
- Verification minimale page: `page-ok`.
- Etat runtime au moment du controle:
- `phase = streaming`
- `connected = true`
- `sample_count = 30371`
- `live_channel_count = 106`
- Le flux runtime est donc reste actif pendant la refonte UI et les nouveaux graphiques s'appuient toujours sur le meme payload live complet.

## Conclusion
- L'interface HTML expose maintenant une selection explicite des constantes live par cases a cocher.
- Chaque constante live selectionnee peut ouvrir son propre grand graphique dedie, sans regression observable du flux runtime cote serveur.
- Les constantes documentees hors trame live restent visibles comme reference documentaire mais ne sont pas tracees comme si elles etaient disponibles en runtime.

## Compte rendu de test
- Refonte front-end validee sur serveur live actif: page correcte, flux correct, separation claire entre selection live et constantes documentees hors trame.