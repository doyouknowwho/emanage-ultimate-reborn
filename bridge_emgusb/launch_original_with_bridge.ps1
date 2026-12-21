param(
    [switch]$Build,
    [int]$Port = 28031,
    [string]$BridgeHost = "127.0.0.1",
    [string]$PythonExe
)

$ErrorActionPreference = "Stop"

$workspaceRoot = Split-Path -Parent $PSScriptRoot
$originalDir = Join-Path $workspaceRoot "original_software GReddy e-manage Ultimate"
$runtimeRoot = Join-Path $PSScriptRoot "runtime"
$runtimeDir = Join-Path $runtimeRoot "eManagerII-bridge"
$shimBuildScript = Join-Path $PSScriptRoot "shim\build_zig.ps1"
$shimDll = Join-Path $PSScriptRoot "shim\out\EmgUsb.dll"
$brokerScript = Join-Path $workspaceRoot "rebuild_client\run_emgusb_bridge.py"
$brokerStdout = Join-Path $runtimeRoot "broker_stdout.log"
$brokerStderr = Join-Path $runtimeRoot "broker_stderr.log"
$brokerLog = Join-Path $runtimeRoot "emgusb_bridge_runtime.log"
$shimLog = Join-Path $runtimeDir "EmgUsbShim.log"
$exePath = Join-Path $runtimeDir "eManagerII.exe"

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

function Get-GreddyLegacyProgramPath {
    $roots = @(
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    )

    $entry = Get-ChildItem $roots -ErrorAction SilentlyContinue |
    Get-ItemProperty -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -eq 'GReddy e-manage Ultimate' -and $_.InstallSource } |
    Select-Object -First 1

    if ($null -eq $entry) {
        return $null
    }

    return (Join-Path $entry.InstallSource 'logiciel')
}

function Publish-LegacyInstallPath {
    param(
        [Parameter(Mandatory = $true)]
        [string]$TargetDir,
        [string]$LegacyProgramDir
    )

    if ([string]::IsNullOrWhiteSpace($LegacyProgramDir)) {
        return $null
    }

    $legacyParent = Split-Path $LegacyProgramDir -Parent
    if (-not (Test-Path $legacyParent)) {
        New-Item -ItemType Directory -Path $legacyParent -Force | Out-Null
    }

    if (-not (Test-Path $LegacyProgramDir)) {
        try {
            New-Item -ItemType Junction -Path $LegacyProgramDir -Target $TargetDir -Force | Out-Null
            return 'junction-created'
        }
        catch {
            robocopy $TargetDir $LegacyProgramDir /E /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null
            $copyCode = $LASTEXITCODE
            if ($copyCode -gt 7) {
                throw "Unable to publish legacy program dir at $LegacyProgramDir"
            }
            return 'copied'
        }
    }

    $existingExe = Join-Path $LegacyProgramDir 'eManagerII.exe'
    if (-not (Test-Path $existingExe)) {
        robocopy $TargetDir $LegacyProgramDir /E /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null
        $copyCode = $LASTEXITCODE
        if ($copyCode -gt 7) {
            throw "Unable to sync legacy program dir at $LegacyProgramDir"
        }
        return 'synced'
    }

    return 'present'
}

function Clear-DeviceHolders {
    param([int]$Port)

    # Close every eManagerII.exe (original or a previous bridge run) so the box's
    # WinUSB handle is released before the broker tries to claim it.
    Get-Process eManagerII -ErrorAction SilentlyContinue | ForEach-Object {
        try { Stop-Process -Id $_.Id -Force -ErrorAction Stop } catch {}
    }

    # Kill any stray broker still bound to the bridge port.
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match 'run_emgusb_bridge' } |
    ForEach-Object {
        try { Stop-Process -Id $_.ProcessId -Force -ErrorAction Stop } catch {}
    }

    $listener = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($listener) {
        try { Stop-Process -Id $listener.OwningProcess -Force -ErrorAction Stop } catch {}
    }

    Start-Sleep -Milliseconds 800
}

New-Item -ItemType Directory -Path $runtimeRoot -Force | Out-Null

Clear-DeviceHolders -Port $Port

$pythonExe = Resolve-PythonExe -WorkspaceRoot $workspaceRoot -RequestedPath $PythonExe

if ($Build -or -not (Test-Path $shimDll)) {
    & $shimBuildScript
}

if (-not (Test-Path $shimDll)) {
    throw "Missing shim DLL at $shimDll"
}
if ([string]::IsNullOrWhiteSpace($pythonExe) -or -not (Test-Path $pythonExe)) {
    throw "Missing Python environment at $pythonExe"
}

New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null

robocopy $originalDir $runtimeDir /E /R:1 /W:1 /NFL /NDL /NJH /NJS | Out-Null
$robocopyCode = $LASTEXITCODE
if ($robocopyCode -gt 7) {
    throw "robocopy failed with exit code $robocopyCode"
}

$runtimeLegacyDll = Join-Path $runtimeDir "EmgUsb.original.dll"
if ((Test-Path (Join-Path $runtimeDir "EmgUsb.dll")) -and -not (Test-Path $runtimeLegacyDll)) {
    Copy-Item (Join-Path $runtimeDir "EmgUsb.dll") $runtimeLegacyDll -Force
}
Copy-Item $shimDll (Join-Path $runtimeDir "EmgUsb.dll") -Force

$legacyProgramDir = Get-GreddyLegacyProgramPath
$legacyPublishState = Publish-LegacyInstallPath -TargetDir $runtimeDir -LegacyProgramDir $legacyProgramDir

$env:EMU_EMGUSB_BRIDGE_HOST = $BridgeHost
$env:EMU_EMGUSB_BRIDGE_PORT = [string]$Port

$brokerArgs = @(
    ('"' + $brokerScript + '"'),
    "--host", $BridgeHost,
    "--port", [string]$Port,
    "--log-file", ('"' + $brokerLog + '"'),
    "--verbose"
)

$brokerProcess = Start-Process -FilePath $pythonExe -ArgumentList $brokerArgs -WorkingDirectory $workspaceRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput $brokerStdout -RedirectStandardError $brokerStderr
Start-Sleep -Milliseconds 750
if ($brokerProcess.HasExited) {
    throw "Broker exited early. See $brokerStdout and $brokerStderr"
}

$emuProcess = Start-Process -FilePath $exePath -WorkingDirectory $runtimeDir -PassThru

Write-Host "Bridge runtime ready"
Write-Host "Broker PID: $($brokerProcess.Id)"
Write-Host "eManagerII PID: $($emuProcess.Id)"
Write-Host "Runtime dir: $runtimeDir"
if ($legacyProgramDir) {
    Write-Host "Legacy MSI key path: $legacyProgramDir ($legacyPublishState)"
}
Write-Host "Python exe: $pythonExe"
Write-Host "Broker log: $brokerLog"
Write-Host "Shim log: $shimLog"

# robocopy and other native calls leak non-zero $LASTEXITCODE even on success.
# Exit cleanly so callers (e.g. the .exe launcher) can trust the exit code.
exit 0