# Remontee UI et etats runtime

## Objectif

Montrer comment eManagerII.exe relie l'objet de communication a l'interface via un message custom et quelques champs d'etat partages.

## Perimetre

- Lot: W03
- Claims couverts: APP-001, APP-002
- Inclus: binding hwnd message, evenements FUN_0042c160, lecture du statut, progression et exemples de controle UI du poll etendu
- Exclu: inventaire exhaustif des consommateurs 0x415, catalogue complet des pages et ressources

## Faits etablis

- Confirme: FUN_0042bbb0 memorise la fenetre cible a +0x64 et le message custom a +0x68; W03 n'observe qu'un binding explicite vers 0x415 depuis l'initialisation du main frame.
- Confirme: FUN_0042c160 envoie SendMessageA(hwnd, 0x415, eventId, payload) apres avoir memorise le dernier event dans l'objet.
- Confirme: le main frame lit le code de statut courant dans comm+0x5C et le convertit en texte UI via FUN_00439c90.
- Confirme: le dialogue de progression lit le pourcentage courant dans comm+0x60, s'arrete si ce pourcentage depasse 99, et se ferme aussi si main_frame+0x7710 passe a 1.
- Confirme: l'event 0x0B n'ecrit que main_frame+0x7714; l'event 0x0C pose main_frame+0x7710 = 1 et main_frame+0x7714 = 100.
- Confirme: des handlers de pages UI pilotent directement des flags du comm object, par exemple le gate du poll etendu a +0x54 et le selecteur a +0x58.
- Correlation partielle: la table complete des consommateurs 0x415 n'est pas fermee dans W03; seules les branches necessaires pour le statut et la progression sont bornees.

## Mecanismes/Structures

### Contrat UI minimal

| Champ | Role |
|---:|---|
| comm+0x5C | code de statut ou de workflow lu par le main frame |
| comm+0x60 | progression numerique lue par les dialogues |
| comm+0x64 | hwnd cible des evenements |
| comm+0x68 | identifiant du message custom |
| main_frame+0x7710 | latch de completion pour certains dialogues |
| main_frame+0x7714 | miroir de progression ou d'etat latente |

### Chemin de remontee minimal

1. Une branche protocolaire ou un workflow met a jour l'etat dans l'objet de communication.
2. FUN_0042c160 emet un evenement synchrone vers la fenetre principale.
3. Le main frame ou un dialogue lit ensuite soit le code +0x5C, soit la progression +0x60, soit les latches +0x7710 +0x7714.
4. Les vues mettent a jour leur texte, ferment un dialogue ou ajustent un workflow sans parler directement a EMGUSB.DLL.

### Exemples de couplage UI vers runtime

- FUN_00403130 active le poll etendu via FUN_0042c120 quand comm+0x54 vaut encore 0.
- FUN_00403450 bascule le selecteur etendu via FUN_00432c80 sur start, puis FUN_00432c90 sur stop.
- Les vues de progression appellent FUN_00438490 et FUN_004384A0 pour lire la progression et le statut de completion depuis le runtime commun.

## Inconnues

- Correlation partielle: la fonction MFC precise qui dispatche 0x415 vers chaque case UI n'est pas cataloguee en entier dans ce lot.
- Correlation partielle: la semantique de tous les codes de +0x5C depend encore de workflows qui seront decrits plus loin par scenario ou par mapping.

## Implications pratiques

- Un client moderne peut remplacer SendMessageA par un bus d'evenements ou un store d'etat, a condition de conserver la separation entre production d'evenements et consommation UI.
- Les vues modernes devront lire un etat runtime partage. Les controles de page ne doivent pas ouvrir leur propre transport ni contourner l'objet de communication.

## Sources amont

- GHI-002
- GHI-004
- DOC-001
- DOC-002