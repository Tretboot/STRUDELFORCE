# STRUDELFORCE — MCP-Integration Bundle (Phase 1)

Komplett-Bundle: MCP-Server + Test-Client, C-TestAPI, Skills,
VS Code/Cline-Integration, Insights. Alles aus einer Hand.

## Struktur
```
mcp_bundle/
├── README.md                  ← du bist hier
├── mcp_server/
│   ├── playtester_mcp.py      MCP-Server (stdlib-only, 15 Tools, JSON-RPC 2.0/stdio)
│   ├── test_client.py         End-to-End-Test mit Fake-Game (ohne C-Compiler)
│   ├── requirements.txt       (leer — stdlib only)
│   └── README.md              Server-Doku + Tool-Tabelle
├── c_side/                    ← ins STRUDELFORCE-Repo kopieren (Pfade 1:1)
│   ├── src/testapi.h          API-Vertrag (transport-agnostisch, 50 Hz)
│   ├── src/testapi_filechan.c Dateikanal + SHA256 + JSON-Serialisierung
│   ├── src/main_testapi.c     Headless-CLI (--seed --frames --state-dump --level)
│   ├── tests/mcp_test_api.md  Anker-Doku für den LLM-Agenten
│   ├── docs/kiwi_phase3/mcp_testapi_spec.md  gekapfte MCP-Doku (≤ 8 KB)
│   ├── docs/kiwi_prompt_chat2.txt             Phase-B-Öffnung (kopierfertig)
│   └── build_slim_snapshot.py A2/A3-Pipeline (Manifest + Injector + Prüfschleife)
├── skills/                    ← nach skill-forge-Standard
│   ├── strudelforce-dev/      Projekt-Wissen (dein Original + TestAPI-Integration)
│   ├── strudelforce-mcp-testapi/  operativer Testskill + 4 references
│   └── kiwi-hotfix-loop/      Handoff-Workflow (Phasen A–D) + reference
├── integration/
│   ├── vscode_cline_setup.md  Schritt-für-Schritt: Cline + MCP + .clinerules
│   └── clinerules_strudelforce.md  → .clinerules/strudelforce.md (1:1 kopieren)
└── docs/
    └── INSIGHTS.md            konsolidierte Erkenntnisse + Entscheidungen + TODOs
```

## Schnellstart
```bash
# 1) MCP-Schicht testen (ohne C-Compiler):
python mcp_server/test_client.py          # → ALL TESTS PASSED

# 2) C-Dateien ins Repo kopieren:
cp -r c_side/src/*  <repo>/src/
cp -r c_side/tests/* <repo>/tests/
cp -r c_side/docs/*  <repo>/docs/
cp c_side/build_slim_snapshot.py <repo>/

# 3) Slim-Snapshot bauen (Phase A3, Prüfschleife läuft automatisch):
python build_slim_snapshot.py --root <repo>

# 4) Cline-Setup:
#    → integration/vscode_cline_setup.md folgen
#    → clinerules_strudelforce.md nach <repo>/.clinerules/strudelforce.md kopieren
```

## Wichtigste Korrekturen gegenüber der Original-Spezifikation
1. **50 Hz** statt 60 Hz (Projekt-Fakt, strudelforce-dev-Skill)
2. **Runs starten eingefroren** — nur time_step/unfreeze_time lassen sie
   laufen (Determinismus, Latenz-immun)
3. **ACK-Vertrag**: State-Dump auch bei eingefrorener Sim, wenn sich
   last_input_id ändert (sonst wartet der MCP-Poller ewig auf start_run)
4. **time_step(n) umgeht die Pause** (frame-exaktes Warte-Primitive)
5. **Input-IDs global monoton** (kein Reset pro Run)

Details + Begründung: `docs/INSIGHTS.md`.
