# Kiwi-Handoff-Phasen (A–D) im Detail

## Phase A — Slim-Snapshot (VS Code-Agent)
Baut mit `build_slim_snapshot.py` (Fehler-Liste = exakte Dateiliste):

| Gruppe | Inhalt |
|---|---|
| A — Kern-Sim & Logik (ALLES) | src/strudelforce.h, game_main.c, game_logic.c, engine_core.c, core_sim.h, core_sim_sf.c, sf_interfaces.h, sf_mixer.h, level_engine.c/.h, level_data.h, strudel_cleanroom.h, strudel_sketch.h, strudel_test_tracks.h, test_suite.c, biomes.c, localization.h, win_audio.h, cyber_paula.h |
| B — GUI-Referenz | src/gui_main.c (wichtig für GUI-Patch Phase 2) |
| C — Python-Oracles | verify_core_sim.py, verify_headless.py, verify_audio_matrix.py, verify_livecode.py |
| D — Doku | AGENTS.md, TODO.md, KIWI_INJECTOR_GUIDE.md, SLIM_BOOTSTRAP.md, KIWI_PERSISTENCE_GUIDE.md, KIWI_HANDOFF_WORKFLOW.md, HANDOFF_SMITH.md, kiwi_level_config_reference.h, ITEMS_LEVELUP.md, LOCAL_ONLY_TESTS.md, specs/AGENT_1_CORE_GAMEPLAY.md, **captains_log.md GEKAPPT (letzte 30 Einträge)** |
| E — Build/Transport | Makefile, build_msvc.bat, BUILD_GUIDE.md, MANIFEST.json, tools/kiwi/* (alle) |
| F — neu (A1) | src/testapi.h, src/testapi_filechan.c, src/main_testapi.c, tests/mcp_test_api.md, docs/kiwi_phase3/mcp_testapi_spec.md, docs/kiwi_prompt_chat2.txt |

**Explizit WEG:** Asset-Header (embedded_music.h u. a.), Audio-Pipeline
(tfmx_player.*, sid_player.*, soundengine_core.*, …), Rendering
(voxel_render.*, livecode_ui.h), main_pc.c, amiga/*, levels/*.json,
levelkit/, assets/*, user_music/*, MOD/*, tests/data/*, wiki/*,
docs/img/*, docs/kiwi_phase3/* (außer mcp_testapi_spec.md),
docs/TURRICAN2_*, docs/LORE*, docs/MUSIC_SYSTEM.md, docs/BIOMES.md,
docs/LEVEL_FORMAT_V2.md, tools/* außer tools/kiwi/*, PROJECT_BIBLE.md,
README.md, LICENSE, .vscode/*, .github/*, .gitignore, .gitattributes,
WORKFLOW_ESSAY.md.

### Check-Loop (Pflicht, A3)
1. `python STRUDELFORCE_SLIM_kiwi.py --list` → Dateianzahl stimmt?
2. Extraktion → **SHA-256 100 % grün?**
3. `wc -c STRUDELFORCE_SLIM_kiwi.py` → **< 850.000 Byte**
4. Tripwire > 600 KB → Warnung; > 850 KB → **Hard-Cut-Reihenfolge:**
   ① gui_main.c streichen ② level_data.h um 50 % kürzen
   ③ gekappte Doku streichen ④ strudel_*-Header streichen

## Phase B — Chat-2 eröffnen (Tretboot)
NEUEN Chat in kiwi secure starten. Nur EIN Anhang:
STRUDELFORCE_SLIM_kiwi.py. Werkzeug "Code ausführen" aktivieren.
Eröffnungs-Prompt = `docs/kiwi_prompt_chat2.txt` (kopierfertig):
1. Injector ausführen, SHA-256 100 % grün
2. AGENTS.md, KIWI_HANDOFF_WORKFLOW.md, mcp_testapi_spec.md lesen
3. TestAPI gemäß testapi.h implementieren (Dateikanal, atomar) in
   core_sim_sf.c + game_logic.c; testapi_filechan.c + main_testapi.c
   finalisieren; verify_core_sim.py um TestAPI-Checks erweitern
4. Verifikation OHNE C-Compiler: Python-Oracles + Linter
5. Hotfix-Paket via hotfix_packer.py → SF_TESTAPI_HOTFIX_001.py
   (< 100 KB) als Datei bereitstellen

## Phase C — kiwi secure (Erwartung)
- C-Seite: testapi.h finalisieren, testapi_filechan.c implementieren,
  core_sim_sf.c + game_logic.c **minimal** patchen (Hook-Points:
  State-Export, Input-Injektion, Seed, Time-Steuerung), main_testapi.c
  fertig, verify_core_sim.py erweitern
- **Review-Pflicht:** Fixed-Point-Überläufe, Off-by-One, Vorzeichenfehler,
  Header-Vertragsbrüche gegen strudelforce.h
- **Hotfix-Inhalt (erwartet):** src/testapi.h, src/testapi_filechan.c,
  src/core_sim_sf.c, src/game_logic.c, src/main_testapi.c,
  verify_core_sim.py, tests/mcp_test_api.md, HOTFIX.md

## Phase D — VS Code-Agent (nach Hotfix-Eingang)
1. `python SF_TESTAPI_HOTFIX_001.py` → SHA-256 grün, Dateien 1:1
2. MSVC-Build: build_msvc.bat um Ziel **"testapi"** erweitern:
   main_testapi.c + Core-Sim-Objekte, **OHNE** gui_main.c/Audio/
   Asset-Objekte → `strudelforce_testapi.exe`
3. Smoke-Test OHNE MCP:
   ```
   strudelforce_testapi.exe --seed 42 --frames 300 --state-dump out/state_0299.json
   ```
   → JSON valid? State ≠ leer? Doppel-Run mit gleichem Seed →
   **identische Dumps** (Determinismus)?
4. MCP-Test (Playtester-MCP, siehe Skill strudelforce-mcp-testapi):
   set_seed → wait_for_condition("player.alive") → state_dump →
   inject_input("jump", frames=10) → time_step(60) → Metriken
5. Ergebnis in `tests/LAST_KIWI_TEST_RUN.txt` + `captains_log.md`

## Risiken & Gegenmittel
| # | Risiko | Gegenmittel |
|---|---|---|
| 1 | Datei fehlt im Snapshot | MISSING_FILES.md → Mikro-Hotfix (1–3 Dateien, < 20 KB) |
| 2 | SHA-256-Mismatch | Injector verweigert mit exaktem Pfad; `wc -c` der .py in VS Code und kiwi vergleichen; neu anhängen, **nie raten** |
| 3 | MSVC-Build bricht nach Hotfix (kiwi hat keinen Compiler!) | HOTFIX.md enthält exakten Build-Befehl + Fallback: git diff der geänderten Dateien + Fehler-Output als Text zurück an kiwi |
| 4 | Latenz reicht nicht | 50 Hz-Dumps statt 10 Hz; frame-exakt via time_step(n); Eskalation: testapi_winsock.c via #ifdef (API bleibt identisch) |
| 5 | Sandbox-Wipe in kiwi | Mega-Atomic-Call-Regel aus AGENTS.md; jeder Zyklus startet mit Bootstrap aus dem Snapshot |
