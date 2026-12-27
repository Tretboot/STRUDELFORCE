# HANDOFF — Amiga GFX/Music/Emulator (2026-12-27, spaet)

> Fortsetzung von `HANDOFF_AMIGA_QUALITY_PASS_2026-12-27.md`. Diese Session:
> Blue-Hang-Fix bestaetigt, Copper-Race-Fix (Loading), Restprobleme + Emulator-Start.

## 0. CURRENT STATE
- **Blue-Hang: GEFIXT & vom Nutzer bestaetigt** ("started faster"). Ursache war
  die VPOSR-Maske in `sys_waitvbl` (amiga/sys.c): Quality-Pass `138d4ba` hatte
  `0x1FF00` -> `0x0FF00` geaendert. Zeile 311 = `0x137` braucht **Bit 16**
  (VHPOSR-Bit 0 = Zeilen-Bit 8; der PAL-Zeilenzähler wirkt 9-stellig). Mit
  `0x0FF00` war `vpos == (311<<8)` unerfuellbar -> Endlosschleife im 2. Wait ->
  Haengung NACH `LoadView(0)` = optischer Blue-Hang. **Maske zurueck auf
  `0x1FF00`** (kommentar im Code). 32-Bit-Lesezugriff `$DFF004` = VPOSR |
  VHPOSR<<16.
- **Copper-Race-Fix (Tick 81):** `set_copper_sky(1)` lief in der LOADING-Phase
  (main.c ~Zeile 1567) VOR `sys_waitvbl` (waehrend Scan) -> Verstoss gegen
  §4.1 ("Copper nur im VBlank-Fenster") -> Weiss-Flackern-Kandidat. **Entfernt**;
  Sky-Steuerung exkl. im VBlank-Fenster (main.c Zeile ~1649).
- Build sauber (Exit 0), ADF neu (901120 B). `tools\retroarch_test.bat` startet.

## 1. RESTPROBLEME (priorisiert)
1. **Weiss-Flackern im PLAYFIELD (Gameplay).** Tick-81-Fix war Loading. Wenn
   Flackern im GAME bleibt: Naechster Verdaechtiger = `set_front()` (main.c
   ~1654) schreibt Copper-BPL-Pointer; Race mit Copper-Fetch wenn Copper
   Listen-Anfang gerade in VBlank holt. Weiteres: Copper-Loop-Timing (Liste
   endet `0xFFFF/0xFFFE`, Loop-Mechanismus ungeprueft), SFC-Sprite-Cache.
   **Ohne Sehen nicht bestaetigbar -> Emulator oder Recording noetig.**
2. **Musik zu langsam.** `p61_music()` pro Frame (main.c ~1650); schwere Frames
   (>20 ms, bes. Sprite-Cache-Bau in Loading-Ticks 33-75) -> Replayer verhungert
   -> langsamer. gleiche Wurzel wie "sterbender KI"-Lade-Sound. Fix: Lade-
   Arbeit glaetten / Replayer entkoppeln.
3. **THE WUG Story-Crawl:** keine epische Musik + Text scrollt nicht 3D-
   perspektivisch (Star-Wars-Crawl, in Ferne konvergierend wie Rennspiel-
   Fahrbahn). PC `gui_main.c` hat 3D-Perspektiv-Crawl (Scanline-Trapezoid) ->
   auf Amiga `render_story()` portieren.

## 2. EMULATOR (tools/amiga_emu/) — LAEUFT, MULTI-SESSION
- `cpu.py`: Header + Helfer fertig (f8/f16/f32, CCR, `ea()`, read/write_ea,
  regval, `_arith_cc`, `_shift_do`). **step()-Dekoder FEHLT noch.**
- Opcodes datengetrieben verifiziert (Assembler+objdump, refs in tmp/emu/):
  - **movep**: Bits 10-9=Dn, 2-0=An, 7=Richtung (0=mem->reg,1=reg->mem),
    6=Size (0=w,1=l), Bits 5-3=001, Displacement-Wort folgt.
  - **MOVE**: byte=0x1xxx, long=0x2xxx, word=0x3xxx (Bits 15-12); EA Bits 5-0
    (mode 5-3, reg 2-0); MOVEA teilt Size-Bits, Bit 6 unterscheidet;
    LEA=0x4xxx (Bits 11-9=Dest-Reg, Bits 8-6=111, EA Bits 5-0).
  - Shift/BitOps/Bcc/DBcc/MOVEM/MUL/DIV/JMP/JSR/RTS/RTE/LINK/UNLK/CLR/TST/NEG/
    NOT/EXT/SWAP/TRAP: Encodings in tmp/emu/ref3.o + opcodes.txt + mv.o.
- **Fehlt:** step()-Dekoder (~600 Z), machine.py (Speicher-Map, Custom-Regs,
  Beam/VPOSR, Copper-Executor, CIA-A/Tastatur/Joy, Framebuffer->PNG,
  exec/gfx/dos Lib-Shims), loader.py, runner.
