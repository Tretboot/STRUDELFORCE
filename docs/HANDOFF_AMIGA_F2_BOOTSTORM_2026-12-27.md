# HANDOFF: Amiga F2-Jagd — Boot-Storm, Copper-Fix, Marker-System — 2026-12-27

> Vorgaenger: `docs/HANDOFF_AMIGA_ASM_REWRITE_2026-12-27.md` (Plan + Findings F1/F1b/F2).
> Dieses Dokument = Arbeitsstand der F2-Jagd am Abend des 27.12.2026 (Capture-Sessions
> 22:30-23:30, Marker-System, Fixes im Working-Tree) — Uebergabe an den naechsten Agenten.

## 1. Status-Panel

| Thema | Status | Beleg |
|---|---|---|
| F1 `sys_waitvbl` (VBEAMCON) | **GEFIXT + feldbestaetigt** | User-Test RetroArch: „keine nervigen Geraeusche, kommt ins Spiel"; `amiga/sys.c` |
| F1b `sfc_get`-Leak | **GEFIXT** | Cursor-Rollback in `main.c` (Code-Review-Fund aus EMU_CAPTURE_FINDINGS) |
| F2 Display schwarz/instabil | **TEILGEFIXT, Laufzeit-Verifikation AUSSTEHEND** | Fixes in `amiga/main.c` (siehe §3); Capture 6 wurde uebersprungen (RA-Konflikt) |
| Boot-Verzoegerung (~60-70 s Schwarzphase) | **FIX nach Theorie, Verifikation ausstehend** | `sfc_init` Halbirungs-Sturm → FAST-first + max. 2 Chip-Versuche |
| PC-Musik (Magnetic Fields 2 + Oldfield C64) | **EINGEBAUT + committet** | Commit 4457f50; SID-Tracks entfernt (ff800cf); test_suite 52/52 |
| Amiga-Musik hoerbar | **UNGEPRUEFT** | ThePlayer/testmod.p61 nie ear-verified; User-Ziel: „Musik als solche erkennen" |
| Strudel-Part (Live-Code) | kaputt (User-Bestaetigung) | nur zur Kenntnis, kein Auftrag |

## 2. Evidenz-Kern (Capture-Sessions; `captures/` ist gitignored)

- **run1/run2 (22:30/22:38, Build ohne Marker):** LOADING farbig bei f4500/f5000
  (Shell-Box + Ladebalken + Logzeilen, exakte Palette); f1500-f4000 + f5400-f8000 schwarz/
  sparse-schwarz; f4200 = WEISS + dunkler Block oben rechts (RA-Flake-Verdacht).
- **run3 (22:52, Marker-Build v1):** `f04600` = **LOADING, Age=54, Marker sichtbar,
  Vollfarbe** — der komplette Display-Pfad (Pointer/Palette/BPLCON0/DIW) FUNKTIONIERT
  im LOADING-Zustand. f5200-f9000 = schwarz, KEINE Marker.
- **run5 (23:10, Marker v2):** f1400-f7200 durchgehend schwarz ohne Marker → das
  Programm verbringt fast seine gesamte Zeit in einer „Schwarzphase" BEVOR es rendert.
- **Schlussfolgerung:** (a) Nach `LoadView(0)` (sys_take) wird der Screen schwarz und
  bleibt es ~60-70 s (Frame ~1200 → ~4600) — klassisches **Chip-Allokations-Defrag-Sturm**-
  Muster unter WB 1.3 (`sfc_init`-Halbirungsloop: jeder fehlgeschlagene `AllocMem(CHIP)`
  = Sekunden-Scan). (b) Danach LOADING gerendert. (c) Ob/wo GAME eingeht und schwarz
  bleibt, ist NICHT abschliessend geklaert (Verifikation ausstehend).
- **Marker-Artefakt:** helles Cluster oben rechts (x≈298-308, y≈11-24 Screen) = zwei
  massive Balken, zustandsunabhaengig in JEDEM Shot (auch LOADING) → Emulator-/RA-Artefakt,
  KEIN Spiel-Inhalt. Ignorieren.
- **WinUAE (23:05, 24 Realzeit-Shots):** cap00-02 = WB-Blau (Boot), cap15+ = weisse
  Marker-aehnliche Blocke + Orange (LOADING-Bar-Farbe) → Programm lebt auch dort;
  Fenster-Framing (42 % grau = WinUAE-Rahmen) machte die Analyse ungenau — bei Bedarf
  mit engerem Content-Crop erneut auswerten.

## 3. Fixes im Working-Tree (heute committet — amiga/main.c + amiga/sys.c)

