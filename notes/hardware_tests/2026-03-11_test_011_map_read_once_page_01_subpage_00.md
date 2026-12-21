# Test 011 - Map read once page 01 subpage 00

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: `ok`.

## Objectif
- Valider une premiere lecture explicite `A0 07 04` tres borne, avec un seul bloc connu et utile, avant de lancer un download complet.

## Safety mode
- `guarded-write`

## Preconditions
- `connect` et `short poll` deja valides sur le backend moderne.
- Les essais passifs 008/009/010 n'ont pas remonte de monitor autonome decodable.

## Script / logiciel de test
- Commande: `python rebuild_client/run_map_read_once.py --timeout-ms 1000 --page 0x01 --subpage 0x00`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `writes_attempted = 2`
- `last_outbound_hex = a00704000100ac`
- `map_read_reply.page = 0x01`
- `map_read_reply.subpage = 0x00`
- `data_length = 79`
- Le payload contient les signatures ASCII `MZ_1` et `Universal` attendues dans la zone de lecture connue.
- `status = ok`
- `closed = true`

## Conclusion
- La lecture explicite `A0 07 04` fonctionne en live sur le boitier reel.
- Le client moderne sait maintenant: ouvrir le device, handshaker, puis lire au moins un bloc config capture-backed avec la reponse attendue.
- Ce resultat ouvre la voie au download complet en lecture seule.

## Compte rendu de test
- Premier succes live confirme sur un bloc config utile, au-dela du simple handshake/poll.