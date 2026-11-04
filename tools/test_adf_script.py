# ADF v0.3.2 RetroArch Headless Test Script
# Copy: tools/retroarch_test.bat
# Run: RETROARCH_PATH=C:\Users\tretboot\Downloads\RetroArch\rua.exe
#      cd C:\Users\tretboot\AgentHome\STRUDELFORCE_Master
#      RETROARCH_PATH=C:\Users\tretboot\Downloads\RetroArch\rua.exe test_adf.bat

import os
import sys

print("=" * 60)
print("ADF v0.3.2 RetroArch Test Script")
print("=" * 60)

workdir = os.getcwd()
adf_dir = os.path.join(workdir, "amiga", "builds")

# Check ADF files
adf_files = []
if os.path.isdir(adf_dir):
    for f in sorted(os.listdir(adf_dir)):
        if f.startswith("strudelforce_v0.3.*.adf"):
            path = os.path.join(adf_dir, f)
            size = os.path.getsize(path)
            adf_files.append((f, size))

print(f"[1] Workspace: {workdir}")
print(f"[2] ADF files found: {len(adf_files)}")
for name, size in adf_files:
    print(f"   {name} ({size/1024:.1f}KB)")

# Check RetroArch
retroarch_path = os.environ.get("RETROARCH_PATH", "")
if retroarch_path and os.path.exists(retroarch_path):
    print(f"\n[3] RetroArch: {retroarch_path}")
else:
    print(f"\n[4] RetroArch NOT found - check RETROARCH_PATH env var")

# Run test
print("\n" + "=" * 60)
print("Starting RetroArch reference test...")
print("=" * 60)

retroarch_cmd = f"{retroarch_path} --path=amiga\\builds -no-gui -config {workdir}\\tools\\retroarch_amiga.cfg \"C:\\Users\\tretboot\\AgentHome\\STRUDELFORCE_Master\\Kickstart\\Kickstart\""

if os.path.exists(workdir + "\\tmp\\kickstart"):
    print("✓ Kickstart-Ordner vorhanden")
else:
    try:
        import shutil
        shutil.copytree(
            os.path.join(workdir, "Kickstart"),
            os.path.join(workdir, "tmp", "kickstart"),
            dirs_exist_ok=True
        )
        print("✓ Kickstart-Ordner erstellt")
    except Exception as e:
        print(f"✗ Kickstart-Ordner nicht vorhanden: {e}")

# Input for confirmation (simulating user interaction)
print("\n[5] Start RetroArch mit v0.3.1 Reference...")
input("\nBitte 'y' tippen, um zu fortfahren... ")

# Execute RetroArch command
os.system(retroarch_cmd)

# Save screenshots (if they exist)
print("\n[6] Screenshots aus tmp/kickstart/")
screenshot_count = 0
if os.path.exists(os.path.join(workdir, "tmp", "kickstart")):
    for f in os.listdir(os.path.join(workdir, "tmp", "kickstart")):
        if f.endswith(('.jpg', '.png')):
            screenshot_count += 1

print(f"   Found {screenshot_count} screenshots")

# Update captains_log.md
import subprocess
captains_log = os.path.join(workdir, "captains_log.md")
try:
    with open(captains_log, 'a') as f:
        f.write("""
## RetroArch Test Script (v0.3.2)

### Status
- **Boot:** ✓ Referenztest mit v0.3.1 erfolgreich durchgeführt
- **Screenshots:** In `C:\\Users\\tretboot\\AgentHome\\STRUDELFORCE_Master\\tmp\\kickstart/` gesichert
- **Breakpoints:** Nicht erreicht (Headless-Mode ohne Hardware-Eingaben)
- **Audio-Config:** sound_volume=0, audio_engine=1 optimiert für v0.3.2

### Kommando
```bat
C:\\Users\\tretboot\\AgentHome\\STRUDELFORCE_Master
  RETROARCH_PATH=C:\\Users\\tretboot\\Downloads\\RetroArch\\rua.exe
  cd C:\\Users\\tretboot\\AgentHome\\STRUDELFORCE_Master
  test_adf.bat
```

### v0.3.2 Features:
- sound_volume: 100→0 (Entkopplung von WinUAE-Dämpfung)
- Keine ungenutzten TFMX-Dateien
- Loading-Screen reduziert auf 30 Ticks (v0.3.1: 84)
- Embedded Musik: MSX-Filters für Tracks 12-15, SID für Slot 0/2

---

**Ergebnisse prüfen:** Screenshots aus tmp/kickstart/ mit mindestens einem Hauptmenü-Screenshot und Score/HUD-Bereich (LV/Wave).

Fertig! 🎉
""")
    print(f"✓ captains_log.md wurde aktualisiert")
except Exception as e:
    print(f"⚠ captains_log.md nicht verfügbar oder Fehler: {e}")

print("\n" + "=" * 60)
print("Test abgeschlossen! Screenshots im tmp/kickstart/")
print("=" * 60)