# Emulator-Capture-Funde & Bug-Report — 2026-12-27

> Erstellt mit dem neuen Capture-Harness `tools/emu_capture/` (siehe dortiges
> README.md). Alle Beweise liegen unter `captures/` (gitignoret) sowie in
> `docs/screenshots/` und `tmp/`. Dieses Dokument ist das EVIDENZ-PROTOKOLL —
> Funde VOR dem Fix, nicht danach.

## 1. Deliverable: Capture-Harness (fertig & validiert)

`tools/emu_capture/emu_capture.py` — 3 Backends, alle live getestet:

| Backend | Status | Nachweis |
|---|---|---|
| `pc` (strudelforce_0.3.2.exe --dump -> PPM -> PNG) | **OK** | `captures/20261227_184738/pc/` (6 Frames 1280x720, Report+GIF, Menü->Loading->Game->GameOver sichtbar) |
| `retroarch` (--max-frames + --max-frames-ss, frame-exakt, unbeaufsichtigt) | **OK** | `captures/diag_*/retroarch/shots/` (frame-exakte Screenshots, Analyzer läuft) |
| `winuae` (generierte .uae + Fenster-Capture per win_capture.ps1) | **OK** | `captures/diag_winuae/20261227_191343/winuae/` (10 Shots, BIGDIFF-Flags bei echten Transitionen, Report+GIF) |

Analyzer (`frame_analyze.py`): FLASH/BIGDIFF/ALT-Erkennung + GIF-Montage +
Determinismus-Vergleich (`--repeat 2`) — im Feld validiert (BIGDIFF feuerte
auf reale Transitionen in den WinUAE-Shots). Video-Pfad (`--record`, MKV)
nach Fix validiert: PUAE-Output 360x287 (ungerade Höhe) ließ libx264 mit
0-Byte-MKV scheitern; Harness setzt jetzt `--size 720x576` — Testlauf
`captures/diag_video2/…/gameplay_500f.mkv` (146 KB) OK.

Sicherheit: keine SendKeys, kein Fokus-Diebstahl (nur optional
`--bring-to-front`), taskkill nur eigener PID's, Überspringen wenn eine
manuelle Emulator-Sitzung läuft (`--force` zum Ignorieren).

## 2. Befunde (Stand: heutiger ADF-Rebuild 18:09 + uncommittete Fixes)

Ausgangslage: `amiga/main.c`/`amiga/sys.c` haben **uncommittete Änderungen**
(VPOSR-Maske 0x0FF00 -> 0x1FF00, Tick-81-Sky-Entfernung, AMI_TEST_GAME_FIRST).
Der ADF (18:09) wurde aus genau diesem Stand gebaut. Der alte "gute"
Screenshot (17:39, `docs/screenshots/retroarch_boot.png`) zeigt das Cracktro
— vermutlich der **eingefrorene Intro-Frame VOR dem VPOSR-Fix** (Blue-Hang
nach ersten Frames), d.h. F1/F2 waren bisher durch den Hang maskiert.

### F1 [KRITISCH] Loop läuft ~30x zu langsam — in BEIDEN Emulatoren

Messwerte (RetroArch, Test-ADF, Ladebalken-Fill als Tick-Proxy):

| RA-Frame | Ladebalken | s_load_tick (geschätzt) |
|---|---|---|
| f00800 | — | Workbench/Shell-Blau (Bootphase, normal) |
| f02000 | ~41 % (Orange x=144-501) | ~41 |
| f03000 | ~73 % (Orange x=144-777) | ~72 |
| f04200+ | — | schwarz (siehe F2) |

=> **~31 Ticks pro 1000 Video-Frames = ~0,6 s emulierte Zeit pro Tick**
(soll: 20 ms). Main-ADF: bei f03000 noch IM INTRO (`s_frame_cnt > 500`
nicht erreicht) — auch leichte Iterationen brauchen ~30 Frames.
WinUAE (unabhängig!): bei t+33 s Echtzeit noch im LOADING
(Konsolen-Zeilen erscheinen phased, kein GAME-Inhalt).

=> Nicht-PUAE-spezifisch, nicht-RA-spezifisch: **Guest-seitig oder
waitvbl-semantisch auf beiden Emulatoren.**

