# Test 009 - Probe session connect plus passive drain

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: `ok` avec `handshake` valide, mais aucun flux passif additionnel observe.

## Objectif
- Verifier si le flux monitor apparait apres le `connect`, sans `poll`, sans `map-read`, et sans autre trame OUT que le handshake.

## Safety mode
- `guarded-write`

## Preconditions
- Test 008 realise et documente.
- `connect` live deja valide par les tests precedents.

## Script / logiciel de test
- Commande: `python rebuild_client/run_probe_session.py --timeout-ms 1000 --no-poll --drain-frames 24 --idle-timeouts 6`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `writes_attempted = 1`
- `last_outbound_hex = a01101004130323332a13200000000008d`
- `drain = []`
- `idle_timeouts_observed = 6`
- `status = ok`
- `closed = true`

## Conclusion
- Le `connect` seul n'est pas suffisant, dans notre pile actuelle, pour faire apparaitre un flux RX autonome decodable apres le handshake.
- Le boitier repond correctement au handshake, mais aucune trame supplementaire n'a ete lue sur la fenetre passive de ce test.
- La suite logique etait de rejouer le meme scenario apres `short poll`.

## Compte rendu de test
- Ce test isole proprement l'effet du `connect` sans ajouter de bruit `poll` ou `A0 07 04`.