# Registre des contradictions

## Regle d'usage

- Ce registre ne cherche pas a reexpliquer tout le sujet; il fige seulement les tie-breaks utiles a la future redaction.
- Une contradiction resolue ici ne doit pas reapparaitre dans les chapitres finaux comme si elle etait encore neutre.

| ID | Statut | Enonce remplace | Enonce retenu pour la librairie | Sources decisives | Impact principal |
|---|---|---|---|---|---|
| CTD-001 | Confirme | Le paquet EMU serait [GROUP][CMD][LEN_LE sur 2 octets][PAYLOAD][CKSUM]. | Le paquet utile est [Type][Length][Cmd0][Cmd1][Data][Checksum] avec Length sur 1 octet. | GHI-004, CAP-001, DOC-001 | 30_Protocole_EMU |
| CTD-002 | Confirme | Le checksum serait une somme nulle negative du type (-sum) & 0xFF. | Le checksum est une somme additive simple modulo 256. | GHI-004, CAP-001, DOC-001 | 30_Protocole_EMU |
| CTD-003 | Confirme | L'exemple A0 08 06 00 40 64 00 52 40 37 E5 serait une trame unitaire valide. | Seuls les 8 premiers octets forment le paquet valide capture; le reste ne doit pas etre repris comme exemple canonique. | CAP-001, DOC-001, DOC-002 | 30_Protocole_EMU |
| CTD-004 | Confirme | Les signatures A0 49 03, A0 47 03, A0 56 03, etc. seraient des familles d'opcodes distinctes. | Ces octets sont majoritairement des longueurs totales de trames associees a Cmd0 03 et a des serializers de sous-pages. | GHI-004, CAP-001, DOC-006 | 30_Protocole_EMU |
| CTD-005 | Confirme | EmgUsb.dll serait le lieu du protocole applicatif EMU. | EmgUsb.dll est un shim USBXpress mince; le framing et la logique de session vivent dans l'EXE. | GHI-006, GHI-004, DOC-007 | 20_Transport_Legacy |
| CTD-006 | Confirme | Les timeouts USBXpress seraient des globaux simples ou des attributs de handle. | Les timeouts sont portes par TLS et donc lies au thread appelant. | GHI-007, DOC-008 | 20_Transport_Legacy |
| CTD-007 | Confirme | EMGUSB_Open echouerait uniquement par retour -1. | EMGUSB_Open peut aussi retourner 0 sur certains echecs bas niveau apres match produit; ce chemin doit rester visible. | GHI-006, DOC-007 | 20_Transport_Legacy |
| CTD-008 | Confirme | L'export USB ecrit le meme modele binaire que le fichier EM2. | Le writer USB applique sa propre couche de transformation; le snapshot disque EM2 suit une persistance locale a trois segments fixes. | GHI-004, GHI-005, DOC-005 | 40_Formats_Offline |
| CTD-009 | Confirme | Les familles B0 C0 seraient deja prouvees en capture terrain. | Le routage B0 C0 est ferme statiquement, mais aucune trame B0 C0 n'est encore observee dans les captures actuelles. | CAP-001, DOC-006, NOTE-005 | 50_Mapping_UI_Runtime_Fichier |
| CTD-010 | Confirme | Les blobs 1E 04 de longueur 2581 dans emu_usb_unique_pairs.csv seraient des frames EMU valides. | Ils doivent etre traites comme des artefacts d'agregation et non comme une preuve contre le mapping EM2. | NOTE-003, NOTE-004, SCR-003 | 40_Formats_Offline |
| CTD-011 | Correlation partielle | Le port moderne devrait d'abord retroconcevoir emng2usb.sys et SiLib.sys en detail car une ABI kernel proprietaire pourrait porter le protocole EMU. | A ce stade, le package driver visible borne surtout un transport USBXpress generique; la couche kernel ne doit etre reouverte qu'en cas de symptome concret sur un prototype moderne. | ORIG-003, GHI-007, DOC-011 | 20_Transport_Legacy |