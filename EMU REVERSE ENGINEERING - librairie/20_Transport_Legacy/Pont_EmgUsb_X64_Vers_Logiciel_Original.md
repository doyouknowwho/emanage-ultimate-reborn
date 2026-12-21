# Pont_EmgUsb_X64_Vers_Logiciel_Original

## Objectif

Fixer l'architecture finale qui permet a `eManagerII.exe` d'origine de fonctionner sur Windows 10/11 x64 avec le boitier reel, ainsi que les preuves courtes qui ferment la validation runtime.

## Perimetre

- Couche dominante: transport legacy remplace
- Inclus: `EmgUsb.dll` de remplacement, broker local user-mode, republication du key path InstallShield, preuves de session et de lecture live depuis l'EXE d'origine
- Exclu: packaging final hors workspace, write-side `Cmd0 = 03`, semantique complete de toutes les vues UI

## Faits etablis

- Confirme: le pont final remplace `EmgUsb.dll` par un shim x86 charge par `eManagerII.exe`, puis delegue les six appels `EMGUSB_*` utiles a un broker Python local qui reemploie le transport USB moderne deja valide.
- Confirme: la dependance bloquante du logiciel original n'etait pas le protocole A0 ni le driver noyau legacy, mais une surface de transport courte `IsConnected/Open/Close/Write/CheckInQue/Read` et une key path InstallShield stalee pour certaines vues map.
- Confirme: sur boitier reel, l'EXE d'origine envoie `A0 11 01`, recoit `A1 11 01`, entre en short poll `A0 05 06 -> A1 05 06`, puis declenche des lectures `A0 07 04` avec reponses `A1 xx 04` valides.
- Confirme: la correction UI map ne passe pas par le bus USB. Elle passe par la republication automatique de `C:\Users\<you>\Desktop\<original software folder>\2.32\logiciel` vers le runtime bridge afin de satisfaire l'auto-reparation InstallShield deja enregistree sur la machine.
- Correlation partielle: les buffers longs lus pendant la session contiennent des segments `A2 DD 08`, coherents avec un flux runtime actif pilote par l'EXE, mais la decomposition complete de toutes ces lectures n'est pas encore close cote librairie.

## Mecanismes/Structures

### Architecture retenue

1. `eManagerII.exe` charge un `EmgUsb.dll` x86 de remplacement.
2. Le shim exporte les symboles `EMGUSB_*` attendus et parle a `127.0.0.1:28031`.
3. Le broker Python ouvre le boitier par le chemin user-mode moderne et expose une FIFO RX compatible `CheckInQue/Read`.
4. Le lanceur clone le runtime original, remplace `EmgUsb.dll`, puis publie une jonction vers l'ancien key path MSI si une installation legacy est deja inscrite dans le registre.

### Frontiere utile du remplacement

| Piece | Role | Interface fermee |
|---|---|---|
| `bridge_emgusb/shim/out/EmgUsb.dll` | ABI x86 visible par l'EXE | `EMGUSB_*` |
| `rebuild_client/src/emu_client/emgusb_bridge.py` | broker local | protocole localhost simple + FIFO RX |
| `bridge_emgusb/launch_original_with_bridge.ps1` | orchestration runtime et key path MSI | lancement local, jonction legacy |

## Inconnues

- Correlation partielle: la meilleure forme de packaging hors workspace reste a figer entre bundle Python brut, venv portable ou broker fige en executable.
- Correlation partielle: les segments `A2 DD 08` observes dans les lectures longues de l'EXE meritent encore une fermeture de parsing si l'on veut documenter finement le live original cote librairie.

## Implications pratiques

- Pour partager le bridge sans recompiler, le minimum utile est le prebuilt `EmgUsb.dll`, le broker Python, le lanceur et le payload original du logiciel.
- Le driver noyau Vista 32 bits n'est plus une dependance runtime du chemin retenu.
- Sur une machine deja marquee par InstallShield, il faut conserver la republication automatique du key path legacy sous peine de faire reapparaitre les popups de reparation lors de l'ouverture de certaines maps.

## Sources amont

- `bridge_emgusb/launch_original_with_bridge.ps1`
- `bridge_emgusb/shim/emgusb_shim.c`
- `bridge_emgusb/README.md`
- `rebuild_client/src/emu_client/emgusb_bridge.py`
- `notes/hardware_tests/2026-03-12_test_025_original_software_bridge_x64.md`