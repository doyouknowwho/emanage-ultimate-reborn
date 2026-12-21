# Serializer_Write_Cmd0_03_Et_Dispatch_A0_B0_C0

## Objectif

Fermer, par lecture statique de la decompilation, la forme canonique de la trame d'ecriture `Cmd0 = 03` et son dispatch `A0/B0/C0`, sans attendre une capture write terrain. Ce document derive la recette d'emission cote ecriture (build de trame, source des donnees, checksum) et nomme ce qui reste a confirmer par une seule capture write/readback.

## Perimetre

- Lot: W08 (write-side, derivation code-backed)
- Claims couverts: PRO-010, PRO-011, PRO-012
- Claims corrobores: MAP-002, SCN-003, FMT-003
- Inclus: builder de trame write, dispatch par plage de page, source des octets de payload, endianness, machine a etats d'export, opcodes RX d'acquittement
- Exclu: byte-identite finale validee sur boitier (reservee a une capture write/readback), trame exacte du `map clear`, semantique fine du cluster `1E 03..05`

## Faits etablis

- Confirme (code): le builder write `FUN_0042f410` ecrit `[type][len][03][00][page][subpage][data...][checksum]`; `len = datalen + 7`; le `cmd1` requete est toujours `0x00`.
- Confirme (code): le checksum `FUN_004316f0` est la somme additive modulo `256` des octets `[0 .. len-2]`, stockee en `[len-1]`; il lit la longueur a l'offset `+1`. Identique au chemin de lecture.
- Confirme (code): les cellules de donnees sont des mots `16 bits` byte-swappes par `FUN_00430490` (`(byte)<<8 | >>8`), soit big-endian sur le fil. `FUN_00430490` est la meme fonction partagee par les serializers read-side.
- Confirme (code): le dispatch d'ecriture `FUN_0042dda0` choisit le type de trame et le buffer EM2 source par plage de page: `0x00..0x1E` -> type `A0`, `0x1F..0x25` -> type `B0`, `0x26..0x28` -> type `C0`.
- Confirme (code): les familles `B0` et `C0` disposent de builders complets (`FUN_004318d0` pose `*p = 0xb0`, `FUN_00432090` pose `*p = 0xc0`), structurellement identiques au builder `A0` au type pres. La verite `B0/C0` est donc desormais code-backed, et non plus seulement statique-routee.
- Confirme (code): l'export "Export data to main unit" est une machine a etats pilotee par acquittement RX, pas une boucle synchrone; chaque ACK declenche la trame suivante.
- Correlation partielle: les opcodes RX d'acquittement `0x20` (map write OK), `0x21` (compare OK), `0x23` (map clear) sont enregistres dans la table de dispatch `FUN_0042ca90`, mais leur semantique fine est deduite des chaines de log Tx/Rx, leurs corps etant replies dans des labels non exportes.

## Mecanismes/Structures

### Trame d'ecriture (recette de remplissage)

```
offset  champ       valeur
+0      type        0xA0 | 0xB0 | 0xC0  (selon plage de page, voir dispatch)
+1      length      6 (en-tete) + datalen + 1 (checksum) = datalen + 7
+2      cmd0        0x03   (write ; 0x04 = read ; 0x05 = compare)
+3      cmd1        0x00   (constant cote requete, pas d'opcode begin/commit)
+4      page        index de page
+5      subpage     index de sous-page
+6..    data        datalen octets, mots 16 bits byte-swappes (FUN_00430490)
[len-1] checksum    somme(octets[0..len-2]) & 0xFF
```

Pour une ligne de map de 16 cellules: `datalen = 0x20` (32) -> `len = 0x27` (39) -> signature de tete `A0 27 03 ...`, coherente avec la famille `A0 27 03` observee en capture (SCN-001). `datalen` n'est pas toujours `0x20`: `FUN_0042f020` route vers des serializers de tailles differentes selon la sous-page (header/aux), donc la signature de longueur varie par sous-page.

### Dispatch d'ecriture par plage de page (`FUN_0042dda0`)

| Plage de page | Type trame | Builder | Buffer EM2 source | Sous-systeme |
|---|---|---|---|---|
| `0x00..0x1E` | `0xA0` | `FUN_0042f410` | `comm + 0x40` | e-manage (principal) |
| `0x1F..0x25` | `0xB0` | `FUN_004318d0` | `comm + 0x44` | v-manage |
| `0x26..0x28` | `0xC0` | `FUN_00432090` | `comm + 0x48` | f-manage |

