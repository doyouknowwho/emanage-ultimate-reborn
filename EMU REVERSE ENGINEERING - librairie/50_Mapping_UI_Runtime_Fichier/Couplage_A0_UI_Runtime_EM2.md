# Couplage A0 UI Runtime EM2

## Objectif

Raccorder les cartes `A0` visibles dans l'UI a leurs serializers connus et aux regions runtime ou `EM2` deja fermees par les lots precedents.

## Perimetre

- Lot: W04
- Claims couverts: MAP-001
- Claims reutilises: FMT-002, FMT-004
- Inclus: `Parameter Setting`, famille recurrente `3130`, autres familles `A0` deja bornees, ancres field-level utiles a l'UI
- Exclu: serializer canonique d'upload `Cmd0 = 03`, fermeture des groupes `24/25`, preuve `B0/C0` terrain

## Faits etablis

- Confirme: pour les groupes `A0` fermes en W04, le `map index` sert aussi de numero de page utile cote serializer et projection `EM2`.
- Confirme: `Parameter Setting` (`index = 1`, `page = 0x01`) n'utilise pas une formule generique; chaque sous-page close renvoie vers une zone fixe et souvent discontinue du runtime.
- Confirme: les groupes `2, 3, 6, 7, 10, 11, 15, 16, 17, 30` partagent une meme famille de projection, ce qui explique la recurrence des libelles `ROM Scale`, `Load Column type/scale`, `Map Data 01..16` et `Other control information`.
- Confirme: les autres familles `A0` utiles se rabattent sur un petit nombre de formes deja fermees en W02: mono-bloc `0x40`, blocs contigus de `0x20`, ou pages composites `0E`, `14`, `15`, `17`.
- Confirme: deux ancres field-level relient deja proprement UI et fichier local: `01/08 Main Logger` et `1E/12 Upper T.P. Sampling`, avec une initialisation one-shot sur `1E/01` a ne pas oublier.
- Correlation partielle: les groupes `Trace`, `Water Temp Table` et `Intake Temp Table` restent hors couplage ferme `UI -> runtime -> EM2` dans l'etat actuel du corpus.

## Mecanismes/Structures

### `Parameter Setting` (`page 0x01`)

Le groupe `3001 = Parameter Setting` est le meilleur point d'ancrage W04 parce qu'il relie des textes UI simples a des bornes runtime fixes.

| Subpage | Libelle UI | Serializer | Payload | Longueur write totale | Region `EM2` |
|---|---|---|---:|---:|---|
| `0` | `Vehicle` | `FUN_0042fc10` | `0x4F` | `0x56` | `0x0080-0x00CE` |
| `1` | `Throttle` | `FUN_0042fd00` | `0x0A` | `0x11` | `0x00D6-0x00DF` |
| `2` | `CH Setting` | `FUN_0042fd70` | `0x1B` | `0x22` | `0x00E8-0x0102` |
| `3` | `Front Panel` | `FUN_0042fe60` | `0x6C` | `0x73` | `0x0106-0x0171` |
| `4` | `A/F Target` | `FUN_0042ff90` | `0x0E` | `0x15` | `0x0178-0x0185` |
| `5` | `I/J` | `FUN_00430000` | `0x4A` | `0x51` | `0x018A-0x01D3` |
| `6` | `IGN` | `FUN_004300f0` | `0x2C` | `0x33` | `0x01DC-0x0207` |
| `7` | `Map Select` | `FUN_004301f0` | `0x08` | `0x0F` | `0x0208-0x020F` |
| `8` | `Main Logger` | `FUN_00430220` | `0x0C` | `0x13` | `0x0218-0x0223` |
| `9` | `A/T Shift` | `FUN_00430270` | `0x10` | `0x17` | `0x022C-0x023B` |

Trois points importent plus que la liste brute:

- la page `01` contient des trous entre sous-pages; ce n'est pas un bloc dense de taille uniforme;
- les signatures `0x56`, `0x11`, `0x22`, `0x73`, `0x15`, `0x51`, `0x33`, `0x0F`, `0x13`, `0x17` decrivent surtout des longueurs de trame, pas des opcodes metier autonomes;
- `3110 = Trace` reste visible dans les ressources, mais n'entre pas dans la fermeture `page 01` de W04.

### Famille recurrente `3130..3148`

Les groupes suivants partagent la meme logique `A0`:

