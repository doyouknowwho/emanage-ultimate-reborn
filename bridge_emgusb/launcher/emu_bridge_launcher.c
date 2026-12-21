/*
 * EMU Bridge Launcher
 *
 * Single-click .exe that starts the whole chain:
 *   - closes whatever is holding the USB box (handled by the PS1)
 *   - starts the Python broker
 *   - launches the bridged eManagerII.exe
 *
 * It simply locates launch_original_with_bridge.ps1 next to itself
 * (this .exe is expected to sit in bridge_emgusb\) and runs it through
 * PowerShell with ExecutionPolicy Bypass. All the real logic lives in
 * the PS1 so there is one source of truth.
 */

#include <windows.h>
#include <shlwapi.h>

#pragma comment(lib, "shlwapi.lib")

static void show_error(const wchar_t *msg)
{
    MessageBoxW(NULL, msg, L"EMU Bridge Launcher", MB_OK | MB_ICONERROR);
}

int WINAPI wWinMain(HINSTANCE hInstance, HINSTANCE hPrev, LPWSTR lpCmdLine, int nShow)
{
    (void)hInstance;
    (void)hPrev;
    (void)lpCmdLine;
    (void)nShow;

    /* Directory that contains this .exe. */
    wchar_t exePath[MAX_PATH];
    if (GetModuleFileNameW(NULL, exePath, MAX_PATH) == 0) {
        show_error(L"Impossible de localiser l'executable.");
        return 1;
    }
    PathRemoveFileSpecW(exePath); /* -> bridge_emgusb\launcher  (or bridge_emgusb) */

    /* The PS1 might be in the same dir as the exe, or one level up if the exe
     * lives in a launcher\ subfolder. Try same dir first, then parent. */
    wchar_t scriptPath[MAX_PATH];
    lstrcpynW(scriptPath, exePath, MAX_PATH);
    PathAppendW(scriptPath, L"launch_original_with_bridge.ps1");

    if (!PathFileExistsW(scriptPath)) {
        wchar_t parent[MAX_PATH];
        lstrcpynW(parent, exePath, MAX_PATH);
        PathRemoveFileSpecW(parent);
        lstrcpynW(scriptPath, parent, MAX_PATH);
        PathAppendW(scriptPath, L"launch_original_with_bridge.ps1");
    }

    /* Fallback: absolute path to the workspace copy. Lets the .exe live on the
     * Desktop (or anywhere) and still find the launcher script. */
    if (!PathFileExistsW(scriptPath)) {
        lstrcpynW(scriptPath,
                  L"C:\\path\\to\\emanage-ultimate-reborn\\bridge_emgusb\\launch_original_with_bridge.ps1",
                  MAX_PATH);
    }

    if (!PathFileExistsW(scriptPath)) {
        show_error(L"launch_original_with_bridge.ps1 introuvable.\n"
                   L"Verifiez que le projet 'E-manage Ultimate Reborn' est bien en place.");
        return 1;
    }

    /* Build: powershell.exe -NoProfile -ExecutionPolicy Bypass -File "<scriptPath>" */
    wchar_t cmd[2048];
    wsprintfW(cmd,
              L"powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"%s\"",
              scriptPath);

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    ZeroMemory(&pi, sizeof(pi));

    if (!CreateProcessW(NULL, cmd, NULL, NULL, FALSE,
                        CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
        show_error(L"Echec du lancement de PowerShell.");
        return 1;
    }

    /* Wait for the launcher script to finish setting everything up so we can
     * report a failure if the broker exits early. The PS1 returns once
     * eManagerII is started; the broker and the app keep running detached. */
    WaitForSingleObject(pi.hProcess, 60000);

    DWORD exitCode = 0;
    GetExitCodeProcess(pi.hProcess, &exitCode);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);

    if (exitCode != 0 && exitCode != STILL_ACTIVE) {
        show_error(L"Le bridge a signale une erreur au demarrage.\n"
                   L"Verifiez que le boitier EMU est branche et alimente, "
                   L"puis consultez bridge_emgusb\\runtime\\broker_stderr.log.");
        return (int)exitCode;
    }

    return 0;
}
