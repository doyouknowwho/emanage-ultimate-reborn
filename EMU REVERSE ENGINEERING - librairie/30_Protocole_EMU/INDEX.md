# 30_Protocole_EMU

## Objectif

Fixer le packet model et le chemin `A0` utile a un remplacant moderne, puis consigner ce que W07 ajoute sur `A0 08`, le poll etendu et le premier flux live `A2 08` observe sur boitier reel.

## Perimetre

- Lots: W01, W07 puis W08
- Claims couverts: PRO-001 a PRO-012
- Inclus: format de trame, checksum, session normale `A0 -> A1`, poll court et etendu, scheduling des lectures `A0 07 04`, lecture explicite `A0 08`, bornes minimales du dispatch RX, builder write `Cmd0 = 03` et dispatch `A0/B0/C0` derives du code
- Exclu: byte-identite write validee sur boitier, fermeture semantique de `selector = 1`, bootloader, trame exacte du `map clear`

## Faits etablis

- Confirme: le paquet utile suit la forme `[Type][Length][Cmd0][Cmd1][Data][Checksum]` avec une longueur sur un octet.
- Confirme: le checksum est additif modulo `256` sur tous les octets precedents.
- Confirme: la session de terrain normale emet `A0` et recoit `A1`; les familles `B` et `C` restent presentes statiquement mais non capturees.
- Confirme: l'automate minimal utile est `detect/open -> connect -> handshake -> poll -> scheduling des lectures map`.
- Confirme: le premier declencheur live non nul prouve sur boitier reel est le poll etendu, pas le short poll seul.
- Confirme: la lecture explicite `A0 08` existe bien comme requete/reponse, mais la fenetre testee reste nulle et ne remplace pas le flux `A2 08` observe apres activation live.

## Mecanismes/Structures

| Document | Sujet principal | Claims fermes |
|---|---|---|
| `Format_De_Trame_Et_Checksum.md` | framing, longueur, checksum et requalification des `A0 xx 03` | PRO-001, PRO-002, PRO-006 |
| `Session_A0_Minimale.md` | detection, ouverture, handshake, timeout et reprise | PRO-003, PRO-004 |
| `Polling_Et_Scheduling_Des_Lectures.md` | poll court, poll etendu, `A1 08 06`, `A0 08`, activation du live et trames intercalees | PRO-004, PRO-005, PRO-008, PRO-009 |
| `RX_Dispatch_Minimal_Et_Bornes_W01.md` | branches RX nommees, frontiere de W01 et utilite immediate pour le remplacant | PRO-007 |
| `Serializer_Write_Cmd0_03_Et_Dispatch_A0_B0_C0.md` | builder write Cmd0 03, dispatch A0/B0/C0 par plage de page, endianness partagee read/write, machine a etats d'export | PRO-010, PRO-011, PRO-012 |

## Inconnues

- Correlation partielle: le sens canonique du `selector = 1` du poll etendu reste ouvert, meme si son effet live est observe.
- Correlation partielle: le serializer `Cmd0 = 03` cote upload est derive du code (PRO-010 a PRO-012); sa byte-identite reste a confirmer par une capture write/readback, surtout sur `page 01` et `1E 03..05`.
- Correlation partielle: les familles `B0` et `C0` ont des builders code-backed mais ne sont pas encore observees en capture sur le fil.

## Implications pratiques

- Le socle `A0` suffit maintenant pour un client lecture, un monitor live et un import read-only, a condition de separer clairement `A0 08` explicite et flux `A2 08` post activation.
- Les couches suivantes peuvent reutiliser ce vocabulaire sans reouvrir les erreurs historiques sur le packet model, le checksum ou le role du poll etendu.

## Sources amont

- GHI-003
- GHI-004
- CAP-001
- NOTE-001
- NOTE-002
- NOTE-009
- DOC-003
- REP-001
- REP-002