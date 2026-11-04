REM ============================================================
REM ADF v0.3.2 Test Skript - RetroArch (PuAE/A500)
REM --- COPY THIS FILE TO tools/retroarch_test.bat OR run manually!
REM ============================================================

@echo off
cd /d "%~dp0"

echo [1] Workspace: %CD%
echo [2] ADF files:
if exist "amiga\builds\strudelforce_v*.adf" (
    for %%F in ("*") do echo   %%F
)
set RETROARCH=%USERPROFILE%\Downloads\RetroArch\rua.exe 2>nul

echo [3] Running reference test with v0.3.1...
set /p CONF="Starte RetroArch? (y/n): "
if not "%CONF%"=="Y" goto :END

%RETROARCH% --path=amiga\builds -no-gui -config tools\retroarch_amiga.cfg "C:\Users\tretboot\AgentHome\STRUDELFORCE_Master\Kickstart\Kickstart"

:END
echo [4] Test completed! Screenshots in tmp/
pause
