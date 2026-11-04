# MCP-TestAPI-Spec (gekürzt, ≤ 8 KB)

> Gekapfte Kopie der vollständigen Playtester-MCP-Doku für den kiwi-Chat-2.
> Vollversion:  Playtester-MCP-Server in `/playtester-mcp/` (VS Code-Seite).
> Hier nur das, was kiwi (kiwi secure, kein Compiler) zur Implementierung
> der C-Seite braucht.  Transport:  **Dateikanal, Phase 1.**

## 1. Architektur

```
LLM-Agent (VS Code)
   │  MCP-Tools
   ▼
Playtester-MCP-Server  ──liest──▶  out/state.json   (50 Hz, atomar)
   │  schreibt atomar
   ▼
out/input_queue.json  ───liest──▶  strudelforce_testapi.exe
                                    (headless core_sim + testapi_filechan.c)
```

- **wait_for_condition lebt im MCP-Server** als Poller (State lesen →
  prüfen → sleep 10 ms).  NICHT im Spiel.
- Frame-exakt:  `time_step(n)` + Check im Folge-Dump = deterministisch,
  Latenz-immun.
- Phase 2 (GUI-Build):  Screenshot-Tool + Winsock-Option
  (`#ifdef TESTAPI_WINSOCK`, API identisch).

## 2. Die 14 MCP-Tools

| # | Tool | Mapping auf TestAPI |
|---|---|---|
| 1 | `get_game_state` | state.json lesen, JSON validieren |
| 2 | `state_dump` | `cmd:dump_state` → Folge-Dump |
| 3 | `inject_input` | Input-Event in Queue (`action`,`frames`) |
| 4 | `release_input` | `release_*`-Event |
| 5 | `set_seed` | `cmd:set_seed` |
| 6 | `set_level` | `cmd:set_level` |
| 7 | `time_step` | `cmd:time_step` (blockierend) |
| 8 | `freeze_time` | `cmd:freeze_time` |
| 9 | `unfreeze_time` | `cmd:unfreeze_time` |
| 10 | `set_time_scale` | `cmd:set_time_scale` |
| 11 | `wait_for_condition` | Poller auf state.json (10 ms) |
| 12 | `start_run` | `cmd:start_run` (Seed-Isolation) |
| 13 | `end_run` | `cmd:end_run` |
| 14 | `record_replay` / `play_replay` | replay_\<run_id\>.json speichern/abspielen |

## 3. State-Schema (schema_version "1.0.0")

```json
{
  "schema_version": "1.0.0",
  "game_clock_ms": 12500, "seed": 1337, "level_id": 2,
  "biome_type": "volcanic_ash",
  "player": { "position_x": 450, "position_y": 128,
    "velocity_x": "0x00010000", "velocity_y": "0xFFFE0000",
    "health": 100, "max_health": 100, "state": "idle",
    "state_flags": ["grounded"], "weapon_damage": 25, "ammo": 50,
    "inventory": ["powerup_shield"] },
  "level_progress": { "checkpoint_reached": true, "enemies_killed": 12,
    "items_collected": 5, "current_section": 3, "total_sections": 8 },
  "entities": [ { "id": "enemy_001", "type": "firebat",
    "position_x": 520, "position_y": 115, "health": 45, "state": "patrol" } ],
  "events": [ { "type": "player_died", "triggered": false },
              { "type": "level_complete", "triggered": false } ],
  "simulation": { "tick_count": 750, "core_sim_hash": "a3f5c8b2...",
                  "paused": false, "last_input_id": 42 }
}
```

- **16.16 Fixed-Point als Hex-String** (`"0x00010000"`):  exakte
  Delta-Checks ohne Float-Verlust.  Dekodierung:  `int(h,16)` → signed
  (≥ 0x80000000 ⇒ − 2³²) → `/ 65536.0`.
- `core_sim_hash`:  SHA256 über alle Fixed-Point-Werte, RNG-State und
  Entity-Positionen, alle **30 Ticks** neu berechnet.
- `last_input_id`:  Monoton-Counter-ACK.  Poller wartet auf
  `last_input_id >= gesendete id`.

## 4. wait_for_condition-Logik (MCP-Poller)

```python
def wait_for_condition(cond, timeout=10.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        s = read_json_atomic(STATE)
        if cond(s): return s
        time.sleep(0.010)
    return TimeoutError(f"condition not met in {timeout}s")
```

Bedingungen (Beispiele):
- `player.alive` ⇒ `player.state != "dead"`
  und `events[].player_died.triggered == false`
- `input_acked(N)` ⇒ `simulation.last_input_id >= N`
- `hash_advanced` ⇒ `core_sim_hash` != letzter gespeicherter Wert

## 5. Input-Queue-Protokoll (Auszug)

- `id` monoton steigend;  `id <= last_input_id` wird übersprungen
  (idempotent, Doppel-Schreiben sicher).
- `frames` optional:  ohne = Edge (1 Tick), mit = n Ticks gedrückt.
- `cmd`-Events:  `set_seed, set_level, time_step, freeze_time,
  unfreeze_time, set_time_scale, dump_state, start_run, end_run`.
- Queue > 16 KB ⇒ Server ignoriert + `input_truncated: true`.
- Atoma-
  rität:  beide Seiten schreiben/lesen nur tmp+rename.

## 6. C-Seite (kiwi-Implementierung)

Dateien:  `src/testapi.h` (Vertrag),  `src/testapi_filechan.c`
(Dateikanal + SHA256 + JSON-Serialisierung),  `src/main_testapi.c`
(headless CLI).  Hooks in `core_sim_sf.c` / `game_logic.c`:

```c
void testapi_hook_apply_input(const char *action, uint32_t frames);
void testapi_hook_fill_snapshot(testapi_ctx_t *ctx,
                                testapi_sim_snapshot_t *out);
void testapi_hook_load_level(uint32_t level_id);
```

- `testapi_tick()` einmal pro Sim-Tick aus main_testapi.c (50 Hz).
- **ACK-Vertrag:**  bei jeder Änderung von `last_input_id` sofort
  State-Dump — auch bei eingefrorener Sim (sonst wartet der MCP-Poller
  ewig auf `start_run`).
- `time_step(n)` umgeht die Pause (forced Ticks) — frame-exaktes
  Warte-Primitive des MCP-Pollers.
- State-Export NUR über `fill_snapshot` (eine Datenquelle).
- RNG-State aus `strudelforce.h`-Definition zeigen, nicht kopieren.
- Review-Pflicht:  Fixed-Point-Überläufe, Off-by-One, Vorzeichen,
  Header-Verträge gegen `strudelforce.h`.

## 7. Akzeptanz Phase 1 (8/8)

1. `get_game_state` → valides JSON, schema "1.0.0"
2. `wait_for_condition` löst auf oder Timeout-Fehler
3. `velocity_x` bei `right` ≤ 2 Ticks sichtbar
4. 1000 Ticks, gleicher Seed + Input → identischer `core_sim_hash`
5. `record_replay` / `play_replay` reproduzieren exakt
6. `start_run`/`end_run`:  Seed-Isolation (Seed 42 → identisch)
7. State-Dump ≤ 100 ms bei 30 Hz
8. Alle 14 Tools ohne Exceptions

**Nicht in Phase 1:**  Screenshot, Audio/TFMX, Amiga, UI, Voxel-Perf,
prozedurale Biome-Qualität.

## 8. Fehl-Datei-Protokoll

Fehlt eine Datei im Snapshot ⇒ kiwi liefert `MISSING_FILES.md` (Text)
an den VS Code-Agenten zurück ⇒ Mikro-Hotfix (1–3 Dateien, < 20 KB).
