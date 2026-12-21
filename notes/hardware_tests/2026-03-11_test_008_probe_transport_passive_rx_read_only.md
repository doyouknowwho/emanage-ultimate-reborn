# Test 008 - Probe transport passive RX read-only

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: `rx-timeout`.

## Objectif
- Verifier si le boitier emet deja un flux RX autonome exploitable juste apres l'ouverture USB, sans aucun `A0` emis par le client moderne.

## Safety mode
- `read-only`

## Preconditions
- Transport PyUSB operationnel avec sequence vendor init USBXpress deja integree.
- Endpoints bulk resolves en `0x81` IN et `0x01` OUT.
- Aucune trame OUT applicative autorisee.

## Script / logiciel de test
- Commande: `python rebuild_client/run_probe_transport.py --timeout-ms 500 --max-frames 24 --idle-timeouts 6`

## Observations
- Device detecte: `VID=0d89`, `PID=0301`, produit `e-Manage2 USB Device`, fabricant `Silicon Labs`, numero de serie `0001`.
- `writes_attempted = 0`
- `frames = []`
- `idle_timeouts_observed = 6`
- `status = rx-timeout`
- `closed = true`

## Conclusion
- Dans le backend moderne actuel, aucune trame RX autonome n'a ete observee juste apres l'ouverture USB seule.
- Cela contredit l'hypothese d'un monitor immediatement visible sans etape session cote client.
- La suite logique etait de tester le meme drain passif apres `connect`, puis apres `short poll`.

## Compte rendu de test
- Test utile pour separer `presence physique du flux boitier` et `visibilite effective dans notre pile moderne`.