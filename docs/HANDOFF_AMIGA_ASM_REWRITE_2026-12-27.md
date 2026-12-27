# Handoff: Amiga Assembler-Rewrite — 2026-12-27

> **Fortsetzung am Abend:** `docs/HANDOFF_AMIGA_F2_BOOTSTORM_2026-12-27.md` — Capture-Evidenz,
> Marker-System, Copper-/Boot-Fixes im Working-Tree, Bisect-Plan B1-B5, Toolchain-Cheatsheet.

## Kontext

Die Emulator-Capture-Tests (2026-12-27) haben drei kritische Bugs aufgedeckt:
- **F1 [KRITISCH]**: `sys_waitvbl()` mit VPOSR/VBEAMCON — unzuverlässige Semantik
- **F1b [HOCH]**: `sfc_get()` Speicherleck bei Cache-Fehlschlägen
- **F2 [KRITISCH]**: Gameplay rendert schwarz/instabil (Copper-Race, Double-Buffer-Konflikt)

**Entscheidung:** Neuanfang in Assembler statt weiterem C-Flicken.

---

## Was bereits existiert

### 1. Test-Suite: emu_capture (tools/emu_capture/)
- **emu_capture.py**: Orchestrator für RetroArch/WinUAE/PC-Captures
- **frame_analyze.py**: FLASH/BIGDIFF/ALT-Erkennung, GIF-Montage, report.md
- **win_capture.ps1**: Fenster-Capture per PID (ohne Fokus-Diebstahl)
- **Status**: Vollständig funktioniert, wird weiter verwendet

### 2. Capture-Findings (docs/EMU_CAPTURE_FINDINGS_2026-12-27.md)
- Alle Bugs dokumentiert (F1, F1b, F2)
- Fixes versucht (sys_waitvbl VBEAMCON, sfc_get Cursor-Rollback)
- Observations: Spiel läuft 50 Hz (nicht mehr 30× langsam), aber rendert schwarz ab Frame 3500+

### 3. Rewrite-Plan (docs/AMIGA_ASM_REWRITE_PLAN_2026-12-27.md)
- Phase 1: Assembler-Kern (VBlank, Copper, Double-Buffer, Paula, Keyboard)
- Phase 2: C-Code adaptieren (main.c dünner machen, Render-Funktionen an Assembler-API)
- Phase 3: Test-Suite erweitern (test_vblank.py, test_copper.py, test_double_buffer.py)

---

## Nächste Schritte (priorisiert)

### 1. Assembler-Basis schreiben (Phase 1)
**Dateien:**
- `amiga/asm/vblank.s` — VBlank-Wait via VBEAMCON (hardware-getestet)
- `amiga/asm/copper.s` — Copper-List-Setup, Double-Buffer-Swap (race-frei)
- `amiga/asm/paula.s` — Paula DMA, Audio-Tick
- `amiga/asm/keyboard.s` — CIA-A Tastatur/Joy

**Referenzen:**
- Turrican (Thargor), Xenon (Top Secret), anderen Amiga-Games
- Amiga Hardware Manual (HRM) für VBEAMCON, Copper, Paula
- Bestehender C-Code (amiga/main.c, amiga/sys.c) für Logik/Struktur

**Test:** Mit emu_capture.py testen (50 Hz, kein Schwarz/Flackern)

### 2. Test-Suite erweitern (Phase 3, parallel zu 1)
**Dateien:**
- `tools/emu_capture/test_vblank.py` — Test: VBlank-Timing (50 Hz)
- `tools/emu_capture/test_copper.py` — Test: Copper-Race (keine Garbage-Muster)
- `tools/emu_capture/test_double_buffer.py` — Test: Double-Buffer (kein Flackern)

**Usage:**
```bash
python tools/emu_capture/test_vblank.py
python tools/emu_capture/test_copper.py
```

### 3. C-Code adaptieren (Phase 2, nach 1+2)
**Änderungen:**
- `amiga/main.c` wird dünner (nur noch State-Machine, Render-Aufrufe)
- Render-Funktionen schreiben in Buffer, die der Assembler-Kern swapped
- Keine direkten Hardware-Zugriffe im C-Code (nur via Assembler-API)

**Test:** Capture-Tests erneut laufen lassen (sollte F1, F1b, F2 fixen)

---

## Wichtige Erkenntnisse

