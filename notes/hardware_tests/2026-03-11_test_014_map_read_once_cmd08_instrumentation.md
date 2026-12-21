# Test 014 - Map read once cmd0=0x08 instrumentation

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: `ok` avec lecture map valide, sans trame `cmd0 = 0x08` intercalee observee.

## Objectif
- Verifier si des trames monitor `cmd0 = 0x08` s'intercalent pendant une lecture config synchrone `A0 07 04`, et si elles sont masquees par `exchange()`.

## Safety mode
- `guarded-write`

## Preconditions
- Test 013 deja realise sur `connect -> short poll`.
- Lecture explicite `A0 07 04` deja connue comme fonctionnelle sur `page 0x01 / subpage 0x00`.

## Script / logiciel de test
- Commande: `python rebuild_client/run_map_read_once.py --timeout-ms 1000 --page 0x01 --subpage 0x00`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `map_read_reply.page = 0x01`
- `map_read_reply.subpage = 0x00`
- `data_length = 79`
- Le payload contient `MZ_1` et `Universal` comme attendu.
- `interleaved_frame_count = 0`
- `interleaved_cmd08_count = 0`
- `interleaved_non_cmd08_count = 0`
- `interleaved_cmd08_frames = []`
- `writes_attempted = 2`
- `last_outbound_hex = a00704000100ac`

## Conclusion
- Meme pendant une lecture map synchrone reussie, aucune trame `cmd0 = 0x08` n'a ete observee puis filtree dans le transport moderne.
- Le monitor live attendu n'est donc pas simplement cache derriere les lectures map capture-backed deja operationnelles.
- Le prochain jalon utile est d'instrumenter ou rejouer explicitement le chemin legacy `A0 08` / `log read` pour voir si le monitor depend d'une lecture log cadencee et non d'un flux brut spontane.

## Compte rendu de test
- Ce test separe clairement le succes des lectures config `A0 07 04` de l'absence persistante du monitor `cmd0 = 0x08`.