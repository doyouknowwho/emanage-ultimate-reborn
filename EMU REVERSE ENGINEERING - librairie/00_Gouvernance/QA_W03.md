# QA W03

## Objectif

Verifier que W03 livre une couche 10_Application_PC exploitable pour le remplacant, sans rouvrir le detail transport ou protocole deja fermes.

## Perimetre

- Lot controle: W03
- Dossier controle: 10_Application_PC
- Claims vises: APP-001, APP-002
- Exclusions imposees: pas de catalogue exhaustif des fenetres MFC, pas de table complete des handlers 0x415, pas de reexplication du framing A0

## Faits etablis

- Confirme: les documents W03 repartent des claims, decompilations et exports, et ne recyclent pas la trame narrative de docs.
- Confirme: la couche 10_Application_PC est separee en trois sujets dominants: frontiere EXE DLL, pipeline periodique TX RX, remontee UI et etats runtime.
- Confirme: la propriete de la logique de communication reste explicitement dans l'EXE; la DLL legacy n'est pas representee comme coeur protocolaire.
- Confirme: les reserves du lot restent visibles, en particulier l'absence de catalogue complet du thunk WM_TIMER et des consommateurs 0x415.

## Controles QA

- Confirme: Frontiere_EXE_Et_Objet_De_Communication.md borne les 6 imports EMGUSB, l'objet comm a main_frame+0x6dd0 et le timer 50 ms.
- Confirme: Boucle_Periodique_TX_RX_Et_Parseur.md decrit l'ouverture, la fermeture, les threads et le parseur sans melanger le packet model W01 dans la couche application.
- Confirme: Remontee_UI_Et_Etats_Runtime.md borne le bridge 0x415, la lecture du statut +0x5C, la progression +0x60 et les latches main_frame+0x7710 +0x7714.
- Confirme: INDEX.md expose les limites de W03 et renvoie proprement vers W04 pour le mapping UI runtime fichier.

## Inconnues

- Correlation partielle: le handler MFC exact de WM_TIMER vers FUN_0042c1d0 n'est pas inventorie exhaustivement.
- Correlation partielle: tous les consommateurs 0x415 ne sont pas encore qualifies.
- Hypothese de travail: W04 refermera une partie de ces zones en reliant subpages et vues aux serializers deja identifies.

## Implications pratiques

- W04 peut maintenant raccorder les vues, sous pages et regions fichier a un objet runtime deja nomme et borne.
- W05 pourra decrire les scenarios operatoires en reutilisant les memes codes d'etat, evenements et points de progression.

## Sources amont

- Plan_de_Lots.md
- Matrice_Claims.md
- Registre_des_Sources.md
- Registre_des_Contradictions.md
- Backlog_Inconnues.md