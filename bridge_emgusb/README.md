# Bridge EmgUsb x64

## Objectif

Lister le paquet minimal a garder pour partager le bridge qui permet a `eManagerII.exe` 32 bits de parler au boitier reel sur Windows 10/11 x64.

## Bundle minimal a partager

### Obligatoire

- `bridge_emgusb/launch_original_with_bridge.ps1`
- `bridge_emgusb/shim/out/EmgUsb.dll`
- `rebuild_client/run_emgusb_bridge.py`
- `rebuild_client/src/emu_client/`
- `original_software GReddy e-manage Ultimate/`

### Obligatoire sur la machine cible

- Windows 10/11 x64
- Python 64 bits accessible soit via `bridge_emgusb/launch_original_with_bridge.ps1 -PythonExe ...`, soit via `.venv\Scripts\python.exe`, soit via `python.exe` ou `py.exe`
- package Python `pyusb`
- acces user-mode fonctionnel au device `VID 0D89 / PID 0301`

### Optionnel seulement si le destinataire doit reconstruire le shim

- `bridge_emgusb/shim/emgusb_shim.c`
- `bridge_emgusb/shim/emgusb_shim.def`
- `bridge_emgusb/shim/build_zig.ps1`

## Fichiers non necessaires pour un partage runtime

- `bridge_emgusb/shim/.tools/`
- `bridge_emgusb/runtime/`
- logs `EmgUsbShim.log`, `broker_stdout.log`, `broker_stderr.log`, `emgusb_bridge_runtime.log`
- `rebuild_client/tests/`

## Installation minimale

1. Placer le dossier `original_software GReddy e-manage Ultimate/` dans le workspace ou conserver un clone deja prepare.
2. Installer Python puis `pyusb`.
3. Lancer `bridge_emgusb/launch_original_with_bridge.ps1`.

Exemple:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip pyusb
& .\bridge_emgusb\launch_original_with_bridge.ps1
```

## Notes pratiques

- Le lanceur republie automatiquement le runtime courant vers l'ancien key path InstallShield si une entree `GReddy e-manage Ultimate` existe deja dans le registre. Cela evite la reparation MSI quand une vue map demande `eManagerII.exe` a son ancien emplacement.
- Le prebuilt `bridge_emgusb/shim/out/EmgUsb.dll` suffit pour un partage runtime. Zig n'est utile que pour modifier ou recompiler le shim.
- Si `pyusb` ne peut pas ouvrir le boitier sur une autre machine, il faut retablir un acces user-mode compatible, par exemple via WinUSB ou libusbK. Le bridge n'a pas besoin du driver noyau Vista 32 bits original.