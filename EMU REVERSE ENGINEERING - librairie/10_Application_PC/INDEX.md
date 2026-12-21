# 10_Application_PC

## Objectif

Fixer l'architecture utile de eManagerII.exe pour le remplacant, en la separant proprement du transport legacy et du detail protocolaire.

## Perimetre

- Lot: W03
- Claims couverts: APP-001, APP-002
- Inclus: frontiere EXE versus DLL, objet de communication, timer periodique, ouverture fermeture, threads TX RX, remontee UI minimale
- Exclu: catalogue exhaustif des fenetres MFC, inventaire complet des ressources, table exhaustive des handlers WM_TIMER et 0x415

## Faits etablis

- Confirme: eManagerII.exe garde la propriete du runtime de communication et n'utilise EMGUSB.DLL que comme facade de transport raw.
- Confirme: le main frame porte un objet de communication partage a +0x6dd0, rattache a la fenetre principale, a un timer interne et a un message custom.
- Confirme: la chaine utile pour un remplacant est maintenant bornee: initialisation objet -> timer 50 ms -> open close -> threads TX RX -> parseur -> evenements UI.
- Confirme: W03 suffit pour nommer les champs runtime et les frontieres applicatives sans rouvrir W01 sur le packet model.

## Mecanismes/Structures

| Document | Sujet principal | Claims fermes |
|---|---|---|
| Frontiere_EXE_Et_Objet_De_Communication.md | imports EMGUSB, objet comm, timer et stop applicatif | APP-001 |
| Boucle_Periodique_TX_RX_Et_Parseur.md | driver periodique, open close, threads et parseur RX | APP-002 |
| Remontee_UI_Et_Etats_Runtime.md | message 0x415, status, progression et couplage UI runtime | APP-001, APP-002 |

## Inconnues

- Correlation partielle: le thunk MFC exact qui route WM_TIMER vers le driver periodique n'est pas catalogue ici.
- Correlation partielle: la table complete des consommateurs UI du message 0x415 reste hors W03.
- Hypothese de travail: W04 refermera une partie du couplage UI runtime en le reliant aux map indices et serializers.

## Implications pratiques

- Un client moderne peut ignorer l'heritage MFC au niveau implementation, mais pas la structure logique qu'il portait: objet runtime partage, timer, files TX RX et bus d'evenements.
- W04 peut maintenant raccorder les vues et les sous-pages a un runtime deja borne, plutot que de repartir d'une vue purement protocolaire.

## Sources amont

- GHI-001
- GHI-002
- GHI-004
- DOC-001
- DOC-002