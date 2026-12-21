# Package_Driver_Legacy_Et_Bypass_Moderne

## Objectif

Borner le package driver legacy et fixer ce que la campagne materielle du 2026-03-11 valide deja pour un bypass moderne en user-mode.

## Perimetre

- Artefacts cibles: `emng2usb.inf`, `emng2usb.sys`, `SiLib.sys`, surface IOCTL visible depuis `SiUSBXp.dll`, client moderne observe sur boitier reel
- Inclus: binding legacy visible, surface user-mode, echelle de validation observee du probe read-only au monitor web et a l'import read-only
- Hors perimetre: decompilation profonde des `.sys`, firmware, bootloader, guide final de deploiement `WinUSB/libusbK`

## Faits etablis

- Confirme: l'INF installe un binding unique sur `USB\VID_0D89&PID_0301` avec un service `EMNG2USB` et le nom visible `e-Manage2 USB Device`.
- Confirme: `SiLib.sys` est copie avec le package, mais l'INF ne l'expose pas comme service distinct.
- Confirme: la surface visible depuis `SiUSBXp.dll` reste celle d'un transport USBXpress generique: bulk write, lecture par IOCTL, consultation de file RX, flush, reset et quelques controles serie-like.
- Confirme: sur l'environnement observe, un client moderne en user-mode atteint deja les paliers suivants sans reouvrir le kernel: open read-only, handshake exact, lecture `A0 07 04` connue, download read-only complet sur `264` pages, streaming live par poll etendu, et import web read-only avec pause puis reprise du monitor.
- Confirme: l'ouverture seule ne produit pas de flux RX spontanne exploitable. Des timeouts IN propres restent compatibles avec un transport sain au stade `probe`.
- Confirme: deux causes pratiques ont mime des echecs protocole alors que la pile transport etait suffisante: boitier non alimente et handle USB encore retenu par une session de fond.
- Correlation partielle: la viabilite du bypass moderne est maintenant observee sur boitier reel, mais le detail du rebinding recommande reste ouvert entre la pile legacy encore presente et un binding moderne explicite.

## Mecanismes/Structures

### Points fermes par l'INF

| Element | Valeur utile |
|---|---|
| Device ID | `USB\VID_0D89&PID_0301` |
| Service installe | `EMNG2USB` |
| Binaire de service | `emng2usb.sys` |
| Nom visible | `e-Manage2 USB Device` |

### Surface transport visible cote user-mode

| Acces | Observation |
|---|---|
| `WriteFile` | emission bulk |
| `0x222080` | lecture bulk ou read-back |
| `0x222084` | etat et profondeur de la file RX |
| `0x222088` | flush |
| `0x22208F` | reset |
| `0x222024`, `0x222028` | controles annexes lies au transport |

### Portee validee du bypass moderne observe

| Palier | Ce qui a ete valide | Portee utile |
|---|---|---|
| `probe` read-only | open, interface `0`, endpoints `0x01/0x81`, timeouts IN propres | admission transport sans OUT |
| session minimale | trame `connect` exacte et handshake `A1` valide | ouverture de session non speculative |
| lecture connue | `A0 07 04` sur `page 01 / subpage 00` | premiere preuve de lecture configuration live |
| download complet | replay read-only des `264` couples `page/subpage` connus | snapshot boitier complet sans ecriture |
| monitor live | poll etendu, drain RX et keepalive non bloquant | flux runtime `A2 08` soutenu |
| import web | pause live, download read-only, artefacts JSON/EM2, reprise live | orchestration navigateur au-dessus du meme chemin read-only |

### Incidents pratiques qui ne rouvrent pas le kernel a eux seuls

| Symptome | Relecture utile |
|---|---|
| `no-bytes` apres `connect` | verifier d'abord l'alimentation du boitier avant d'accuser le sequencing transport |
| `Access denied` au redemarrage du monitor | fermer les sessions de fond qui retiennent deja le device |
| timeouts IN au stade `probe` | attendu tant qu'aucune trame OUT n'a encore active de session |

## Inconnues

- Correlation partielle: la recommandation finale de rebinding reste a fermer. La campagne prouve la viabilite pratique du bypass, pas encore le meilleur couple driver/deploiement.
- Correlation partielle: il reste a comparer, sur un binding moderne force, si un flush ou un profil de timeout specifique est necessaire pour reproduire l'environnement observe.

## Implications pratiques

- Le seuil de reouverture du noyau remonte fortement: tant que le user-mode sait atteindre `probe -> handshake -> read -> live -> import`, le sujet principal n'est plus la reproduction d'une ABI kernel proprietaire.
- L'ordre de diagnostic rationnel devient: enumeration et binding visibles, alimentation du boitier, exclusivite USB, probe read-only, handshake exact, lecture connue, puis seulement reouverture du transport profond si un palier casse de facon reproductible.

## Sources amont

- ORIG-003
- DOC-011
- NOTE-009
- REP-001
- REP-002