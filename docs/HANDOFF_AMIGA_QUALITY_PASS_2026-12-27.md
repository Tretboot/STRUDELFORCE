# HANDOFF — Amiga Quality-Pass & Root-Cause-Session (2026-12-27)

> **Zweck:** Übergabe an einen frischen Chat/Kontext. Alles Erfahrene aus der
> Session 2026-12-27 (Assembler/Amiga-Fokus), was gebaut/gefixt wurde, und was
> als Nächstes ansteht. Projektregeln: `AGENTS.md`, `TODO.md`,
> `docs/AMIGA_AUDIO_FINDINGS.md`, `docs/PORTING_CANDIDATES.md`.

---

## 0. CURRENT STATE (Stand dieses Handoffs)

**Gemappt & gepusht:** `138d4ba` (origin/main). Dieser Handoff-Commit enthält
zusätzlich den **Boot-Allokations-Fix** (siehe §0.1).

**Letztes vom Nutzer verifiziertes Spielbar-Sein:** vor dem Quality-Pass
(Ruckler ja, aber spielbar; Sound "da"). Seit dem Quality-Pass-Build meldet der
Nutzer: **ADF bootet in Workbench (blau), hängt dann auf Blau** — das Programm
übernimmt den Schirm nicht bzw. hängt früh im Boot.

### 0.1 Boot-Hang: Vermutung + bereits angewandter Fix
- **Vermutung (stärkster Kandidat):** `sfc_init()` fragte bei Boot
  `AllocMem(160KB, MEMF_CHIP|MEMF_CLEAR)` an. Unter Workbench 1.3 auf einem
  512K-A500 (Chip fast voll durch WB + Plane-Puffer) kann ein solches
  AllocMem **minutenlang defragmentieren → optischer Blue-Hang**. Der
  vorherige (spielbare) Build hatte diese Allokation nicht.
- **Fix (in diesem Commit):** `sfc_init()` nutzt jetzt
  `sys_chip_avail()` (AvailMem) − 96KB-Reserve, `sys_alloc_chip_noclear()`
  (kein MEMF_CLEAR!), Failure-Halbierung bis 16KB Minimum.
  Zusätzlich in `amiga/sys.c`: `sys_chip_avail()`, `sys_alloc_chip_noclear()`.
- **Status:** Build sauber, ADF neu gebaut — **vom Nutzer noch NICHT getestet.**
- **Falls der Blue-Hang trotzdem bleibt — Bisect-Plan (der Reihe nach):**
  1. Alten ADF testen: `amiga/builds/strudelforce_v0.3.2.adf` (vor
     Quality-Pass) — bootet der, ist die Umgebung OK und der Bug im neuen Code.
  2. `sfc_init()`-Aufruf in `main()` auskommentieren → Build → Test
     (Sprite-Cache dann über Pixel-Fallback, langsam aber bootet).
  3. `sfx_init()`-Aufruf auskommentieren → Test (ThePlayer/DMACON-Eingriff).
  4. TOD-Entfernung rückgängig machen (siehe §4.2) → Test.
  5. WinUAE + Bartman-Debugger (Extension ist installiert) einzigschritt-
     weise durch `main()` booten — Rom `Kickstart/kick34005.A500`.

---

## 1. BUILD & TEST (exakte Befehle)

```bash
# Toolchain (Bartman-Extension, GCC 15.1 m68k):
export PATH="/c/Users/tretboot/.vscode/extensions/bartmanabyss.amiga-debug-1.8.2/bin/win32:/c/Users/tretboot/.vscode/extensions/bartmanabyss.amiga-debug-1.8.2/bin/win32/opt/bin:$PATH"
cd amiga && gnumake            # -> out/a.exe (Hunk), 0 Warnungen erwartet
cd .. && python tools/build_amiga_adf.py   # -> strudelforce.adf (901120 B)
```
- **Test:** `tools\retroarch_test.bat` Doppelklick (Steam-RetroArch + PUAE-Core;
  cfg: `tools/retroarch_amiga.cfg`, system_directory = Kickstart-Ordner).
  Boot dauert ~15 s (Floppy-Emulation), danach Intro (10 s auto) → Menü.
- **PC-Seite unverändert diese Session** (nur Amiga-Dateien):
  `verify_core_sim.py`, `test_suite` etc. bleiben gültig (zuletzt grün).
