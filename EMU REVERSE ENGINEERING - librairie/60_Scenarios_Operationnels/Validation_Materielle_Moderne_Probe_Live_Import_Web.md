# Validation_Materielle_Moderne_Probe_Live_Import_Web

## Objectif

Fixer une echelle de validation materielle moderne, depuis le probe USB read-only jusqu'au monitor web et a l'import navigateur read-only, afin de reutiliser une methode stable sur boitier reel.

## Perimetre

- Lot: W07
- Claims couverts: SCN-004, SCN-005
- Inclus: progression des tests `001` a `024`, points d'arret, incidents pratiques, monitor live, import web read-only
- Hors perimetre: capture terrain `B0/C0`, fermeture write-side `Cmd0 = 03`, semantique exhaustive de tous les canaux live

## Faits etablis

- Confirme: une progression sure et reproductible existe maintenant sur boitier reel: `probe` read-only, `connect` exact, lecture `A0 07 04` connue, replay read-only des `264` pages, monitor live par poll etendu, puis import web read-only avec pause et reprise du flux.
- Confirme: ni l'ouverture seule, ni `connect` seul, ni `connect -> short poll` ne suffisent a faire apparaitre un flux runtime passif non nul.
- Confirme: la premiere lecture configuration robuste reste `A0 07 04`, d'abord sur `page 01 / subpage 00`, puis a l'echelle du download complet des `264` couples `page/subpage` connus.
- Confirme: le premier declencheur live non nul observe est le poll etendu, pas la lecture explicite `A0 08` dans la fenetre testee.
- Confirme: l'import web n'est pas un nouveau protocole. Il orchestre `pause live -> download read-only -> artefacts JSON/EM2 -> reprise live` au-dessus du meme chemin `A0 07 04` deja valide.
- Confirme: deux causes pratiques ont cree des faux negatifs majeurs au cours de la campagne: boitier non alimente et exclusivite USB deja prise par une session en arriere-plan.

## Mecanismes/Structures

### Echelle de securite validee

| Palier | Ce qui est autorise | Resultat utile | Point d'arret |
|---|---|---|---|
| `0` | open USB, aucun OUT | visibilite device, endpoints, timeouts IN propres | si le device n'apparait pas |
| `1` | `connect` exact borne | handshake `A1` valide et model/version observes | si aucun handshake, verifier d'abord l'alimentation |
| `2` | une lecture `A0 07 04` connue | premiere preuve de lecture configuration live | si le bloc lu ne ressemble pas a la page attendue |
| `3` | replay read-only complet | snapshot `264` pages et projection `EM2` | garder toute ecriture desactivee |
| `4` | poll etendu, drain RX, keepalive | flux runtime `A2 08` soutenu | conserver les trames intercalees |
| `5` | pause live puis import web | coexistence stable navigateur / device / reprise live | ne jamais partager le handle USB entre import et live |

### Procedure reproductible

1. Verifier que le device est visible et qu'aucun autre processus ne tient deja l'USB.
2. Demarrer par un `probe` strictement read-only et accepter des timeouts IN propres sans conclusion prematuree.
3. Valider le `connect` exact et le handshake avant toute interpretation sur le poll.
4. Lire un bloc `A0 07 04` deja connu, puis seulement ensuite lancer le download complet read-only.
5. Pour le live, activer le poll etendu et conserver les trames intercalees autour de l'activation.
6. Pour le web, traiter l'import comme une orchestration de lecture seule: suspendre le live, importer, publier les artefacts, puis relancer le flux.

### Incidents pratiques et relecture utile

| Symptome | Premier controle utile | Lecon |
|---|---|---|
| `no-bytes` apres `connect` | alimentation du boitier | un symptome transport peut etre purement electrique |
| `Access denied` au redemarrage du monitor | sessions de fond encore actives | l'exclusivite USB passe avant le debug protocolaire |
| plateau court du flux live | presence ou absence de keepalive | un burst initial ne suffit pas a prouver le monitor soutenu |
| gel periodique du flux | keepalive synchrone dans la boucle RX | le keepalive doit rester non bloquant |
| import web pendant le live | partage du handle USB | l'import doit prendre puis relacher l'USB de facon exclusive |

## Inconnues

- Correlation partielle: la signification exacte de `selector = 1` reste ouverte meme si son effet live est maintenant observe.
- Correlation partielle: la lecture explicite `A0 08` reste bornee a une fenetre nulle dans cette campagne.
- Correlation partielle: la recommandation finale de rebinding moderne reste a fermer sur un environnement compare explicitement.
- Correlation partielle: la vue ECU du monitor web reste utile operationalement, mais toute la semantique champ par champ n'est pas encore close.

## Implications pratiques

- Toute nouvelle campagne materielle doit suivre cette echelle et ne monter de palier qu'apres validation nette du precedent.
- Les futurs diagnostics doivent d'abord eliminer alimentation, exclusivite USB et keepalive avant d'ouvrir un chantier de reverse protocolaire.
- Le monitor web et l'import navigateur sont maintenant des outils de travail valides pour la lecture moderne, pas seulement des demos d'interface.

## Sources amont

- NOTE-009
- REP-001
- REP-002