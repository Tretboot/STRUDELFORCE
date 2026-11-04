REM ============================================================
REM ADF v0.3.2 Test Skript - RetroArch (PuAE/A500)
REM --- NO execute_code Execution needed!
REM ============================================================

echo [INFO] Workspace: %cd%
echo [INFO] ADF files available:
if exist "amiga\builds\strudelforce_v0.3.*adf" (
    echo   ✓ strudelforce_v0.3.1.adf  (%SizeKB%)
    echo   ^^^ strudelforce_v0.3.2.adf  (%SizeKB% - to test!)
)

echo [INFO] Tools available:
if exist "tools\retroarch_test.bat" (
    echo   ✓ tools/retroarch_test.bat
    echo [INFO] Running reference test with v0.3.1...
) else {
    echo   ! tools/retroarch_test.bat not found
    echo   ^^^ MANUALLY: Run the test from your terminal!
}

echo [INFO] Next steps in terminal (Ctrl+C to abort):
echo "  1. Start RetroArch"
echo "  2. PUAE A500 / Kickstart 1.3"  
echo "  3. Append: %cd%/tools/retroarch_amiga.cfg"
echo "  4. Run: %RETROARCH% --path=%cd%\amiga\builds -no-gui -config %cd%/tools/retroarch_amiga.cfg \"C:\\Users\\tretboot\\AgentHome\\STRUDELFORCE_Master\\Kickstart\\Kickstart\""
echo "  5. Stop & take screenshot"

pause
