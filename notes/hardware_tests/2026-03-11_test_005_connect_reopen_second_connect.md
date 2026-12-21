# Test 005 - Connect, reopen, second connect

## Statut
- Execution live en serie via la campagne handshake.
- Resultat final: `no-bytes`.

## Objectif
- Test whether the first connect is lost and a reopen plus one second exact connect recovers the handshake.
- Chercher un premier RX valide sans sortir de la whitelist de trames OUT.

## Safety mode
- `guarded-write`

## Preconditions
- Test 001 valide: transport USB ouvert en read-only.
- Test 002 valide comme point de blocage sur le connect exact sans handshake recu.
- Boitier branche et acces exclusif au peripherique.

## Script / logiciel de test
- Lanceur de campagne: `python rebuild_client/run_handshake_campaign.py`
- Variante executee: `connect_reopen_second_connect`
- Connect exact autorise: `a01101004130323332a13200000000008d`
- Aucune autre trame OUT n'est autorisee dans cette campagne PyUSB.

## Parametres de la variante
- `settle_ms = 250`
- `predrain_reads = 0`
- `read_cadence_ms = 10`
- `read_window_ms = 100`
- `connect_attempts = 2`
- `reopen_between_attempts = true`

## Observations
- Device: `VID=0d89` `PID=0301` produit `e-Manage2 USB Device` bus `2` adresse `3`.
- Interface: numero `0`, classe `255`, sous-classe `0`, protocole `0`.
- Endpoints: 0x81 in bulk max=64, 0x01 out bulk max=64.
- `writes_attempted = 2`
- `last_outbound_hex = a01101004130323332a13200000000008d`
- Attempt 1: outbound `a01101004130323332a13200000000008d`, predrain_reads `0`, predrain_data_bytes `0`, rx_timeouts `7`, rx_data_bytes `0`, closed `true`.
- Attempt 2: outbound `a01101004130323332a13200000000008d`, predrain_reads `0`, predrain_data_bytes `0`, rx_timeouts `6`, rx_data_bytes `0`, closed `true`.

## Conclusion
- Aucun octet RX exploitable n'a ete observe pendant la fenetre de lecture de cette variante.
- Attempts sans bytes: `2` sur `2`.
- La prochaine etape logique est la variante suivante de la campagne, pas un retry identique.

## Compte rendu de test
- Rapport genere automatiquement par la campagne handshake live.
