# Test 016 - Probe session short poll after power restore

## Statut
- Execution live sur boitier re-alimente.
- Resultat final: `ok` avec `connect + short poll` de nouveau fonctionnels.

## Objectif
- Verifier que l'echec precedent venait bien de l'absence d'alimentation et non d'une regression du client moderne.

## Safety mode
- `guarded-write`

## Preconditions
- Des essais precedents avaient echoue sans handshake alors que le boitier etait eteint.

## Script / logiciel de test
- Commande: `python rebuild_client/run_probe_session.py --timeout-ms 1000`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `poll_reply.status = 0x80`
- Pas de page runtime annoncee par le short poll.
- `interleaved_frame_count = 0`
- `interleaved_cmd08_count = 0`
- `writes_attempted = 2`
- `last_outbound_hex = a0050600ab`
- Fermeture propre du handle USB.

## Conclusion
- Le chemin minimal `connect + short poll` reste stable lorsque le boitier est alimente.
- L'echec precedent n'etait pas interpretable sur le plan protocolaire.
- La suite logique pouvait donc reprendre sur le vrai point de decision: l'extended poll.

## Compte rendu de test
- Test de sante de session reussi avant de reprendre l'exploration du flux live.