# Test 007 - Exact connect with RX loop 64B/10ms/100ms

## Statut
- Execution live en serie via la campagne handshake.
- Resultat final: `handshake-ok`.

## Objectif
- Reproduce the minimal capture-backed connect and read behavior with a short paced RX loop.
- Chercher un premier RX valide sans sortir de la whitelist de trames OUT.

## Safety mode
- `guarded-write`

## Preconditions
- Test 001 valide: transport USB ouvert en read-only.
- Test 002 valide comme point de blocage sur le connect exact sans handshake recu.
- Boitier branche et acces exclusif au peripherique.

## Script / logiciel de test
- Lanceur de campagne: `python rebuild_client/run_handshake_campaign.py`
- Variante executee: `exact_connect_rx_loop_64b_10ms_100ms`
- Connect exact autorise: `a01101004130323332a13200000000008d`
- Aucune autre trame OUT n'est autorisee dans cette campagne PyUSB.

## Parametres de la variante
- `settle_ms = 0`
- `predrain_reads = 0`
- `read_cadence_ms = 10`
- `read_window_ms = 100`
- `connect_attempts = 1`
- `reopen_between_attempts = false`

## Observations
- Device: `VID=0d89` `PID=0301` produit `e-Manage2 USB Device` bus `2` adresse `3`.
- Interface: numero `0`, classe `255`, sous-classe `0`, protocole `0`.
- Endpoints: 0x81 in bulk max=64, 0x01 out bulk max=64.
- `writes_attempted = 1`
- `last_outbound_hex = a01101004130323332a13200000000008d`
- Premiere frame valide recue: `a11101003032333327ee00000000000090`.
- Handshake parse: model_code `0233` version `10222`.
- Attempt 1: outbound `a01101004130323332a13200000000008d`, predrain_reads `0`, predrain_data_bytes `0`, rx_timeouts `0`, rx_data_bytes `17`, closed `true`.
- Attempt 1: first valid frame at about `0` ms -> `a11101003032333327ee00000000000090`.

## Conclusion
- La communication applicative A0/A1 est etablie pour le handshake.
- Le boitier a repondu au `connect` exact avec un handshake model_code `0233`.
- La prochaine etape logique est un poll court borne avec le meme backend et la meme strategie RX.

## Compte rendu de test
- Rapport genere automatiquement par la campagne handshake live.
