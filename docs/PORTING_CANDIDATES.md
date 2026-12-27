# PORTING_CANDIDATES — Was wir aus SGC-Command, Solo Wing 1990 & rustel übernehmen

> Stand: 2026-12-27 · Quellen geprüft am Original (Pfade unten) ·
> Ziel: STRUDELFORCE (Amiga-First, 50 Hz, fix16, deterministisch, MIT)

## 0. Lizenz-Matrix (VERBINDLICH vor jedem Port!)

| Quelle | Lizenz | Darf nach STRUDELFORCE (MIT)? |
|---|---|---|
| `G:\AgentHome\solo_wing_1990` (JS-Code, Specs) | **MIT** | ✅ Ja, mit Attribution (Copyright-Vermerk in portierten Dateien) |
| `G:\AgentHome\SGC-Command` (sound.js, drum808.js) | **AGPL-3.0** | ⚠️ NUR Konzepte/Musiktheorie-Fakten; Code = Clean-Room-Neuimplementierung aus eigenen Specs (wie schon `strudel_cleanroom.h`) |
| `Referenz\sgc-iso-ascii-strudel\` (Workspace-Referenz-Bundle) | obelisk.js **MIT**, asciiid **MIT**, @strudel/web **AGPL** | ✅ obelisk/asciiid portierbar (Attribution); ❌ strudel-web nur Referenz |
| `github.com/tzfm/rustel` | **AGPL-3.0** | ⚠️ Nur Doku/Methodik (compatibility docs, Goldens-Corpus-Ansatz) |
| WC1-OST-MODs in `solo_wing_1990\audio\mod\` (Mark Knight/Origin-Rips) | **Urheberrechtlich fremd** | ❌ Nie mitliefern/vertreiben; nur privat als Testmaterial (wie MOD/-Strategie hier) |

---

## 1. Solo Wing 1990 (`G:\AgentHome\solo_wing_1990`) — MIT, die beste Beute

### 1.1 WC1-PCI: zweischichtige Gegner-KI  ⭐ HÖCHSTER WERT
**Quelle:** `WC1_PCI_ANALYSE.md` (Reverse-Analyse von WC1s `wingleader.c`,
Chris Roberts 1989/90) + `SPEC-FLUGMODELL.md` (Forschung: wc1-re/wc2-re/OpenReliant).
**Konzept:** State-Matrix pro Schiff, ZWEI Ebenen:
- **Mission** (was): `patrol, escort, strike, defend, wingman, rendezvous,
  rout, come_home, goto_warp, warp_arrive`
- **Taktik** (wie, wechselt nach Distanz/Drohung): `cruise, look_out,
  head_home, approach_target, engage, destroy, sit_still, warp_in,
  warp_out, self_defense`

**Port-Plan → STRUDELFORCE:** `game_logic.c`-Gegner haben heute flache
Pattern (Walker/Shooter/Tank/WUG-Zustandsautomat). Die zwei-Ebenen-Struktur
passt als Verallgemeinerung: `Enemy.mission` + `Enemy.tactic` (je 1 Byte,
deterministische Übergänge aus Distanz/HP/Welle — alles fix16, kein float,
LCG für Zufall). Der WUG-Automat (`WUG_ST_*`) wird zum Sonderfall einer
Taktik (`self_defense`/`engage`).
**Aufwand:** M · **Wirkung:** GROSSE Gameplay-Tiefe (Turrican-Gegner mit
WC1-Gehirn) · **Risiko:** niedrig (Additiv; Oracle muss Spiegelung lernen)

### 1.2 MOD-Player-Features  ⭐ HOHER WERT für Audio-Parität
**Quelle:** `js/mod_player.js` (MIT) — "ProTracker 2.x, 4-Kanal, M.K./Paula
Chip": Pitch-Bends, **Portamento, Vibrato, Sample-Loops, Pattern-Breaks**
und **Amiga-LED-Low-Pass-Filter-Emulation**. Track-Library: 17 WC1-OST-Mods
(Rec Room, Briefing, Combat, Landing, Debrief, Funeral …).
**Port-Plan:**
- Unser MOD-Player + TODO §9 ("15-Sample-Support, Biquad/SVF-Filter") —
  die Solo-Wing-Features sind eine fertige Feature-Liste zum Abgleichen:
  Portamento/Vibrato/Breaks in C89 nachziehen.
- Die **Amiga-Low-Pass-Emulation** = exakt das, was TODO §1 als
  "7-kHz-Filter (CIA-A $BFE001 Bit 1)" lists — JS-Referenz zeigt die
  erwartete Kurve; auf Hardware = echter CIA-Filter-Schalter.
- Die WC1-Mods selbst: NICHT ins Release (Lizenz, s.o.) — aber als
  Privat-Testmaterial für den MOD-Player nutzbar (wie `MOD/` hier).
**Aufwand:** M · **Wirkung:** MOD-Parität Amiga↔PC, Great-Bath-Tribute-Filter

### 1.3 Vektor-Flugmodell (`SPEC-FLUGMODELL.md`, MIT) — NIEDRIGE PRIORITÄT
WC1-getreues Modell: `pos/vel`-Vektoren, `orient(yaw,pitch)`, Antrieb
entlang Orientierung, Trägheit, Auto-Bank aus Yaw-Rate, Waypoint-Autopilot
mit Flyby (Phase P1 ✅ umgesetzt in Solo Wing, P2 = Vektor-Physik specs).
**Für STRUDELFORCE (2D-Run-and-Gun/Turrican) passt das nicht 1:1** — ABER:
die Spec ist Blaupause für fix16-Rotations-/Trägheits-Physik (Sin/Cos-
Tabellen wie in `core_sim_sf.c`). Falls später ein Flug-/Schwebesegment
(Morph-Ball-Upgrade? Boss-Shooter-Phase?) dazukommt: Spec als Referenz.
**Nicht jetzt porten.**

---

## 2. SGC-Command (`G:\AgentHome\SGC-Command`) — AGPL: Konzepte ja, Code nein

### 2.1 Tension-Adaptive Musik  ⭐ HÖCHSTER KONZEPT-WERT
**Quelle:** `game/sound.js` — "Dynamische Missions-Adaption (Tension-System)
+ Generative Pattern-Mutation".
**Konzept (Clean-Room, da AGPL):** Musik-Intensität folgt Spielzustand —
weniger Layer bei Ruhe, mehr bei Kampf. **Passt perfekt zu Gesetz 3
(Cyber-Paula Hyper-Reaktivität):** wir haben schon Waffen-/Schild-/HP-
Kopplung; das Tension-Konzept verallgemeinert das: `tension = f(HP%,
Gegnerzahl, Welle, Beam)` → Tempo/Voice-Count/Filter-Modulation in
`soundengine_core.c` (PC) bzw. Musik-Parametern (Amiga).
Deterministisch: tension aus State-Dimensionen (fix16), Mutation via
Projekt-LCG. **Aufwand:** M · **Wirkung:** HIGH (Game-Musik, die mitfühlt)

### 2.2 Skala/Akkord/Degree-Parsing  ⭐ HOHER WERT für Live-Coding
**Quelle:** `sound.js` `_NOTE_SEMI`/`_SCALE_INTERVALS`/`_CHORD_MAP` +
Degree-Notation (Zahl im Kontext `e:minor` → Skala-Stufe → MIDI).
Das ist **öffentliche Musiktheorie** (keine AGPL-kreative Leistung) —
Tabellen/Fakten frei übernehmbar, Implementierung in unserem
`strudel_cleanroom.h`-Stil (C89, Integer-Noten).
**Port-Plan:** Degree-Parser + Skala/Akkord-Tabellen in den Strudel-Cleanroom-
Parser → ESC-Live-Coding kann `n("0 2 4", "e:minor")` statt nur MIDI.
**Aufwand:** S-M · **Wirkung:** M (Live-Coding-QoL)

### 2.3 Pattern-Mutation (🧬)  — MITTELWER
**Konzept:** Rhythmus-/Pitch-Vektoren mutieren unter Struktur-Erhalt.
Clean-Room: deterministische Mutation über LCG (z.B. nur Velocity/Versatz/
Variation auf dasselbe Muster). Kern-seitig → PC & Amiga automatisch gleich.
**Aufwand:** M · **Wirkung:** M (Live-Coding-Feature, Demoszene)

### 2.4 TR-808-Stimmen-Simulation (`drum808.js`) — NIEDRIG-MITTEL
**Fakten (frei übernehmbar):** Pitch-Drop-Kick (Sinus + kurze Tonhöhen-
hüllkurve + Klick), Snare = 2 Sinus (~180/330 Hz) + HP-Rauschen,
**Hats = 6 Nicht-Harmonische-Rechtecke [205.3, 304.4, 369.6, 522.7, 540,
800] Hz** + Bandpass, Clap = mehrfaches BP-Rauschen + Hall.
**Port-Plan:** Drum-Voice-Definitionen für `tfmx_macro_synth`/`cyber_paula`
(PC); Amiga: unsere PER-Tabellen-Technik in `amiga/sfx.c` kann
Nicht-Harmonisches über Multiple-Periods simulieren.
**Aufwand:** M · **Wirkung:** M (bessere Drum-Sounds überall)

### 2.5 Referenz-Bundle (`Referenz\sgc-iso-ascii-strudel\`)
- **obelisk.js (MIT):** 2:1-Iso-Voxel-Engine — Referenz für unseren
  2.5D-Voxel-Planer (`engine_core.c`, Gesetz 2); Projektions-Math MIT-
  portierbar (mit Attribution).
- **asciiid (MIT):** CP437-ASCII-Rendering — Referenz für das Terminal-
  Frontend (`game_main.c`), portierbar.

---

## 3. rustel (`github.com/tzfm/rustel`) — AGPL: nur Doku & Methodik

**Was es ist:** Native Rust-Live-Coding-Engine für Strudel (.strudel),
Tidal (.tidal), Mondo, mini-notation (.mini), experimentelles
SuperCollider (.scd). "One small binary. No browser. No server." —
Studio (Terminal-Editor mit Live-Update; "A bad update leaves the last
good score playing"), Auto-Evaluate nach Tipp-Pause, LSP + VS-Code-
Extension, Session-Tapes, MIDI/OSC/Ableton-Link, VST3, Hydra-Visuals,
Offline-Render (WAV/MP3, repeatable). **AGPL-3.0, Rust 1.100+.**
**Für uns relevant (ohne Code-Übernahme):**
1. **`docs/compatibility.md`** — welcher Strudel-Subset supported ist =
   Auswahlhilfe für unseren Cleanroom-Parser-Umfang (was ist auf dem
   Amiga in 50 Hz realistisch?).
2. **Goldens-Corpus-Methodik:** "The corpus evaluates and renders every
   score, then compares timing and audio with committed reference
   results" + Scalar-Reference-Kernels — EXACT unser Oracle-Muster
   (`verify_core_sim.py`, `sid_hashtest`); Ausbauplan für ein
   **Strudel-Render-Goldens-Test** (C-Renderer vs. committed Referenz-
   Hashes).
3. **"Bad update leaves last good score playing"** — unser Zyklusrand-
   Swap (pending→active) hat das schon; Bestätigung.
**Nicht portieren:** der Rust-Code selbst (AGPL + 68000-Ziel).

---

## 4. Empfohlene Reihenfolge (nach Wirkung/Aufwand)

| # | Item | Quelle | Aufwand | Wirkung |
|---|---|---|---|---|
| 1 | WC1-PCI-Zweischichten-Gegner-KI (mission→tactic) | Solo Wing (MIT) | M | ★★★ |
| 2 | Tension-adaptive Musik (Clean-Room) | SGC (AGPL→Konzept) | M | ★★★ |
| 3 | MOD-Features: Portamento/Vibrato/Breaks + LED-LP-Filter | Solo Wing (MIT) | M | ★★ |
| 4 | Degree/Skala/Akkord-Parser in Strudel-Cleanroom | SGC (Theorie=Fakt) | S-M | ★★ |
| 5 | Strudel-Goldens-Corpus-Test (Oracle-Muster) | rustel (Methodik) | M | ★★ |
| 6 | TR-808-Drum-Voices (Frequenz-Fakten) | SGC (Fakten) | M | ★ |
| 7 | Pattern-Mutation (LCG-deterministisch) | SGC (Konzept) | M | ★ |
| 8 | obelisk/asciiid-Referenzen für Voxel+Terminal | MIT-Bundle | S | ★ |

**Erster konkreter Schritt (Empfehlung):** Item 1 — die PCI-KI ist reine
Spiel-Logik (kein Audio-Risiko, SFX-Ohrentests laufen ja noch), MIT-
lizenzziert, und hebt die Gegner-Tiefe von "Welle wird bunter" auf
"Gegner verhalten sich" — parallel zu den Ohrentests der SFX-Engine
(AMIGA_AUDIO_FINDINGS §5).