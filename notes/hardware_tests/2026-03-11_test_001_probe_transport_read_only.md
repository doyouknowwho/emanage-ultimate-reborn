# Test 001 - Probe transport read-only

## Statut
- Script de test construit.
- Execution live sur boitier reel lancee une fois dans ce tour.

## Objectif
- Valider le chemin de communication USB minimal sans envoyer de paquet OUT vers le boitier.
- Confirmer la detection du peripherique `0D89:0301`, l'ouverture, la resolution de l'interface et des endpoints bulk `0x01/0x81`.
- Verifier qu'une ou deux lectures IN bornees se comportent proprement, y compris en cas de timeout.

## Safety mode
- `read-only`

## Preconditions
- Boitier EMU branche et alimente.
- Binding utilisateur actif sur le peripherique: WinUSB ou libusbK.
- Environnement Python du workspace disponible avec l'extra PyUSB si le test live doit etre lance.
- Aucune autre application ne doit monopoliser le peripherique pendant l'essai.

## Script / logiciel de test
- Lanceur simple: `python rebuild_client/run_probe_transport.py`
- Variante explicite: `python rebuild_client/run_probe_transport.py --timeout-ms 250 --read-attempts 2`
- Projet: `rebuild_client`
- Effet attendu: ouverture du device, introspection USB, lectures IN bornees, fermeture propre.
- Effet interdit: aucune ecriture USB OUT, aucun connect, aucun poll, aucun reset.

## Procedure prevue
1. Activer l'environnement Python du workspace.
2. Lancer `run_probe_transport.py` via le chemin Python complet du workspace.
3. Verifier le JSON retourne: statut, identite USB, endpoints, resultat des lectures, fermeture.
4. Si le statut est `rx-timeout`, considerer le probe comme techniquement valide si l'ouverture et les endpoints sont corrects.
5. Ne passer a `probe-session` qu'apres validation explicite de ce test.

## Compte rendu de test
- 2026-03-11: commande read-only preparee dans `rebuild_client/src/emu_client/cli.py`.
- 2026-03-11: separation explicite entre `probe` sans OUT et `probe-session` avec connect/poll pour la suite.
- 2026-03-11: `pyusb>=1.2.1` installe dans l'environnement Python du workspace.
- 2026-03-11: lancement du test via `python rebuild_client/run_probe_transport.py`.
- 2026-03-11: verification Windows apres branchement: peripherique present comme `USB\VID_0D89&PID_0301\0001`, nomme `e-Manage2 USBXpress Device`.
- 2026-03-11: une erreur logicielle locale dans l'introspection PyUSB des types d'endpoints a ete corrigee, puis le test a ete relance a l'identique.

## Observations
- JSON retourne: `status = open-error`.
- Message retourne: `device 0d89:0301 not found; bind WinUSB/libusbK first`.
- `writes_attempted = 0`, donc aucune ecriture OUT n'a ete envoyee au boitier.
- `closed = false` parce que l'ouverture n'a jamais abouti a un handle USB utilisable.
- Le blocage actuel est situe avant toute semantique protocolaire A0/A1: detection PyUSB ou binding utilisateur.
- Verification Windows complementaire via `Get-PnpDevice -PresentOnly` sur `VID_0D89&PID_0301`: aucun resultat.
- Verification Windows complementaire via `pnputil /enum-devices /connected` sur `VID_0D89&PID_0301` et `e-Manage2 USB Device`: aucun resultat.
- Les indices disponibles dans ce tour pointent donc plutot vers un peripherique non enumere sur Windows a cet instant qu'un simple echec de handshake applicatif.
- Nouvelle verification Windows apres branchement: `Get-PnpDevice` retourne `e-Manage2 USBXpress Device`, classe `USB`, instance `USB\VID_0D89&PID_0301\0001`.
- Nouvelle verification Windows apres branchement: `pnputil /enum-devices /connected` retourne `e-Manage2 USBXpress Device`, fabricant `Silicon Labs`, pilote `oem121.inf`.
- Relance du test 001 apres correction locale: ouverture reussie, peripherique vu sur `bus = 2`, `address = 3`, produit `e-Manage2 USB Device`, endpoints bulk resolus `0x81` IN et `0x01` OUT, taille max paquet `64`.
- Les deux lectures IN bornees ont retourne `status = timeout` avec `[Errno 10060] Operation timed out`, ce qui est acceptable pour ce stage 0 passif.
- Resultat final du probe: `status = rx-timeout`, `closed = true`, `writes_attempted = 0`.

## Conclusion
- Le logiciel minimal pour le test 001 est pret et s'execute correctement.
- Le test 001 est maintenant valide: le chemin de transport minimal permet d'ouvrir le boitier reel et d'observer un comportement IN propre sans envoyer de paquet OUT.
- A ce stade, la couche USB minimale est confirmee. L'etape suivante logique est `probe-session`, qui enverra pour la premiere fois les trames de session `connect` puis `poll` sous supervision explicite.