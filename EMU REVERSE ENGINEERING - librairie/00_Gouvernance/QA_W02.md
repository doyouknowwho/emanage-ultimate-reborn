# QA W02

## Objectif

Verifier que W02 livre une couche `40_Formats_Offline` exploitable pour `EM2`, tout en laissant visibles les formats offline encore partiels.

## Perimetre

- Lot controle: W02
- Dossier controle: `40_Formats_Offline`
- Claims vises: FMT-001 a FMT-004
- Exclusions imposees: pas de parser canonique `LG2`, pas de fermeture exhaustive `IDX/DEF`, pas de serializer upload `Cmd0 = 03` presente comme acquis
- Note de lecture: ce document fige l'etat du lot W02 au moment de sa QA. La fermeture ciblee de `LG2` v3 intervenue ensuite est documentee dans `40_Formats_Offline/LG2_Format_V3.md` et `40_Formats_Offline/LG2_IDX_DEF_Etat_De_Preuve.md`.

## Faits etablis

- Confirme: les documents W02 sont rediges depuis les claims, contradictions, notes de verification et decompilations repertoriees en gouvernance, sans recycler la structure narrative de `docs/`.
- Confirme: la couche `40_Formats_Offline` est separee en quatre sujets dominants: modele disque `EM2`, projection lecture, contraintes write-safe locales, et formats offline encore partiels.
- Confirme: les contradictions critiques du lot restent visibles, en particulier la separation `EM2` versus upload USB et l'exclusion des artefacts `1E/04` agreges.
- Confirme: les ancres field-level fermees sont presentees comme telles seulement apres prise en compte des initialisations one-shot observees par save-diffs.

## Controles QA

- Confirme: `Modele_Binaire_EM2.md` borne un fichier fixe de `0x337C` octets et n'assimile pas `Cmd0 = 03` au format disque.
- Confirme: `Projection_A1xx04_Vers_Image_EM2.md` borne les familles de projection utiles et isole explicitement le reliquat `1E/03..05`.
- Confirme: `Regles_Write_Safe_Locales.md` s'appuie sur les diffs `Baseline`, `Main Logger`, `Upper T.P. Sampling` et `Anti Engine Stall` sans transformer les zones encore bruitees en faits clos.
- Confirme: `LG2_IDX_DEF_Etat_De_Preuve.md` maintenait `LG2`, `IDX` et `DEF` au statut partiel au moment du lot, ce qui etait correct avant la fermeture ciblee ulterieure de `LG2` v3.

## Inconnues

- Hypothese de travail: `1E/03` reste la meilleure cible pour la prochaine fermeture write-safe utile.
- Correlation partielle: le parser `LG2` et la semantique exacte de `IDX/DEF` restaient hors W02 initial; seule la partie `LG2` v3 a ete refermee ensuite.
- Hypothese de travail: W04 devra recoller davantage les formats offline partiels avec les textes UI et le mapping runtime/fichier.

## Implications pratiques

- W03 peut maintenant decrire `eManagerII.exe` en s'appuyant sur un vocabulaire stable pour l'image `EM2` et les chemins de lecture map.
- W04 pourra reutiliser les ancres `page 01` et `page 1E` deja fermees sans rouvrir les principes write-safe de base.

## Sources amont

- Plan_de_Lots.md
- Matrice_Claims.md
- Registre_des_Sources.md
- Registre_des_Contradictions.md
- Backlog_Inconnues.md