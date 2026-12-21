# Plan de lots

## Principe

L'ordre de redaction recommande suit la densite de preuve et le niveau de contradiction residuel, pas l'ordre historique des anciens rapports.

## Lots recommandes pour la phase write

| Lot | Dossiers cibles | Objectif du lot | Claims d'entree minimum | Exclusions explicites |
|---|---|---|---|---|
| W01 | 20_Transport_Legacy; 30_Protocole_EMU | Rediger le socle transport legacy et le chemin A0 lisible par un implementateur moderne. | TRN-001 a TRN-005; PRO-001 a PRO-007 | Pas de prose definitive sur B0 C0 terrain, selector 1 non capture, bootloader |
| W02 | 40_Formats_Offline | Rediger EM2 coeur, projection read-side, contraintes write-safe et fermeture evidence-backed de `LG2` v3. | FMT-001 a FMT-004 | `IDX` et `DEF` restent bornes comme partiels tant que leurs parsers ou leur semantique fine ne sont pas fermes |
| W03 | 10_Application_PC | Rediger l'architecture eManagerII.exe utile au remplacant: threads, timers, opens closes, dispatch. | APP-001, APP-002, plus les claims W01 necessaires | Pas de catalogue exhaustif des fenetres MFC ni des ressources UI |
| W04 | 50_Mapping_UI_Runtime_Fichier | Rediger la cartographie map index subpage vers serializers, runtime et regions fichier. | MAP-001, MAP-002, FMT-002, FMT-004 | B0 C0 restent marques statiques tant qu'aucune capture ne les ferme |
| W05 | 60_Scenarios_Operationnels | Rediger les scenarios reproductibles de connexion, import, export, polling et captures cibles. | SCN-001 a SCN-003, NOTE-007 | Pas de scenario firmware ni de claims hardware non observes |
| W06 | 90_Annexes_Preuve | Ranger les contradictions, inconnues, claims archives et notes QA de lots. | REGISTRES de 00_Gouvernance complets | Aucune exclusion; c'est la couche de cloture et d'audit |

## Ordre recommande

W01 -> W02 -> W03 -> W04 -> W05 -> W06

## Etat au 2026-03-11

- W01, W02, W03, W04, W05 et W06 sont rediges et valides en gouvernance.
- La couche `40_Formats_Offline` a ensuite ete consolidee par la fermeture operatoire de `LG2` v3; les reliquats offline portent maintenant surtout sur `IDX`, `DEF`, les profils float logger et les canaux calcules `1219..1221`.

## Pourquoi cet ordre

- W01 pose le vocabulaire technique commun du reste de la bibliotheque.
- W02 ferme la couche EM2 sans attendre les sujets terrain plus fragiles.
- W03 et W04 reutilisent le socle protocole et formats deja stabilise.
- W05 redige les scenarios seulement apres stabilisation du langage de couches et des claims.
- W06 cloture la bibliotheque avec les preuves secondaires, les archives et la QA de lots.

## Meilleur prochain batch

Aucun batch write supplementaire n'est recommande pour le scope `all` actuel. La phase write est complete; la suite utile est un retour en phase `read` ciblee pour fermer `INC-004`, `INC-002`, `INC-001` et `INC-009`, puis une mise a jour selective des registres et des chapitres techniques touches par ces nouvelles preuves.