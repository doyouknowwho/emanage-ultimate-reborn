# Test 013 - Probe session cmd0=0x08 instrumentation

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: `ok` sans trame `cmd0 = 0x08` intercalee observee.

## Objectif
- Instrumenter explicitement le chemin `connect -> short poll` pour verifier si des trames monitor `cmd0 = 0x08` sont deja recues puis silencieusement filtrees par la boucle synchrone `exchange()`.

## Safety mode
- `guarded-write`

## Preconditions
- Sequence vendor init USBXpress deja integree dans `PyUsbTransport.open()`.
- Instrumentation de `exchange()` activee pour enregistrer les trames intercalees et exposer `interleaved_cmd08_frames` dans la sortie CLI.

## Script / logiciel de test
- Commande: `python rebuild_client/run_probe_session.py --timeout-ms 1000 --drain-frames 4 --idle-timeouts 2`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `short poll` recu: `status = 0x80`, aucune page annoncee.
- `drain = []`
- `idle_timeouts_observed = 2`
- `interleaved_frame_count = 0`
- `interleaved_cmd08_count = 0`
- `interleaved_non_cmd08_count = 0`
- `interleaved_cmd08_frames = []`
- `writes_attempted = 2`
- `last_outbound_hex = a0050600ab`

## Conclusion
- Sur le chemin nominal `connect -> short poll`, la pile moderne ne jette pas de trames `cmd0 = 0x08` deja recues: aucune n'a ete vue, ni en drain passif final, ni dans l'instrumentation de `exchange()`.
- L'absence du monitor live n'est donc pas expliquee par une simple perte silencieuse sur cette fenetre synchrone.
- La prochaine hypothese la plus solide est l'absence d'un chemin d'activation ou de lecture log explicite (`A0 08`) encore non rejoue par le client moderne.

## Compte rendu de test
- Ce test ferme proprement l'hypothese "les `0x08` arrivent deja mais sont filtres pendant le poll".