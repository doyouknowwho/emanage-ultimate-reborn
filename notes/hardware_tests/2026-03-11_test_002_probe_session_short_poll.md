# Test 002 - Probe session connect plus short poll

## Statut
- Script de test pret et execute une fois.
- Execution live effectuee sans retry.

## Objectif
- Verifier le premier echange applicatif borne avec le boitier reel.
- Envoyer exactement deux trames OUT maximum: `connect` puis `short poll`.
- Confirmer qu'une reponse handshake puis une reponse poll peuvent etre parsees proprement.

## Safety mode
- `guarded-write`

## Preconditions
- Test 001 valide.
- Boitier branche et vu par Windows sur `VID_0D89:PID_0301`.
- Aucun autre logiciel ne doit parler au boitier pendant l'essai.
- Timeout USB fixe a `1000 ms` pour ce premier essai.
- Poll etendu interdit pour ce test.

## Script / logiciel de test
- Lanceur simple: `python rebuild_client/run_probe_session.py`
- Variante explicite: `python rebuild_client/run_probe_session.py --timeout-ms 1000`
- Projet: `rebuild_client`
- Effet attendu: ouverture, envoi d'un `connect`, reception handshake, envoi d'un `short poll`, reception poll, fermeture.
- Effet interdit: extended poll, boucle de retry, map-read ulterieur, log-read, write map, reset.

## Procedure prevue
1. Verifier que le boitier reste branche et que Windows le voit toujours.
2. Lancer `run_probe_session.py` sans option `--extended`.
3. Verifier le JSON retourne: `phase`, `writes_attempted`, `last_outbound_hex`, bloc `connect`, bloc `poll`, fermeture.
4. Arreter immediatement apres la premiere reponse de poll ou au premier timeout ou a la premiere erreur.

## Compte rendu de test
- 2026-03-11: test cadre pour `connect` puis `short poll` uniquement.
- 2026-03-11: `probe-session` durci pour retourner `phase`, `writes_attempted` et `last_outbound_hex`.
- 2026-03-11: execution live lancee via `python rebuild_client/run_probe_session.py`.

## Observations
- Ouverture USB reussie sur le boitier reel: produit `e-Manage2 USB Device`, interface `0`, endpoints bulk `0x81` IN et `0x01` OUT.
- La commande a envoye exactement une trame OUT avant l'arret: `a01101004130323332a13200000000008d`.
- `writes_attempted = 1` et `last_outbound_hex = a01101004130323332a13200000000008d`.
- Aucune reponse handshake n'a ete recue dans la fenetre de `1000 ms`.
- Le test s'est arrete en `phase = connect` avec `status = session-error` et `error = [Errno 10060] Operation timed out`.
- Aucun `short poll` n'a ete emis puisque le `connect` n'a pas abouti.
- `closed = true`, donc la fermeture du handle USB s'est faite proprement apres l'echec.

## Conclusion
- Le transport USB minimal reste confirme, mais la premiere transaction applicative A0 n'a pas encore obtenu de reponse du boitier reel.
- Le test 002 montre un blocage precise: timeout apres le `connect`, avant tout `poll`.
- La suite logique n'est pas un retry automatique dans ce meme test. Le prochain axe doit cibler la cause de l'absence de handshake: delai de reponse, preconditions boitier ou nuance de session legacy a reproduire.