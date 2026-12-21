# Edits Locaux Et Validation Par Export Import

## Objectif

Montrer que les edits de cartes observes dans l'UI vivent d'abord dans le runtime local, puis ne deviennent un transfert massif vers le boitier qu'au moment d'un `Export` explicite suivi, si voulu, d'un `Import` de verification.

## Perimetre

- Claim couvert: SCN-002
- Claims reutilises: PRO-006, PRO-007
- Fenetres clefs: edits `18:12:45 -> 18:13:35`, export `18:15:19 -> 18:15:24`, import `18:15:30 -> 18:15:35`
- Inclus: edits sur `I/J Adj. Map1` et `Ignition Adj. Map1`, variations de compte par fenetre, frontiere entre write-style isole et burst d'export
- Exclu: fermeture definitive du `Compare`, serializer canonique write-side page `01` et cluster `1E 03..05`, preuves `B0/C0`

## Faits etablis

- Confirme: les fenetres d'edition corrigees autour des changements de cellules restent dominees par `A0 05 06`, typiquement `40` a `41` paires `bulk` par tranche de `5 s`.
- Confirme: certaines editions voisinent avec `1` ou `2` echanges `A0 27 03`, mais jamais avec un burst massif comparable a un export explicite.
- Confirme: le second `Export data to main unit` observe `82`, puis `145` paires `A0 27 03` sur les deux fenetres corrigees, ce qui change clairement d'echelle par rapport aux edits locaux.
- Confirme: le `Import data from main unit` lance juste apres cet export produit `100`, puis `164` paires `A0 07 04`, ce qui correspond a un readback ou une relecture explicite plutot qu'a une synchronisation continue a chaque edition.
- Correlation partielle: le chemin `Compare` existe dans la surface logicielle et le dispatcher RX, mais il n'est pas isole comme action utilisateur distincte dans cette session capturee.

## Mecanismes/Structures

### Signature comparative des fenetres utiles

| Bloc operatoire | Fenetre corrigee | Volume d'echanges | Familles dominantes | Lecture |
|---|---|---:|---|---|
| Edits injection | `71 s -> 94 s` | `41` a `42` echanges par fenetre | `A0 05 06`, parfois `1` `A0 27 03` | mutation locale avec au plus un write-style isole |
| Edits ignition | `112 s -> 121 s` | `41` a `42` echanges par fenetre | `A0 05 06`, parfois `1` a `2` `A0 27 03` | meme regime local, sans bascule vers un export massif |
| Export explicite | `225 s -> 230 s` | `125`, puis `182` echanges | `A0 27 03` devant `A0 05 06` | vrai transfert device, visible a l'echelle de la capture |
| Import de verification | `236 s -> 241 s` | `126`, puis `179` echanges | `A0 07 04` devant `A0 05 06` | relecture du boitier apres transfert |

### Modele operatoire minimal borne par W05

1. `Import` lit l'etat du boitier et le projette dans le runtime local.
2. Les edits de cellules modifient ce runtime et l'etat UI sans produire automatiquement un burst `A0 27 03` a chaque geste.
3. `Export data to main unit` pousse un transfert massif identifiable comme burst `A0 27 03`.
4. `Import data from main unit` peut ensuite servir de readback capture-backed pour verifier le resultat applique.

Ce modele reste volontairement plus sobre qu'un workflow complet `Import -> Edit -> Compare -> Export -> Compare`, car le maillon `Compare` n'est pas encore visible comme sequence terrain autonome dans la capture de reference.

## Inconnues

- Hypothese de travail: les rares `A0 27 03` isoles voisins de certaines editions correspondent a des flushs locaux ou a des ecritures tres bornees, mais la capture ne suffit pas a les eriger en contrat general.
- Correlation partielle: le rythme USB exact d'un clic `Compare` reste a capturer dans une session dediee, meme si le binaire ferme deja son existence fonctionnelle.
- Correlation partielle: les serializers write-side utiles a `page 01` et au cluster `1E 03..05` restent des sujets ouverts hors W05.

## Implications pratiques

- Un remplacant moderne doit garder un modele `dirty local state` puis un point de commit explicite, au lieu de re-emettre tout le contenu de carte a chaque modification de cellule.
- Les tests de non regression ne doivent pas conclure a une erreur si une edition locale ne provoque qu'un faible bruit `A0 27 03` ou aucun burst visible tant qu'aucun `Export` n'est lance.
- Une future capture `Compare` devra etre courte et isolee, de facon a distinguer clairement son burst des sequences `Import` et `Export` deja fermees.

## Sources amont

- CAP-001
- NOTE-002
- NOTE-007
- NOTE-008
- GHI-004
- DOC-001