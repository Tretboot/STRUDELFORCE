# STRUDELFORCE — Cline Projektregeln

## Projekt in einem Satz
50Hz Fixed-Point Retro-Action (Turrican-Hommage), Dual-Target
Amiga 500 bare metal + PC.

## Harte Regeln
- **50 Hz** Fixed-Tick (20 ms), fix16 Fixed-Point — **keine Floats** in
  der Simulation.
- **LCG-Determinismus ist heilig:** Jede Änderung, die den LCG-Stream
  oder das Fixed-Point-Rounding beeinflusst, muss
  `verify_core_sim.py` grün belegen — sonst P0-Bug.
- Vor jedem Commit:
  `python verify_core_sim.py` (bit-identischer Determinismus).

## TestAPI (MCP-Playtester, Phase 1)
- Dateien: `src/testapi.h` (Vertrag), `src/testapi_filechan.c`
  (Dateikanal + SHA256 + JSON), `src/main_testapi.c` (headless CLI).
- **Drei Hook-Nähte** in core_sim_sf.c / game_logic.c:
  - `testapi_hook_apply_input(action, frames)` — Input-Flags setzen
    (gleiche Pfade wie Tastatur, IM selben Tick ⇒ velocity ≤ 2 Ticks)
  - `testapi_hook_fill_snapshot(ctx, out)` — EINZIGER Datenpfad
    Sim → JSON; Entities id-sorted; rng_state auf echten RNG zeigen
  - `testapi_hook_load_level(level_id)` — level_data.h laden
    (einzige Quelle der Wahrheit)
- `testapi_tick()` wird einmal pro Sim-Tick aus main_testapi.c gerufen.
- Build-Ziel "testapi": main_testapi.c + Core-Sim-Objekte, OHNE
  gui_main.c / Audio / Asset-Objekte.

## Hotfix-Protokoll (kiwi-Handoff)
- Nur **Vollversionen** geänderter/neuer Dateien, nie Partial-Patches.
- Jedes Paket hat eine **HOTFIX.md** (Changelog, Patch-Ordnung,
  exakter Build-Befehl, Erster-Testlauf-Checkliste).
- Fehlende Datei im Snapshot → kiwi liefert **MISSING_FILES.md**
  → Mikro-Hotfix (1–3 Dateien, < 20 KB).
- SHA-256-Mismatch → `wc -c` vergleichen, neu anhängen, **nie raten**.

## Sprache
- Kommunikation mit Tretboot: **Deutsch**.
- Code, Kommentare in Code, Docstrings: **Englisch**.

## Skills
Lade `skills/<name>/SKILL.md`, wenn die Triggerbedingungen zutreffen
(Struktur: SKILL.md + scripts/ + references/ + assets/):
- `strudelforce-dev` — Projekt-Wissen (jede Aufgabe im Repo)
- `strudelforce-mcp-testapi` — Spieltests über Playtester-MCP
- `kiwi-hotfix-loop` — Handoff an kiwi secure (Snapshot/Hotfix)
