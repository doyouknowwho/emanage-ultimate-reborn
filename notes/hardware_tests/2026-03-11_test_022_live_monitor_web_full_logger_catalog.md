# Test 022 - Live monitor web full logger catalog

## Statut
- Execution live sur boitier reel via le serveur HTML et le flux runtime long `A2 08`.
- Resultat final: `ok` apres nettoyage d'une ancienne session qui gardait l'acces USB.

## Objectif
- Verifier que le monitor HTML n'est plus limite au RPM et expose bien le catalogue live complet ferme dans le workspace.
- Verifier que le backend publie aussi le reliquat des constantes documentees mais hors trame live fermee.

## Safety mode
- `guarded-write`

## Preconditions
- Le moniteur web RPM-only etait deja stable apres les correctifs des tests 020 et 021.
- Le nouveau scope ajoute: catalogue live `106` canaux, distinction documentaire `121` constantes, tableau des `15` constantes hors trame live fermee.

## Script / logiciel de test
- Commande serveur: `python rebuild_client/run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8766`
- Verification locale: lecture de `http://127.0.0.1:8766/state` apres demarrage, puis une seconde lecture differee.

## Observations
- Premier redemarrage apres edition: `Access denied (insufficient permissions)` sur l'ouverture USB.
- Cause pratique retenue: ancienne session de monitor encore ouverte en arriere-plan sur le meme boitier.
- Apres arret des deux serveurs de fond residuels, le redemarrage propre a reussi.
- Etat live valide observe via `/state`:
- `status.phase = streaming`
- `status.connected = true`
- `catalog.live_channel_count = 106`
- `catalog.documented_constant_count = 121`
- `catalog.documented_non_live_count = 15`
- Snapshot runtime observe:
- `last_sample.live_channel_count = 106`
- `last_sample.sample_count = 3918` puis `5933` sur la lecture suivante
- `record_prefix = [8031, 8031]`
- Le payload live expose maintenant la liste brute complete `channel_values[106]`, exploitee cote HTML avec le catalogue statique et les statuts de preuve.

## Conclusion
- Le monitor HTML expose maintenant correctement tout le sous-ensemble live ferme du boitier, soit `106` canaux, tout en gardant le RPM en metrique principale.
- Le serveur publie aussi la distinction documentaire complete `121 = 106 live + 15 hors trame live`, ce qui permet a l'interface d'afficher les constantes documentees non encore fermees cote runtime.
- Le seul incident observe pendant cette validation etait un verrou USB residuel lie a une ancienne session; le comportement du nouveau code est valide une fois la session stale fermee.

## Compte rendu de test
- Le moniteur web multi-canaux fonctionne sur le boitier reel et le compteur d'echantillons continue de monter apres demarrage propre, ce qui confirme la viabilite du flux HTML au-dela du RPM seul.