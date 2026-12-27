# Playtester-MCP (STRUDELFORCE, Phase 1 — Dateikanal)

MCP-Server (Model Context Protocol), mit dem ein LLM-Agent (VS Code oder Cline)
das headless Test-Binary `strudelforce_testapi.exe` testet — 15 Tools,
Dateikanal, **keine externen Python-Abhängigkeiten** (nur stdlib).

## Architektur

```
Cline (VS Code)
   │  MCP (JSON-RPC 2.0, stdio)
   ▼
playtester_mcp.py  ─── schreibt ──▶  out/input_queue.json  (atomar, monotone IDs)
   │  liest (10 ms Poller)
   ▼
out/state.json  ◀── schreibt je Sim-Tick (50 Hz, atomar) ──  strudelforce_testapi.exe
```

- Das Spiel schreibt `state.json` **auf jeden Tick** (50 Hz = 20 ms) und
  liest `input_queue.json`. Beide Seiten schreiben atomar (tmp + rename).
- Unter Windows werden kurzzeitige Dateisperren beim Lesen/Ersetzen bis zu
  100 ms wiederholt; bleibt die Datei gesperrt, meldet der Server den Fehler.
- Input-IDs sind monoton steigend; bereits ackte IDs (
  `simulation.last_input_id`) überspringt das Spiel — Doppel-Schreiben
  ist sicher.
- `wait_for_condition` ist ein **10 ms-Poller in diesem Server**, nicht
  im Spiel. Frame-exakt: `time_step(n)` + Check im Folge-Dump
  (Latenz-immun).

## Starten

```bash
# 1) Headless-Server (MCP-Modus, läuft bis end_run):
strudelforce_testapi.exe --state-dir out

# 2) MCP-Server (wird von Cline als Subprozess gestartet):
python playtester_mcp.py
```

## Konfiguration (Env)

| Variable | Default | Bedeutung |
|---|---|---|
| `PLAYTESTER_STATE_DIR` | `mcp_bundle/mcp_server/out` relativ zu `playtester_mcp.py` | Verzeichnis für state.json / input_queue.json |
| `PLAYTESTER_POLL_MS` | `10` | Poll-Intervall des wait_for_condition-Pollers |

## Die 15 Tools

| Tool | Argumente | Wirkung |
|---|---|---|
| `get_game_state` | — | state.json lesen + validieren |
| `state_dump` | — | Sofort-Dump erzwingen, frischen State liefern |
| `inject_input` | `action`, `frames=1` | Input-Event queueen (frames = Ticks gedrückt) |
| `release_input` | `action` | `release_<action>`-Event |
| `set_seed` | `seed` | RNG-Seed (nur ohne aktiven Run) |
| `set_level` | `level_id` | Level laden (level_data.h) |
| `time_step` | `n` | exakt n Ticks (funktioniert auch eingefroren), Folge-Dump |
| `freeze_time` | — | Sim einfrieren |
| `unfreeze_time` | — | Sim freilaufen lassen |
| `set_time_scale` | `scale` (0..4) | Zeitfaktor |
| `wait_for_condition` | `condition`, `timeout=10` | Pollen bis Bedingung; Timeout = Fehler. Benannt: `player.alive`, `player.died`, `level_complete`, `hash_advanced`, `tick_reached:<N>` — oder `pfad.zu.feld == wert` (auch !=, >=, <=, >, <) |
| `start_run` | `seed` | deterministischer Run (startet EINGEFROREN) |
| `end_run` | — | finaler Dump, Run beendet |
| `record_replay` | `run_id` | Call-Tape nach `replay_<run_id>.json` speichern |
| `play_replay` | `run_id` | Tape abspielen, `core_sim_hash` vergleichen |

Velocity-Felder sind **16.16 Fixed-Point als Hex-String**
(`"0x00010000"`):  `v = int(h,16)`;  `if v >= 0x80000000: v -= 0x100000000`;
`float = v / 65536`.

## Testen (ohne C-Compiler)

```bash
python test_client.py
```

Der Test-Client startet ein **Fake-Game** (deterministische 50-Hz-Sim mit
exakter File-Channel-Semantik) + den echten MCP-Server als Subprozess und
prüft den kompletten Acceptance-Szenario (Determinismus, Replay,
Conditions, alle 15 Tools). Erwartete Ausgabe: `ALL TESTS PASSED`.

## Registrierung in VS Code / Cline

Siehe `../integration/vscode_cline_setup.md`.
