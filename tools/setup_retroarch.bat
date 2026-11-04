REM ============================================================
REM ADF v0.3.2 Test-Skript - RetroArch (PUAE + Kickstart)
REM ============================================================
REM Autor: Local-Sandbox Agenten-Orchestrator
REM Ziel: Amiga ADF booten, Screenshots speichern, Breakpoints dokumentieren
REM ============================================================

setlocal enabledelayedexpansion
cd /d "%~dp0"

REM ----- Konfiguration -----
echo [INFO] Workspace: %CD%
echo [INFO] ADF-Datei: strudelforce_v0.3.2.adf
if not exist "amiga/builds/strudelforce_v0.3.2.adf" (
    echo [ERROR] ADF nicht gefunden! Check dir amiga/builds/
    exit /b 1
)

set RETROARCH=%USERPROFILE%\Downloads\RetroArch\rua.exe 2>nul
echo [INFO] RetroArch-Pfad: %RETROARCH%

if not exist "%RETROARCH%" (
    echo [WARN] RetroArch nicht gefunden! Installiere oder copy %~dp0/retroarch_setup.sh -> Run.
    set RETROARCH=rua.exe  # Alternative: Suche lokal unter C:\Users\...\Downloads\RetroArch\rwa.exe
    if not exist "%RETROARCH%" (
        echo [WARN] RetroArch fehlert - kann ohne Boot starten!
        goto :NEIN
    )
)

set CONFIG_PATH=%~dp0tools/retroarch_amiga.cfg 2>nul
echo [INFO] Config-Pfad: %CONFIG_PATH%

REM ----- Screenshots erstellen -----
echo [INFO] Startende RetroArch...
echo [INFO] Kickstart: 1.3
echo [INFO] Append config: %CONFIG_PATH%
echo [INFO] Amiga-Config entpackt (PUAE A500)...

rem start retroarch in interactive mode ohne GUI für automatisiert Test
echo "Starting RetroArch..."
set /p CONF="Starte RetroArch? (y/n): "
if not "%CONF%"=="Y" if "%CONF%"=="N" goto :NEIN

echo "Loading Kickstart 1.3... Loading Amiga ADF v0.3.2..."
%RETROARCH% --config "%CONFIG_PATH%" --appendkickstart=1.3 --path=%~dp0/retroarch_setup.bat "C:\Users\tretboot\AgentHome\STRUDELFORCE_Master\Kickstart"

:NEIN
exit /b 1

REM ----- Script fertig - manuell Screenshots machen -----
echo [INFO] RetroArch läuft! (manuell Screenshots in tmp/)
