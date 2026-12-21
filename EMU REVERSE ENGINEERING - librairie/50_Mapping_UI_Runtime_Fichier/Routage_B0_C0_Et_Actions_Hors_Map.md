# Routage B0 C0 Et Actions Hors Map

## Objectif

Borner proprement les groupes `31..40`, en separant ce qui est deja prouve statiquement sur `B0/C0` de ce qui reste a fermer par capture terrain.

## Perimetre

- Lot: W04
- Claim couvert: MAP-002
- Inclus: dispatch `B0/C0`, strides runtime, cas dedies `v-manage` et `f-manage`, reserve explicite sur les actions UI hors sous-pages normales
- Exclu: validation USB live des familles `B0/C0`, workflows firmware et protection, comparaison exhaustive avec toutes les boites de dialogue

## Faits etablis

- Confirme: `FUN_00431830` route `31..37` vers la banque `B0`; `FUN_00432030` route `38..40` vers la banque `C0`.
- Confirme: `31..34` et `38..39` reutilisent le meme serializer `FUN_004320e0`, mais pas la meme organisation runtime: stride `0x164` cote `B0`, stride `0x168` cote `C0`.
- Confirme: `35..36` utilisent un serializer trois sous-pages `FUN_00431920`; `37` utilise `FUN_004319e0`; `40` utilise `FUN_004321a0`.
- Confirme: les sous-pages `v-manage` normales se limitent a `0..2`, alors que `f-manage` en ferme `0..7` avec un routage hybride vers `60..62`, `3104`, `142` et `143`.
- Correlation partielle: aucune capture actuelle du workspace ne montre encore un premier octet de trame `B0`, `B1`, `B2`, `C0`, `C1` ou `C2`; W04 ferme donc un routage statique, pas un scenario terrain.

## Mecanismes/Structures

### Vue d'ensemble par groupe

| Map index | Groupe UI | Banque | Base runtime | Sous-pages normales | Serializer dominant |
|---|---|---|---|---|---|
| `31..34` | `IN Valve Timing MAP`, `IN Valve Timing Adjustment MAP`, `EX Valve Timing MAP`, `EX Valve Timing Adjustment MAP` | `B0` | `base + 0x18 + (index - 31) * 0x164` | `0..17` | `FUN_004320e0` |
| `35..36` | `VVTL MAP`, `VTEC MAP` | `B0` | `base + 0x5E0` | `0..2` | `FUN_00431920` |
| `37` | `v-manage` | `B0` | `base + 0x06` | `0..2` | `FUN_004319e0` |
| `38..39` | `A/F Target value MAP`, `A/F Target value Adjustment MAP` | `C0` | `base + 0x78 + (index - 38) * 0x168` | `0..17` | `FUN_004320e0` |
| `40` | `f-manage` | `C0` | `base + 0x00` | `0..7` | `FUN_004321a0` |

Le partage `FUN_004320e0` est important. Il explique pourquoi les familles `31..34` et `38..39` reemploient le meme bloc de libelles `3130..3147` tout en changeant de banque transport.

### Serializer partage `FUN_004320e0`

Le dispatcher commun `FUN_004320e0` borne clairement les sous-pages `0..17`:

| Subpage | Libelle UI | Payload | Longueur write totale | Regle |
|---|---|---:|---:|---|
| `0` | `ROM Scale` | `0x20` | `0x27` | copie `rev16` d'un axe complet |
| `1` | `Load Column type/scale` | `0x42` | `0x49` | mot `rev16` puis bloc `rev32` |
| `2..17` | `Map Data 01..16` | `0x10` | `0x17` | ligne compacte de `16` octets |

Deux bornes ressortent de ce tableau:

- `3148 = Other control information` n'entre pas dans ce serializer `B0/C0` partage, alors qu'il existe pour plusieurs familles `A0`;
- la signature `0x49` garde ici le meme sens pratique qu'en `A0`: page d'echelle, pas opcode metier autonome.

### Cas special `37 = v-manage`

`FUN_004319e0` ferme trois sous-pages normales et leurs offsets internes:

| Subpage | Libelle UI | Offset runtime relatif | Serializer | Payload | Longueur write totale |
|---|---|---:|---|---:|---:|
| `0` | `vehicle` | `+0x00` | `FUN_00431a40` | `0x3E` | `0x45` |
| `1` | `throttle` | `+0x3E` | `FUN_004323f0` | `0x0A` | `0x11` |
| `2` | `MAP SELECT` | `+0x48` | `FUN_00432450` | `0x02` | `0x09` |

Les textes `63`, `64`, `65` (`Locking`, `Unlocking`, `Deleting`) restent hors de ce chemin. Ils doivent etre traites comme actions ou boites de dialogue separees, pas comme de simples sous-pages `B0`.

### Cas special `40 = f-manage`

`FUN_004321a0` est plus riche et ferme huit sous-pages:

| Subpage | Libelle UI | Offset runtime relatif | Serializer | Payload | Longueur write totale |
|---|---|---:|---|---:|---:|
| `0` | `vehicle` | `+0x06` | `FUN_004322e0` | `0x42` | `0x49` |
| `1` | `throttle` | `+0x48` | `FUN_004323f0` | `0x0A` | `0x11` |
| `2` | `MAP SELECT` | `+0x52` | `FUN_00432450` | `0x02` | `0x09` |
| `3` | `A/F Target` | `+0x54` | `FUN_00432470` | `0x22` | `0x29` |
| `4` | `A/F Sensor Table` | `+0x348` | copie directe | `0x28` | `0x2F` |
| `5` | `A/F Sensor Table` | `+0x370` | `FUN_00432590` | `0x28` | `0x2F` |
| `6` | `A/F Sensor Table` | `+0x398` | `FUN_00432590` | `0x28` | `0x2F` |
| `7` | `O2 Sensor Table` | `+0x3C0` | bloc mixte | `0x30` | `0x37` |

Le cas `40` montre que le texte UI `f-manage` n'est pas un simple miroir de la topologie transport. Les labels `136..145` servent a la fois de vocabulaire de workflow et de reservoir de noms de pages.

## Inconnues

- Hypothese de travail: la premiere capture `B0/C0` reelle confirmera ou corrigera le timing exact des requetes `Import`, `Compare` et `Export` sur `v-manage` puis `f-manage`.
- Correlation partielle: les conditions runtime qui activent chaque banque sont bornees par l'iterateur, mais pas encore illustrees par une session hardware dediee.
- Correlation partielle: plusieurs textes `f-manage` (`136..145`) et les actions `v-manage` `63..65` restent hors du perimetre des sous-pages serializees.

## Implications pratiques

- Un client moderne peut deja pre-router `31..37` vers des requetes `B0` et `38..40` vers des requetes `C0`, a condition de garder ces chemins derriere une validation hardware explicite.
- Les serializers partages peuvent etre factorises: `FUN_004320e0` pour les cartes `16x16`, `FUN_00431920` pour `VVTL/VTEC`, et des packers dedies pour `v-manage` et `f-manage`.
- Les actions UI hors map doivent rester hors du modele `page/subpage` tant qu'aucune preuve supplementaire ne les relie a un transport similaire.

## Sources amont

- CAP-001
- DOC-002
- DOC-006
- NOTE-005
- ORIG-002