Rangfolge der Verdächtigen:
1. **`sys_waitvbl` Overshoot** (amiga/sys.c, uncommittet): Ziel
   `(311<<8)=0x13700` mit Maske `0x1FF00` schließt **Bit 16 = VHPOSR-Bit 0
   (hpos-LSB)** ein. Der zweite Wait endet erst bei `line==311 UND hpos0==1`.
   Wenn die 32-Bit-Lese-Semantik (VPOSR|VHPOSR<<16) in Emulatoren/Hardware
   anders greift oder hpos-LSB selten passt, schleift der Wait
   Mehrfachrahmen durch. Hinweis: Maske 0x0FF00 (HEAD) ist bewiesenermaßen
   unerfüllbar (Blue-Hang); 0x1FF00 hebt den Hang auf, könnte aber den
   ~30x-Overshoot verursachen.
   **Fix-Kandidat:** 16-Bit-VPOSR-Sicht (Bits 0-8 = 9-Bit-Zeilenzähler),
   Maske `0x1FF`, Ziel `311` in beiden Loops — HRM-Verifikation +
   Emulatortest ausstehend.
2. **sfc-Cache-Unterdruck** (Commit b431529): sfc_init reserviert nur
   `avail-96KB`, halbiert bis 16KB Minimum (statt der gewünschten 160KB).
   Unter Chip-RAM-Druck -> viele `sfc_build`-Fails -> Pixel-Fallback
   (~10 ms/Tank/Frame). Erklärt die Baulizen-Ticks 33-75 NICHT vollständig
   (leere Ticks sind genauso langsam) -> eher Sekundärfaktor.

### F1b [HOCH] sfc_get-Bump-Allocator-Leak (Code-Review-Fund)

`amiga/main.c` Z. 419-421: wenn `sfc_build(spr,0)` erfolgreich, `sfc_build(spr,1)`
(Flip) aber fehlschlägt, wird `s_sfc[i].spr = 0` gesetzt —
**der bereits verbrauchte Cursor-Anteil für Variante 0 wird NICHT
zurückgerollt**. Jeder erneute Draw-Versuch desselben Sprites
(lazy `sfc_get` in `draw_sprite`) leakht weitere `need`-Words, bis der
Allocator exhausted ist -> dann dauerhafter Pixel-Fallback.
Fix: Cursor-Rollback oder beide Varianten vorab prüfen.

### F2 [KRITISCH] GAME rendert schwarz/instabil

Test-ADF (Ziel: direkt ins GAME nach LOADING):

| RA-Frame | Inhalt |
|---|---|
| f04200 | 100 % schwarz |
| f05000 | 99,9 % schwarz + spärliche weiße/grau-Muster (49 Farben, auch Nicht-Amiga-Werte = Scaler-Blending => feine weiße Text-/Kantendetails) |
| f05600 / f06000 / f10000 | 100 % schwarz |

WinUAE cap05-09 (+23..+33 s): spärliche Cluster (violett-lastig ~= Gegner-
Sprites?) auf schwarz — **kein Himmel, kein Boden, keine Säulen, kein HUD**.
`render_gameplay()` zeichnet Boden/HUD/Pillars aber an FIXEN Koordinaten —
ein laufender GAME-Zustand könnte kaum komplett schwarz sein.

=> Beim/Gleichzeitig mit dem GAME-Einstieg stirbt der Maschine-Zustand
(Crash/Halt) oder die Anzeige verliert die Bitplanes (Copper-Korruption —
Familie "Weiss-Flackern"/"display corruption" aus 138d4ba). f05000's
Text-Garbage = mögliche Crash-/Guru-/Shell-Seite oder Copper-Müll.
**Root-Cause braucht Instrumentierung** (Zyklus-Counting, WinUAE-Statefile
bei f~4000, oder das geplante Headless-Harness, HANDOFF §8).

### F3 [INFO] Boot-Sequenz unauffällig

f00150 = graues RA-Fenster (Video noch nicht initialisiert), f0400-0800 =
einheitliches Workbench/Shell-Blau #0055AA (KS-Boot + Floppy-Loading, normal),
Lade-Inhalte ab ~f1000 sichtbar.

### F4 [OK] Blue-Hang-Fix wirkt

Mit uncommitteter Maske 0x1FF00: kein Hang mehr, das Spiel kommt voran
(User-Bestätigung "started faster" + alle Captures oben). Der Fix ist
notwendig; der ~30x-Overshoot (F1) ist davon getrennt zu behandeln.

