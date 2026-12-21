# Test 019 - Live monitor selector 1 first run

## Statut
- Execution live sur boitier alimente, moteur allume.
- Resultat final: `ok` avec lecture directe du flux runtime via la nouvelle commande `live-monitor`.

## Objectif
- Valider sur le materiel la nouvelle commande dediee au flux constant live d'information moteur.
- Verifier qu'elle produit une synthese exploitable sans dump massif et sans dependre du `log-session` borne.

## Safety mode
- `guarded-write`

## Preconditions
- Test 017: `selector = 0` sur extended poll produit deja des `A2 08` non nuls en drain.
- Test 018: `selector = 1` produit aussi des `A2 08` non nuls et peut en faire apparaitre pendant l'echange synchrone.

## Script / logiciel de test
- Commande: `python rebuild_client/run_live_monitor.py --timeout-ms 1000 --selector 1 --max-frames 4 --idle-timeouts 2`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `poll_reply.status = 0x80`
- `drain_frame_count = 4`
- `drain_log_frame_count = 4`
- `log_frame_count = 4`
- `idle_timeouts_observed = 0`
- `record_kind_first = 27346`
- `record_kind_last = 27349`
- `current_index_first = 893`
- `current_index_last = 894`
- `current_index_min = 893`
- `current_index_max = 894`
- `active_slot_indices = [1, 3, 5, 7]`
- Les valeurs observees dans l'echantillon restent coherentes avec les essais precedents:
- `slot 5`: `channel_id = 18`, `raw_value = 22`, `scaled_value = 28`, `31`, `28`, `31`
- `slot 3` et `slot 7` varient aussi et restent probablement lies a d'autres canaux runtime.
- Sur ce run precis, aucune trame `cmd0 = 0x08` n'a ete captee en interleaved:
- `interleaved_cmd08_count = 0`
- `writes_attempted = 2`
- `last_outbound_hex = a008060040640153`

## Conclusion
- La commande `live-monitor` est le bon point d'entree operatoire pour lire le flux constant live d'information moteur dans le client moderne.
- Le chemin fonctionnel est maintenant etabli: `connect -> extended poll -> drain des A2 08`, avec synthese immediate des indices et des slots actifs.
- Le prochain travail n'est plus de faire apparaitre le flux, mais de qualifier la structure `A2 08` longue et de mapper les slots/champs vers des signaux moteur nommes.

## Compte rendu de test
- Le client moderne sait maintenant ouvrir la session live runtime et en extraire un resume compact, reproductible et borne.