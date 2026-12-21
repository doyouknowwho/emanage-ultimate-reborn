# Test 021 - Live monitor web non blocking keepalive

## Statut
- Execution live sur boitier alimente, moteur allume.
- Resultat final: `ok` avec disparition du freeze periodique d'environ `0.2 s` observe sur le RPM HTML.

## Objectif
- Corriger la micro-coupure reguliere du regime moteur dans l'interface HTML.
- Verifier que le maintien de session live n'interrompt plus la lecture des trames runtime pendant le keepalive.

## Safety mode
- `guarded-write`

## Preconditions
- Test 020 avait deja corrige le plateau dur a `30` echantillons, mais un freeze court persistait visuellement environ toutes les `1 s`.
- Cause suspectee: keepalive live realise par `poll_once()` synchrone, donc pause temporaire de la lecture RX pendant l'entretien de session.

## Script / logiciel de test
- Commande serveur: `python rebuild_client/run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8765`
- Verification locale: interrogation repetee de `http://127.0.0.1:8765/state` toutes les `50 ms` pendant `3 s`.

## Observations
- Correctif applique: remplacement du keepalive synchrone par un poll etendu `write-only` non bloquant, cadence a environ `100 ms`, avec lecture RX continue.
- Le backend n'attend plus une reponse `cmd0 = 0x06` avant de reprendre la lecture des `A2 08`.
- Validation live apres redemarrage du serveur:
- `sample_count` est passe de `1571` a `1766` sur `3 s` (`delta = 195`).
- `max_equal_run = 2` sur un echantillonnage de `60` mesures a `50 ms` d'intervalle.
- Cela correspond a un plateau maximum d'environ `100 ms`, nettement inferieur au freeze d'environ `200 ms` observe avant correction.

## Conclusion
- Le freeze du RPM HTML venait bien du keepalive bloquant cote serveur, pas du front-end.
- Le keepalive non bloquant reduit le plateau maximal observe a environ `100 ms` dans cette mesure et supprime la coupure visuelle periodique precedente.
- Le monitor HTML garde maintenant un flux RPM beaucoup plus continu pendant la maintenance de session live.

## Compte rendu de test
- Le dashboard RPM reste en mode `streaming` tout en maintenant la session active, sans pause longue perceptible liee au poll de maintien.