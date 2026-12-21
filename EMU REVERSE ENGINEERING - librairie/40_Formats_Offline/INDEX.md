# 40_Formats_Offline

## Objectif

Fixer ce que le workspace prouve deja sur l'image disque `EM2`, la variante logger `LG2` v3 et les tables offline complementaires, sans surinterpreter les familles encore ouvertes.

## Perimetre

- Lot: W02 consolide au `2026-03-11`
- Claims couverts: FMT-001 a FMT-004
- Inclus: layout disque `EM2`, projection read-side `A1 xx 04 -> EM2`, contraintes write-safe deja fermees, fermeture documentaire `LG2` v3, statut documentaire courant de `IDX` et `DEF`
- Exclu: variantes `LG2` hors v3 de reference, semantique exhaustive `IDX/DEF`, serializer upload `Cmd0 = 03` ferme

## Faits etablis

- Confirme: `EM2` est un snapshot disque fixe de `0x337C` octets ecrit en trois segments persistants, sans header additionnel visible en W02.
- Confirme: la projection lecture des reponses `A1 xx 04` couvre la quasi-totalite des pages `A0` utiles et se rejoue de maniere scriptable.
- Confirme: le writer USB `Cmd0 = 03` n'est pas le modele du fichier `EM2`; il faut traiter l'export USB et la persistance disque comme deux couches distinctes.
- Confirme: deux ancres field-level sont deja fermees en sauvegarde locale apres prise en compte des initialisations one-shot: `page 01/08 Main Logger` et `page 1E/12 Upper T.P. Sampling`.
- Confirme: `LG2` v3 n'est plus un format offline partiel dans la librairie. Son header `0x14BC`, ses records `106 x int16`, sa palette, ses tables d'affichage et son statut A/F sont documentes separement.
- Correlation partielle: `IDX` et `DEF` sont bien presents dans le corpus offline, mais leur semantique fine reste encore ouverte.

## Mecanismes/Structures

| Document | Sujet principal | Claims fermes |
|---|---|---|
| `Modele_Binaire_EM2.md` | layout disque, segments persistants et separation avec l'upload USB | FMT-001, FMT-003 |
| `EM2_Cartes_Decodage_RETEX.md` | decodage cote lecture des cartes 16x16 (offsets, echelles, axes) + methode | cartes UI EM2 |
| `Projection_A1xx04_Vers_Image_EM2.md` | projection read-side, familles de serializers et reliquat `1E 03..05` | FMT-002 |
| `Regles_Write_Safe_Locales.md` | save-diffs, initialisations one-shot et ancres field-level | FMT-004 |
| `LG2_Format_V3.md` | specification evidence-backed du logger `LG2` v3 et de ses sorties machine-lisibles | fermeture `LG2` v3 |
| `Catalogue_Constantes_Logger.md` | catalogue documentaire des IDs logger et separation `106 live` vs `hors trame` | support live runtime et LG2 |
| `LG2_IDX_DEF_Etat_De_Preuve.md` | statut consolide de `LG2` v3, `IDX`, `DEF` et `DAT` | reliquats offline |

## Inconnues

- Hypothese de travail: la semantique metier exacte du cluster `1E/03..05` reste le principal trou utile cote persistance locale.
- Correlation partielle: la semantique fine des profils float `LG2` et le chemin exact des canaux calcules `1219..1221` restent a fermer.
- Correlation partielle: les fichiers `IDX` et `DEF` sont bornes par leur presence et quelques regularites de structure, mais pas encore par un mapping complet vers les usages UI.

## Implications pratiques

- Un client moderne peut deja construire ou verifier une image `EM2` a partir des lectures `A0/A1` sans assimiler les payloads d'upload au format disque.
- Un client moderne peut aussi relire un `LG2` v3, extraire ses `106` canaux, ses profils d'affichage et son statut A/F sans hypothese de structure supplementaire.
- Un editeur moderne doit travailler sur des fichiers complets de `0x337C` octets et preserver a l'octet pres les zones non explicitement gerees.
- W03 et W04 peuvent maintenant reemployer un vocabulaire stable pour parler de runtime, projection disque, logger `LG2` v3 et ancres de mutation locale.

## Sources amont

- GHI-005
- NOTE-003
- NOTE-004
- NOTE-006
- SCR-003
- SCR-004
- ORIG-001
- ORIG-002
- DOC-004
- DOC-005