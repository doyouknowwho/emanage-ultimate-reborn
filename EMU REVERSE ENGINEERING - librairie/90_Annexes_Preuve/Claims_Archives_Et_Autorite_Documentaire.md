# Claims_Archives_Et_Autorite_Documentaire

## Objectif

Definir quels corpus et quels sujets restent archives, ce qu'ils peuvent encore apporter, et ce qu'ils n'ont pas le droit d'imposer a la bibliotheque finale.

## Perimetre

- Lot: W06
- Sources archivees dominantes: DOC-010
- Sujets archives relies: INC-010, zones inspectees sans evidence utile, croyances historiques remplacees
- Inclus: regles d'autorite, usages legitimes, seuils de reactivation
- Exclu: fermeture de nouveaux claims techniques uniquement a partir d'archives

## Faits etablis

- Archive: le corpus comparatif `EMU_Dossier_Technique_Consolide`, les specs retroconstruites et leur synthese de comparaison sont conserves pour audit historique, pas comme autorite technique finale.
- Confirme: les sujets firmware `.p`, bootloader, familles `B1/B2/C1/C2` hors session normale et details kernel profonds restent archives tant que le scope produit reste centre sur le chemin `A0` utile.
- Confirme: les dossiers `captures_api` et `captures_procmon` ont ete inspectes au 2026-03-11 et n'apportent aucun claim exploitable a ce stade.
- Confirme: une synthese archivee ou une croyance historique ne peut jamais renverser seule une preuve Ghidra, une capture brute ou un save-diff script-backe.
- Correlation partielle: certaines archives restent utiles pour formuler des hypotheses d'acquisition ou pour expliquer l'origine d'une croyance remplacee.

## Mecanismes/Structures

| Classe archivee | Contenu couvert | Usage autorise | Ce qui ne doit pas etre fait | Declencheur de reactivation |
|---|---|---|---|---|
| Corpus comparatif historique | `DOC-010` et ses variantes de spec | auditer l'origine d'un claim, reperer une croyance tenace, proposer une piste de capture | copier la structure narrative ou s'en servir comme tie-break contre une preuve primaire | contradiction non expliquee entre capture, Ghidra et implementation |
| Sujets profonds hors `A0` | firmware `.p`, bootloader, familles `B1/B2/C1/C2`, details kernel profonds | garder un point d'entree si le scope produit s'etend | faire deriver le plan produit courant vers un chantier firmware sans demande explicite | besoin d'update firmware, diagnostic profond ou anomalie live non explicable |
| Zones inspectees mais vides | `captures_api`, `captures_procmon` | prouver qu'une zone a bien ete verifiee | supposer une preuve absente ou inventer un role systeme a partir du vide | apparition de nouveaux fichiers dans ces dossiers |
| Implementation divergente | ecarts eventuels entre `rebuild_client` et les preuves primaires | detecter un besoin de contre-verification | promouvoir le code au rang de preuve primaire | test reproductible qui contredit une capture ou une decompilation |

## Inconnues

- Hypothese de travail: certaines croyances archivees sur le writer `Cmd0 = 03` pourront redevenir utiles comme liste d'experiences a tenter, mais pas comme description finale du protocole.
- Correlation partielle: les sujets firmware et bootloader restent largement non explores, non parce qu'ils seraient faux, mais parce qu'ils ne conditionnent pas encore le scope produit critique.

## Implications pratiques

- Tout futur redacteur doit partir des preuves primaires et n'utiliser les archives que comme journal d'audit ou comme generateur d'hypotheses.
- Si une archive semble contredire la bibliotheque finale, la bonne reponse n'est pas de modifier un chapitre technique immediatement, mais d'ouvrir une acquisition ou une verification du meme niveau de preuve.

## Sources amont

- Registre_des_Sources.md
- Registre_des_Contradictions.md
- Backlog_Inconnues.md
- GOV-001
- GOV-003
- DOC-010
- ORIG-003
- GHI-003