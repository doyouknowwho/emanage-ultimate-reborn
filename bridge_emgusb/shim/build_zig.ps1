param(
    [string]$ZigVersion = "0.15.2"
)

$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$toolsDir = Join-Path $scriptDir ".tools"
$zigDir = Join-Path $toolsDir ("zig-x86_64-windows-" + $ZigVersion)
$zigExe = Join-Path $zigDir "zig.exe"
$zigZip = Join-Path $toolsDir ("zig-x86_64-windows-" + $ZigVersion + ".zip")
$zigUrl = "https://ziglang.org/download/$ZigVersion/zig-x86_64-windows-$ZigVersion.zip"
$sourceFile = Join-Path $scriptDir "emgusb_shim.c"
$defFile = Join-Path $scriptDir "emgusb_shim.def"
$outDir = Join-Path $scriptDir "out"
$outDll = Join-Path $outDir "EmgUsb.dll"

New-Item -ItemType Directory -Path $toolsDir -Force | Out-Null
New-Item -ItemType Directory -Path $outDir -Force | Out-Null

if (-not (Test-Path $zigExe)) {
    Write-Host "Downloading Zig $ZigVersion from $zigUrl"
    Invoke-WebRequest -Uri $zigUrl -OutFile $zigZip
    Expand-Archive -Path $zigZip -DestinationPath $toolsDir -Force
}

& $zigExe cc `
    -target x86-windows-gnu `
    -shared `
    -Os `
    -o $outDll `
    $sourceFile `
    $defFile `
    -lws2_32

if (-not (Test-Path $outDll)) {
    throw "Zig build did not produce $outDll"
}

Write-Host "Built $outDll"