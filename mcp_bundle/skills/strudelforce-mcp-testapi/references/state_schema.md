# State-Schema (schema_version "1.0.0")

`state.json` wird vom Spiel **auf jeden Sim-Tick** (50 Hz, 20 ms) atomar
geschrieben (tmp + MoveFileExW). Der MCP-Poller liest also immer eine
ganze Datei.

```json
{
  "schema_version": "1.0.0",
  "game_clock_ms": 12000,
  "seed": 42,
  "level_id": 2,
  "biome_type": "volcanic_ash",
  "player": {
    "position_x": 450,
    "position_y": 128,
    "velocity_x": "0x00020000",
    "velocity_y": "0xFFFE0000",
    "health": 100,
    "max_health": 100,
    "state": "idle",
    "state_flags": ["grounded"],
    "weapon_damage": 25,
    "ammo": 50,
    "inventory": ["powerup_shield"]
  },
  "level_progress": {
    "checkpoint_reached": true,
    "enemies_killed": 12,
    "items_collected": 5,
    "current_section": 3,
    "total_sections": 8
  },
  "entities": [
    { "id": "enemy_001", "type": "firebat",
      "position_x": 520, "position_y": 115,
      "health": 45, "state": "patrol" }
  ],
  "events": [
    { "type": "player_died", "triggered": false },
    { "type": "level_complete", "triggered": false }
  ],
  "simulation": {
    "tick_count": 600,
    "core_sim_hash": "f6555ead3040c3abf697aff54e9d37d2c1f942468abea097034557cf16b77350",
    "paused": false,
    "last_input_id": 7,
    "time_scale": 1,
    "input_truncated": false,
    "entity_truncated": false,
    "last_error": ""
  }
}
```

## Feld-Verträge
- `game_clock_ms`: simuliert (20 ms pro Tick), **nie** Echtzeit.
- `player.position_x/y`: Integer (px), abgerundet aus 16.16.
- `player.velocity_x/y`: **16.16 Fixed-Point als Hex-String** — exakte
  Delta-Checks ohne Float-Verlust.
- `entities[].id`: stabil innerhalb eines Runs (`enemy_001`, `item_014`);
  keine Re-Indexierung nach Tod (sonst bricht Replay).
- `events[].triggered`: flippt einmalig auf `true` und bleibt true.
- `simulation.core_sim_hash`: SHA256 über kanonisches Sim-Image
  (Fixed-Point-Werte, RNG-State, Entity-Positionen), alle **30 Ticks**
  neu berechnet, dazwischen unverändert.
- `simulation.last_input_id`: Ack der höchsten verarbeiteten Input-ID
  (startet bei 0 = keine Inputs).
- `simulation.last_error`: `""` = OK; sonst Fehlerstring
  (z.B. `"cmd:time_step:unknown"`, `"set_seed:run_active"`).

## 16.16-Hex-Dezodierung
```python
def decode_fixed16(h):
    """Decode a 16.16 fixed-point hex string to a signed float."""
    v = int(h, 16)
    if v >= 0x80000000:
        v -= 0x100000000
    return v / 65536.0

decode_fixed16("0x00020000")  #  2.0
decode_fixed16("0xFFFE0000")  # -2.0
```

## Input-Queue-Protokoll (input_queue.json)
```json
{ "queue_version": 1,
  "inputs": [
    { "id": 1, "action": "cmd", "cmd": "start_run", "arg": 42 },
    { "id": 2, "action": "right", "frames": 30 },
    { "id": 3, "action": "cmd", "cmd": "time_step", "arg": 60 }
  ] }
```
- `id` monoton steigend (global, kein Reset pro Run).
- `frames` optional: ohne = Edge (1 Tick), mit = N Ticks gedrückt.
- `cmd`-Events: set_seed, set_level, time_step, freeze_time,
  unfreeze_time, set_time_scale, dump_state, start_run, end_run.
- Queue > 16 KB ⇒ Spiel ignoriert + `input_truncated: true`.
- Das Spiel löscht die Datei **nie**; der MCP-Server re-schreibt sie
  atomar und behält unackte Events.
