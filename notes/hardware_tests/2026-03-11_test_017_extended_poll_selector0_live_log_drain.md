# Test 017 - Extended poll selector 0 live log drain

## Statut
- Execution live sur boitier alimente, moteur allume.
- Resultat final: `ok` avec flux live `A2 08` non nul recu pendant le drain passif.

## Objectif
- Verifier si l'extended poll `selector = 0` est le vrai declencheur du flux constant d'informations moteur.

## Safety mode
- `guarded-write`

## Preconditions
- Test 016 valide: `connect + short poll` fonctionne de nouveau.
- Tests 013 et 014: aucun `cmd0 = 0x08` observe sur les chemins synchrones short poll et map read once.
- Test 015: `A0 08` explicite repond, mais la fenetre `request_kind = 1 / index 0..3` reste nulle.

## Script / logiciel de test
- Commande: `python rebuild_client/run_probe_session.py --timeout-ms 1000 --extended --selector 0 --drain-frames 4 --idle-timeouts 2`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `poll_reply.status = 0x80`
- `drain_frames = 4`
- `idle_timeouts_observed = 0`
- Les 4 trames drainees sont des `A2 08` de longueur `0xDD`.
- `record_kind` progresse sur l'echantillon: `10037`, `10038`, `10039`, `10040`.
- `current_index` est non nul et progresse: `881`, `881`, `882`, `883`.
- `slot 5` est le seul champ parse simple qui varie clairement dans l'echantillon:
- `channel_id = 18`
- `raw_value = 22`
- `scaled_value = 38`, `43`, `39`, `28`
- D'autres champs varient aussi, notamment `slot 3` et `slot 7`, mais restent difficiles a interpreter avec le parseur actuel.
- `interleaved_frame_count = 0`
- `writes_attempted = 2`
- `last_outbound_hex = a008060040640052`

## Conclusion
- Le flux constant live d'information moteur est bien derriere l'extended poll, meme sans envoyer de `A0 08` explicite pendant la session.
- Pour lire ce flux en pratique, la base n'est plus `short poll + log-session`, mais `connect + extended poll + drain continu du RX`.
- Le parseur `log_chunk` capture deja une partie utile du signal, mais il faut maintenant qualifier la structure longue `0xDD` au-dela des 8 premiers slots simplifies.

## Compte rendu de test
- C'est le premier test qui demontre un flux monitor non nul, repetitif et directement observable dans le client moderne.