1. **Copper-Tail-Kodierung** (`build_copper`): Alt `((line<<8)|1)` + `0xFFFE`-Dummies +
   Terminal `0xFFFF/0xFFFE` (SKIP=15!) → Copper fetchte JSEITIGS der Liste in Fremdspeicher
   (Noise-Hauptverdaechtige F2). Neu: WAIT = Zeilennummer direkt, Terminal `0x0FFF`
   (WAIT=4095 erreicht der Beam-Zaehler nie → stiller Halt). Pointer-/Palette-Sektionen
   blieben BYTE-IDENTISCH (empirisch bewaehrt — nicht angetastet!).
2. **`set_front`: CPU-Direktwrites** der BPLxPTH/PTL-Register ($DFF0E0+4i) zusaetzlich zu
   den Copper-List-Worten — unabhaengig vom Copper-Parser, im VBlank race-frei.
3. **`COPJMP1=0` pro Frame im VBlank** (nach set_copper_sky/set_front) — startet die Liste
   neu; ohne Neustart haelt das Terminal (0x0FFF) den Copper fuer immer an.
4. **`sfc_init` boot-safe revidiert:** FAST-RAM-Versuch (64 KB, fail-schnell), dann Chip-
   Fallback mit MAX. 2 Versuchen (avail−112 KB bzw. SFC_WANT, dann 40 KB), sonst Cache=0
   (draw_sprite faellt sauber in den Pixel-Pfad zurueck). KEIN Halbirungs-Sturm mehr.
5. **Main-Allokation ohne MEMF_CLEAR** (`sys_alloc_chip_noclear`) — beide Buffer werden vor
   der ersten Anzeige komplett geschrieben (memclr pro Frame / build_copper); dazu
   `memclr(copper, COP_WORDS*2)` explizit (Lenient-Parser-Sicherheit jenseits der Liste).
6. **TEMP-DEBUG-Marker** (ENTFERNEN sobald F2 stabil!): 4 Blocks oben links in der
   Render-Schleife — `[0-8]=palette[state+1]`, `[10-18]=age&31`, `[20-28]=(age>>5)&31`,
   `[30-38]=(age>>10)&31]`. Fundstelle: `grep -n "TEMP-DEBUG" amiga/main.c`.
7. Aus der Vor-Session uebernommen: F1b-Rollback, `AMI_TEST_GAME_FIRST`-Testpfad,
   Tick-81-Sky-Entfernung (alles in main.c/sys.c).

## 4. Nächste Schritte für den nächsten Agenten (priorisiert)

1. **Boot-Fix verifizieren** (Capture 6 fiel aus — RA lief noch beim Start mit):
   ```
   python tools/emu_capture/emu_capture.py --emu retroarch --adf test \
     --frames 1200,1600,2000,2400,2800,3200,3600,4000 --timeout 600
   python tmp/markers.py captures/<neu>/retroarch/shots/run1/*.png
   ```
   Erwartung mit Fix: LOADING+Marker schon bei ~f1500-2500, GAME ab ~f2500.
   Der aktuelle `strudelforce_test.adf` = Build 4 (alle Fixes, Marker v2, GAME_FIRST).
2. **GAME-schwarz-Bbisect** (falls Marker GAME zeigen aber Hintergrund schwarz, oder
   Tod am GAME-Uebergang) — EINE Änderung pro Lauf:
   - B1: SFX aus (`sfx_poll_game(trig)` + `sfx_tick()` auskommentieren) — DMACON-RMW +
     SETCLR-Semantik in PUAE ungeklaert (Verdacht: Display-DMA-Tod beim ersten SFX)
   - B2: Sky aus (`set_copper_sky` No-Op)
   - B3: Warmup aus (Ticks 81/85 `render_gameplay`+memclr deaktivieren)
   - B4: COPJMP1 aus (CPU-Pointerwrites bleiben)
   - B5: p61 aus (nur Diagnose — dann ist Musik weg)
3. **Copper-Parser-Semantik** bleibt ein Restraetsel: die empirisch bewaehrten
   Pointer/Palette-Paare (grad Adresse + Datenwort, OHNE Kommandowort davor) sind unter
   strikter HRM-„command-first"-Kodierung nicht erklaerbar — das Lenient-Bit0-Modell
   passt zu ALLER Evidenz (RA + WinUAE + alte Builds). Sky-Band-Positionen
   (WAIT=Zeile vs (line<<4)|fine) koennten cosmetic falsch sitzen — erst wenn GAME
   stabil steht, per Capture verfeinern.
