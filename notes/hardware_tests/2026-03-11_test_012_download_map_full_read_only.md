# Test 012 - Download map full read-only

## Statut
- Execution live sur boitier branche, moteur allume.
- Resultat final: passe proactive apparemment complete, a confirmer par projection ou replay resumee.

## Objectif
- Rejouer en lecture seule l'ensemble connu des `A0 07 04` de la phase de download observee dans la capture, afin de verifier que le client moderne peut lire la cartographie complete du boitier.

## Safety mode
- `guarded-write`

## Preconditions
- Test 011 valide sur une lecture explicite unique `A0 07 04`.
- Commande `download-map` branchee dans la CLI et testee unitairement.

## Script / logiciel de test
- Commande: `python rebuild_client/run_download_map.py --timeout-ms 1000`

## Observations
- La sortie complete a depasse la taille inline du terminal et a ete persistee dans un fichier temporaire Copilot.
- La fin de sequence observee atteint `page = 30 (0x1E)`, `subpage = 18 (0x12)`, c'est-a-dire le dernier selecteur prevu dans la table de download connue.
- `writes_attempted = 265`, soit `1 connect + 264 lectures map`, ce qui correspond exactement a la cardinalite du jeu de download connu.
- `closed = true`
- La queue finale contient encore des blocs data valides, y compris `page 30 / subpage 18` avec `data_length = 8`.
- Aucun `error` n'a ete observe en fin de run, mais le champ `status` du JSON persiste n'a pas pu etre relu directement depuis l'artefact temporaire tronque par l'outil.

## Conclusion
- Tous les indices disponibles convergent vers une passe de download complete en lecture seule sur le boitier reel.
- Le client moderne semble maintenant capable de rejouer la phase de lecture proactive capture-backed a l'echelle complete, pas seulement sur un bloc unique.
- La prochaine etape naturelle est de rejouer ce download avec projection EM2 vers un fichier de sortie, puis de comparer l'image obtenue a un `.EM2` de reference.

## Compte rendu de test
- Ce test marque le passage du simple handshake a une lecture extensive du contenu device.