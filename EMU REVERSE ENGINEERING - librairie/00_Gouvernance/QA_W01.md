# QA W01

## Objectif

Verifier que le lot W01 livre une base finale exploitable pour le transport legacy et le protocole A0, sans masquer les zones encore ouvertes.

## Perimetre

- Lot controle: W01
- Dossiers controles: `20_Transport_Legacy`, `30_Protocole_EMU`
- Claims vises: TRN-001 a TRN-005, PRO-001 a PRO-007
- Exclusions imposees: pas de prose definitive sur B0 C0 terrain, selector `1` du poll etendu non capture, bootloader hors lot

## Faits etablis

- Confirme: les chapitres W01 sont rediges depuis une page blanche a partir des claims, contradictions et preuves repertoriees en gouvernance.
- Confirme: la separation par couche est respectee; le transport legacy, le framing protocolaire, l'automate A0 et les bornes RX ne sont pas fusionnes dans un document unique.
- Confirme: les contradictions critiques du lot restent visibles dans la prose finale, en particulier le format de trame, le checksum additif, la requalification de `A0 xx 03` et le role mince de `EmgUsb.dll`.
- Confirme: les documents W01 couvrent le chemin utile a un remplacant moderne lecture seule, de l'ouverture legacy jusqu'au scheduling des `A0 07 04`.

## Controles QA

- Confirme: `20_Transport_Legacy` couvre le shim `EMGUSB_*`, la couche `SI_*`, le package driver et le seuil de reouverture du sujet kernel.
- Confirme: `30_Protocole_EMU` couvre le format `[Type][Length][Cmd0][Cmd1][Data][Checksum]`, le checksum additif, la session normale `A0 -> A1`, le poll court et etendu, puis la conversion d'une reponse `A1 08 06` en rafale de `A0 07 04`.
- Confirme: les sujets differes restent etiquetes comme gaps et non comme faits clos: `selector = 1`, upload `Cmd0 = 03` canonique, validation live Windows x64.

## Inconnues

- Hypothese de travail: le comportement capture-backed de `A0 08 06 00 40 64 01 ck` reste a acquerir.
- Hypothese de travail: le chemin write-side `Cmd0 = 03`, surtout sur `page 01` et le cluster `1E 03..05`, n'est pas ferme par W01.
- Hypothese de travail: un prototype WinUSB ou libusbK doit encore valider sur materiel reel l'equivalence pratique de l'ouverture, des timeouts et d'un eventuel `flush` initial.

## Implications pratiques

- W02 peut maintenant s'appuyer sur un vocabulaire stable pour la lecture et la projection des pages A0 dans `EM2`.
- W03 pourra decrire `eManagerII.exe` sans reexpliquer la pile transport ni le packet model.

## Sources amont

- Plan_de_Lots.md
- Matrice_Claims.md
- Registre_des_Sources.md
- Registre_des_Contradictions.md
- Backlog_Inconnues.md