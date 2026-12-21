# Test 010 - Probe session short poll plus passive drain

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: `ok` avec `handshake` valide et `short poll` valide, mais aucun flux passif additionnel observe.

## Objectif
- Verifier si le flux monitor apparait seulement apres le chemin session standard `connect -> short poll`.

## Safety mode
- `guarded-write`

## Preconditions
- Tests 008 et 009 realises et documentes.
- `short poll` live deja connu comme stable sur le backend moderne.

## Script / logiciel de test
- Commande: `python rebuild_client/run_probe_session.py --timeout-ms 1000 --drain-frames 24 --idle-timeouts 6`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `poll_reply.status = 0x80`
- `poll_reply.page = null`
- `writes_attempted = 2`
- `last_outbound_hex = a0050600ab`
- `drain = []`
- `idle_timeouts_observed = 6`
- `status = ok`
- `closed = true`

## Conclusion
- Le chemin standard `connect -> short poll` reste stable, mais n'a pas fait apparaitre de trames RX autonomes supplementaires pendant la fenetre de drain passee.
- A ce stade, le monitor live n'est donc pas encore observable passivement dans notre client moderne, malgre le comportement attendu cote logiciel d'origine.
- La prochaine etape utile etait de valider explicitement la lecture config `A0 07 04`.

## Compte rendu de test
- Ce test confirme que l'absence de flux passif observe n'est pas due a l'oubli du `short poll` normal.