- **Capture-Pipeline (`tmp/capture*.ps1`, Screen-Capture + SendKeys):
  VORSICHT — hat Fokus gestohlen und Tasten in fremde Apps geschickt, als der
  Nutzer parallel arbeitete. Nur mit expliziter Zustimmung des Nutzers und
  nie bei aktiver Arbeit am Rechner verwenden. RA pausiert/ff't bei
  Fokusverlust — Captures sonst wertlos (gleiche Frames).**

---

## 2. HARDWARE-WISSENSBASIS (in dieser Session verifiziert)

### 2.1 Paula-Register-Map (WAHR — nicht die "Folklore"-Map $B0/Stride-8!)
Dreifach belegt: HRM 3rd ed. App. A/B/C (via Clone `darius600/nanomig-hrm-tests`,
lag in `%TEMP%/nanomig`), ThePlayer-6.1a-Binärsweep (nur $A0/$96/$9C/$00 absolut),
Laufzeit-Beweis (Musik läuft mit a6=$DFF000).

| Register | AUD0 | AUD1 | AUD2 | AUD3 (SFX) | Bedeutung |
|---|---|---|---|---|---|
| LCH | $DFF0A0 | $B0 | $C0 | $D0 | Adresse HIGH (OCS: obere 3 Bit) |
| LCL | $A2 | $B2 | $C2 | $D2 | Adresse LOW (Bits 15:0) |
| LEN | $A4 | $B4 | $C4 | $D4 | Block-Länge in Wörtern; Restart bei LC |
| PER | $A6 | $B6 | $C6 | $D6 | Sample-Intervall |
| VOL | $A8 | $B8 | $C8 | $D8 | 7 Bit / 65 Level (HRM Table 5-9) |
| DAT | $AA | $BA | $CA | $DA | 8-Bit-Samples, signed, high-byte-first, 2/Word |

- **Frequenz:** `f = 3546893 / (2×(PER+1))` (Quadrat, 2 Samples/Zyklus);
  Gegenproben: ProTracker PER 213 → 8287 Hz ✓; AGENTS.md "16574 Hz" = Rate bei PER 213 ✓.
- **DMA-Loop:** Block läuft bis Stopp und replays (LEN-Wörter, Restart bei LC).
- **VPOSR = $DFF004** (HRM "undisputed"): Zeile in Bits 8-15; **Maske 0x0FF00**
  (Bit 16 = VHPOSR-Bit 0 = Flickquelle — war Bug, jetzt fixed).
- **Nicht existierende Adressen (Fehlerquelle, entfernt):** $BFD800/$BFD900/
  $BFDA00/$BFDF00 ("CIA-B TOD"-Konstrukt) — CIA-B-TOD liegt bei $BFE100+,
  und CIA-TOD ist eine Uhr, kein Zeilenzähler.
- **Verdächtig, aber "funktioniert unter PUAE" (NICHT anfassen ohne Test):**
  `CIAA_PRA=$BFE001`, Tastatur `SDR=$BFEC01/ICR=$BFED01/CRA=$BFEE01`,
  `R_JOY1DAT=$DFF00C`. Enter/Feuer funktionieren damit unter PUAE — auf
  echtem Hardware-Layout unplausibel; vor einem Hardware-Release verifizieren.
- **ThePlayer 6.1a:** Modul-Magie `P61A`; Aufruf A0=Modul(chip), A3=Player,
  **A6=$DFF000, D0=0 (MUSS 0 sein!)**; Jump +0 Init / +4 Tick / +8 End.
- **#embed:** Bartman-Toolchain = GCC 15.1 → unterstützt #embed; CI nutzt
  dieselbe Toolchain aus der .vsix → kein INCBIN-Workaround nötig.
- **PUAE/RetroArch:** `[mist] Error spawning subprocess ... os error 267` =
  harmlos (RA-Metadata-Subprozess). RA-Overlay-Symbole (⏸/▶▶) = Pause/FF-Zustand,
  bei Fokusverlustirreführend in Captures.
- **Workbench-Boothang-Muster:** große `AllocMem(CHIP|MEMF_CLEAR)` unter WB 1.3
  kann defrag-hangen → Boot bleibt auf Blau. Regel: Chip-Allokationen
  verfügbarkeitsbewusst + ohne CLEAR + halbierend (siehe §0.1).
---

## 3. WAS DIESE SESSION GEBAPT HAT (Commit-Kette, alt → neu)

