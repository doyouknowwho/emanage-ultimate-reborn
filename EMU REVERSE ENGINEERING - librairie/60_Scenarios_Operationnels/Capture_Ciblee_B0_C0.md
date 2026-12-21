# Capture Ciblee B0 C0

## Objectif

Definir une acquisition courte et exploitable qui ferme enfin la premiere verite terrain `B0/C0`, sans confondre un octet de payload avec le type de transport reel.

## Perimetre

- Claim couvert: SCN-003
- Claim reutilise: MAP-002
- Inclus: criteres de succes, ordre de priorite `v-manage` puis `f-manage`, gestes minimums, tri immediat apres capture
- Exclu: firmware, `Locking/Unlocking/Deleting`, longues sessions mixtes `A0`, conclusion prematuree sur `B0/C0` tant qu'aucun premier octet de trame ne l'atteste

## Faits etablis

- Confirme: aucune capture actuelle du workspace n'expose un premier octet hote `B0` ou `C0`, ni un premier octet device `B1`, `B2`, `C1` ou `C2`.
- Confirme: les faux positifs `b0` ou `c0` vus dans certains derives proviennent d'octets internes de payload ou de checksum, pas du type de transport.
- Confirme: le routage statique deja ferme separe `31..37 -> B0` et `38..40 -> C0`, avec `37 = v-manage` et `40 = f-manage` comme meilleures cibles operatoires.
- Hypothese de travail: `v-manage` doit etre tente en premier, parce qu'il n'expose que trois sous-pages normales et reduit le bruit compare a `f-manage`.

## Mecanismes/Structures

### Critere de succes minimal

| Observation | Validation attendue |
|---|---|
| Premier octet host `bulk OUT` | `B0` ou `C0` |
| Premier octet device `bulk IN` | idealement `B1`, `B2`, `C1` ou `C2` |
| Capture | une session par scenario, pas une session longue mixant `A0`, `B0` et `C0` |
| Notes operateur | timestamps manuels `HH:MM:SS` a chaque clic important |

### Scenarios cibles recommandes

| Cible | Map index | Banque attendue | Pages a ouvrir en premiere passe | Action de validation minimale |
|---|---:|---|---|---|
| `v-manage` | `37` | `B0` | `vehicle`, `throttle`, `MAP SELECT` | import si prompt present, pause `1 a 2 s` sur chaque page, une edition reversible, puis `Export` |
| `f-manage` | `40` | `C0` | `vehicle`, `throttle`, `MAP SELECT`, `A/F Target`, `A/F Sensor Table`, `O2 Sensor Table` | nouvelle capture propre, meme sequence, edition reversible si possible, puis `Export` |

### Regles de conduite pendant l'acquisition

1. Demarrer la capture avant le branchement du boitier.
2. Ne viser qu'un seul module par fichier de capture.
3. Laisser une pause visible entre navigation, eventuel `Compare` et `Export`.
4. Eviter les cartes `A0` classiques dans la meme session pour ne pas noyer le signal `B0/C0`.
5. Exclure, pour la premiere passe, les actions `Locking`, `Unlocking`, `Deleting` et tout workflow firmware.

### Post-tri minimal

- verifier d'abord le premier octet des `bulk OUT` et `bulk IN`
- ne pas tenir compte d'un `b0` ou `c0` qui apparait seulement en milieu de payload
- si aucun `B0/C0` n'apparait, reessayer avec une capture encore plus courte et uniquement l'ouverture du module cible puis `Export`

## Inconnues

- Correlation partielle: le prompt `Import data from e-manage Ultimate and v-manage ?` deja vu dans la chronologie ne prouve pas a lui seul un trafic `B0`; seule une capture centree sur le premier octet de trame fermera ce point.
- Correlation partielle: le moment exact ou inserer `Compare` pour maximiser la visibilite `B0/C0` n'est pas encore ferme par une session reelle.
- Hypothese de travail: certains textes UI hors sous-pages normales peuvent suivre un chemin distinct du serializer principal et doivent rester hors premiere passe.

## Implications pratiques

- Le remplacant moderne doit garder les chemins `B0/C0` derriere une validation hardware explicite tant que cette capture manque.
- La bonne heuristique d'analyse n'est pas de parser tout le payload d'abord, mais d'identifier le type de trame au premier octet puis seulement ensuite de decortiquer le contenu.
- Une fois la premiere capture `B0` ou `C0` obtenue, W06 pourra archiver proprement la reserve actuelle sur `CTD-009` et `INC-004` sans rouvrir le reste de la bibliotheque.

## Sources amont

- CAP-001
- NOTE-005
- NOTE-007
- DOC-006