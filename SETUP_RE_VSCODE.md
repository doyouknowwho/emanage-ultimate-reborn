# SETUP — Stack Reverse Engineering VS Code + Ghidra + MCP

## Versions installées

| Composant | Version | Chemin |
|----|----|----|
| Windows | 10/11 x64 | — |
| VS Code | 1.110.1 | `%USERPROFILE%\AppData\Local\Programs\Microsoft VS Code\` |
| GitHub Copilot Chat | 0.38.2 | extension VS Code |
| Java JDK | 25 (Oracle) | `C:\Program Files\Java\jdk-25` |
| Python | 3.13 | `C:\Users\<you>\AppData\Local\Programs\Python\Python313\python.exe` |
| Git | 2.50.0 | dans PATH |
| Ghidra | 12.0.4 (03/03/2026) | `C:\Users\<you>\ghidra_12.0.4_PUBLIC\` |
| GhidraMCP | 1.4 (buildé depuis sources) | `C:\Users\<you>\GhidraMCP\` |
| mcp (Python) | 1.5.0 | package système Python 3.13 |
| requests (Python) | 2.32.3 | package système Python 3.13 |


---

## Chemins exacts

```
Ghidra installation       : C:\Users\<you>\ghidra_12.0.4_PUBLIC\
Ghidra projet RE          : C:\Users\<you>\EMU_ReverseEngineering.gpr
Ghidra plugin GhidraMCP   : C:\Users\<you>\ghidra_12.0.4_PUBLIC\Extensions\Ghidra\GhidraMCP\
Bridge MCP Python         : C:\Users\<you>\GhidraMCP\bridge_mcp_ghidra.py
Sources GhidraMCP         : C:\Users\<you>\GhidraMCP\
mcp.json workspace        : <workspace>\.vscode\mcp.json
Instructions Copilot      : <workspace>\.github\copilot-instructions.md
Binaires cibles           : <workspace>\original_software GReddy e-manage Ultimate\
JAVA_HOME                 : C:\Program Files\Java\jdk-25
```


---

## Composants installés

### Plugin Ghidra (GhidraMCPPlugin)

* Compilé manuellement depuis les sources GhidraMCP avec Java 25 + JARs Ghidra 12.0.4
* Installé dans `Extensions\Ghidra\GhidraMCP\`
* Activé via : CodeBrowser → File → Configure → Developer → GhidraMCPPlugin ✓
* Expose un serveur HTTP sur `http://127.0.0.1:8080/`

### Bridge Python MCP

* `bridge_mcp_ghidra.py` fait le pont entre VS Code Copilot Agent (MCP stdio) et le serveur HTTP Ghidra
* Configuré dans `.vscode/mcp.json` avec transport `stdio`


---

## Comment relancer la stack

### À chaque session de reverse

**Étape 1 — Lancer Ghidra :**

```
Double-clique : C:\Users\<you>\ghidra_12.0.4_PUBLIC\ghidraRun.bat
```

**Étape 2 — Ouvrir le projet et le binaire :**

* File → Open Project → `C:\Users\<you>\EMU_ReverseEngineering.gpr`
* Double-clique sur le binaire voulu (ex : `eManagerII.exe`)
* CodeBrowser s'ouvre → le serveur HTTP se lance automatiquement sur port 8080

**Étape 3 — Vérifier que le serveur tourne :**

```powershell
python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/list_functions').status)"
# Attendu : 200
```

**Étape 4 — Utiliser Copilot Agent dans VS Code :**

* Ouvre le panneau Chat (Ctrl+Alt+I)
* Mode : **Agent**
* Le serveur `ghidramcp` est automatiquement disponible via `.vscode/mcp.json`
* Les tools `mcp_ghidramcp_*` sont interrogeables directement


---

## Importer un nouveau binaire (headless, sans GUI)

```powershell
$ghidra = "C:\Users\<you>\ghidra_12.0.4_PUBLIC"
$projet = "C:\Users\<you>"
$nom    = "EMU_ReverseEngineering"
$binaire = "C:\path\to\emanage-ultimate-reborn\original_software GReddy e-manage Ultimate\eManagerII.exe"

& "$ghidra\support\analyzeHeadless.bat" $projet $nom -import $binaire -overwrite
```

Ensuite ouvrir le binaire dans le CodeBrowser GUI pour que le MCP le voie.


---