| Commit | Inhalt |
|---|---|
| `c312359` | Drift-Fix core_sim_sf (1/50s-Faktor 1342177>>26, 224× genauer) + Tests |
| `3638261` | MCP-Harness robust (Atomic-Replace), MCP-Registrierung, `.clinerules` neu, CHANGELOG v0.3.1 |
| `e8493a3` | Root-Aufräumung (WUG-Recovery-Dumps raus) |
| `f1a7ddb` | **Paula-SFX-Engine Kanal 3** (`amiga/sfx.c/h`): DMA-Wellen-Loop, Chip-RAM-Wellenbank (Fixed-Seed-LCG), 15 Effekte, Volumen-Selbstkalibrierung aus ThePlayer-VOL, DMACON-Gating; Event-Erkennung in main.c (liest g_state nie schreibend = Determinismus sicher); retroarch_test.bat neu geschrieben; docs/AMIGA_AUDIO_FINDINGS.md + docs/PORTING_CANDIDATES.md |
| `8ac0372` | Ladebildschirm Phase 1 (echte Arbeit), SFX-Retune v1 |
| `138d4ba` | **Root-Causes**: Copper-Scan-Race (set_copper_sky Change-Detection + VBlank-Placement), Fake-TOD entfernt (s_dt=1 vsync-gesperrt), VPOSR-Maske 0x0FF00, Loader-Logzeile; **Quality-Pass**: Sprite-Mask-Cache (Wort-Blit, ~5× schneller), draw_char2x-Masken-Expansion (~30×), Loader 98 Ticks mit echten Phasen (Sprite-Cache-Vorbau aller ~55 Frames, 2 Warmup-Frames), Menü-Input-Debug-Zeile (PRA/PRB/JOY-Hex), Story-Crawl-Overlap-Fix + Fade, LEVEL_CLEAR-Fanfare, Steuerungstexte |
| *dieser Commit* | **Boot-Allokations-Fix** (sfc_init verfügbarkeitsbewusst, noclear, halbierend) + sys_chip_avail/sys_alloc_chip_noclear + diese Handoff-Doku |

**Davor (Repo-Hygiene, gleiche Session):** `src/sid_header.h`-Overwrite
zurückgenommen; Root aufgeräumt (Altlasten → archive/root_cleanup_2026-12-27/);
12 Commits zu GitHub gepusht.

---

## 4. ROOT-CAUSES & LEHREN (die wichtigstes Wissen)

### 4.1 Copper-Scan-Race → Bildschirmschmutz
`set_copper_sky()` schrieb Copper-Wörter (COLOR-Instruktionen) **während des
Scans**. Race mit dem Copper-Fetch → korrupte Copper-Operanden → Palette/Plane-
Garbage (Weiss-Nebel, Noise-Spalten). **Regel: Copper-Daten nur im VBlank-
Fenster schreiben + Change-Detection.** (War auch Ursache der älteren
"ein paar Glitches".)

### 4.2 Fake-TOD-Timing → Ruckler & wirre Sim-Geschwindigkeit
Frame-Takt las nicht existierende Adressen ($BFD800…) → `s_dt` Zufallswert
1-4 → Simulation in wilder Geschwindigkeit + verlorene Inputs. **Regel: Frame-
Takt nur aus VPOSR/VBlank-Sync (sys_waitvbl); kein TOD-Konstrukt bei
Adressen ohne HRM-Beleg.**

### 4.3 Capture-Pipeline-Fokus-Diebstahl
Screen-Capture + SendKeys hat dem Nutzer Fokus gestohlen / Tasten in fremde
Apps geschickt (RA war nicht im Vordergrund). **Regel: keine Screen-
Automatisierung ohne explizite Zustimmung; Tests bevorzugt vom Nutzer selbst
(bat Doppelklick) oder headless (später: eigener 68k-Test-Harness, s. §5).**

### 4.4 cmd.exe-Klammern-Falle
`%VAR%` mit `(x86)` in `if (...)`-Blöcken zerstört den cmd-Parser →
**delayed expansion (`!VAR!`) + Pfade normalisieren (`for %%I/%%~fI`)**;
RetroArch/MIST verwirft ".."-Pfade (os error 267).

### 4.5 Ladebildschirm-Phasen-Mismatch
`render_loading` war auf 6-7 Phasen à 14 Ticks ausgelegt, `LOAD_TICKS_TOTAL`
stand auf 30 → Logzeilen 3-6 nie sichtbar, Balken Fake. **Regel: Timing-
Konstanten und Renderer-Phasen together ändern; Loader soll ECHTE Arbeit
phasen-synchron erledigen (jetzt: Core/Level/Sprite-Cache/Warmup).**

---