4. **Amiga-Musik**: ThePlayer/testmod.p61 wurde nie gehoert. User-Ziel: erkennbare Musik.
   Erst Hoer-Test (`--audio` im Harness / manuell in RA), dann Entscheidung:
   (a) ThePlayer behalten, oder (b) C89-`mod_player` aus `src/soundengine_core.c` auf
   M68K portieren (TODO §10 „Eigene Soundengine") → dann sind auch Magnetic Fields 2 +
   Oldfield C64 als Amiga-Lade-/Menü-/Level-Songs moeglich (User-Wunsch, dokumentiert in
   `docs/HANDOFF_AMIGA_ASM_REWRITE_2026-12-27.md` Update-Sektion + TODO.md).
5. **Marker entfernen**, wenn F2 verifiziert stabil ist (§3.6).
6. Danach: Release-Pipeline (User: „neuer Release fuer alle Plattformen" — PC-EXEs sind
   gruen: build_msvc 3/3, test_suite 52/52, verify_core_sim OK; Amiga wartet auf F2).

## 5. Toolchain-/Environment-Cheatsheet (heute verifiziert)

- **M68K-Build:** PATH ergaenzen um
  `C:\Users\tretboot\.vscode\extensions\bartmanabyss.amiga-debug-1.8.2\bin\win32` und
  `...\bin\win32\opt\bin`; dann in `amiga/`:
  `gnumake.exe clean && gnumake.exe -j4 CCFLAGS="-g -MP -MMD -m68000 -O2 -std=gnu99
  -nostdlib -ffreestanding -Wextra -Wno-unused-function -Wno-volatile-register-var
  -fomit-frame-pointer -fno-tree-loop-distribution -fno-exceptions -I. -I../src
  -DM68K -DAMIGA [-DAMI_TEST_GAME_FIRST]"` — CCFLAGS-Override per Kommandozeile wirkt
  (Dry-Run verifiziert); fuer den Test-ADF `AMI_TEST_GAME_FIRST` anhaengen.
- **ADF:** `python tools/build_amiga_adf.py` → `strudelforce.adf` (901120 B). Fuer RA-Tests
  `cp strudelforce.adf strudelforce_test.adf` (Harness `--adf test` mappt darauf).
  **Kapazitaets-Antwort (User-Frage):** 880-KB-ADF nutzt aktuell ~145-190 KB (EXE 139.5 KB
  + Boot-Block + startup) → **~690 KB frei**; zwei MODs (132 KB) wuerden locker passen —
  technisch waere alles drin, ES FEHLT NUR die Wiedergabe-Engine fuer Standard-MODs
  (ThePlayer spielt nur P61A).
- **Captures:** `python tools/emu_capture/emu_capture.py --emu retroarch --adf test
  --frames <liste> --timeout 600 [--force] [--repeat 2] [--audio]`; Analyzer
  `frame_analyze.py` laeuft automatisch (report.md, montage.gif, FLASH/BIGDIFF/ALT).
  Auswertung: `tmp/hist.py` (Farb-Histogramm), `tmp/ascii.py` (ASCII-Vorschau),
  `tmp/markers.py` (Marker-Decoder, positions-genau fuer 4 Blocks).
- **RA:** Steam-RetroArch + `puae_libretro.dll`; WinUAE: `tools/winuae_a500.uae`
  (Pfade jetzt G:\), `tools/start_winuae.bat`. Achtung: Harness ueberspringt Laeufe, wenn
  eine RA-Instanz laeuft (Capture 6 fiel genau so aus) — erst pruefen/abwarten oder
  `--force` (bei Instanz-Konflikten aber Riskant: weisse-Flake f4200).
- **Shell-Eigenheit:** Das Terminal verschluckt manchmal das erste Zeichen eines Befehls
  (`cd`→`d`, `git`→`it`) — Workaround: Befehl mit fuehrendem Leerzeichen senden oder
  `git -C <pfad>` statt `cd && git`.
- **PC-Build/Tests:** `build_msvc.bat` (3/3 EXE), `test_suite.exe` (52 PASS),
  `verify_core_sim.py` (Determinismus-Gate vor jedem Commit).

## 6. Commit-Landkarte (27.12.2026)

- `4457f50` feat(audio): Magnetic Fields 2 + Oldfield C64 embedded (PC)
- `ff800cf` fix(audio): Turrican-SID-Tracks entfernt (GUI-Playback silent)
- `b42ff82` docs: User-Test-Feedback + Amiga-Musik-Wunschliste
- (dieser Push) Amiga-F2-Fixe + Capture-Harness + HANDOFF F2-Bootstorm

## 7. Offene Alt-Schulden (unveraendert, aus Vor-Sessions)

- `tools/amiga_emu/cpu.py` (Headless-68000-Kern) = WIP, ungetestet gegen gcc -O2-Output.
- docs/screenshots/ (retroarch_boot/menu.png) = Beweis-Bilder aus EMU_CAPTURE_FINDINGS.
- `tools/emu_capture/` war bis heute ungetrackt — wird mit diesem Push committet.