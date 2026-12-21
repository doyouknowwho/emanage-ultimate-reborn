# Etat_D_Implementation_Du_Client_Moderne

## Objectif

Placer `rebuild_client` au bon niveau d'autorite apres la campagne materielle W07: implementation utile pour verifier la coherence documentaire, desormais appuyee par des lectures, du live et un import web read-only observes sur boitier reel, mais encore insuffisante seule pour fermer les gaps residuels.

## Perimetre

- Lots: W06 puis W07
- Claims couverts: IMP-001, IMP-002
- Corpus implementation observe: `rebuild_client/README.md`, `protocol.py`, `session.py`, `client.py`, `transport.py`, `em2.py`, `snapshot.py`, `realtime.py`, `web_monitor.py`, `static/live_monitor.html`, tests unitaires, rapports hardware `001..024`
- Inclus: framing, session `A0` minimale, projection read-side `EM2`, transport user-mode moderne, monitor live, dashboard web, import read-only, couverture de tests et validation hardware observee
- Hors perimetre: writer `Cmd0 = 03`, mutation write-safe complete, recommandation finale de rebinding, equivalence totale avec `eManagerII.exe`

## Faits etablis

- Confirme: `protocol.py` encode le checksum additif, la longueur totale de trame, la requete `connect` capturee, le poll court et etendu, la lecture map `A0 07 04` et la lecture log avec octet reserve nul.
- Confirme: `session.py` maintient une machine d'etat minimale `DISCONNECTED -> WAIT_HANDSHAKE -> READY`, gere les retries et transforme une reponse `A1 08 06` en rafale de lectures map suivant la fenetre annoncee.
- Confirme: `client.py` encapsule ce flux dans un client synchrone simple, proche du chemin utile `open -> connect -> poll -> read`.
- Confirme: `transport.py` fournit un `MockTransport` pour les tests et un backend moderne qui a maintenant ete exerce sur boitier reel pour `probe`, handshake, lecture connue, download read-only, live monitor et import web read-only.
- Confirme: `em2.py` et `snapshot.py` projettent les reponses `A1 xx 04` deja fermees vers des patches `EM2`, gardent visibles les conflits de variantes et refusent de masquer une divergence non resolue.
- Confirme: `realtime.py`, `web_monitor.py` et `static/live_monitor.html` portent desormais un chemin live complet: activation par poll etendu, publication `106` canaux, keepalive non bloquant, graphiques selectionnables, import read-only avec pause et reprise, et vue ECU d'exploration du snapshot importe.
- Confirme: les tests couvrent les octets de trame captures, le scheduling des lectures, les projections `EM2`, la logique du monitor web et l'orchestration d'import read-only. Les rapports hardware confirment en plus la viabilite terrain de la lecture, du live et de l'import.
- Correlation partielle: le client moderne reste intentionnellement lecture-dominant; l'ecriture sure, le chemin `Cmd0 = 03`, la semantique fine de la majorite des champs live et la recommandation finale de binding ne sont pas fermes.

## Mecanismes/Structures

| Module ou artefact | Ce qui est effectivement encode | Limite volontaire maintenue |
|---|---|---|
| `protocol.py` | `EmuFrame`, checksum additif, builders `connect/poll/map-read/log-read`, parseurs handshake/poll/read/log | aucune modelisation du writer canonique `Cmd0 = 03` |
| `session.py` et `client.py` | handshake minimal, retries, poll etendu, generation des `A0 07 04`, orchestration synchrone | signification canonique de `selector = 1` encore ouverte |
| `transport.py` | mock deterministic, echanges stream-safe, backend moderne observe sur boitier reel | detail du rebinding recommande encore a comparer |
| `em2.py` et `snapshot.py` | projection read-side `EM2`, patches deterministes, aggregation et conflits explicites | cluster `1E/03..05` encore borne plutot que ferme |
| `realtime.py` | catalogue runtime ferme, alignement provisoire des `106` canaux live et payload exploitable cote UI | semantique champ par champ encore partielle |
| `web_monitor.py` | SSE live, keepalive non bloquant, artefacts HTTP, pause/import/reprise | dependance a un seul handle USB a la fois |
| `static/live_monitor.html` | monitor live, charts selectionnables, onglet d'import, bouton d'acces, vue ECU du snapshot importe | interpretation metier encore inegale selon les familles de page |
| tests et rapports hardware | regression locale + validation terrain des paliers read/live/import | ne remplacent pas une preuve primaire de semantique protocolaire |

## Inconnues

- Correlation partielle: `INC-001` reste ouverte sur le sens exact de `selector = 1`, meme si son effet live est maintenant observe.
- Correlation partielle: `INC-002` et `INC-003` restent ouvertes car aucune mutation write-safe complete ni serializer upload ferme n'existe encore dans le client.
- Correlation partielle: `INC-009` ne porte plus sur la viabilite de base, deja observee, mais sur le meilleur rebinding moderne a recommander hors environnement de test.
- Correlation partielle: le resume d'import a montre une divergence ponctuelle sur `version_word`; cette presentation reste a requalifier avant d'en faire une reference de diagnostic.

## Implications pratiques

- `rebuild_client` sert maintenant a la fois de banc de regression et d'outil operateur lecture-dominant pour `probe`, snapshot complet, live monitor et import read-only.
- Le code ne doit toujours pas etre promu au rang de preuve primaire. Les comportements runtime doivent etre ancres d'abord dans les rapports hardware et les preuves protocole, puis seulement contre-verifies dans l'implementation.

## Sources amont

- REP-001
- REP-002
- NOTE-009
- DOC-009
- GHI-004
- NOTE-003
- NOTE-006