# Polling_Et_Scheduling_Des_Lectures

## Objectif

Fixer comment le runtime `A0` passe du poll periodique a l'enfilage des lectures `A0 07 04`, puis ce que la campagne materielle ajoute sur `A0 08` et sur l'activation du flux live `A2 08`.

## Perimetre

- Fonctions et chemins cibles: builder du poll `A0`, mode court et etendu, interpretation des reponses `A1 05 06` et `A1 08 06`, enfilage des `map read`, lecture explicite `A0 08`, activation du flux runtime live
- Hors perimetre: semantique metier complete des pages, write-side `Cmd0 = 03`, fermeture terrain `B0/C0`

## Faits etablis

- Confirme: le poll `A0` court est la trame `A0 05 06 00 AB`.
- Confirme: le poll `A0` etendu prend la forme `A0 08 06 00 40 64 xx ck`, activee par le flag runtime `+0x54`.
- Confirme: `+0x58` ne gate pas le mode etendu; il choisit seulement l'octet variable `xx` du poll etendu.
- Confirme: dans les captures du `2026-03-09`, seule la variante `xx = 00` est observee. La campagne materielle moderne prouve toutefois qu'une variante `selector = 1` fonctionne aussi sur boitier reel, sans encore fermer son origine UI canonique.
- Confirme: une reponse `A1 08 06` transporte soit un statut d'erreur court-circuitant le workflow normal, soit un couple `page / plage de sous-pages` a lire.
- Confirme: quand la page est runtime-active, la boucle enfile une lecture `A0 07 04 00 <page> <subpage> <ck>` pour chaque sous-page de la plage inclusive.
- Confirme: la lecture explicite `A0 08` repond bien en synchrone dans la fenetre testee, mais les reponses de cette campagne restent nulles et ne remplacent pas le flux runtime non nul.
- Confirme: le premier declencheur materiellement prouve du flux runtime non nul est le poll etendu suivi d'un drain RX, avec des trames `A2 08` longues.
- Confirme: avec `selector = 1`, des trames live `A2 08` peuvent apparaitre des l'activation et se retrouver intercalees dans les echanges synchrones.

## Mecanismes/Structures

### Choix du mode de poll

| Condition runtime | Builder A0 | Trame utile |
|---|---|---|
| `+0x54 = 0` | `FUN_00430330(..., 0, 0, selector)` | `A0 05 06 00 AB` |
| `+0x54 != 0` | `FUN_00430330(..., 0x40, 0x64, selector)` | `A0 08 06 00 40 64 xx ck` |

### Interpretation minimale des reponses

| Reponse | Effet utile |
|---|---|
| `A1 05 06 80 2C` | poll court valide, pas de plage a lire |
| `A1 08 06 80 1E 03 04 54` | demander `page = 1E`, `subpages = 03..04` |
| `packet[4] = 0x80/0x81/0x82` | deriver vers le traitement d'erreur dedie |

### Enfilage des lectures map

1. la reponse de poll remet `+0xA4 = 0`, ce qui marque la fin du poll en vol;
2. la page recue en `packet[4]` est testee contre le gate runtime des pages actives;
3. la plage `packet[5] .. packet[6]` est parcourue inclusivement;
4. chaque iteration enfile `A0 07 04 00 <page> <subpage> <ck>` via le builder `A0` de lecture map.

### Builder de lecture map `A0`

| Champ | Valeur |
|---|---|
| `Type` | `A0` |
| `Length` | `07` |
| `Cmd0` | `04` |
| `Cmd1` | `00` |
| `Data[0]` | `page` |
| `Data[1]` | `subpage` |
| `Checksum` | somme additive des six premiers octets |

### Validation materielle W07

| Chemin teste | Observation utile |
|---|---|
| `connect -> short poll -> passive drain` | pas de flux live non nul visible |
| `connect -> A0 08 borne` | reponses synchrones valides mais nulles dans la fenetre testee |
| `connect -> poll etendu selector 0 -> drain` | premieres trames `A2 08` non nulles observees |
| `connect -> poll etendu selector 1 -> drain` | trames `A2 08` non nulles, avec apparition possible en interleave pendant l'activation |
| `monitor web soutenu` | keepalive non bloquant requis pour eviter le mode burst-only et les gels periodiques |

## Inconnues

- Correlation partielle: la signification canonique de `selector = 1` et le chemin UI exact qui le pose restent a fermer.
- Correlation partielle: la lecture explicite `A0 08` reste seulement bornee sur une fenetre de test nulle; une autre combinaison `request_kind/index` peut encore porter de l'information utile.
- Correlation partielle: le gate runtime qui decide si une page est eligible a la lecture est connu par appel de fonction, mais pas encore decrit page par page.

## Implications pratiques

- Le poll court suffit a la maintenance minimale de session, pas a prouver l'arrivee du flux live non nul.
- Un lecteur runtime moderne doit conserver les trames `A2 08` intercalees pendant les echanges synchrones, surtout autour de l'activation du poll etendu `selector = 1`.
- Il ne faut pas fusionner le chemin `A0 08` explicite et le flux `A2 08` observe apres poll etendu en une seule semantique prematuree.

## Sources amont

- GHI-004
- CAP-001
- NOTE-009
- DOC-003
- REP-001
- REP-002