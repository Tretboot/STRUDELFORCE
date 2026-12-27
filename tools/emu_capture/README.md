# Emulator-Capture-Harness (`tools/emu_capture/`)

STRUDELFORCE in **verschiedenen Emulatoren** booten, Spielszenen als
**PNG-Sequenzen und/oder Video** aufzeichnen und daraus **Bug-Kandidaten**
(Weiss-Flackern, Copper-Races, Nicht-Determinismus) automatisch melden.
Wiederverwendbar für jede künftige Version (Amiga-ADF oder PC-Referenz).

## Voraussetzungen

- Python 3 mit `numpy` + `Pillow` (auf diesem Rechner installiert)
- Ein Backend (beliebig viele gleichzeitig möglich):
  - **RetroArch** + PUAE-Core (Steam-Installation, Kickstarts in `Kickstart/`)
  - **WinUAE** 6 (`C:\Program Files\WinUAE\winuae64.exe`)
  - **PC-Referenz**: `strudelforce_0.3.2.exe` im Projekt-Root
- ADF im Projekt-Root: `strudelforce.adf` (Normal-Build) oder
  `strudelforce_test.adf` (`AMI_TEST_GAME_FIRST`: direkt ins Gameplay —
  ideal für Bug-Jagden ohne Menü-Navigation)

## Schnellstart

```bat
cd /d G:\AgentHome\STRUDELFORCE_MASTER

rem 1) RetroArch/PUAE: 6 deterministische Gameplay-Shots + Analyse
python tools\emu_capture\emu_capture.py --emu retroarch --adf test

rem 2) + 20 s Video (MKV, natives RA-Recording mit Ton)
python tools\emu_capture\emu_capture.py --emu retroarch --adf test --video 1000 --audio

rem 3) Determinismus-Check: gleicher Frame 2x eingefangen -> pixel-identisch?
python tools\emu_capture\emu_capture.py --emu retroarch --adf test --frames 500,900 --repeat 2

rem 4) WinUAE: Fenster-Screens (Wall-Time), 12 Shots über ~18 s
python tools\emu_capture\emu_capture.py --emu winuae --adf test

rem 5) PC-Referenz (headless PPM-Dump -> PNG, Menü->Loading->Game->GameOver)
python tools\emu_capture\emu_capture.py --emu pc --dump-frames 150

rem 6) Alles kombiniert (eigener Unterordner pro Backend)
python tools\emu_capture\emu_capture.py --emu all --adf test
```

## Output (jeder Lauf einen eigenen Zeitstempel-Ordner, `captures/` ist gitignoret)

```
captures/<zeitstempel>/
  retroarch/
    shots/run1/f00120.png ... f02000.png   (emulierte Frames, 50 Hz)
    shots/run1/report.md                   Metrik-Tabelle + Findings
    shots/run1/montage.gif                 Animations-Montage (8 fps)
    shots/run1/_diff/diff_f00500.png       nur bei Flags: Vergröberung des Frame-Diffs
    shots/determinism.md                   nur bei --repeat > 1
    video/gameplay_1000df.mkv              nur bei --video
    log/ra_f00500_run1.log                 RA-Konsolen-Protokoll pro Run
    cfg/ra_run1.cfg                        generierte Appendconfig
  winuae/
    winuae_capture.uae                     generierte Konfiguration (Pfade -> G:)
    shots/cap00.png ... cap11.png          Wall-Time-Fenster-Captures
    shots/report.md, shots/montage.gif
  pc/
    ppm/pc_000.ppm ...                     rohe --dump-Frames (1280x720)
    shots/pc_000.png ...                   PNG-Konvertierung (ppm2png.py)
    shots/report.md, shots/montage.gif
```

## Backends im Detail