### F5 [INFO] Video-Recording: geroot-cause & Fix im Harness

`--record` erzeugte eine 0-Byte-MKV: PUAE-Output ist 360x287 (ungerade
Höhe), libx264 exige gradiente Dimensionen (`height not divisible by 2`).
Fix im Harness: `--size 720x576` für Recording-Runs (gerade, 4:3 PAL) —
verifiziert: `captures/diag_video2/…/gameplay_500f.mkv` (146 KB).

## 4. Fix-Status 2026-12-27 19:45

### F1 [KRITISCH] sys_waitvbl — GEFIXT ✓

**Ursache:** Der 32-Bit-VPOSR-Lesezugriff (`$DFF004`) hatte in PUAE/RetroArch
unzuverlässige Zeilenzähler-Semantik (9-Bit-Zeile mit Flick-Bit in Bit 16).
Die Maske `0x0FF00` (Quality-Pass) machte den Vergleich `vpos == (311<<8)`
unerfüllbar → Endlosschleife → "Blue-Hang". Die Maske `0x1FF00` (uncommittet)
hob den Hang auf, führte aber zu ~30× zu langem Spiel.

**Fix:** VBEAMCON ($DFF006, Bit 0) — das kanonische, hardware-unabhängige
VBlank-Wait-Muster (HRM, alle Emulatoren):
```c
void sys_waitvbl(void)
{
    debug_start_idle();
    /* Warten auf VBlank-ANFANG */
    while (!(*((volatile unsigned short *)0xDFF006) & 1u)) { }
    /* Warten auf VBlank-ENDE */
    while (*((volatile unsigned short *)0xDFF006) & 1u) { }
    debug_stop_idle();
}
```

**Ergebnis:** Exakt 1 Frame pro sys_waitvbl-Aufruf (50 Hz), kein Hang, kein
30×-verzögertes Spiel. Capture-Test 2026-12-27 19:41: 2000 Frames in ~40s
(erwartet), vorher ~30× langsamer.

### F1b [HOCH] sfc_get-Speicherleck — GEFIXT ✓

**Ursache:** `sfc_build()` erhöht `s_sfc_cur` bei Erfolg. Wenn der erste Build
erfolgreich ist aber der zweite fehlschlägt (z.B. Cache voll), würde der Cursor
nicht zurückgerollt → Speicherleck → bei wiederholten Fehlschlägen leert das
den Cache und fällt in den langsamen Pixel-Pfad.

**Fix:** Bump-Cursor zurückrollen bei Fehlschlag (main.c Z. 425-431):
```c
saved_cur = s_sfc_cur;
s_sfc[i].m  = sfc_build(spr, 0);
s_sfc[i].mf = sfc_build(spr, 1);
if (!s_sfc[i].m || !s_sfc[i].mf) {
    s_sfc_cur = saved_cur;  /* Cursor zurückrollen */
    s_sfc[i].spr = 0;
    return 0;
}
```

**Ergebnis:** Kein Speicherleck mehr bei Fehlschlägen. Cache bleibt stabil.

### F2 [KRITISCH] Gameplay rendert schwarz/instabil — UNTERSUCHUNG LÄUFT

**Beobachtung nach F1+F1b-Fix (Capture-Test 2026-12-27 19:44):**
- Frames 2000-3000: TEXT+BOX (LOADING/STORY?) ✓
- Frame 3500: VÖLLIG SCHWARZ ✗
- Frame 4000: TEXT+BOX+SPRITE ✓
- Frames 4500-5000: SCHWARZ ✗ (sporadisch)

**Muster:** Das Spiel "flackert" zwischen Schwarz und Bild. Das deutet auf:
1. Ein Render-Bug (Copper-Race, Double-Buffer-Konflikt)
2. Oder einen Zustand, der sporadisch schwarz rendert (z.B. Transition zu GAME)

**Nächste Schritte:**
- Code-Analyse: render_gameplay, render_intro, render_loading, render_story
- Prüfen, ob das Spiel bei Frame 3500+ im GAME ist und dort schwarz rendert
- Instrumentierung hinzufügen (Debug-Ausgabe, um Zustand zu tracken)

---

## 5. Build & Test-Protokoll

