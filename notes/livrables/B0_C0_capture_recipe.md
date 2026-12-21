# Recette de capture cible B0/C0

Date: 2026-03-10
But: obtenir une capture USB qui montre au moins une vraie requete hote en famille `B0` ou `C0`, idealement sur `v-manage` (`map index = 37`) puis `f-manage` (`map index = 40`).

## Verdict sur l'existant

- Aucune capture du workspace ne montre aujourd'hui de trafic `B0/C0` reel.
- Les familles observees dans la capture utile restent `A0 05 06`, `A0 07 04`, `A0 27 03`, `A0 08 06` et quelques variantes `A0 xx 03`.
- Les faux positifs `b0` ou `c0` vus dans certains CSV viennent d'octets de payload ou de checksum, pas du byte de type transport.
- Les labels UI `3200..` et `3000+index` sont charges depuis `e-manage2US.txt` ou `e-manage2JP.txt`, pas depuis une string table PE.

## Preuves workspace

- Capture principale analysee: `captures_usb/Capture_USB_09032026_emu_only.pcapng`
- Rapport derive: `notes/archive/usb_analysis_raw/emu_usb_report.md`
- Synthese humaine: `notes/livrables/usb_capture_human.md`
- Transcript corrige: `notes/transcripts/Capture_USB_09032026.phrases.absolute.md`

## Critere de succes

La capture est validee si l'un des motifs suivants apparait en tete de trame hote:

- `b0 ?? ??`
- `c0 ?? ??`

et idealement avec une reponse device dans une des familles:

- `b1`, `b2`
- `c1`, `c2`

Le point cle est le premier octet du paquet USB bulk OUT ou bulk IN, pas un octet interne de payload.

## Priorite 1: scenario `v-manage` (`map index = 37`, transport `B0`)

Raison: c'est la cible la plus petite. Le serializer connu n'expose que trois sous-pages normales.

Sous-pages attendues:

- `0 = vehicle`
- `1 = throttle`
- `2 = MAP SELECT`

Actions recommandees:

1. Demarrer Wireshark ou USBPcap avant de brancher le boitier.
2. Lancer `eManagerII.exe` avec le boitier et le module `v-manage` reellement presents/en ligne.
3. Si une boite de dialogue propose `Import data from e-manage Ultimate and v-manage ?`, cliquer `OK`.
4. Une fois l'import termine, naviguer explicitement dans l'arbre ou l'UI vers `v-manage` puis ouvrir dans cet ordre:
   - `vehicle`
   - `throttle`
   - `MAP SELECT`
5. Laisser 1 a 2 secondes de pause sur chaque page pour isoler les requetes de lecture.
6. Modifier une valeur reversible et sans risque sur une seule page.
7. Lancer `Compare` depuis ce contexte si disponible.
8. Lancer ensuite `Export data to main unit` depuis ce meme contexte.
9. Revenir a la valeur d'origine si une modification a ete faite.

Actions a eviter lors de la premiere passe:

- `Locking the v-manage main unit`
- `Unlocking the v-manage main unit`
- `Deleting v-manage setting data`
- toute mise a jour firmware

Motif attendu si le scenario reussit:

- requete hote `B0 ...`
- eventuelle reponse `B1 ...` ou `B2 ...`

## Priorite 2: scenario `f-manage` (`map index = 40`, transport `C0`)

Si `v-manage` n'est pas disponible ou reste muet, passer a `f-manage`.

Sous-pages attendues:

- `0 = vehicle`
- `1 = throttle`
- `2 = MAP SELECT`
- `3 = A/F Target`
- `4 = A/F Sensor Table`
- `5 = A/F Sensor Table`
- `6 = A/F Sensor Table`
- `7 = O2 Sensor Table`

Actions recommandees:

1. Demarrer une nouvelle capture propre.
2. Ouvrir `f-manage` dans l'UI.
3. Parcourir dans cet ordre:
   - `vehicle`
   - `throttle`
   - `MAP SELECT`
   - `A/F Target`
   - `A/F Sensor Table`
   - `O2 Sensor Table`
4. Laisser 1 a 2 secondes entre chaque page.
5. Modifier une seule valeur reversible si possible sur `A/F Target` ou `A/F Sensor Table`.
6. Lancer `Compare`, puis `Export data to main unit`.

Motif attendu si le scenario reussit:

- requete hote `C0 ...`
- eventuelle reponse `C1 ...` ou `C2 ...`

## Conseils de capture

- Faire une capture par scenario, pas une longue session mixte.
- Noter les timestamps manuellement au format `HH:MM:SS` pour chaque clic important.
- Garder une pause courte mais visible entre navigation, compare et export.
- Eviter les manipulations sur des cartes A0 classiques dans la meme session, sinon le bruit `A0 07 04` et `A0 27 03` dominera de nouveau.
- Si un prompt d'import apparait au lancement, noter exactement son texte et l'action choisie.

## Post-tri rapide

Des la capture terminee, verifier dans les paquets bulk:

- premier octet host OUT = `b0` ou `c0`
- premier octet device IN = `b1`, `b2`, `c1` ou `c2`

Si rien n'apparait:

- verifier que le module `v-manage` ou `f-manage` etait vraiment detecte par le logiciel
- recommencer avec une session plus courte et uniquement la navigation vers le module cible
- tester `Import from main unit` puis ouverture immediate des pages ciblees avant tout autre travail A0

## Conclusion pratique

Le meilleur pari est `v-manage` d'abord: trois sous-pages seulement, prompt d'import deja observe dans les transcripts, et surface de bruit nettement plus faible que `f-manage`.