Le sous-dispatch sous-page -> serializer + offset dans le buffer EM2 est porte par `FUN_0042f020` (lecture des cellules) et reutilise les memes familles de serializers que la projection read-side. La projection EM2 read-side deja fermee s'inverse donc directement en payload write.

### Initialisations one-shot avant build (etat local, pas une trame separee)

`FUN_0042dda0` applique, pour certaines sous-pages 0, une preparation de flags lue depuis l'INI avant la serialisation:

| (page, subpage) | Action | Cible |
|---|---|---|
| `(0x01, 0x00)` | lit `Option/reserve0` et `Option/airflow_average` | flags a `buffer+0xce` |
| `(0x25, 0x00)` | lit `Valve Timing Control/airflow_average` et `/Duty_Out` | flags a `buffer+0x34` (v-manage) |
| `(0x28, 0x00)` | lit `Valve Timing Control/airflow_average` | flags a `buffer+0x34` (f-manage) |

Aucune trame d'initialisation `1E/01` distincte n'apparait dans ce chemin d'emission; l'init `1E/01` documentee cote save-diff (FMT-004) est un effet de persistance locale, pas un opcode write separe.

### Machine a etats d'export

| Etape | Fonction | Role |
|---|---|---|
| Entree write | `FUN_0042be20` | pose le mode write (`comm+0xa8 = 2`), calcule le total de trames (`FUN_0042e7b0`), arme l'iterateur |
| Iterateur page/subpage | `FUN_0042e8f0` | parcourt `0x00..0x1E`, puis `0x1F..0x25`, puis `0x26..0x28`, gate par les bits de groupe a `comm+0x380`; nb de sous-pages par page lu dans la table `DAT_004dba00` |
| Build + enqueue | `FUN_0042dda0` -> `FUN_0042c4f0` | construit la trame puis l'enfile dans la file TX |
| Emission | `FUN_0042c5d0` -> `FUN_0042c660` -> `EMGUSB_Write` | thread TX, ecrit les octets bruts (gere les writes partiels) |
| Avance sur ACK | table `FUN_0042ca90` | `0x20`/`0x21`/`0x23` rappellent `FUN_0042e890` et derives pour emettre la trame suivante |

### Table des sous-pages (dumpee du binaire, base `0x400000`)

- `DAT_004dba00` pages `0x00..0x1E`: `[1,10,18,18,1,1,18,18,19,9,18,18,1,1,2,18,18,18,19,7,3,3,1,1,0,0,1,1,1,1,19]` (pages `0x18` et `0x19` = 0, donc sautees)
- `DAT_004dba7c` pages `0x1F..0x25`: `[18,18,18,18,3,3,3]`
- `DAT_004dba98` pages `0x26..0x28`: `[18,18,8]`

## Inconnues

- Correlation partielle: la byte-identite de la sequence produite par le serializer inverse n'est pas encore validee contre une capture write/readback reelle; c'est la coche de confirmation restante, pas un mystere de structure.
- Inconnue: la trame exacte du `map clear` (cmd0/cmd1 et presence de payload) reste repliee dans le label non exporte `LAB_0042dad0`; non lisible statiquement a ce stade.
- Correlation partielle: la semantique fine des opcodes RX `0x21`/`0x23` est deduite des chaines de log, pas de la lecture du corps des handlers.
- Correlation partielle: le mapping fin offset EM2 -> sous-page pour les payloads de taille `!= 0x20` (cas header/aux) demande un recoupement avec le projecteur read-side.

## Implications pratiques

- Un client moderne peut implementer `build_map_write_frame(page, subpage, data)` en miroir exact de `build_map_read_frame`, avec `cmd0 = 0x03`, `cmd1 = 0x00`, payload byte-swappe par mot et checksum additif; aucun envoi materiel n'est requis pour ecrire et tester ce builder hors-ligne.
- La projection EM2 read-side deja codee s'inverse pour produire le payload write; il n'y a pas de serializer a reinventer, seulement a miroiter.
- Le support `B0` (v-manage) et `C0` (f-manage) est desormais derivable du code: meme builder, type different, buffer EM2 different; l'absence de capture B0/C0 ne bloque plus la connaissance de leur format, seulement sa confirmation terrain.
- L'emission write doit rester pilotee par ACK (une trame par acquittement) et ne pas presumer un envoi en rafale libre; le mode write doit rester previsualise/bloque tant que la capture de confirmation n'est pas faite.

## Sources amont

- GHI-008
- GHI-003
- GHI-004
- GHI-005
- CAP-001
- DOC-006
- INC-002
- INC-004
