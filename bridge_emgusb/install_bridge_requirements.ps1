param(
    [string]$PythonExe
)

$ErrorActionPreference = "Stop"

$workspaceRoot = Split-Path -Parent $PSScriptRoot
$requirementsFile = Join-Path $PSScriptRoot "requirements-bridge.txt"

function Resolve-PythonExe {
    param([string]$WorkspaceRoot, [string]$RequestedPath)

    if (-not [string]::IsNullOrWhiteSpace($RequestedPath)) {
        return $RequestedPath
    }

    $venvPython = Join-Path $WorkspaceRoot ".venv\Scripts\python.exe"
    if (Test-Path $venvPython) {
        return $venvPython
    }

    $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($null -ne $pythonCommand -and $pythonCommand.Source) {
        return $pythonCommand.Source
    }

    $pyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($null -ne $pyLauncher -and $pyLauncher.Source) {
        return $pyLauncher.Source
    }

    return $null
}

$pythonExe = Resolve-PythonExe -WorkspaceRoot $workspaceRoot -RequestedPath $PythonExe
if ([string]::IsNullOrWhiteSpace($pythonExe) -or -not (Test-Path $pythonExe)) {
    throw "Missing Python environment at $pythonExe"
}

if (-not (Test-Path $requirementsFile)) {
    throw "Missing requirements file at $requirementsFile"
}

& $pythonExe -m pip install --upgrade pip
& $pythonExe -m pip install -r $requirementsFile

Write-Host "Bridge Python dependencies installed"
Write-Host "Python exe: $pythonExe"
Write-Host "Requirements: $requirementsFile"
