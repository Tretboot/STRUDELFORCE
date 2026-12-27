@echo off
rem =========================================================================
rem  retroarch_test.bat - STRUDELFORCE Amiga-ADF unter RetroArch (PUAE/A500)
rem
rem  Startet die Steam-RetroArch-Installation mit dem PUAE-Core, Kickstart
rem  1.3 aus ./Kickstart (system_directory via retroarch_amiga.cfg) und der
rem  projektweiten strudelforce.adf. Fehlt die ADF, wird sie zuerst mit
rem  tools\build_amiga_adf.py neu gebaut.
rem
rem  Hinweis 2026-12-27: Datei war middle-truncated (kein Start-Befehl,
rem  if-Block ungeoeffnet) und wurde neu geschrieben. WICHTIG: delayed
rem  expansion (!VAR) in den if-Bedingungen/Echoes - die RetroArch-Pfade
rem  enthalten "(x86)", und ein %RA% mit Klammer zerstoert den cmd-Block-
rem  Parser sonst ("... was unexpected at this time").
rem =========================================================================
setlocal enabledelayedexpansion
set "RA=C:\Program Files (x86)\Steam\steamapps\common\RetroArch\retroarch.exe"
set "CORE=C:\Program Files (x86)\Steam\steamapps\common\RetroArch\cores\puae_libretro.dll"
rem ROOT normalisiert (for/%%~fI loest ".." auf) - RetroArch/MIST verwirft
rem Pfade mit ".."-Segmenten ("The directory name is invalid", os error 267)
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "ADF=%ROOT%\strudelforce.adf"
set "CFG=%ROOT%\tools\retroarch_amiga.cfg"

if not exist "!RA!" (
    echo [FEHLER] RetroArch nicht gefunden.
    echo Pfad: !RA!
    exit /b 1
)
if not exist "!CORE!" (
    echo [FEHLER] PUAE-Core nicht gefunden.
    exit /b 1
)
if not exist "!CFG!" (
    echo [FEHLER] Config nicht gefunden: !CFG!
    exit /b 1
)
if not exist "!ADF!" (
    echo [INFO] ADF fehlt - baue sie neu: python tools\build_amiga_adf.py
    pushd "!ROOT!"
    python tools\build_amiga_adf.py
    popd
    if not exist "!ADF!" (
        echo [FEHLER] ADF-Erzeugung fehlgeschlagen.
        exit /b 1
    )
)

echo [INFO] Starte RetroArch/PUAE mit: !ADF!
echo [INFO] Config: !CFG!
"!RA!" -L "!CORE!" "!ADF!" --appendconfig "!CFG!"
endlocal