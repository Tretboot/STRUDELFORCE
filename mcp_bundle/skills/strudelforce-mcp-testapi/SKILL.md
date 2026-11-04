---
name: strudelforce-mcp-testapi
title: STRUDELFORCE TestAPI (MCP-Playtester)
description: Operativer Skill für Spieltests über Playtester-MCP (15 Tools, Dateikanal, 50 Hz). Aktivieren wenn Tretboot das Spiel testen will, "MCP-Test", "Playtester", "TestAPI", "Determinismus-Check" oder "Replay" sagt.
---
# STRUDELFORCE TestAPI (MCP)

Headless-Test des Spiels über den Playtester-MCP-Server. Das Spiel läuft als
`strudelforce_testapi.exe` (keine GUI, kein Audio) und kommuniziert über
zwei Dateien: `state.json` (Spiel → Agent, 50 Hz, atomar) und
`input_queue.json` (Agent → Spiel, monotone IDs, Ack via
`simulation.last_input_id`).

## Quick Start
1. `strudelforce_testapi.exe --state-dir out` läuft (MCP-Modus).
2. Playtester-MCP-Server ist in Cline registriert (siehe
   `integration/vscode_cline_setup.md`).
3. **Erster Call immer `start_run(seed)`** — ein Run startet eingefroren;
   nur `time_step` / `unfreeze_time` lassen ihn laufen.

## Die 5 Goldenen Regeln
1. **Frame-exakt warten:** `time_step(n)` + Check im Folge-Dump. Nie auf
   Echtzeit warten.
2. **Warten passiert im MCP-Server** (10 ms-Poller von
   `wait_for_condition`), nie im Spiel.
3. **Input-IDs sind monoton** und werden nie wiederverwendet — das
   überspringt das Spiel idempotent.
4. **Determinismus-Vertrag:** gleicher Seed + gleiche Input-Sequenz ⇒
   identischer `core_sim_hash` (alle 30 Ticks neu berechnet).
5. **Fehler lesen, nicht raten:** `simulation.last_error` im State-Dump
   ist die einzige Fehlerquelle (leer = OK).

## Phase-1-Scope (bewusst NICHT dabei)
Screenshot/Grafik, Audio/TFMX, Amiga-Backport, UI/Menü, Voxel-Perf,
prozedurale Biome-Qualität. Phase 2 (GUI-Build) bringt Screenshot +
Winsock-Option (`#ifdef TESTAPI_WINSOCK`, identische API).

## References (on-demand laden)
| Datei | Inhalt |
|---|---|
| `references/tool_reference.md` | Alle 15 Tools mit Argumenten + Call-Beispielen |
| `references/state_schema.md` | Komplettes state.json-Schema + 16.16-Hex-Dezodierung |
| `references/acceptance_checklist.md` | MVP 8/8 mit exaktem Check je Kriterium |
| `references/error_table.md` | Symptom → Ursache → Aktion (6 Zeilen) |
