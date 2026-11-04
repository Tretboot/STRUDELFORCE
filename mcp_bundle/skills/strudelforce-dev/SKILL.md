---
name: strudelforce-dev
description: Projekt-Wissen für STRUDELFORCE (50Hz Fixed-Point Retro-Action, Amiga 500 & PC). Struktur, Verify-Suite, Audio-Stack (TFMX/MOD/Strudel), Determinismus- und Code-Regeln. Aktivieren bei jeder Aufgabe im STRUDELFORCE-Repo oder beim lokalen Spiel-Stand.
---
# STRUDELFORCE-Dev

## Projekt in einem Satz
50Hz Fixed-Point Retro-Action (Turrican-Hommage) mit 2.5D-Voxel-Grafik und hybrider
Sound-Engine (TFMX, MOD, Strudel) für Commodore Amiga 500 (bare metal) & PC.

## Kern-Fakten
- **Dual-Target:** Amiga 500 bare metal (`m68k-amiga-elf-gcc`) & PC
- **Amiga-Restriktionen:** 512 KB Chip-RAM, OCS/AGA Bitplanes, Copper-Listen
- **Audio:** TFMX Professional (Hülsbeck-Engine), ProTracker MOD, TidalCycles/Strudel
  Live-Coding; Amiga-Seite über ThePlayer 6.1a (DMA Audio)
- **Simulation:** Fixed-Point (fix16), 50Hz-Fixed-Tick, LCG-Determinismus

## Projektstruktur (STRUDELFORCE_Master)
```
amiga/          # Bare-Metal-Target (m68k-amiga-elf-gcc)
  main.c        # OCS 5-Bitplane Renderer, Copper-Sky, ThePlayer 6.1a DMA Audio
  sys.c         # Hardware Takeover/Restore (LoadView, DMACON, Interrupts, Boot-Banner)
  rt.c          # Freestanding 64-Bit Arithmetik (__muldi3 für fix16_mul)
assets/  docs/  levelkit/  tools/  wiki/  user_music/  tests/data/
releases/       # RELEASE_NOTES_vX.Y.Z.md, SHA256SUMS.txt
```
> **Achtung:** Der **lokale Stand ist neuer** als GitHub (v0.3.1). Die
> Referenz-Python-Datei des lokalen Stands liegt in `references/` dieses Skills —
> bei Widersprüchen gewinnt der lokale Stand.
> `[TODO: referenzdatei.py aufnehmen, sobald Tretboot sie sendet]`

## Anstehende Integration: TestAPI (MCP-Playtester, Phase 1)
- **Modul:** Headless-Test-API, mit der ein LLM-Agent (Playtester-MCP in
  VS Code/Cline) die Core-Sim ohne GUI/Audio testen kann.
- **Dateien:** `src/testapi.h` (API-Vertrag, transport-agnostisch),
  `src/testapi_filechan.c` (Dateikanal: state.json 50 Hz atomar,
  input_queue.json mit monotone IDs + Ack via last_input_id, SHA256 für
  core_sim_hash), `src/main_testapi.c` (CLI: `--seed --frames
  --state-dump --level --state-dir`).
- **Integrations-Punkte (3 Hooks in core_sim_sf.c / game_logic.c):**
  `testapi_hook_apply_input(action, frames)` (Input-Flags, IM selben
  Tick ⇒ velocity ≤ 2 Ticks sichtbar), `testapi_hook_fill_snapshot(ctx,
  out)` (einziger Datenpfad Sim → JSON, Entities id-sorted, rng_state
  auf echten RNG zeigen), `testapi_hook_load_level(level_id)`
  (level_data.h = einzige Quelle der Wahrheit).
- **Build:** MSVC-Ziel "testapi" in build_msvc.bat (main_testapi.c +
  Core-Sim-Objekte, OHNE gui_main.c/Audio/Asset-Objekte).
- **Verifikation:** `verify_core_sim.py` grün + neue TestAPI-Checks
  (MCP-End-to-End via `mcp_server/test_client.py` mit Fake-Game — läuft
  ohne C-Compiler).
- **Betrieb:** der operative Skill ist `strudelforce-mcp-testapi`
  (15 MCP-Tools, Acceptance 8/8, Fehler-Tabelle).

## Verify-Suite (vor jedem Commit & Release)
```
python verify_core_sim.py     # Bit-identischer LCG-Determinismus (Endlos & Kampagne)
python verify_audio_matrix.py # Reaktive Audio-Filter & SFX
python verify_headless.py     # Strudel-AST & Macro-Engine
python verify_livecode.py     # Live-Coding & Truhen-Tribute
```
Goldene Regel: Die deterministische Simulation ist heilig. Jede Änderung, die den
LCG-Stream oder das Fixed-Point-Rounding beeinflusst, muss mit `verify_core_sim.py`
grün belegt werden — sonst ist es ein P0-Bug.

## Code-Standards
- Python- & C-Code nach dem **codementor**-Skill (Holodeck-Protokoll): English code,
  Docstrings mit Args/Returns, max. 1–2 Easter Eggs pro Datei, trockener Ton.
- Neues Python-Tooling nach `tools/`-Konvention ablegen.
- Keine Floats in der Spiel-Simulation — fix16.

## Bewusst offene Lücken (von Tretboot ergänzen)
- `[TODO: exakte Build-Aufrufe PC & Amiga (Compiler-Flags, Linker)]`
- `[TODO: Konvention für Testdaten unter tests/data/]`
- `[TODO: Ort der Versionsnummer]`
