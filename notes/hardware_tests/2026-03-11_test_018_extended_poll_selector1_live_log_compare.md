# Test 018 - Extended poll selector 1 live log compare

## Statut
- Execution live sur boitier alimente, moteur allume.
- Resultat final: `ok` avec flux live `A2 08` non nul recu a la fois en interleaved et en drain passif.

## Objectif
- Comparer `selector = 1` a `selector = 0` pour voir si la variante d'extended poll change la forme ou le timing du flux live.

## Safety mode
- `guarded-write`

## Preconditions
- Test 017 valide: `selector = 0` produit deja des `A2 08` non nuls en drain passif.

## Script / logiciel de test
- Commande: `python rebuild_client/run_probe_session.py --timeout-ms 1000 --extended --selector 1 --drain-frames 4 --idle-timeouts 2`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `poll_reply.status = 0x80`
- `drain_frames = 4`
- `idle_timeouts_observed = 0`
- Les 4 trames drainees sont des `A2 08` de longueur `0xDD`.
- `record_kind` observe sur le drain: `10067`, `10068`, `10069`, `10070`.
- `current_index` reste stable a `892` sur l'echantillon de drain.
- `slot 5` varie encore sur le drain avec `channel_id = 18`, `raw_value = 22`, `scaled_value = 27`, `35`, `23`, `39`.
- Difference importante avec `selector = 0`: `interleaved_frame_count = 2` et `interleaved_cmd08_count = 2`.
- Les trames intercalees contiennent aussi des `A2 08` non nuls:
- `record_kind = 10065`, `10066`
- `current_index = 891`
- `writes_attempted = 2`
- `last_outbound_hex = a008060040640153`

## Conclusion
- `selector = 1` produit lui aussi le flux live, mais avec une difference de timing visible: une partie des `A2 08` arrive deja pendant l'echange synchrone et pas seulement pendant le drain passif.
- Cela suggere que le `selector` d'extended poll influence soit la phase de mise en route du stream, soit le point de reprise/index du flux runtime.
- La prochaine brique logicielle utile est un mode dedie `live-monitor` qui assume ce comportement: il doit lancer `connect + extended poll`, enregistrer les `cmd0 = 0x08` interleaves, puis drainer en continu sans perdre les premieres trames.

## Compte rendu de test
- Ce test ferme la question tactique immediate: la bonne session pour lire le flux constant live n'est pas le short poll, mais l'extended poll, avec gestion explicite des `A2 08` interleaves des l'etape d'activation.