| Backend | Mechanik | Stärken | Einschränkungen |
|---|---|---|---|
| `retroarch` | `--max-frames=N --max-frames-ss-path=out.png` pro Shot; `--record=out.mkv` für Video | frame-exakt, deterministisch, **unbeaufsichtigt** (kein Fokus-Diebstahl, keine SendKeys), Video nativ inkl. Ton | ein RA-Prozess pro Shot (Boot kostet einige Sekunden Echtzeit) |
| `winuae` | generierte `.uae`-Config + Fenster-Capture per `win_capture.ps1` (CopyFromScreen) | echte WinUAE-Hardware-Emulation (OCS, cycle-exact) zum Gegencheck | Wall-Time statt Frame-Nummern; Fenster darf nicht verdeckt sein; keine native CLI-Screenshot-Dokumentation in WinUAE 6 |
| `pc` | `strudelforce_0.3.2.exe --dump N <basis>` (headless PPM) + `tools/analysis/ppm2png.py` | deterministische Referenzbilder des kompletten GUI-Flows | PC-Renderer ≠ Amiga-Renderer (nur Logik-/Timing-Vergleich) |

## Analyse: was `report.md` meldet

- **FLASH** — Near-White-Anteil (alle Kanäle ≥ 200) springt über
  `max(2 %, 5× Median)` → Kandidat für das bekannte **Weiss-Flackern**
  im Playfield (HANDOFF_AMIGA_GFX_MUSIC_EMU §1.1).
- **BIGDIFF** — > 25 % der Pixel ändern sich zum Vorframe (nur wenn die
  Sequenz sonst ruhig ist).
- **ALT** — A/B-Alternanz (Frame i weicht von i−1 und i+1 ab, i−1 ≈ i+1) →
  **Copper-Race-Signatur**.
- **Determinismus** (`--repeat 2`): gleicher emulierter Frame in zwei
  separaten Runs muss pixel-identisch sein (`determinism.md`). Abweichung =
  Timing-/Race-Bedingung (AGENTS.md: „LCG-Determinismus ist heilig").

## Sicherheitsregeln (aus `docs/HANDOFF_AMIGA_QUALITY_PASS_2026-12-27.md` §4.3)

- **Keine SendKeys/Tasten-Automatisierung** in v1 — Menü-Navigation
  bewusst manuell oder über die Test-ADF umgangen.
- `win_capture.ps1` fordet das Fenster **nur** mit `--bring-to-front` in den
  Vordergrund; Standard-Capture läuft ohne Fokuswechsel.
- Beendet werden **nur vom Tool selbst gestartete PID's** (nie `taskkill /IM`),
  damit manuelle Emulator-Sitzungen unversehrt bleiben.
- Läuft bereits eine RetroArch-/WinUAE-Instanz, wird das Backend übersprungen
  (Ausnahme: `--force`).

## Bug-Hunting-Workflow (empfohlen)

1. `--emu retroarch --adf test --video 1000 --audio` → MKV abspielen
   (Weiss-Flackern, Musik-Tempo, Sprite-Glitches).
2. `report.md` lesen: FLASH/ALT-Marker → zugehörige Shots + `_diff/*.png`.
3. `--repeat 2` → `determinism.md`: Nicht-Determinismus = Race-Bedingung.
4. `--emu winuae` gegen RetroArch: Flackern **nur** in einem Emulator ⇒
   emulator-spezifisch; in **beiden** ⇒ Spiel-Logik/Copper (`amiga/main.c`).
5. `--emu pc` als Referenz: Gameplay-Logik/Timing des PC-Builds vergleichen.
6. Funde in `captains_log.md` / `TODO.md` dokumentieren (Projektregel).

## Bekannte Einschränkungen (v1)

- WinUAE-Captures sind Wall-Time-basiert (nicht frame-exakt) und brauchen ein
  sichtbares Fenster (nicht verdeckt; notfalls `--bring-to-front`).
- Keine Input-Automatisierung: Menü-Szenen der Haupt-ADF brauchen manuelles
  Eingreifen; für Gameplay-Bugs immer `--adf test` verwenden.
- FS-UAE ist nicht installiert; für weitere Emulatoren genügt ein
  generisches Fenster-Capture per `-ProcName` in `win_capture.ps1`
  (erweiterungsfertig vorhanden).
- RA-Video: Container ist MKV (RA-Default); Frame-Extraktion daraus braucht
  ffmpeg (nicht installiert) — für Flicker-Analysen die PNG-Shots nutzen.