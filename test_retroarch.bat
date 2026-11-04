@echo off
REM ============================================================
REM RetroArch Test-Skript für ADF (strudelforce_v0.3.*)
REM --- Kopierbarkeit: strudelforce_adf.py oder retroarch_test.py ---
REM ============================================================

setlocal enabledelayedexpansion

REM ----- Konfiguration -----
set ADFPATH=%~dp0amiga\builds\strudelforce_v0.3.2.adf
set RETROARCH_PATH=C:/Users/tretboot/Downloads/RetroArch/rua.exe
set CONFIG_PATH=C:/Users/tretboot/AgentHome/STRUDELFORCE_Master/tools/retroarch_amiga.cfg
set TMPDIR=C:\Users\tretboot\AgentHome\STRUDELFORCE_Master\tmp

REM ----- RetroArch Command -----
echo [INFO] RetroArch Test starten für %ADFPATH%...
echo [INFO] Config: %CONFIG_PATH%

if not exist "%RETROARCH_PATH%" (
    echo [WARN] RetroArch nicht gefunden! Installiere RetroArch?
    exit /b 1
)

REM ----- PUAE Command mit Amiga-Config -----
echo [INFO] Startende RetroArch ...
echo [INFO] Kickstart: 1.3
echo [INFO] Append config: %CONFIG_PATH%
rua.exe --config "%CONFIG_PATH%" --appendkickstart=1.3 --path=%RETROARCH_PATH% "C:\Users\tretboot\AgentHome\STRUDELFORCE_Master\Kickstart\Kickstart"

REM ----- Screenshots aufnehmen (optional) -----
echo [INFO] Screenshot-Modus: Off (für den schnellen Test)

endlocal

if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] RetroArch Test fehlgeschlagen!
    pause
    exit /b 1
)

pause
