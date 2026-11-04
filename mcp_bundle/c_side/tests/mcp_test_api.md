# STRUDELFORCE — TestAPI (MCP) Anker-Doku

> **Für den LLM-Playtester.**  Diese Datei ist dein einziger Anker für die
> TestAPI.  Der Spielserver läuft headless (`strudelforce_testapi.exe`) und
> kommuniziert über den **Dateikanal** (Phase 1):  eine State-Datei, die du
> liest, und eine Input-Datei, die du schreibst.  Kein Socket, kein GUI.

## 1. Die zwei Dateien (Dateikanal)

| Datei | Richtung | Rate | Atomar? |
|---|---|---|---|
| `state.json` | Spiel → du (lesen) | 50 Hz (je Tick) | ja (tmp + MoveFileExW) |
| `input_queue.json` | du → Spiel (schreiben) | on-demand | ja (tmp + rename) |

Beide liegen im `--state-dir` des Servers (Standard: `out/`).

### state.json (lesen)
Schlüsselfelder:
- `schema_version` — muss `"1.0.0"` sein, sonst: STOP, Bug melden.
- `simulation.tick_count` — Fortschritt; wächst um 1 pro Tick.
- `simulation.last_input_id` — **ACK**:  höchste von dir verarbeitete Input-ID.
- `simulation.core_sim_hash` — SHA256-Fingerabdruck, alle 30 Ticks neu.
- `simulation.last_error` — `""` bei OK; sonst Fehlerstring des Servers.
- `player.velocity_x` / `velocity_y` — **16.16 Fixed-Point als Hex-String**
  (z.B. `"0x00010000"`).  Dekodieren:  `int(h,16)`;  `if v >= 0x80000000: v -= 0x100000000`;  `float = v/65536`.
- `player.state`, `player.state_flags`, `player.health` — Player-Status.
- `entities[]` — id/type/position/health/state;  ids sind stabil pro Run.
- `events[]` — `player_died`, `level_complete`;  `triggered` flippt einmalig.
- `level_progress` — KPIs (enemies_killed, items_collected, sections).

### input_queue.json (schreiben)
```json
{
  "queue_version": 1,
  "inputs": [
    { "id": 1, "action": "right", "frames": 30 },
    { "id": 2, "action": "jump" },
    { "id": 3, "action": "cmd", "cmd": "time_step", "arg": 60 }
  ]
}
```
Regeln:
1. `id` ist monoton steigend, startet bei 1 (nach `start_run` bei 0).
   **Niemals wiederverwenden** — das Spiel skippt `id <= last_input_id`.
2. Schreiben = atomar:  `input_queue.json.tmp` schreiben, dann rename.
3. Ohne `frames` = 1-Tick-Edge.  Mit `frames` = n Ticks gedrückt.
4. **Nicht löschen, nicht truncate** — das Spiel liest idempotent.
5. Ein `cmd`-Event = Kommando (s. u.);  sonst = Input-Aktion.
6. **ACK-Vertrag:**  Das Spiel schreibt bei jeder Änderung von
   `last_input_id` sofort einen State-Dump — auch eingefroren.
   D.h. nach `start_run` ist die Ack garantiert im Folge-Dump,
   ohne dass du `unfreeze_time` rufen musst.

## 2. Kommandos (via `cmd`-Events)

| cmd | arg | Wirkung |
|---|---|---|
| `set_seed` | Seed (uint) | RNG säen — nur ohne aktiven Run |
| `set_level` | Level-ID | Level laden (level_data.h) |
| `time_step` | n Ticks | **deterministisch** exakt n Ticks + Folge-Dump (funktioniert auch eingefroren) |
| `freeze_time` | — | Sim pausieren (time_scale 0) |
| `unfreeze_time` | — | weiter mit letzter time_scale |
| `set_time_scale` | 1..4 | Geschwindigkeit (0 = freeze) |
| `dump_state` | — | sofortigen State-Dump erzwingen |
| `start_run` | Seed | Run:  Ticks=0, Events reset, **Run startet EINGEFROREN** (nur time_step/unfreeze lassen ihn laufen) |
| `end_run` | — | finaler Dump, Run beendet |

Inputs:  `left` `right` `up` `down` `jump` `fire` `pause` `unpause`
+ `release_*` für jede Richtung/Aktion.

## 3. Wait-Logik (wichtig!)

**`wait_for_condition` lebt IM MCP-Server, nicht im Spiel.**  Der Poller:

```
while elapsed < timeout:
    state = read_json("state.json")          # atomares Lesen
    if condition(state): return state
    sleep(0.010)                             # 10 ms
return TIMEOUT_ERROR
```

