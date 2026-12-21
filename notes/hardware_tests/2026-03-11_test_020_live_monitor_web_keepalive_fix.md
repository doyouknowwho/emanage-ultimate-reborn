# Test 020 - Live monitor web keepalive fix

## Statut
- Execution live sur boitier alimente, moteur allume.
- Resultat final: `ok` avec flux RPM HTML qui depasse largement le burst initial de 30 echantillons.

## Objectif
- Verifier si le plateau observe a `30` points venait d'une limite UI ou d'un arret du flux live cote backend.
- Valider un mecanisme de relance du poll live pour garder le monitor HTML actif dans le temps.

## Safety mode
- `guarded-write`

## Preconditions
- La premiere version du monitor HTML affichait correctement le RPM, mais le compteur restait bloque a `30` echantillons.
- Le front-end n'imposait pas cette limite: la fenetre glissante etait deja reglee a `90` points.

## Script / logiciel de test
- Commande serveur: `python rebuild_client/run_live_monitor_web.py --selector 1 --timeout-ms 1000 --port 8765`
- Verification locale: lecture repetee de `http://127.0.0.1:8765/state`

## Observations
- Avant correction, le backend restait en etat `streaming`, mais `sample_count` stagnait a `30`.
- Cause retenue: absence de re-emission du poll live apres extinction du premier burst de trames `A2 08`.
- Correctif applique: sur inactivite RX, le worker re-emet un poll etendu `selector = 1` et publie aussi les trames `cmd0 = 0x08` intercalees non encore diffusees.
- Validation live apres redemarrage du serveur:
- premiere mesure: `sample_count = 474`, `rpm = 868`, `status = streaming`
- seconde mesure environ 3 secondes plus tard: `sample_count = 947`, `rpm = 861`, `status = streaming`
- Le flux HTML n'est donc plus borne a `30` points et continue a se mettre a jour.

## Conclusion
- `30` n'etait pas une limite normale ou voulue de l'interface HTML.
- C'etait un symptome backend: le monitor ne faisait qu'exploiter le burst initial sans relancer le poll live.
- Le monitor web corrige tient maintenant le flux en continu et le compteur d'echantillons continue a croitre largement au-dela de `30`.

## Compte rendu de test
- Le dashboard HTML RPM est maintenant exploitable comme vrai monitor live continu, et non plus comme simple lecture d'un burst initial.