| Map index / page | Groupe UI | Base `EM2` |
|---|---|---:|
| `2 / 0x02` | `Airflow Adjustment Map` | `0x0244` |
| `3 / 0x03` | `Airflow Outout Map` | `0x04B0` |
| `6 / 0x06` | `Injector Adjustment Map 1` | `0x07B0` |
| `7 / 0x07` | `Injector Adjustment Map 2` | `0x0A1C` |
| `10 / 0x0A` | `A/F Target Map` | `0x1018` |
| `11 / 0x0B` | `Vehicle Speed Adjustment Map` | `0x1284` |
| `15 / 0x0F` | `Sub Injector Map` | `0x1614` |
| `16 / 0x10` | `Ignition Adjustment Map 1` | `0x1880` |
| `17 / 0x11` | `Ignition Adjustment Map 2` | `0x1AEC` |
| `30 / 0x1E` | `Data Sampling Map` | `0x2358` |

La regle de projection read-side est commune:

- `subpage 00` ecrit un bloc `rev16` de `0x20` octets a `base + 0x00`;
- `subpage 01` ecrit un mot `rev16` a `base + 0x20`, puis une zone `rev32` a `base + 0x24`; le mot reserve `base + 0x22..0x23` reste hors payload;
- `subpages 02..11` tombent sur des lignes regulieres de `0x20` octets a `base + 0x24 + subpage * 0x20`;
- `subpage 12` occupe un petit bloc final a `base + 0x264`.

Deux consequences pratiques en decoulent:

- la signature write `0x49` revient fortement parce qu'elle represente surtout le `Load Column type/scale` de `subpage 01`;
- le groupe `3030 = Data Sampling Map` n'est pas special cote forme binaire. Il reuse la meme famille que les autres cartes `3130`, avec des ancres plus precises sur sa fin de page.

### Autres familles `A0` suffisamment bornees

| Map index / page | Bloc UI | Serializer principal | Regle runtime / `EM2` |
|---|---|---|---|
| `4 / 0x04` | `3160` | `FUN_0042f580` | un bloc `0x40` a `0x071C-0x075B` |
| `8 / 0x08` | `3180..3198` | `FUN_0042f5e0` | blocs contigus `0x20`, de `0x0C88` a `0x0EE7` |
| `9 / 0x09` | `3200..` | `FUN_0042fa40` | blocs contigus `0x20`, de `0x0EF0` a `0x100F` |
| `12 / 0x0C`, `13 / 0x0D`, `28 / 0x1C`, `29 / 0x1D` | `3210` | `FUN_0042f580` | un bloc `0x40` par page temperature |
| `14 / 0x0E` | `3220..3221` | `FUN_0042f700` | un bloc `0x48`, puis un bloc mixte `0x42` |
| `19 / 0x13` | `3200` | `FUN_0042f7e0` | blocs contigus `0x20`, de `0x1FC0` a `0x209F` |
| `20 / 0x14` | `3240..3242` | `FUN_0042f860` | `0x20`, puis mixte `0x42`, puis `0x22` |
| `21 / 0x15` | `3250..3252` | `FUN_00431920` | `0x20`, puis mixte `0x42`, puis `0x20` |
| `22 / 0x16` | `3260` | `FUN_0042f580` | un bloc `0x40` a `0x21C4-0x2203` |
| `23 / 0x17` | `3270` | `FUN_0042f940` | une page composite `0x32` a partir de `0x220C` |
| `26 / 0x1A`, `27 / 0x1B` | `3280` / `3290` | `FUN_0042f580` | un bloc `0x40` par page, avec `27` encore ambigu |

Cette table n'ajoute pas une nouvelle theorie du format. Elle sert a raccorder les textes UI a des pages deja fermees dans W02.

### Ancres field-level utiles a W04

- `01/08 Main Logger` occupe `0x0218-0x0223`. Les save-diffs ferment deja ce bloc comme ancre fiable de l'UI vers le fichier.
- `1E/12 Upper T.P. Sampling` occupe `0x25BC-0x25C3`. La comparaison de sauvegardes montre que le bloc n'est interpretable proprement qu'apres une initialisation one-shot sur `1E/01`.

## Inconnues

- Correlation partielle: `Trace` reste un libelle UI sans couplage ferme vers un serializer `A0` ou une region `EM2` dans le corpus actuel.
- Correlation partielle: `Water Temp Table` et `Intake Temp Table` sont visibles cote groupes, mais ne sont pas refermes ici comme pages `A0` ordinaires.
- Hypothese de travail: la fermeture write-safe du reste de `page 01` demandera encore des save-diffs mono-champ au-dela de `Main Logger`.

## Implications pratiques

- Un client moderne peut deja nommer et placer une grande partie des pages `A0` sans confondre l'upload USB et l'image disque locale.
- Les vues UI peuvent s'appuyer sur des regions `EM2` concretes pour afficher, comparer ou verifier des edits locaux, au moins sur les groupes fermes en W02 et W04.
- Toute extension write-side devra preserver les zones non closes et respecter les initialisations one-shot deja observees.

## Sources amont

- DOC-004
- DOC-005
- DOC-006
- NOTE-006
- ORIG-002
- REP-002