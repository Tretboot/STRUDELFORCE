@echo off
rem =========================================================================
rem  retroarch_test.bat - STRUDELFORCE Amiga-ADF unter RetroArch (PUAE/A500)
rem
rem  Startet die Steam-RetroArch-Installation mit dem PUAE-A500-Core,
rem  Kickstart 1.3 aus ./Kickstart und dem gebauten strudelforce.adf.
rem  Fehlt die ADF, wird erst `make amiga_adf` ausgefuehrt.
rem =========================================================================
setlocal
set "RA=C:\Program Files (x86)\Steam\steamapps\common\RetroArch\retroarch.exe"
set "CORE=C:\Program Files (x86)\Steam\steamapps\common\RetroArch\cores\puae_libretro.dll"
set "ROOT_DIR=%~dp0"
set "ADF=%ROOT%\strudelforce.adf"

if not exist "%RA%" (
    echo [FEHLER] RetroArch nicht gefunden: %RA%
    echo Bitte den Pfad oben anpassen (oder EmuVR-Instanz).
    exit /b 1
)
if not exist "%CORE%" (
# Configurable root directory for RetroArch and Kickstart
set "ROOT_DIR=%~dp0"

# Default ADF path (test with strudelforce_adf.adf)
set "ADF_PATH=%ROOT_DIR%amiga\builds\strudelforce_adf.adf"
