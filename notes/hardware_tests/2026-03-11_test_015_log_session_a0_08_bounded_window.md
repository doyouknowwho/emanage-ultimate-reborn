# Test 015 - Log session A0 08 bounded window

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: `ok` avec `connect` valide et 4 reponses `cmd0 = 0x08` recues.

## Objectif
- Verifier qu'un mode live dedie peut envoyer explicitement `A0 08` avec une fenetre bornee d'index.
- Correlier le comportement observe avec l'hypothese RE selon laquelle la branche `Rx:log` progresse via des `log read` successifs.

## Safety mode
- `guarded-write`

## Preconditions
- Test 013: aucune trame `cmd0 = 0x08` intercalee observee sur `connect -> short poll`.
- Test 014: aucune trame `cmd0 = 0x08` intercalee observee sur `connect -> map read once`.
- Le builder `A0 08` et le parseur `log_chunk` etaient deja disponibles dans le client moderne.

## Script / logiciel de test
- Commande: `python rebuild_client/run_log_session.py --timeout-ms 1000 --request-kind 1 --start-index 0 --end-index 4 --max-reads 4`

## Observations
- `handshake` recu: `model_code = 0233`, `version_word = 10222 (0x27EE)`.
- `reads_done = 4`
- `writes_attempted = 5` (`1 connect + 4 log read`)
- `interleaved_frame_count = 0`
- `interleaved_cmd08_count = 0`
- Chaque reponse `cmd0 = 0x08` a ete recue de facon synchrone par la commande dediee.
- Pour les 4 lectures:
- `record_kind = 0`
- `returned_current_index = 0`
- `returned_total_index = 0`
- Tous les `channel_id`, `raw_value` et `scaled_value` parses sont a zero.
- La logique d'avancement n'a jamais suivi un `current_index` retourne, donc:
- `followed_current_index_count = 0`
- `fallback_increment_count = 4`
- Les requetes effectivement emises ont progresse par repli local: index `0`, `1`, `2`, `3`.
- `last_outbound_hex = a00a08000001000300b6`

## Conclusion
- Le chemin live `A0 08` est maintenant confirme fonctionnel dans le client moderne: le boitier repond aux lectures log explicites.
- Sur la fenetre testee `request_kind = 1`, `index 0..3`, la reponse n'embarque toutefois aucune donnee moteur exploitable et ne fait pas avancer `current_index`.
- Cela renforce une lecture plus precise de l'hypothese RE: la boucle `Rx:log -> Tx: log read(current_index)` existe probablement bien, mais il manque encore au moins une condition d'activation, un autre `request_kind`, un index de depart different, ou un preambule de session supplementaire pour obtenir un flux monitor non nul.
- L'absence d'interleaving observee confirme aussi que le probleme n'est pas un filtrage silencieux des `cmd0 = 0x08` deja recus: il faut maintenant qualifier le contenu et les preconditions de ces lectures log.

## Compte rendu de test
- Le nouveau mode `log-session` remplit son role de sonde active et bornee.
- Il permet de separer deux questions qui etaient melangees jusque-la: `le boitier repond-il a A0 08 ?` oui; `les premieres lectures donnent-elles deja le monitor moteur attendu ?` non.