## Procédure de test minimale (smoke test)

Avec Ghidra ouvert + CodeBrowser actif sur un binaire :

```powershell
# 1. Vérifier le serveur
python -c "
import urllib.request
r = urllib.request.urlopen('http://127.0.0.1:8080/list_functions')
print('Serveur OK :', r.status)
data = r.read(500).decode()
print(data[:300])
"
```

Puis dans Copilot Agent, taper :

```
Liste les 10 premières fonctions de eManagerII.exe
```

→ Copilot appelle `mcp_ghidramcp_list_functions` automatiquement.

```
Décompile la fonction d'entrée (entrypoint)
```

→ Copilot appelle `mcp_ghidramcp_get_current_function` puis `mcp_ghidramcp_decompile_function`.

```
Liste tous les imports de eManagerII.exe
```

→ Copilot appelle `mcp_ghidramcp_list_imports`.


---

## Binaires cibles dans le projet

| Fichier | Priorité | Description |
|----|----|----|
| `eManagerII.exe` | **1 — PRINCIPALE** | Application PC complète |
| `EmgUsb.dll` | 2 | Couche USB propriétaire |
| `SiUSBXp.dll` | 3 | Driver Silicon Labs bas niveau |
| `e_manage2US.dll` | 4 | Localisation US + logique métier |
| `e_manage2JP.dll` | 4 | Localisation JP |
| `driver/emng2usb.sys` | 5 | Driver kernel USB WDM |
| `driver/silib.sys` | 5 | Driver kernel SiLabs |


---

## En cas de problème

### Serveur GhidraMCP ne répond pas


1. Vérifier que le CodeBrowser est ouvert (pas seulement le Project Manager)
2. Edit → Tool Options → GhidraMCP HTTP Server → vérifier port = 8080
3. File → Configure → Developer → vérifier que GhidraMCPPlugin est coché

### Plugin GhidraMCPPlugin absent de la liste Developer

* Vérifier que le dossier existe : `C:\Users\<you>\ghidra_12.0.4_PUBLIC\Extensions\Ghidra\GhidraMCP\lib\GhidraMCP.jar`
* File → Install Extensions → cocher GhidraMCP → Restart

### Recompiler le plugin après une mise à jour Ghidra

```powershell
$base  = "C:\Users\<you>\GhidraMCP"
$java  = "C:\Program Files\Java\jdk-25\bin"
$g     = "C:\Users\<you>\ghidra_12.0.4_PUBLIC"
$lib   = "$base\lib"

# Recopier les JARs si version Ghidra changée
Copy-Item "$g\Ghidra\Features\Base\lib\Base.jar"                          "$lib\Base.jar" -Force
Copy-Item "$g\Ghidra\Features\Decompiler\lib\Decompiler.jar"              "$lib\Decompiler.jar" -Force
Copy-Item "$g\Ghidra\Framework\Docking\lib\Docking.jar"                   "$lib\Docking.jar" -Force
Copy-Item "$g\Ghidra\Framework\Generic\lib\Generic.jar"                   "$lib\Generic.jar" -Force
Copy-Item "$g\Ghidra\Framework\Project\lib\Project.jar"                   "$lib\Project.jar" -Force
Copy-Item "$g\Ghidra\Framework\SoftwareModeling\lib\SoftwareModeling.jar" "$lib\SoftwareModeling.jar" -Force
Copy-Item "$g\Ghidra\Framework\Utility\lib\Utility.jar"                   "$lib\Utility.jar" -Force
Copy-Item "$g\Ghidra\Framework\Gui\lib\Gui.jar"                           "$lib\Gui.jar" -Force

# Compiler
$cp = (Get-ChildItem $lib -Filter "*.jar" | Select-Object -ExpandProperty FullName) -join ";"
$outDir = "$base\target\classes"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
& "$java\javac.exe" -cp $cp -d $outDir "$base\src\main\java\com\lauriewired\GhidraMCPPlugin.java"

# Packager
& "$java\jar.exe" --create --file "$base\target\GhidraMCP.jar" --manifest "$base\src\main\resources\META-INF\MANIFEST.MF" -C $outDir .

# Installer
$extDest = "$g\Extensions\Ghidra\GhidraMCP"
Copy-Item "$base\target\GhidraMCP.jar" "$extDest\lib\GhidraMCP.jar" -Force
Write-Host "Done — redémarre Ghidra"
```


