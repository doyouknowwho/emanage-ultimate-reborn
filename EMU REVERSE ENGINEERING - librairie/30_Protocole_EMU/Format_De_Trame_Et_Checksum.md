# Format_De_Trame_Et_Checksum

## Objectif

Fixer le packet model reel du protocole EMU utile a W01, avec sa longueur, son checksum et ses exemples de terrain les plus stables.

## Perimetre

- Champ couvert: structure des paquets, machine d'assemblage RX, familles vues en capture A0/A1, requalification des signatures `A0 xx 03`
- Hors perimetre: semantique complete de tous les payloads, bootloader, familles B et C en situation reelle

## Faits etablis

- Confirme: le parser RX valide une trame sous la forme `[Type][Length][Cmd0][Cmd1][Data][Checksum]`.
- Confirme: `Length` est un octet et couvre la trame complete, checksum inclus.
- Confirme: le checksum est `sum(frame[0..Length-2]) mod 256`.
- Confirme: la capture normale montre `A0` en OUT et `A1` en IN; le parser accepte aussi `A2`, `B1`, `B2`, `C1`, `C2` cote reception.
- Confirme: les octets `0x49`, `0x47`, `0x56` et voisins vus dans `A0 xx 03` sont majoritairement des longueurs de trame, pas des opcodes autonomes.

## Mecanismes/Structures

### Champs de trame

| Offset | Sens |
|---:|---|
| `0` | `Type` |
| `1` | `Length` total de la trame |
| `2` | `Cmd0` |
| `3` | `Cmd1` |
| `4 .. Length-2` | `Data` |
| `Length-1` | `Checksum` additif |

### Lecture du parser RX

| Etat du parser | Effet observe |
|---|---|
| `0` | attend un type RX parmi `A1/A2/B1/B2/C1/C2` |
| `1` | lit `Length` et initialise la cible de fin de trame |
| `2` et `3` | absorbe `Cmd0` puis `Cmd1` |
| `>= 4` | additionne les octets jusqu'au dernier, puis compare le checksum calcule au checksum lu |

### Exemples simples

| Trame | Verification |
|---|---|
| `A0 05 06 00 AB` | `A0 + 05 + 06 + 00 = AB` |
| `A1 05 06 80 2C` | `A1 + 05 + 06 + 80 = 2C` |
| `A0 07 04 00 1E 03 CC` | `A0 + 07 + 04 + 00 + 1E + 03 = CC` |
| `A1 08 06 80 1E 03 04 54` | somme des sept premiers octets egale `54` |

### Requalification des `Cmd0 = 03`

- Confirme: dans les captures, des sequences telles que `A0 49 03 ...`, `A0 47 03 ...` ou `A0 56 03 ...` ne designent pas une famille de commande distincte.
- Confirme: l'octet variable est la longueur totale de la trame, ce qui explique la dispersion observee sans multiplier artificiellement les opcodes metier.

## Inconnues

- Correlation partielle: le parser accepte statiquement B et C cote RX, mais W01 n'a aucune capture de terrain pour confirmer leur forme utile.

## Implications pratiques

- Un client moderne doit traiter `Length` comme une taille totale de paquet et non comme une longueur de payload sur deux octets.
- Toute implementation qui repose sur une somme nulle negative ou sur des `A0 xx 03` consideres comme opcodes autonomes produira des interpretations fausses de la capture et du binaire.

## Sources amont

- GHI-004
- CAP-001
- NOTE-001
- NOTE-002