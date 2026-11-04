# Fehler-Tabelle (TestAPI / MCP)

| Symptom | Ursache | Aktion |
|---|---|---|
| `state.json` fehlt > 100 ms | Server tot / Dump-Blocker / falsches `--state-dir` | `strudelforce_testapi.exe`-Prozess checken, State-Dir abgleichen; letzten Dump lesen (evtl. `last_error` darin) |
| `simulation.last_error` != `""` | Server-interne Fehlermeldung | String **1:1 weitergeben** (an kiwi / Tretboot), nicht raten; z.B. `cmd:time_step:unknown` = falsche Argumente, `set_seed:run_active` = Seed nur außerhalb eines Runs |
| `schema_version` != `"1.0.0"` | Breaking Change / falsches Binary | **STOP** — Version prüfen, Binary neu bauen; nie weiter testen |
| `input_truncated: true` | Queue > 16 KB | Input-Batch aufteilen (weniger/ kürzere Events), Queue abwarten (Ack) |
| `core_sim_hash` stabil, obwohl Inputs fließen | Sim eingefroren / time_scale 0 | `simulation.paused` checken; `unfreeze_time()` oder `time_step(n)`; danach `hash_advanced` warten |
| SHA-256-Mismatch beim Hotfix-Entpacken | Transport-Beschädigung | `wc -c` der .py in VS Code und kiwi vergleichen; **neu anhängen, nie raten**; Injector zeigt exakten Pfad des Mismatches |

## Meta-Regeln
- Fehler kommen **nur** über `simulation.last_error` und Tool-`isError` —
  nie via Exception im Spiel (Akzeptanz #8).
- Bei `hash_match: false` in `play_replay` = **P0-Bug**:
  `verify_core_sim.py` grün? Wenn ja → TestAPI-Hook-Problem
  (Review-Pflicht: Fixed-Point-Überläufe, Off-by-One, Vorzeichen).
- Bei Determinismus-Bruch zwischen zwei identischen Runs: zuerst
  `last_error` beider Dumps vergleichen, dann `game_clock_ms` und
  `tick_count`.
