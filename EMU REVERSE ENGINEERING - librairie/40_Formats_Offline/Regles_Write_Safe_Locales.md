# Regles Write-Safe Locales

## Objectif

Definir les contraintes minimales de mutation locale `EM2` qui tiennent deja sur preuves, puis nommer les ancres field-level fermees sans masquer les zones encore bruitees.

## Perimetre

- Lot: W02
- Claim couvert: FMT-004
- Inclus: save-diffs locaux, normalisation du premier save, initialisations one-shot, ancres field-level `page 01/08` et `page 1E/12`
- Exclu: semantique complete du cluster `1E/03..05`, writer canonique cote USB, couverture exhaustive de `page 01`

## Faits etablis

- Confirme: le premier save du sample historique normalise deja `888` octets dans le snapshot principal; un baseline de travail doit donc etre un fichier deja resauve par le logiciel legacy, pas le sample brut.
- Confirme: `Main Logger cycle` se ferme au niveau field-level sur `page 01/08` une fois l'initialisation initiale passee; l'ancre disque pratique est `0x0218`.
- Confirme: `Upper T.P. Sampling` se ferme au niveau field-level sur `page 1E/12` apres une initialisation one-shot de `page 1E/01`; l'ancre disque pratique est `0x25BE`.
- Confirme: l'activation de `Anti Engine Stall Setting` n'est pas une sonde propre de champ unique; elle diffuse sur `page 01` et sur les deux queues persistantes.
- Correlation partielle: la plus grosse inconnue utile pour la mutation locale reste `1E/03`, pas les ancres deja fermees par diff.

## Mecanismes/Structures

| Experience | Delta principal | Lecture utile |
|---|---|---|
| `sample historique -> Baseline_save` | `888` octets modifies, uniquement dans `main_a0_snapshot` | le premier save normalise deja l'image locale |
| `Baseline_save -> Anti_engine_stall_param_only` | `197` octets modifies sur les trois segments | action trop large pour servir de probe field-level |
| `Baseline_save -> Main_logger_cycle_20_to_50` | `197` octets, mais ancre metier visible a `0x0218` | premiere edition de famille encore bruitee |
| `Main_logger_cycle_20_to_50 -> Main_logger_cycle_50_to_100` | `1` seul octet a `0x0218` | fermeture field-level de `page 01/08` |
| `Main_logger_cycle_50_to_100 -> Upper_TP_Sampling_1` | `27` octets dans la seule famille `1E`, dont `1` octet a `0x25BE` | premier save de famille avec initialisation one-shot de `1E/01` |
| `Upper_TP_Sampling_1 -> Upper_TP_Sampling_2` | `1` seul octet a `0x25BE` | fermeture field-level de `page 1E/12` |

Deux comportements structurants ressortent de ces diffs:

- une premiere edition dans une famille peut initialiser des sous-structures voisines avant que les mutations suivantes deviennent propres;
- une fois cette phase passee, certains champs se reduisent a un diff d'un seul byte et deviennent de bonnes ancres pour un editeur moderne.

Les deux ancres fermees en W02 sont donc:

| Champ | Region | Offset disque | Observation fermee |
|---|---|---:|---|
| `Main Logger cycle` | `page 01/08` | `0x0218` | `20 -> 50 -> 100` se traduit par la mutation directe du byte porte par le packer `FUN_00430220` |
| `Upper T.P. Sampling` | `page 1E/12` | `0x25BE` | `0x00 -> 0x01 -> 0x02` une fois l'initialisation de `1E/01` passee |

## Inconnues

- Hypothese de travail: `page 1E/03` reste la meilleure cible pour le prochain diff mono-champ vraiment utile.
- Correlation partielle: le reste de `page 01` n'est pas ferme champ par champ en W02, meme si sa zone disque est bien bornee.
- Hypothese de travail: le chemin upload `Cmd0 = 03` devra rester desactive ou borne tant que ses serializers canoniques ne sont pas relies a une preuve write-back propre.

## Implications pratiques

- Un editeur moderne doit partir d'un baseline deja initialise lorsqu'il veut etablir un diff de champ fin.
- Les zones non explicitement prises en charge doivent etre recopiees a l'octet pres, y compris les queues de fin.
- L'activation d'un champ ne doit passer en mode editable par defaut que lorsqu'un diff local propre existe deja pour sa famille.

## Sources amont

- NOTE-006
- SCR-004
- NOTE-004
- DOC-005
- INC-003
- INC-007