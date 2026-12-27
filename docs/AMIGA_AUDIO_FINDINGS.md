# AMIGA_AUDIO_FINDINGS — Paula-Hardware, ThePlayer 6.1a & die SFX-Engine

> Stand: 2026-12-27 · Autor: Assembler-Session (Cline) · Kontext: TODO §1/§3/§9,
> `amiga/sfx.c`, `amiga/main.c`, `docs/PORTING_CANDIDATES.md`
> Alles hier wurde in dieser Session **mechanisch verifiziert** (Belege unten).

---

## 1. Die korrekte Paula-Register-Map (WICHTIG: nicht die "Folklore"-Map!)

**Quelle (dreifach verifiziert):**
1. **Amiga Hardware Reference Manual 3rd ed.**, Appendix A (pp. 265-266),
   Appendix B (pp. 290-291), Appendix C (pp. 298-309) — zitiert wörtlich in
   der NanoMig-HRM-Conformance-Suite `github.com/darius600/nanomig-hrm-tests`
   (RTL-Tests statement-by-statement gegen das gedruckte Handbuch).
2. **ThePlayer 6.1a Binärsweep** (`amiga/player610.6.no_cia.bin`, 6502 Bytes):
   absolute Adress-Zugriffe nur `lea $DFF000` (a6-Konvention), `$DFF096`
   (DMACON), `$DFF09C` (INTREQ ×2), `$DFF0A0` (= AUD0LCH!). **Null** Zugriffe
   im Bereich `$DFF0B0-$DFF0CE` → die verbreitete "Folklore"-Map
   (`AUD0LC=$DFF0B0`, Stride 8) ist FALSCH.
3. **Laufzeit-Beweis**: Die Musik funktioniert mit `a6=$DFF000` (main.c) —
   Audio liegt bei `a6+$A0` usw.

### Registerübersicht (Wort-Zugriffe, Basis $DFF000)

| Register | AUD0 | AUD1 | AUD2 | AUD3 (SFX!) | Bedeutung |
|---|---|---|---|---|---|
| LCH | $DFF0A0 | $B0 | $C0 | **$D0** | Location-Counter HIGH (Chip-RAM-Adresse, OCS: obere 3 Bit) |
| LCL | $A2 | $B2 | $C2 | **$D2** | Location-Counter LOW (Adresse Bits 15:0) |
| LEN | $A4 | $B4 | $C4 | **$D4** | Block-Länge in 16-Bit-Wörtern; DMA restartet bei LC |
| PER | $A6 | $B6 | $C6 | **$D6** | Period: Sample-Intervall |
| VOL | $A8 | $B8 | $C8 | **$D8** | Volume, HRM: 7 Bit / 65 Level (Table 5-9, p.163) |
| DAT | $AA | $BA | $CA | **$DA** | Datapuffer (8-Bit-Modus: High-Byte zuerst) |

Andere Agnus-Register (bestätigt via `amiga/main.c` R_-Makros):
DMACON $DFF096 (Bit 3 = AUD3-DMA-Enable), INTENA $DFF09A, INTREQ $DFF09C.

### Sample-Modell (HRM Kap. 5, via NanoMig-Tests)
- 8-Bit-Samples: signed Two's-Complement, volller Bereich **-128..+127**
- **Jedes 16-Bit-Wort enthält ZWEI Samples** (High-Byte zuerst, sequenziell)
- LEN = Wörter pro Block; DMA läuft bis Stopp und **replayed** den Block
  ("DMA continues until stopped, then replays"; Restart NIET mid-buffer,
  LEN ist Backup-Register)
- PER setzt das Sample-Intervall; kleiner PER = höhere Rate; 16-Bit-Bereich

### Frequenzformel (verifiziert)
```
Sample-Rate  = 3546893 / (PER + 1)          [Samples/s]
Tontiefe     = 3546893 / (2 × (PER + 1))    [Hz, Quadrant mit 2 Samples/Zyklus]
Rückwärts    = PER = 1773446 / Hz − 1
```
Gegenprobe: ProTracker-Periode 213 → 8287 Hz ✓ (bekannte Tabelle),
AGENTS.md "16574 Hz TFMX-Streaming" = Rate bei PER 213 ✓.

---

## 2. ThePlayer 6.1a (`player610.6.no_cia.bin` + `testmod.p61`)

