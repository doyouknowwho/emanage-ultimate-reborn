# QA W04

## Objectif

Verifier que W04 livre une couche `50_Mapping_UI_Runtime_Fichier` exploitable sans melanger le mapping UI, le transport `B0/C0` et le detail de persistance deja ferme en W02.

## Perimetre

- Lot controle: W04
- Dossier controle: 50_Mapping_UI_Runtime_Fichier
- Claims vises: MAP-001, MAP-002
- Claims reutilises: FMT-002, FMT-004
- Exclusions imposees: pas de capture `B0/C0` inventee, pas de parser `IDX/DEF`, pas de fermeture artificielle de `Trace` ou du bloc `3200`

## Faits etablis

- Confirme: les documents W04 repartent des claims, des textes UI, des offsets runtime et des regles de serializer, sans reprendre la narration du dossier `docs`.
- Confirme: la couche `50_Mapping_UI_Runtime_Fichier` est separee en trois sujets dominants: resolveurs de libelles, couplage `A0` vers runtime et `EM2`, routage statique `B0/C0`.
- Confirme: les reserves du lot restent visibles, en particulier l'absence de trames `B0/C0` capturees et les zones UI encore ambigues (`Trace`, bloc `3200`, actions hors map).

## Controles QA

- Confirme: `Resolveurs_De_Libelles_Et_Enumeration.md` borne `3000 + map_index`, les familles `31xx/32xx`, le cas hybride `40` et l'iterateur a trois banques.
- Confirme: `Couplage_A0_UI_Runtime_EM2.md` relie `Parameter Setting` a des regions `EM2` fixes, formalise la famille `3130` et reemploie proprement les ancres `01/08` et `1E/12` deja fermees en W02.
- Confirme: `Routage_B0_C0_Et_Actions_Hors_Map.md` borne `31..40`, les strides runtime `B0/C0`, les sous-pages normales de `v-manage` et `f-manage`, et distingue les actions UI hors serializer normal.
- Confirme: `INDEX.md` expose les limites de W04 et ouvre proprement W05 pour les scenarios operatoires.

## Inconnues

- Correlation partielle: aucune capture actuelle n'illustre encore un aller-retour `B0/C0` reel.
- Correlation partielle: le bloc `3200` et la zone `Trace` restent en bordure du mapping ferme.
- Hypothese de travail: W05 pourra reconnecter les scenarios `Import`, `Compare` et `Export` a ces familles sans rouvrir les structures de W04.

## Implications pratiques

- W05 peut maintenant decrire des scenarios reproductibles avec un vocabulaire stable de groupes UI, de sous-pages et de banques transport.
- W06 pourra archiver les reserves `B0/C0` et les ecarts de ressources restants sans retoucher la structure du lot W04.

## Sources amont

- Plan_de_Lots.md
- Matrice_Claims.md
- Registre_des_Sources.md
- Registre_des_Contradictions.md
- Backlog_Inconnues.md