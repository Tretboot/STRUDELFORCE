# Tool-Referenz: Playtester-MCP (15 Tools)

Alle Tools liefern JSON. Tool-Fehler kommen als `isError: true` mit einem
`{"error": "..."}`-Text — nie als Exception.

## get_game_state
- **Args:** —
- **Wirkung:** `state.json` lesen, Schema validieren (`"1.0.0"`), liefern.
- **Fehler:** Datei fehlt / ungültiges JSON / Schema-Mismatch.

```
get_game_state()
→ { "schema_version": "1.0.0", "player": {...}, "simulation": {...}, ... }
```

## state_dump
- **Args:** —
- **Wirkung:** Kommando `dump_state` senden, auf Ack warten, frischen
  State liefern (nutzen, wenn der 50-Hz-Dump zu alt sein könnte).

## inject_input
- **Args:** `action` (left, right, up, down, jump, fire, pause, unpause),
  `frames` (optional, Default 1 = Edge-Event; N = N Ticks gedrückt)
- **Wirkung:** Input-Event mit nächster monotoner ID in die Queue.
- **Vertrag:** `right` ist in `player.velocity_x` **≤ 2 Ticks** sichtbar.

```
inject_input("right", frames=30)  → { "id": 2, "action": "right", "frames": 30 }
inject_input("jump")              → { "id": 3, "action": "jump", "frames": 1 }
```

## release_input
- **Args:** `action`
- **Wirkung:** `release_<action>`-Event.

```
release_input("right")  → { "id": 4, "action": "release_right" }
```

## set_seed
- **Args:** `seed` (int)
- **Wirkung:** RNG-Seed setzen. **Nur ohne aktiven Run** (sonst
  `last_error: "set_seed:run_active"`). Für Runs: `start_run(seed)`.

## set_level
- **Args:** `level_id` (int)
- **Wirkung:** Level laden. `level_data.h` ist die einzige Quelle der
  Wahrheit (keine levels/*.json).

## time_step
- **Args:** `n` (int, > 0)
- **Wirkung:** Exakt n Sim-Ticks (funktioniert auch eingefroren — das ist
  das frame-exakte Warte-Primitive), dann Folge-Dump.
- **Warten-Logik:** `time_step(60)` + Check im Folge-Dump = Latenz-immun.

```
time_step(60)  →  State mit tick_count = vorher + 60
```

## freeze_time / unfreeze_time / set_time_scale
- **Args:** — / — / `scale` (0..4)
- **Wirkung:** Sim einfrieren (Kommandos + time_step funktionieren weiter)
  / freilaufen mit letzter non-zero-Scale / Scale setzen (0 = freeze).

## wait_for_condition
- **Args:** `condition` (string), `timeout` (seconds, Default 10)
- **Wirkung:** 10 ms-Poller auf state.json; löst auf oder Timeout-Fehler.
- **Benannte Bedingungen:**
  - `player.alive` — `player.state != "dead"` UND player_died nicht triggered
  - `player.died`
  - `level_complete`
  - `hash_advanced` — core_sim_hash hat sich seit letztem Check geändert
  - `tick_reached:<N>` — `tick_count >= N`
- **Generische Bedingungen:** `pfad.zu.feld == wert` (auch `!=`, `>=`,
  `<=`, `>`, `<`); Dot-Pfade, List-Index per Zahl; Hex-Velocity gegen
  Zahl = Dezodierung (16.16 → float).

```
wait_for_condition("player.alive")
wait_for_condition("tick_reached:300", timeout=5)
wait_for_condition("player.velocity_x != 0")     # Hex wird dekodiert
wait_for_condition("level_progress.enemies_killed >= 3")
```

## start_run
- **Args:** `seed` (int)
- **Wirkung:** Run initialisieren: Seed, Ticks=0, Events reset,
  **Run startet EINGEFROREN** (Determinismus-Vertrag: nur time_step /
  unfreeze_time lassen ihn laufen). Input-IDs bleiben global monoton
  (kein Reset — so werden verwaiste Queue-Einträge nie re-applyt).

```
start_run(42)  →  State mit paused=true, tick_count=0, seed=42
```

## end_run
- **Args:** —
- **Wirkung:** Finaler Dump, Run beendet.

## record_replay
- **Args:** `run_id` (int)
- **Wirkung:** Call-Tape des aktuellen Runs nach
  `replay_<run_id>.json` speichern: `{"schema_version","run_id","seed",
  "level_id","frames","final_hash","inputs":[...],"tape":[...]}`.

```
record_replay(1)  →  { "replay_file": "out/replay_1.json", "inputs": 1, "tape_calls": 7 }
```

## play_replay
- **Args:** `run_id` (int)
- **Wirkung:** Tape abspielen (start_run(seed) + identische Calls),
  finalen `core_sim_hash` mit gespeichertem `final_hash` vergleichen.

```
play_replay(1)  →  { "replayed": true, "hash_match": true, "final_hash": "..." }
```
`hash_match: false` = Determinismus-Bruch → P0-Bug, `verify_core_sim.py`
laufen lassen.
