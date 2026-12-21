# Inconnues_Actives_Et_Suites_De_Verification

## Objectif

Transformer le backlog residuel en plan d'acquisition evidence-backed, ordonne par rendement technique pour le remplacant moderne et la maintenance de la bibliotheque.

## Perimetre

- Lot: W06
- Inconnues couvertes: INC-001 a INC-011
- Couches touchees: protocole, formats offline, mapping, transport, archive transverse
- Inclus: priorites, dependances, acquisitions minimales, criteres de fermeture
- Exclu: reecriture d'un lot technique sans preuve nouvelle

## Faits etablis

- Confirme: les gaps les plus rentables pour le produit restent le sens canonique de `selector = 1`, le serializer canonique `Cmd0 = 03`, la premiere capture `B0/C0` et la recommandation finale de rebinding moderne.
- Confirme: `LG2` v3 n'est plus un gap de parser. Les reliquats offline portent maintenant sur les profils float logger, `IDX/DEF`, le cluster `1E 03` et le chemin des canaux calcules `1219..1221`.
- Confirme: le backlog est deja decouple par couche; aucune inconnue restante n'impose de reouvrir tout le corpus en bloc.
- Correlation partielle: le cluster `1E 03..05` reste le principal point de friction entre runtime capture, image `EM2` et ecriture sure.

## Mecanismes/Structures

| Priorite | IDs | Question a fermer | Acquisition minimale recommandee | Critere de fermeture |
|---|---|---|---|---|
| Haute | INC-004 | premiere preuve terrain `B0/C0` | session courte `v-manage` puis `f-manage` avec controle du premier octet OUT et IN | au moins une paire requete/reponse `B0` ou `C0` isolee sans agregat ambigu |
| Haute | INC-002, INC-003 | writer `Cmd0 = 03` et semantique `1E/03` | changement metier unique, export, readback immediat et diff disque corrige | lien stable entre action UI, payload USB et mutation `EM2` sur une region ciblee |
| Haute | INC-001 | sens canonique de `selector = 1` du poll etendu | forcer le chemin UI qui pose `+0x58 = 1` et capturer une session courte | confirmation du chemin UI exact et du lien entre `selector = 1` capture-backed et l'effet live deja observe |
| Moyenne | INC-009 | rebinding recommande du transport moderne | session materielle `probe -> connect -> poll -> read` sur binding moderne force | comparaison stable des timeouts, du flush et du comportement live/import selon le binding retenu |
| Moyenne | INC-005, INC-006, INC-011 | reliquats offline apres fermeture `LG2` v3 | diff controle de profils logger, decodage `IDX/DEF`, export TXT natif ou configuration logger avec `1219..1221` actifs | fermeture d'un reliquat offline sans ambiguite de source |
| Moyenne | INC-007, INC-008 | extensions write-safe page `01` et mapping UI secondaire | save-diffs mono-champ complementaires, lecture systematique des textes US JP et recollage des labels manquants | nouvelle ancre field-level ou libelle recolle sans contradiction de source |
| Basse | INC-010 | firmware, bootloader et details kernel profonds | reouvrir seulement si le scope produit exige update firmware ou diagnostic profond | demande explicite ou symptome reproductible hors chemin `A0` |

## Inconnues

- Correlation partielle: une capture write bien instrumentee peut fermer simultanement `INC-001`, `INC-002` et une partie de `INC-003`.
- Correlation partielle: `INC-009` ne porte plus sur la viabilite de base, deja observee, mais sur le meilleur rebinding a recommander hors environnement de test.
- Correlation partielle: les inconnues offline de priorite moyenne sont maintenant etroites et se pretent a des acquisitions courtes, non a une reouverture globale de la structure `LG2`.
- Hypothese de travail: fermer `INC-004` reduira aussi l'incertitude documentaire de `CTD-009` et de plusieurs reserves laissees en W04 et W05.

## Implications pratiques

- Aucun nouveau batch write des couches `10` a `60` n'est recommande avant l'acquisition d'au moins une preuve haute priorite.
- Le meilleur rendement documentaire vient d'acquisitions courtes et ciblees, pas d'une capture longue melangeant plusieurs workflows.

## Sources amont

- Backlog_Inconnues.md
- Matrice_Claims.md
- Registre_des_Sources.md
- Registre_des_Contradictions.md
- NOTE-005
- NOTE-006
- GHI-004
- ORIG-002
- REP-001