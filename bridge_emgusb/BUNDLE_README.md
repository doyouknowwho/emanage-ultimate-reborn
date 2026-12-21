# Bundle shippable EmgUsb x64

## Objectif

Produire un bundle runtime pret a zipper et a partager pour lancer `eManagerII.exe` d'origine sur Windows 10/11 x64 avec le bridge `EmgUsb.dll` deja valide sur boitier reel.

## Scripts ajoutes

- `bridge_emgusb/install_bridge_requirements.ps1` et `.cmd` : installe `pyusb` dans l'environnement Python choisi
- `bridge_emgusb/launch_original_with_bridge.cmd` : wrapper simple pour lancer le bridge sans taper la commande PowerShell complete
- `bridge_emgusb/build_shippable_bundle.ps1` : fabrique le dossier `dist/` et le zip final

## Contenu du bundle produit

- `bridge_emgusb/` avec le lanceur, l'installateur de dependances, le shim prebuilt et les sources de rebuild du shim
- `rebuild_client/run_emgusb_bridge.py`
- `rebuild_client/src/emu_client/`
- `original_software GReddy e-manage Ultimate/`
- `bridge_emgusb/docs/` avec la note d'architecture finale et la preuve de validation hardware
- `MANIFEST.txt` et `SHA256SUMS.txt`

## Utilisation cote destinataire

```powershell
& .\bridge_emgusb\install_bridge_requirements.ps1
& .\bridge_emgusb\launch_original_with_bridge.ps1
```

Ou en wrappers `.cmd` :

```cmd
bridge_emgusb\install_bridge_requirements.cmd
bridge_emgusb\launch_original_with_bridge.cmd
```

## Fabrication du zip

```powershell
& .\bridge_emgusb\build_shippable_bundle.ps1
```

Le script produit :

- `bridge_emgusb/dist/emgusb-original-software-bridge-x64/`
- `bridge_emgusb/dist/emgusb-original-software-bridge-x64.zip`