- Modul-Magie: **`P61A`** (testmod.p61, 5240 Bytes), Player-Binary 6502 Bytes
- Aufrufkonvention (main.c `p61_init`): A0=Modul(chip), A1=0, A2=0,
  A3=Player-Basis, **A6=$DFF000**, **D0=Startposition (MUSS 0 sein!**
  war undefiniert → stumm; Fix-Commit `fd02630` "p61_init-D0-Fix")
---

## 3. Toolchain-Fakten (TODO-Annahmen korrigiert!)

- Die Bartman-Extension-Toolchain ist **GCC 15.1.0**
  (`m68k-amiga-elf-gcc-15.1.0.exe`, Extension `bartmanabyss.amiga-debug-1.8.2`,
  `bin/win32/opt/bin/`) — **`#embed` wird unterstützt** (kompiliert verifiziert).
  CI (`build.yml`) nutzt dieselbe Toolchain aus der `.vsix` → **kein
  INCBIN/Generator-Workaround nötig** (TODO §3-Anmerkung war veraltet).
- Vorhandene portable Alternativen (bei älteren GCC): `gcc8_c_support.h`
  hat `INCBIN`/`INCBIN_CHIP`-Makros (GAS-`.incbin`, funktioniert mit GCC+Clang)
  und `EMBED_CHIP` (Section `.INCBIN.MEMF_CHIP`); `src/amiga_music.c` nutzt
  dasselbe Muster.
- Division: GCC optimiert Division durch Konstanten zu Magic-Multiply
  (kein libgcc-Bedarf); variable Division via `divuw`/`divsw`-Inline-Asm
  (68000 DIVU/DIVS) aus `gcc8_c_support.h`.
- Build-Kette: `make -C amiga` (gnumake aus der Extension) → `out/a.elf` →
  `elf2hunk` → `out/a.exe` (Hunk) → `tools/build_amiga_adf.py` (amitools/
  xdftool, OFS + boot1x, KS 1.3) → `strudelforce.adf` (901120 Bytes).
- `tools/retroarch_amiga.cfg`: `system_directory` war auf veraltetes
  `F:/...` → korrigiert auf `G:/AgentHome/STRUDELFORCE_MASTER/Kickstart`.
- `tools/retroarch_test.bat` war middle-truncated (kein Start-Befehl;
  `%RA%` mit "(x86)" in %-Blöcken brach den cmd-Parser — Error
  "\Steam\... was unexpected at this time") → **neu geschrieben**
  (delayed expansion `!VAR!`, normalisiertes ROOT via `for %%I/%%~fI` —
  RetroArch/MIST verwirft ".."-Pfade mit os error 267, CRLF).
  Verifiziert: PUAE 5.3.0 lädt `kick34005.A500`
  ("Known ROM 'KS ROM v1.3' loaded") + unsere ADF; Prozess bleibt lebendig.
  `[mist]`-Fehler in RA-Logs = harmlos (RetroArch-Metadata-Subprozess).

---

## 4. Die SFX-Engine (`amiga/sfx.c` / `sfx.h`, Commit f1a7ddb)

Architektur (alle Fakten aus §1-3):
- **Kanal 3** (`AUD3BASE=$DFF0D0`), DMA-Wellen-Loop: bei `sfx_init()` wird
  eine Wellen-Bank in **Chip-RAM** generiert (Quadratwort: 1 Wort = 2 Samples
  ±100; Noise: 32 Wörter, Fixed-Seed-LCG `0x5EEDCAFE` → deterministisch,
  keine Assets, kein malloc)
- **Stummschaltung über DMACON-Bit 3** (Semantik zu 100 % bekannt) —
  garantiert Stille unter JEDER Volumen-Interpretation