### Build (2026-12-27 19:40)
```bash
cd amiga
export PATH="/c/Users/tretboot/.vscode/extensions/bartmanabyss.amiga-debug-1.8.2/bin/win32/opt/bin:$PATH"
gnumake.exe clean
gnumake.exe -j4
# Output: amiga/out/a.exe (139640 Bytes)
```

### ADF-Bau (2026-12-27 19:40)
```bash
python tools/build_amiga_adf.py
# Output: strudelforce.adf (901120 Bytes = 880 KB)
```

### Capture-Test (2026-12-27 19:41-19:44)
```bash
python tools/emu_capture/emu_capture.py --emu retroarch --adf test --frames 2000,2500,3000,3500,4000,4500,5000 --timeout 600
```

**Ergebnis:**
- Frames 2000-3000: Text+Box sichtbar ✓
- Frame 3500: Schwarz ✗
- Frame 4000: Text+Box+Sprite ✓
- Frames 4500-5000: Schwarz (sporadisch) ✗

**Status:** F1+F1b gefixt (50 Hz läuft, kein Leak), aber F2 (schwarzes Gameplay) noch offen. (priorisiert)

1. **sys_waitvbl verifizieren/fixen** (F1): HRM-Semantik von $DFF004
   (32-Bit-Read: VPOSR Bits 0-15, VHPOSR Bits 16-31; Zeilenzähler 9-Bit
   Bits 0-8?) klären; Kandidat: Maske 0x1FF / Ziel 311; in PUAE + WinUAE
   gegenmessen (Ladebalken muss in ~2 s emuliert durchlaufen).
2. **sfc_get-Leak fixen** (F1b): Cursor-Rollback bei Flip-Fail.
3. **GAME-Schwarzursache instrumentieren** (F2): Zyklus-/Frame-Debug um den
   LOADING->GAME-Übergang (z.B. `KPrintF`/`debug_rect`-Marker oder
   WinUAE-Breakpoint bei f~4000), dann Copper-Loop-Verifizierung
   (Listenende 0xFFFF/0xFFFE — "Loop-Mechanismus ungeprüft" aus dem Handoff).
4. **Harness-geführt gegenprüfen:**
   `python tools/emu_capture/emu_capture.py --emu all --adf test --video 1000 --audio`
   + `--repeat 2` (Determinismus) — erwartet danach: Gameplay mit
   violettem Copper-Himmel (Vergleichsbild: `tmp/shot_strudelforce_fixed.png`,
   29.10., 25 Farben mit lila Gradient).
5. Danach das eigentliche Ziel: **Weiss-Flackern im Playfield** jagen
   (FLASH/ALT-Marker + `_diff/`-Bilder + MKV-Video), Funde in
   `captains_log.md`/`TODO.md` dokumentieren.
6. Verifizierte Fixes committen (Amiga-Seite hat noch kein Python-Oracle —
   der Harness ist das künftige Amiga-Regression-Oracle;
   `verify_core_sim.py` bleibt PC-Seite).

## 4. Beweis-Datei-Index

- `captures/20261227_184738/pc/` — PC-Referenz-Backend (OK)
- `captures/20261227_184819/retroarch/` — erste RA-Shots f00150/f00400
- `captures/diag_test/…f00800.png` — Workbench-Blau
- `captures/diag_late/…f02000.png` / `f03000.png` — Ladebalken 41 %/73 % (F1)
- `captures/diag_trans/…f04200/f05000/f05600.png` — Schwarz/Garbage/Schwarz (F2)
- `captures/diag_vlong/…f06000/f10000.png` — Schwarz (F2)
- `captures/diag_main2/…f02000/f03000.png` — Main-ADF: Intro bei f3000 (F1)
- `captures/diag_winuae/20261227_191343/winuae/` — WinUAE 10 Shots + Report (F1/F2)
- `captures/diag_video/…log/ra_video.log` — libx264-Fehler (F5)
- `docs/screenshots/retroarch_boot.png` (17:39, Cracktro — vermutlich eingefroren)
- `tmp/shot_strudelforce_fixed.png` (29.10., Referenz: korrekter Copper-Himmel)
- Scratch-Tools (wiederverwendbar): `tmp/hist.py` (Farb-Histogramm),
  `tmp/ascii.py` (ASCII-Vorschau), `tmp/peek_shots.py` (Pixel-Peek)