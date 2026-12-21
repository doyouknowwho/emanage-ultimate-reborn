param(
    [string]$BundleName = "emgusb-original-software-bridge-x64",
    [switch]$RebuildShim
)

$ErrorActionPreference = "Stop"

$workspaceRoot = Split-Path -Parent $PSScriptRoot
$distRoot = Join-Path $PSScriptRoot "dist"
$bundleRoot = Join-Path $distRoot $BundleName
$zipPath = Join-Path $distRoot ($BundleName + ".zip")

$originalDir = Join-Path $workspaceRoot "original_software GReddy e-manage Ultimate"
$clientRoot = Join-Path $workspaceRoot "rebuild_client"
$clientPackageDir = Join-Path $clientRoot "src\emu_client"
$clientBroker = Join-Path $clientRoot "run_emgusb_bridge.py"

$bridgeFiles = @(
    "README.md",
    "BUNDLE_README.md",
    "launch_original_with_bridge.ps1",
    "launch_original_with_bridge.cmd",
    "install_bridge_requirements.ps1",
    "install_bridge_requirements.cmd",
    "requirements-bridge.txt"
)

$shimDir = Join-Path $PSScriptRoot "shim"
$shimBuildScript = Join-Path $shimDir "build_zig.ps1"
$shimSource = Join-Path $shimDir "emgusb_shim.c"
$shimDef = Join-Path $shimDir "emgusb_shim.def"
$shimDll = Join-Path $shimDir "out\EmgUsb.dll"

$validationNote = Join-Path $workspaceRoot "notes\hardware_tests\2026-03-12_test_025_original_software_bridge_x64.md"
$architectureNote = Join-Path $workspaceRoot "EMU REVERSE ENGINEERING - librairie\20_Transport_Legacy\Pont_EmgUsb_X64_Vers_Logiciel_Original.md"

function Invoke-RobocopyTree {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Source,
        [Parameter(Mandatory = $true)]
        [string]$Destination,
        [string[]]$ExtraArgs = @('/E')
    )

    New-Item -ItemType Directory -Path $Destination -Force | Out-Null
    & robocopy $Source $Destination @ExtraArgs /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null
    $copyCode = $LASTEXITCODE
    if ($copyCode -gt 7) {
        throw "robocopy failed from $Source to $Destination with exit code $copyCode"
    }
}

function Write-AsciiFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path,
        [Parameter(Mandatory = $true)]
        [string[]]$Lines
    )

    $content = ($Lines -join [Environment]::NewLine) + [Environment]::NewLine
    [System.IO.File]::WriteAllText($Path, $content, [System.Text.Encoding]::ASCII)
}

function Get-BundleRelativePath {
    param(
        [Parameter(Mandatory = $true)]
        [string]$BasePath,
        [Parameter(Mandatory = $true)]
        [string]$TargetPath
    )

    return [System.IO.Path]::GetRelativePath($BasePath, $TargetPath).Replace('\', '/')
}

if ($RebuildShim -or -not (Test-Path $shimDll)) {
    & $shimBuildScript
}

$requiredPaths = @(
    $originalDir,
    $clientPackageDir,
    $clientBroker,
    $shimBuildScript,
    $shimSource,
    $shimDef,
    $shimDll,
    $validationNote,
    $architectureNote
)

foreach ($bridgeFile in $bridgeFiles) {
    $requiredPaths += (Join-Path $PSScriptRoot $bridgeFile)
}

foreach ($path in $requiredPaths) {
    if (-not (Test-Path $path)) {
        throw "Missing required bundle input: $path"
    }
}

New-Item -ItemType Directory -Path $distRoot -Force | Out-Null

if (Test-Path $bundleRoot) {
    Remove-Item $bundleRoot -Recurse -Force
}
if (Test-Path $zipPath) {
    Remove-Item $zipPath -Force
}

$bundleBridgeDir = Join-Path $bundleRoot "bridge_emgusb"
$bundleBridgeDocsDir = Join-Path $bundleBridgeDir "docs"
$bundleBridgeShimDir = Join-Path $bundleBridgeDir "shim"
$bundleBridgeShimOutDir = Join-Path $bundleBridgeShimDir "out"
$bundleClientDir = Join-Path $bundleRoot "rebuild_client"
$bundleClientSrcDir = Join-Path $bundleClientDir "src"
$bundleOriginalDir = Join-Path $bundleRoot "original_software GReddy e-manage Ultimate"

New-Item -ItemType Directory -Path $bundleBridgeDocsDir -Force | Out-Null
New-Item -ItemType Directory -Path $bundleBridgeShimOutDir -Force | Out-Null
New-Item -ItemType Directory -Path $bundleClientSrcDir -Force | Out-Null

foreach ($bridgeFile in $bridgeFiles) {
    Copy-Item (Join-Path $PSScriptRoot $bridgeFile) $bundleBridgeDir -Force
}

Copy-Item $shimBuildScript $bundleBridgeShimDir -Force
Copy-Item $shimSource $bundleBridgeShimDir -Force
Copy-Item $shimDef $bundleBridgeShimDir -Force
Copy-Item $shimDll $bundleBridgeShimOutDir -Force

Copy-Item $validationNote (Join-Path $bundleBridgeDocsDir "validation_original_software_bridge_x64.md") -Force
Copy-Item $architectureNote (Join-Path $bundleBridgeDocsDir "architecture_finale_pont_emgusb_x64.md") -Force

Copy-Item $clientBroker $bundleClientDir -Force
Invoke-RobocopyTree -Source $clientPackageDir -Destination (Join-Path $bundleClientSrcDir "emu_client") -ExtraArgs @('/E', '/XD', '__pycache__', '/XF', '*.pyc')
Invoke-RobocopyTree -Source $originalDir -Destination $bundleOriginalDir -ExtraArgs @('/E')

$manifestLines = @(
    "BundleName: $BundleName",
    "BuiltUtc: $((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))",
    "Launcher: bridge_emgusb/launch_original_with_bridge.ps1",
    "LauncherCmd: bridge_emgusb/launch_original_with_bridge.cmd",
    "DependencyInstaller: bridge_emgusb/install_bridge_requirements.ps1",
    "Shim: bridge_emgusb/shim/out/EmgUsb.dll",
    "Broker: rebuild_client/run_emgusb_bridge.py",
    "BrokerPackage: rebuild_client/src/emu_client/",
    "OriginalSoftware: original_software GReddy e-manage Ultimate/",
    "ProofDocs: bridge_emgusb/docs/"
)
Write-AsciiFile -Path (Join-Path $bundleRoot "MANIFEST.txt") -Lines $manifestLines

$hashLines = @()
foreach ($file in Get-ChildItem $bundleRoot -File -Recurse | Sort-Object FullName) {
    $relativePath = $file.FullName.Substring($bundleRoot.Length + 1).Replace([char]92, [char]47)
    $hash = (Get-FileHash -Path $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $hashLines += "$hash  $relativePath"
}
Write-AsciiFile -Path (Join-Path $bundleRoot "SHA256SUMS.txt") -Lines $hashLines

Compress-Archive -Path $bundleRoot -DestinationPath $zipPath -CompressionLevel Optimal

Write-Host "Bundle root: $bundleRoot"
Write-Host "Bundle zip: $zipPath"
