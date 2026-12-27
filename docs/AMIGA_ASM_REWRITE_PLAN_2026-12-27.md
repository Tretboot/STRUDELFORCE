# Amiga Assembler-Rewrite Plan — 2026-12-27

## Entscheidung: Neuanfang statt C-Flickerei

### Warum?

Die Capture-Tests (2026-12-27) haben drei kritische Bugs aufgedeckt:
1. **F1 [KRITISCH]**: `sys_waitvbl()` mit VPOSR/VBEAMCON — unzuverlässige Semantik in Emulatoren
2. **F1b [HOCH]**: `sfc_get()` Speicherleck bei Cache-Fehlschlägen
3. **F2 [KRITISCH]**: Gameplay rendert schwarz/instabil (Copper-Race, Double-Buffer-Konflikt)

**Das Muster:** Wir haben versucht, den Amiga in C zu patchen, aber:
- Die Hardware-Semantik (VPOSR, Copper, Double-Buffer) ist in Emulatoren unzuverlässig
- Der C-Code ist zu komplex (1680 Zeilen main.c, viele globale States)
- Jeder Fix führt zu neuen Bugs (30× zu langsam → schwarz → flackern)

---

## Der neue Ansatz: Assembler-Basis, dann C

### Phase 1: Assembler-Kern (VBlank, Copper, Double-Buffer)

**Ziel:** Ein minimaler, bewährter Amiga-Assembler-Kern, der:
- VBlank synchron (VBEAMCON, hardware-getestet)
- Copper-Listen verwaltet (Double-Buffer, kein Race)
- Bitplanes swapped (race-frei)
- Paula DMA (Audio)
- Tastatur/Joy (CIA-A)

**Vorteile:**
- Assembler = direkte Hardware-Kontrolle, keine Emulator-Überraschungen
- Bewährte Muster (von anderen Amiga-Games, z.B. Turrican, Xenon)
- Testbar mit WinUAE/RetroArch (frame-exakte Screenshots)

**Dateien:**
- `amiga/asm/vblank.s` — VBlank-Wait, Frame-Timing
- `amiga/asm/copper.s` — Copper-List-Setup, Double-Buffer-Swap
- `amiga/asm/paula.s` — Paula DMA, Audio-Tick
- `amiga/asm/keyboard.s` — CIA-A Tastatur/Joy

### Phase 2: C-Code adaptieren (Render, Game-Logic)

**Ziel:** Den bestehenden C-Code (game_logic.c, level_engine.c, sfx.c) an die Assembler-Basis andocken.

**Änderungen:**
- `main.c` wird dünner (nur noch State-Machine, Render-Aufrufe)
- Render-Funktionen schreiben in Buffer, die der Assembler-Kern swapped
- Keine direkten Hardware-Zugriffe im C-Code (nur via Assembler-API)

**Vorteile:**
- C-Code wird einfacher (kein VPOSR/Copper-Race mehr)
- Hardware-Details sind im Assembler gekapselt
### Phase 3: Test-Suite (emu_capture + neue Tests)

**Ziel:** Eine automatisierte Test-Suite, die:
- Frames erfasst (emu_capture.py, bereits vorhanden)
- Bugs erkennt (FLASH/BIGDIFF/ALT, bereits in frame_analyze.py)
- Determinismus prüft (gleiches Seed → gleiches Ergebnis)
- Performance misst (50 Hz, nicht 30× langsamer)

**Dateien:**
- `tools/emu_capture/` — bereits vorhanden, wird erweitert
- `tools/emu_capture/test_vblank.py` — Test: VBlank-Timing (50 Hz)
- `tools/emu_capture/test_copper.py` — Test: Copper-Race (keine Garbage-Muster)
- `tools/emu_capture/test_double_buffer.py` — Test: Double-Buffer (kein Flackern)

---

## Findings aus den Capture-Tests (2026-12-27)

### F1: sys_waitvbl — VPOSR/VBEAMCON unzuverlässig

**Symptom:** Spiel läuft 30× zu langsam (oder hängt)

**Ursache:** 
- 32-Bit-VPOSR-Lesezugriff (`$DFF004`) hat in PUAE/RetroArch unzuverlässige Semantik
- Maske `0x0FF00` (Quality-Pass) → `vpos == (311<<8)` unerfüllbar → Endlosschleife
- Maske `0x1FF00` (uncommittet) → hebt Hang auf, aber 30× zu langsam
- VBEAMCON (`$DFF006` Bit 0) → kanonisch, aber Swap-Timing falsch

