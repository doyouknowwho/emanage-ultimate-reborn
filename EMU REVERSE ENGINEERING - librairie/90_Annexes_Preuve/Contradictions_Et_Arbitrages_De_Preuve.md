# Contradictions_Et_Arbitrages_De_Preuve

## Objectif

Transformer les contradictions deja tranchees en regles operatoires de relecture, afin qu'aucun lot technique ne reintroduise un modele invalide sans preuve primaire nouvelle.

## Perimetre

- Lot: W06
- Contradictions couvertes: CTD-001 a CTD-011
- Couches touchees: protocole, transport legacy, formats offline, mapping, seuil kernel
- Inclus: enonces retenus, effet pratique, seuils de reouverture
- Exclu: fermeture de nouveaux gaps `B0/C0`, capture `selector = 1`, detail firmware hors corpus courant

## Faits etablis

- Confirme: le packet model utile est `[Type][Length][Cmd0][Cmd1][Data][Checksum]` avec `Length` sur un octet et checksum additif simple.
- Confirme: les signatures `A0 xx 03` observees en terrain sont d'abord des longueurs de trame de serializers, pas une proliferation d'opcodes metier.
- Confirme: `EmgUsb.dll` reste un shim mince au-dessus de `SiUSBXp.dll`; le framing, la session et le scheduling restent dans `eManagerII.exe`.
- Confirme: le snapshot disque `EM2` n'est pas le writer USB, et les blobs `1E/04` agreges de longueur `2581` ne valent pas preuve contre le mapping ferme.
- Correlation partielle: la couche kernel legacy reste bornee et non rouverte tant qu'aucun symptome concret n'apparait sur un prototype moderne.

## Mecanismes/Structures

| Zone d'arbitrage | Contradictions tranchees | Enonce retenu | Effet pratique |
|---|---|---|---|
| Packet model | CTD-001, CTD-002, CTD-003 | trame utile a six champs, `Length` sur un octet, checksum additif | tout parseur ou generateur doit valider la longueur totale et recalculer la somme modulo `256` |
| Families `Cmd0 = 03` | CTD-004 | l'octet variable apres `A0` est majoritairement une longueur totale de trame | les traces doivent etre classees par serializer et taille avant toute lecture metier |
| Shim legacy | CTD-005, CTD-006, CTD-007 | `EmgUsb.dll` delegue a USBXpress, les timeouts vivent en TLS, `EMGUSB_Open` peut echouer autrement que par `-1` | un client moderne peut viser un transport user-mode simple sans cloner l'ABI interne du shim |
| Persistance offline | CTD-008, CTD-010 | `EM2` suit un modele disque local distinct du writer USB; certains aggregates capture sont a exclure | la projection read-side et les save-diffs restent prioritaires pour fermer les regions `EM2` |
| Routage non capture | CTD-009 | `B0/C0` sont fermes statiquement mais pas encore observes en terrain | aucun document ne doit les presenter comme capture-backed avant acquisition dediee |
| Seuil kernel | CTD-011 | la couche driver profonde reste archivee tant qu'aucun symptome live n'impose sa reouverture | la migration moderne reste centree sur `WinUSB` ou `libusbK` jusqu'a preuve contraire |

Un arbitrage ne doit etre reouvert que par une preuve primaire de niveau egal ou superieur. Une synthese historique, une intuition de reverse ou une divergence d'implementation ne suffit pas a elle seule.

## Inconnues

- Correlation partielle: `CTD-009` restera suspendue jusqu'a la premiere capture `B0/C0` propre.
- Correlation partielle: `CTD-011` ne pourra etre durci qu'apres une validation live du client moderne sur transport Windows x64.
- Hypothese de travail: `INC-001`, `INC-002` et `INC-009` sont les voies les plus probables de reouverture partielle, car elles touchent respectivement le poll etendu, le write-side et le transport moderne.

## Implications pratiques

- Toute regression documentaire ou logicielle qui reintroduit un `LEN_LE` sur deux octets, un checksum negatif ou un `EmgUsb.dll` coeur protocolaire doit etre traitee comme une erreur de base.
- Les futurs travaux doivent d'abord chercher une preuve contradictoire, puis mettre a jour cette annexe et le registre avant de retoucher `20_Transport_Legacy`, `30_Protocole_EMU`, `40_Formats_Offline` ou `50_Mapping_UI_Runtime_Fichier`.

## Sources amont

- Registre_des_Contradictions.md
- Registre_des_Sources.md
- Matrice_Claims.md
- GHI-004
- GHI-006
- GHI-007
- CAP-001
- NOTE-003
- NOTE-004
- DOC-011