- **Volumen-Selbstkalibrierung**: liest VOL von AUD0/1/2 (HRM: readable;
  ThePlayer's Kanäle sind per funktionierender Musik bewiesen), Sticky-Max,
  Clamp 0..64, skaliert pro Effekt in %; Fluchttür `SFX_VOL_INVERTED=1`
  (sfx.c, bei SFX_VOL_INVERTED)
- **15 Effekte**: Segment-Ketten (Segment = Wellenart + PER-Tabelle oder
  statische PER + Ticks + Volumen%): Feuer je Waffe (Spread/Laser/Bounce mit
  Sweeps), Sprung, Hit, Tank-Hit, Explosion (fallender Noise), Kristall
  (1568/2093 Hz), Pickup-Arpeggio, Truhen-Fanfare, **WUG-Charge-Telegraph**
  (200→3000 Hz bei Eintritt in `WUG_ST_CHARGE`), GameOver, Sieg, Menü-Blips
- **Event-Erkennung** (`sfx_poll_game()` in main.c): Input-Kanten
  (Feuer→Waffen-Sound, Sprung nur if on_ground), State-Deltas
  (HP↓→Hit, Score↑→Explosion, XP↑→Kristall, Level↑→Pickup, Lives↓→Tank-Hit,
  chest_opened→Fanfare), WUG-Charge-Flanken pro Gegner-Slot,
  GAMEOVER/VICTORY-Flanken. **Reine Beobachtung — schreibt g_state nie**
  → Sim-Determinismus (Gesetz 1) bit-identisch. Re-Arm bei Neustart
  (`s_sfx_armed=0` nach core_init im LOADING-State).
- Runtime: keine Division im Hot-Path (alle PER-Tabellen const), keine
  Allokation, ~850 Bytes .text + ~440 Bytes .rodata (a.map).

Verifikation (Stand Commit f1a7ddb): Build ohne Warnungen, ADF neu gebaut,
RetroArch-Boot-Smoke-Test bestanden. **Audio-Playback selbst noch NICHT
gehör-verifiziert** (→ §5).

---

## 5. Offene Punkte / Test-Checkliste (menschliche Ohren nötig)

1. **Lautstärke & Scale-Richtung**: SFX in RetroArch/PUAE hören
   (`tools\retroarch_test.bat` Doppelklick). Kein Ton/zu leise →
   `SFX_VOL_INVERTED=1` in sfx.c; zu laut → `vol_pct`-Tabellen senken.
2. **Kanal-3-Konflikt**: Musik-Knarzer NUR während SFX → testmod.p61 nutzt
   Kanal 3. Optionen: (a) 3-Kanal-Module ersetzen, (b) SFX-Ducking
   (p61_music kurz pausieren), (c) eigene Musik-Engine (TODO §10 "Eigene
   Soundengine statt ThePlayer" — dann entfällt der Konflikt ohnehin).
3. **PER-Rewriter-Timing**: Sweeps schreiben AUD3PER pro Tick; wenn die
   Hardware den Wechsel erst am Sample-Ende wirksam wird (erwartet), ist
   der Sweep evtl. grobstufiger → Sweeps über mehr Ticks strecken.
4. **LCH/LCL-Semantik**: Address = (LCH & 0x1F)<<16 | LCL angenommen
   (HRM: "high three bits", OCS). Bei Chip-RAM < $80000 ist LCH=0 —
   falls Töne komplett ausbleiben: LCH-Bits testen (0x07 vs 0x1F Masking).
5. **7-kHz-Filter** (CIA-A $BFE001 Bit 1) beim Great-Bath-Tribute: ausstehend
   (TODO §1) — Implementation offen.

---

## 6. Quellen & Referenzen

- `github.com/darius600/nanomig-hrm-tests` — HRM-Conformance-Suite
  (lokaler Klon: `%TEMP%/nanomig`): ch5-audio-* Pakete zitieren das
  gedruckte Handbuch wörtlich (Register-Map, LEN/PER/VOL/DAT-Semantik,
  DMA-Verhalten, Direct-Output-Modus p157/164)
- ThePlayer 6.1a: `amiga/player610.6.no_cia.bin`, `amiga/testmod.p61`
- PUAE 5.3.0 (RetroArch-PUAE-Core, Steam-Installation unter
  `C:\Program Files (x86)\Steam\steamapps\common\RetroArch\`)
- rustel (`github.com/tzfm/rustel`): natives Rust-Engine-Bundle für
  Strudel/Tidal/mini-notation — **AGPL**, nur Konzept-/Doku-Referenz
  (siehe `docs/PORTING_CANDIDATES.md`)
- Jump-Tabelle: +0 = Init, +4 = Music-Tick (pro VBlank ×s_dt), +8 = End
- Player schreibt selbst nur DMACON/INTREQ/LCH absolut; Audio-Kanäle
  vermutlich per Zeiger-Offset (nicht aus dem Binärsweep ersichtlich)
- **Kanalzahl von testmod.p61 unbekannt** (P61A-Format undokumentiert).
  TODO spricht von "4-Kanal"; der Binärsweep fand NUR AUD0BASE ($A0).
  → Risiko: SFX auf Kanal 3 kann mit Musik-Kanal 3 kollidieren.
  Verhalten: `sfx_tick()` läuft NACH `p61_music()` → SFX gewinnt pro Tick;
  im Fehlerfall (Musik-Knarzer bei SFX) siehe AMIGA_AUDIO_FINDINGS §5.