### VPOSR/VBEAMCON in Emulatoren
- 32-Bit-VPOSR-Lesezugriff (`$DFF004`) hat unzuverlässige Semantik (9-Bit-Zeile mit Flick-Bit)
- VBEAMCON (`$DFF006` Bit 0) ist kanonisch, aber Swap-Timing muss IM VBlank passieren
- **Lesson:** Assembler-Kern muss das hardware-getestet handhaben

### Double-Buffering
- Swap muss IM VBlank passieren (nach VBlank-Start, vor Zeile 0 des nächsten Rasters)
- Render muss in den Buffer passieren, den der Copper NICHT scannt
- **Lesson:** Assembler-Kern kapselt das Double-Buffering (race-frei)

### Speicher-Management (sfc_get)
- `sfc_build()` erhöht `s_sfc_cur` bei Erfolg. Wenn der erste Build erfolgreich ist aber der zweite fehlschlägt, wird der Cursor nicht zurückgerollt.
- **Lesson:** Cache-Voll-Szenario muss getestet werden

---

## Dokumentation

- `docs/EMU_CAPTURE_FINDINGS_2026-12-27.md` — alle Bugs, Fixes, Observations
- `docs/AMIGA_ASM_REWRITE_PLAN_2026-12-27.md` — der Plan (Phase 1-3, Roadmap)
- `docs/HANDOFF_AMIGA_ASM_REWRITE_2026-12-27.md` — dieser Handoff

---

## Quick-Start für nächste Session

1. **Lesen:** `docs/AMIGA_ASM_REWRITE_PLAN_2026-12-27.md` (der Plan)
2. **Lesen:** `docs/EMU_CAPTURE_FINDINGS_2026-12-27.md` (die Bugs)
3. **Starten:** `amiga/asm/vblank.s` schreiben (VBlank-Wait via VBEAMCON)
4. **Testen:** `python tools/emu_capture/emu_capture.py --emu retroarch --adf test --frames 2000,3000,4000 --timeout 300`

**Ziel:** Ein minimaler Assembler-Kern, der VBlank synchronisiert und Double-Buffering race-frei handhabt. Dann C-Code adaptieren.

---

## Update 2026-12-27 (User-Test + Musik-Wünsche für den nächsten Pass)

### User-Test-Ergebnisse (Stand: Working-Tree mit F1/F1b-Fix)
- **WinUAE:** Boot + Ladevorgang OK; Problem am Übergang ins Spiel/Intro
  (Halt/Korruption) — deckt sich mit F2.
- **RetroArch/PUAE 5.3.0:** Keine nervösen Audio-Geräusche mehr (F1-Fix
  wirkt), kommt ins Spiel; Screen aber als weiße Noise-Schraffur auf
  Schwarz (Screenshot im User-Chat; Muster = F2/„Weiss-Flackern"-Familie).
- **Fazit für den Pass:** F1 (Waitvbl) + F1b (Leak) feldbestätigt gelöst.
  **F2 (Display-Korruption ab GAME) ist der offene KRITISCH-Bug.**
  Erstverdächtige: Copper-Listen-Format/Loop-Ende (`0xFFFF/0xFFFE`,
  „Loop-Mechanismus ungeprüft") + `set_front`-/Sky-Write-Timing.

### Musik-Wunschliste für den Amiga-Pass (Tretboot, 2026-12-27)
- Die beiden neu auf dem PC eingebauten Tracks **Magnetic Fields 2 (Jarre)**
  und **Oldfield Goes C64** sollen auch in die Amiga-Version.
- Gewünschte Rollen: **Ladesong**, **Menü-/Intro-Song**, **Level-Song(s)**.
- Übergeordnetes Ziel: **Parität aller Versionen** — PC und Amiga sollen
  „das gleiche Spiel" sein (Musik, Scroll, Flow).
- Technik-Optionen (Amiga spielt aktuell nur ThePlayer 6.1a / P61A):
  (a) MOD→P61A-Packung reverse-engineeren (Format undokumentiert,
  AMIGA_AUDIO_FINDINGS §6), oder
  (b) den C89/Integer-only `mod_player` aus `src/soundengine_core.c` in den
  M68K-Build portieren (passt zu TODO §10 „Eigene Soundengine statt
  ThePlayer") — dann sind beliebige MODs als Lade-/Menü-/Level-Songs möglich
  und die Kanal-3-Konflikt-Frage mit den SFX löst sich neu.
- PC-Seitig erledigt: Commit 4457f50 (beide MODs embedded) + SID-Entfernung
  (siehe captains_log 2026-12-27).