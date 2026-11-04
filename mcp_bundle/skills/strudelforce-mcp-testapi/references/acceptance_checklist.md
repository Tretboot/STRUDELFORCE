# Acceptance MVP — 8/8

Alle Checks laufen über die MCP-Tools; "grün" = Bedingung erfüllt.

- [ ] **1. get_game_state → valides JSON, schema "1.0.0"**
  `get_game_state()` liefert ohne Tool-Fehler;
  `state["schema_version"] == "1.0.0"`; `player`, `entities`,
  `simulation` vorhanden.
- [ ] **2. wait_for_condition löst auf ODER Timeout-Fehler**
  `wait_for_condition("tick_reached:100", timeout=5)` → State;
  `wait_for_condition("tick_reached:999999", timeout=0.3)` →
  `isError: true` mit Timeout-Text.
- [ ] **3. velocity_x ändert sich bei "right" ≤ 2 Ticks**
  `start_run(42)` → `inject_input("right", frames=30)` →
  `time_step(2)` → `decode_fixed16(state["player"]["velocity_x"]) != 0`.
- [ ] **4. Determinismus: 1000 Ticks, gleicher Seed + Input →
  identischer core_sim_hash** (besser: 5000 Ticks)
  Run A: `start_run(42)`, feste Input-Sequenz, `time_step(1000)`,
  `end_run` → Hash A. Run B identisch → Hash B. `A == B`.
- [ ] **5. record_replay speichert Input-Script; play_replay
  reproduziert exakt**
  `record_replay(1)` → `replay_1.json` existiert mit
  `final_hash`; `play_replay(1)` → `hash_match == true`.
- [ ] **6. start_run/end_run: Seed-Isolation (zwei Runs Seed 42
  identisch)**
  Gleiches Szenario wie #4, aber über `start_run(42)` / `end_run`
  abgegrenzt; beide Runs liefern identisches `core_sim_hash` UND
  identische Player-Positionen im finalen Dump.
- [ ] **7. State-Dump ≤ 100 ms bei 50 Hz**
  `state_dump()` liefert die verbrauchte Zeit im Server-Log
  `[TODO: C-Seite muss Dump-Dauer in state.json ausgeben oder Messung
  über File-Mtime]`; alternativ: 1000 Dumps, Median der
  File-Mtime-Differenz < 100 ms.
- [ ] **8. Alle MCP-Tools laufen ohne Exceptions**
  Jeder der 15 Tools mindestens einmal aufgerufen, kein
  `isError: true` aus internem Fehler (Timeout-Fehler bei #2 sind
  erwartet und OK).

## Abschluss
Alle 8 grün → Ergebnis in `tests/LAST_KIWI_TEST_RUN.txt` +
`captains_log.md` eintragen (Phase D, Schritt 5).