- **KEY INSIGHT (Lade-Adresse):** Programm liest `SysBase = *(ulong*)$4`;
  `.text` ist bei $0 gelinkt -> $4 = Code-Bytes (0x203C0001). Emulator registriert
  **fake exec Lib bei 0x203C0001** + JSR-Dispatch per a6-Bereich. KEINE Relocs
  noetig (Felder vor- geloest via --emit-relocs; bei Link-Adressen laden).
  ELF entry=0, .text@0, .rodata@0x89d4, .data@0x1c000, .INCBIN.MEMF_CHIP@0x1d978.

## 3. WISSSENSBASIS
- **sfc_pal_map** (main.c:341) bildet SF_SPRITE_GLOBAL_PALETTE approx. auf
  Amiga-Farbregister ab; Sprite-Blau (Idx 1/2/3) -> Gruen (palette[4/3/2]).
  main.c nutzt SF_SPRITE_GLOBAL_PALETTE NICHT. Moeglicher Farb-Mismatch
  (falsche Farben, nicht "Glitch").
- **Frame-Loop:** render->Backbuffer (draw_idx=front^1), memclr Backbuffer,
  sys_waitvbl, set_copper_sky (VBlank), p61_music, sfx_tick, front=draw_idx,
  set_front (VBlank).
- **Display:** 320x256, 5 Bitplanes, Doppelbuffer, DIWSTRT=0x2C81,
  BPLCON0=0x5200, Copper setzt BPL-Pointer + Farben + Sky-Gradient (WAIT je
  16 Zeilen).
- **Copper-Regel (§4.1):** Copper-Datenwörter NUR im VBlank-Fenster schreiben
  + Change-Detection.

## 4. BUILD/TEST
```bash
export PATH="/c/Users/tretboot/.vscode/extensions/bartmanabyss.amiga-debug-1.8.2/bin/win32:/c/Users/tretboot/.vscode/extensions/bartmanabyss.amiga-debug-1.8.2/bin/win32/opt/bin:$PATH"
cd amiga && gnumake                       # -> out/a.exe
cd .. && python tools/build_amiga_adf.py  # -> strudelforce.adf
# Test: tools\retroarch_test.bat (RetroArch PUAE; cfg tools/retroarch_amiga.cfg)
```

## 5. NAEGSTE SCHRITTE
1. **Test-ADF Quickstart: ERLEDIGT (diese Session).** `strudelforce_test.adf`
   (Root) = Build mit `-DAMI_TEST_GAME_FIRST` -> startet nach LOADING (~2 s)
   direkt ins GAME (Endlos), ueberspringt INTRO/MENU/STORY. Main-ADF
   `strudelforce.adf` bleibt Normal-Build (Intro/Menue, tick-81-Fix drin).
  Code: main.c `#ifdef AMI_TEST_GAME_FIRST` bei s_ami_state (->LOADING) +
   s_mode (->MODE_ENDLESS). Build-Rezept:
   ```bash
   cd amiga && export PATH="<bartman bin+opt/bin>:$PATH"
   FULL="-g -MP -MMD -m68000 -O2 -std=gnu99 -nostdlib -ffreestanding -Wextra -Wno-unused-function -Wno-volatile-register-var -fomit-frame-pointer -fno-tree-loop-distribution -fno-exceptions -I. -I../src -DM68K -DAMIGA"
   touch main.c && gnumake CCFLAGS="$FULL -DAMI_TEST_GAME_FIRST"   # -> Test a.exe
   cd .. && python tools/build_amiga_adf.py && mv -f strudelforce.adf strudelforce_test.adf
   cd amiga && touch main.c && gnumake                              # -> Normal a.exe
   cd .. && python tools/build_amiga_adf.py                         # -> strudelforce.adf
   ```
   **ACHTUNG:** Test- und Normal-Build NIEMALS parallel laufen lassen (Race auf
   out/a.exe + strudelforce.adf) — sequenziell in EINEM Shell-Kommando.
   Testen: `strudelforce_test.adf` in RetroArch/PUAE laden (oder
   retroarch_test.adf-Varante) -> sollte direkt Gameplay zeigen.
2. **Andere Cores/Settings:** WinUAE (tools/winuae_a500.uae, start_winuae.bat),
   andere Kickstarts, PUAE-Settings -> eingrenzen ob Flackern emulator-
   spezifisch (Race) oder Spiel-Logik. (Noch offen.)
3. **Emulator:** step()-Dekoder -> machine.py -> loader -> runner -> Game
   headless booten, Frames capturen, Flackern analysieren.
4. **Musik-Fix:** Lade-Arbeit glaetten / Replayer entkoppeln.
5. **Story-Crawl:** 3D-Perspektive + epische Musik.

## 6. DATEIEN
- amiga/sys.c — sys_waitvbl (VPOSR-Fix), sys_take/free, Alloc-Helfer.
- amiga/main.c — State-Maschine, render_gameplay, SFC, Copper, Frame-Loop.
- amiga/sfx.c/h — Paula-SFX-Engine (Kanal 3).
- tools/amiga_emu/cpu.py — Emulator-CPU (in Arbeit).
- tmp/emu/ — Opcode-Refs (opcodes.txt, ref3.o, mv.o, player_disasm.txt).
- docs/HANDOFF_AMIGA_QUALITY_PASS_2026-12-27.md — vorheriges Handoff.