## 5. OFFENE PUNKTE & EMPFOHLENES VORGEHEN (Reihenfolge)

1. **Boot-Hang verifizieren** (§0.1): Nutzer testet den neuen ADF
   (`tools\retroarch_test.bat`). Falls weiter blau: Bisect-Plan §0.1.
2. **Gameplay-Verifikation** (sobald Boot OK): Farben ok? Ruckler weg
   (Sprite-Cache + s_dt=1)? Schüsse treffen? → Nutzer-Feedback einholen.
3. **Flightstick-Mapping**: Menü zeigt `IN xx/xx Jxxxx` (PRA/PRB/JOY-Hex).
   Nutzer drückt Trigger → Hex-Ziffer notieren → RA-Binding danach
   (RetroPad "B / Fire" = Feuer, "A / 2nd Fire" = Beam lt. PUAE-Doku) oder
   CIA-Bit in `read_input()` ergänzen.
4. **WC1-PCI-Gegner-KI** (Top-Porting-Item, Solo Wing MIT): Mission→Taktik-
   Zweischichten in `game_logic.c` (additiv, Oracle-Spiegelung!). Spec in
   `docs/PORTING_CANDIDATES.md` §1.1 + `G:\AgentHome\solo_wing_1990\WC1_PCI_ANALYSE.md`.
5. **Tension-adaptive Musik** (SGC-Konzept, Clean-Room wegen AGPL) → Gesetz 3.
6. **MOD-Features** (Solo Wing MIT: Portamento/Vibrato/Breaks + Amiga-LED-LP-
   Emulation = TODO-7kHz-Filter-Plan).
7. **Sprite-/Level-Kreativpass** (ref/turrican2_*.png; mehr Sprites,
   interessantere Level) + **Schiff/R-Type-Level-Konzept** (TODO §11).
8. **Headless-Test-Harness** (Nutzer-Idee): eigener minimaler 68000+Amiga-
   Emulator (Hunk-Loader, Chip/CIA/VPOSR-Subset, Framebuffer→PPM, Zyklus-
   Profiling) für deterministische Screenshots/Regression ohne RA-Fokus-
   Probleme. Größerer Block, eigene Session.
9. **Hardware-Adress-Verdächtige** (§2.1) vor einem echten Hardware-Release
   validieren (Kickstart-Rom-Disasm oder reales Amiga-I/O).

---

## 6. LIZENZ-MATRIX (bindend vor Ports)

| Quelle | Lizenz | Nutzung |
|---|---|---|
| STRUDELFORCE selbst | MIT | — |
| `G:\AgentHome\solo_wing_1990` | MIT | Code portierbar (Attribution) |
| `G:\AgentHome\SGC-Command` | AGPL-3.0 | NUR Konzepte/Musiktheorie-Fakten; Clean-Room |
| `tzfm/rustel` (GitHub) | AGPL-3.0 | NUR Doku/Methodik (compat-Subset, Goldens-Corpus) |
| Referenz-Bundle obelisk.js / asciiid | MIT | portierbar (Attribution) |
| WC1-OST-MODs (Solo Wing `audio/mod/`) | fremd (Origin/Mark Knight) | NIE mitliefern; nur Privat-Testmaterial |

---

## 7. DATEIKARTE (wichtigste Dateien)

- `amiga/main.c` — State-Maschine, Render-Primitives, Sprite-Cache (SFC),
  Loader-Phasen, Input-Readout, sfx_poll_game
- `amiga/sfx.c/h` — Paula-SFX-Engine (Kanal 3, DMA-Wellen-Loop)
- `amiga/sys.c` — sys_take/waitvbl/Alloc-Helfer (inkl. neu: sys_chip_avail,
  sys_alloc_chip_noclear)
- `amiga/Makefile` — gnumake-Build (Bartman-PATH nötig, §1)
- `tools/build_amiga_adf.py`, `tools/retroarch_test.bat`, `tools/retroarch_amiga.cfg`
- `docs/AMIGA_AUDIO_FINDINGS.md` — Hardware-Findings + Ohren-Test-Checkliste
- `docs/PORTING_CANDIDATES.md` — 8 priorisierte Port-Items + Lizenzmatrix
- `docs/HANDOFF_AMIGA_QUALITY_PASS_2026-12-27.md` — dieses Dokument
- `TODO.md` — Aufgabenliste (inkl. §11 Schiff/R-Type-Konzept)
- `tmp/capture*.ps1`, `tmp/shots*/` — Capture-Pipeline (VORSICHT §4.3; löschbar)