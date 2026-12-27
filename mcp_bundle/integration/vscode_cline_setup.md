# VS Code + Cline: Playtester-MCP einrichten

Schritt-für-Schritt-Anleitung (Phase-1-Dateikanal).

## a) Voraussetzungen
- Python 3.10+ (nur stdlib — **kein pip**, keine Netzwerke)
- `mcp_server/playtester_mcp.py` (aus diesem Bundle)
- Gebautes `strudelforce_testapi.exe` (MSVC, Ziel "testapi")
- State-Verzeichnis, Default `out/`

## b) Headless-Server starten
```bat
rem MCP-Modus (läuft, bis der Agent end_run schickt):
strudelforce_testapi.exe --state-dir out

rem Smoke-Modus (deterministisch, 300 Ticks, finaler Dump):
strudelforce_testapi.exe --seed 42 --frames 300 --state-dump out\state_0299.json
```

## c) Playtester-MCP in VS Code oder Cline registrieren

Für den VS-Code-MCP-Client ist die Projektkonfiguration
`.vscode/mcp.json` bereits vorbereitet. Sie startet `playtester_mcp.py` mit
dem projektrelativen `out/`-Verzeichnis. Stelle sicher, dass `python` Python
3.10+ aufruft.

Für Cline:
Cline-Sidebar → **MCP Servers** → Server hinzufügen:
- **Command:** `python` (besser: absoluter Pfad zum Python-Interpreter)
- **Args:** `["<absoluter Pfad>/mcp_server/playtester_mcp.py"]`
- **Env:** `PLAYTESTER_STATE_DIR = "<absoluter Pfad>/mcp_bundle/mcp_server/out"`

[TODO: exakte UI-Schritte + Speicherort der Cline-MCP-Konfiguration
mit Tretboots Cline-Version abgleichen — keine Details erfinden]

## d) Projektregeln für Cline
Datei `.clinerules/strudelforce.md` im Repo anlegen — Inhalt =
`clinerules_strudelforce.md` aus diesem Ordner (byte-identisch
kopieren). Damit kennt jeder Cline-Run die Projekt-Grundlagen
(50 Hz, fix16, LCG heilig, Hotfix-Protokoll).

## e) Skills in Cline
Cline hat keinen bekannten nativen SKILL.md-Loader →
[TODO: Cline-Skill-Unterstützung prüfen].
**Fallback (funktioniert heute):** die `skills/`-Ordner liegen im Repo,
und `.clinerules/strudelforce.md` enthält die Zeile
„Lade `skills/<name>/SKILL.md`, wenn die Triggerbedingungen zutreffen“ —
jeder Agent kann sie on-demand lesen, ohne den Kontext zu belasten.

## f) Erste Test-Session (copy-paste-fertig)
```
Teste STRUDELFORCE über Playtester-MCP (Skill: strudelforce-mcp-testapi):
1. start_run(42)
2. inject_input("right", frames=30)
3. time_step(60)
4. Lies player.velocity_x aus dem State — muss != 0 sein
   (16.16-Hex dekodieren: int(h,16), ≥ 0x80000000 ⇒ − 2³², / 65536)
5. time_step(50)
6. end_run → core_sim_hash notieren (Hash A)
7. Wiederhole 1.–6. mit Seed 42 → core_sim_hash (Hash B)
8. Vergleiche A und B — sie müssen IDENTISCH sein.
Ergebnis nach tests/LAST_KIWI_TEST_RUN.txt schreiben.
```

## g) Troubleshooting
| Symptom | Ursache | Aktion |
|---|---|---|
| state.json fehlt > 100 ms | Server tot / Dump-Blocker / falsches --state-dir | Prozess checken, Dir abgleichen |
| `last_error` != "" | Server-Fehlermeldung | String 1:1 weitergeben, **nicht raten** |
| `schema_version` != "1.0.0" | Version-Mismatch | STOP, Binary neu bauen |
| `input_truncated: true` | Queue > 16 KB | Input-Batch aufteilen |
| core_sim_hash stabil bei Inputs | Sim eingefroren | `paused` checken, `unfreeze_time()` / `time_step(n)` |
| SHA-256-Mismatch beim Hotfix | Transport | `wc -c` der .py in VS Code vs kiwi vergleichen, neu anhängen, nie raten |