**Lesson learned:** VPOSR/VBEAMCON in Emulatoren ist nicht 100% zuverlässig. Assembler-Kern muss das hardware-getestet handhaben.

### F1b: sfc_get — Speicherleck

**Symptom:** Cache leert sich, Spiel fällt in langsamen Pixel-Pfad

**Ursache:** `sfc_build()` erhöht `s_sfc_cur` bei Erfolg. Wenn der erste Build erfolgreich ist aber der zweite fehlschlägt, wird der Cursor nicht zurückgerollt.

**Lesson learned:** Speicher-Management muss sauber getestet werden (Cache-Voll-Szenario).

### F2: Gameplay rendert schwarz/instabil

**Symptom:** Ab Frame 3500+ wird das Spiel schwarz/flackert

**Ursache:** 
- Copper-Race: `set_front()` schreibt Copper-Pointer, während der Copper noch scannt
- Double-Buffer-Konflikt: Swap passiert zur falschen Zeit (nach VBlank-Ende statt während)
- Render-Race: Render passiert, während der Copper den Buffer scannt

---

## Roadmap: Nächste Schritte

### Sofort (diese Woche):
1. **Assembler-Basis schreiben** (`amiga/asm/vblank.s`, `copper.s`, `paula.s`)
2. **Test-Suite erweitern** (emu_capture + neue Tests für VBlank/Copper/Double-Buffer)
3. **Handoff schreiben** (alle Findings, der neue Ansatz, die Roadmap)

### Kurzfristig (nächste 2 Wochen):
4. **C-Code adaptieren** (main.c dünner machen, Render-Funktionen an Assembler-API andocken)
5. **Capture-Tests erneut laufen lassen** (sollte F1, F1b, F2 fixen)
6. **Performance messen** (50 Hz, nicht 30× langsamer)

### Mittelfristig (nächster Monat):
7. **Gameplay stabilisieren** (kein Schwarz/Flackern mehr)
8. **Sound polish** (Paula DMA, SFX, Musik)
9. **WinUAE/RetroArch-Parität** (beide Emulatoren zeigen gleiches Bild)

---

## Test-Suite: emu_capture (bereits vorhanden)

Die bestehende Test-Suite (`tools/emu_capture/`) ist bereits sehr gut:
- **emu_capture.py**: Orchestrator für RetroArch/WinUAE/PC-Captures
- **frame_analyze.py**: FLASH/BIGDIFF/ALT-Erkennung, GIF-Montage, report.md
- **win_capture.ps1**: Fenster-Capture per PID (ohne Fokus-Diebstahl)

**Erweiterungen (Phase 3):**
- `test_vblank.py`: Testet VBlank-Timing (50 Hz, nicht 30× langsamer)
- `test_copper.py`: Testet Copper-Race (keine Garbage-Muster)
- `test_double_buffer.py`: Testet Double-Buffer (kein Flackern)
- `test_determinism.py`: Testet Determinismus (gleiches Seed → gleiches Ergebnis)

**Usage:**
```bash
python tools/emu_capture/emu_capture.py --emu retroarch --adf test --frames 2000,3000,4000 --timeout 300
python tools/emu_capture/test_vblank.py
python tools/emu_capture/test_copper.py
```

---

## Handoff: Status & nächste Schritte

**Status:** C-Code hat Bugs (F1, F1b, F2), die wir nicht schnell fixen können.  
**Entscheidung:** Neuanfang in Assembler (Phase 1), dann C-Code adaptieren (Phase 2).  
**Nächste Schritte:**
1. Assembler-Basis schreiben (`amiga/asm/vblank.s`, `copper.s`, `paula.s`)
2. Test-Suite erweitern (emu_capture + neue Tests)
3. C-Code adaptieren (main.c dünner machen)
4. Capture-Tests erneut laufen lassen (sollte F1, F1b, F2 fixen)

**Dokumentation:**
- `docs/EMU_CAPTURE_FINDINGS_2026-12-27.md` — alle Bugs, Fixes, Observations
- `docs/AMIGA_ASM_REWRITE_PLAN_2026-12-27.md` — dieser Plan
- `docs/HANDOFF_AMIGA_ASM_REWRITE_2026-12-27.md` — Handoff für nächste Session