**Frame-exakte Bedingungen (Latenz-immun):**  Nutze `time_step(n)` statt
echtem Warten:
1. Schreibe `{"id": N, "action":"cmd","cmd":"time_step","arg":60}`.
2. Warte auf `last_input_id >= N` **UND** `tick_count >= erwartet`.
3. Checke die Bedingung im Folge-Dump.  → deterministisch, keine Latenz.

Typische Bedingungen:
- `"player.alive"` → `player.state != "dead"` und `events.player_died.triggered == false`
- `"velocity_x_changed"` → `int(velocity_x,16)` != Startwert (Akzeptanz #3:  ≤ 2 Ticks nach "right")
- `"hash_advanced"` → `core_sim_hash` != vorheriger Wert (Sim läuft)
- `"input_acked"` → `last_input_id >= N`

## 4. Beispiel-Session (kopierfertig)

```
# Setup (MCP-Tools)
set_seed(42)
set_level(2)
start_run(42)

# Spieler nach rechts, springen
inject_input("right", frames=30)      # id=1
inject_input("jump", frames=10)       # id=2

# Warten:  Input acked + 2 Ticks für Velocity-Check
wait_for_condition("input_acked", timeout=5s)
time_step(2)
assert abs(decode(player.velocity_x)) > 0.1    # Akzeptanz #3

# 1 Sekunde Sim (60 Ticks)
time_step(60)

# Metriken auslesen
state = state_dump()
print(state["level_progress"]["enemies_killed"])
print(state["simulation"]["core_sim_hash"])

# Determinismus-Check (Akzeptanz #4)
end_run()
hash_a = state["simulation"]["core_sim_hash"]
start_run(42)          # gleicher Seed
time_step(300)         # gleiche Inputs erneut (id ab 1)
end_run()
hash_b = state_dump()["simulation"]["core_sim_hash"]
assert hash_a == hash_b
```

## 5. Hooks (C-Seite, für kiwi-Phase C)

Die TestAPI ruft drei extern-Hooks aus `core_sim_sf.c` ab — kiwi implementiert:

```c
void testapi_hook_apply_input(const char *action, uint32_t frames);
void testapi_hook_fill_snapshot(testapi_ctx_t *ctx,
                                testapi_sim_snapshot_t *out);
void testapi_hook_load_level(uint32_t level_id);
```

- `apply_input`:  übersetzt `action` auf die bestehenden Input-Flags in
  `game_logic.c` (gleiche Pfade wie die Tastatur — keine Parallel-Logik!).
  Muss IM selben Tick laufen → Akzeptanz #3 (≤ 2 Ticks sichtbar).
- `fill_snapshot`:  füllt `testapi_sim_snapshot_t` aus der Live-Sim.
  **Einziger Datenpfad** Sim → JSON.  Entities id-sorted liefern.
  `rng_state`/`rng_state_bytes` auf den echten RNG-Zustand zeigen.
- `load_level`:  `level_data.h` laden, Entities spawnen, KPIs resetten.

`testapi_tick()` wird einmal pro Simulationstick aus dem Main-Loop
(`main_testapi.c`) aufgerufen — nicht aus der GUI.

## 6. Fehler-Protokoll

| Symptom | Ursache | Aktion |
|---|---|---|
| `state.json` fehlt > 100 ms | Server tot / Dump-Blocker | Server-Log, `last_error` im letzten Dump |
| `last_error` != `""` | Server-Interpretation | String an kiwi melden, **nicht** raten |
| `schema_version` != `1.0.0` | Breaking Change | STOP — Version prüfen |
| `input_truncated: true` | Queue > 16 KB | Input-Liste kürzen / aufteilen |
| `core_sim_hash` stabil bei Input | Sim eingefroren | `freeze_time`-Status checken |
| SHA-256-Mismatch beim Injector | Transport | `wc -c` .py vergleichen, neu anhängen |

## 7. Akzeptanz (MVP 8/8)

1. `get_game_state` → valides JSON, `schema_version "1.0.0"`
2. `wait_for_condition` löst auf **oder** Timeout-Fehler
3. `velocity_x` ändert sich bei `right` ≤ 2 Ticks
4. 1000 Ticks, gleicher Seed + Input → identischer `core_sim_hash`
5. `record_replay` speichert Input-Script;  `play_replay` reproduziert exakt
6. `start_game`/`stop_game`:  Seed-Isolation (Seed 42 → identisch)
7. State-Dump ≤ 100 ms bei 30 Hz
8. Alle MCP-Tools ohne Exceptions
