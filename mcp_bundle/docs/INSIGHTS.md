# INSIGHTS — STRUDELFORCE MCP-Integration (Phase 1)

Stand: nach Bau des MCP-Bundles (Server, Test-Client, Skills,
Integration). Alles aus einer Hand, alle Entscheidungen mit Begründung.

## 1. Architektur-Überblick

```
Tretboot
   │
   ▼
Cline (VS Code)  ── liest ──▶  skills/ (strudelforce-dev, -mcp-testapi, kiwi-hotfix-loop)
   │  MCP: JSON-RPC 2.0 über stdio
   ▼
playtester_mcp.py  (stdlib-only, 15 Tools, 10 ms-Poller)
   │  schreibt atomar (tmp+rename)          │  liest 10 ms
   ▼                                        ▼
out/input_queue.json  ◀──── strudelforce_testapi.exe ────▶  out/state.json
                     (main_testapi.c + core_sim_sf.c +     (50 Hz, atomar
                      game_logic.c + testapi_filechan.c)   tmp+MoveFileExW)
```

- **Ein Dateikanal, zwei Dateien, beide Seiten atomar.**
- Der MCP-Server ist der einzige Ort mit "Intelligenz" (Conditions,
  Replay, Poller) — das Spiel bleibt deterministisch und dünn.

## 2. Wichtige Entscheidungen + Begründung

| # | Entscheidung | Begründung |
|---|---|---|
| 1 | **Dateikanal statt Winsock in Phase 1** | Einfach, atomar, debugbar (Dateien kann man sich ansehen). Winsock kommt in Phase 2 via `#ifdef TESTAPI_WINSOCK` — die API (testapi.h) bleibt identisch, nur die 4 Kanal-Prims tauschen. |
| 2 | **50 Hz statt 60 Hz** | Projekt-Fakt aus dem strudelforce-dev-Skill (50Hz-Fixed-Tick). Die Original-Aufgabenspezifikation ging von 60 Hz aus — **Korrektur nachträglich eingearbeitet** in testapi.h, testapi_filechan.c, main_testapi.c. |
| 3 | **State-Dump auf JEDEM Tick (50 Hz)** | Erfüllt die 30-Hz-Anforderung mit Reserve; der Poller sieht immer den frischsten Stand; 20 ms/Tick liegt locker im 100-ms-Budget (Akzeptanz #7). |
| 4 | **Monotone Input-IDs + idempotentes Skip** | Doppel-Schreiben ist sicher, kein Locking nötig; Ack = eine Zahl im State (`last_input_id`). IDs sind **global** (kein Reset pro Run) — verwaiste Queue-Einträge eines alten Runs werden nie re-applyt. |
| 5 | **Runs starten EINGEFROREN** | Determinismus-Vertrag: nur `time_step` / `unfreeze_time` lassen einen Run laufen. Zwei identische Runs werden damit bit-identisch — ohne dass der Agent "schnell genug" klicken müsste. |
| 6 | **ACK-Vertrag: State-Dump auch bei eingefrorener Sim** | Gefundener Design-Bug (Test-Client): `start_run` schreibt den State VOR der Ack-Aufzeichnung; eingefroren schreibt das Spiel sonst nie wieder → MCP-Poller wartet ewig. Fix: bei jeder Änderung von `last_input_id` sofort Dump (C + Fake-Game). |
| 7 | **`time_step(n)` umgeht die Pause** | Das frame-exakte Warte-Primitive: blockierend, exakt n Ticks, Folge-Dump — Latenz-immun. Ohne diesen Bypass wäre time_step auf einem frozen Run wertlos. |
| 8 | **16.16 Fixed-Point als Hex-STRING im JSON** | Vermeidet Float-Verlust bei großen Ganzzahlen und Vorzeichen-Ambiguität (0xFFFE0000). Der Poller dekodiert exakt: `int(h,16)`, `≥ 0x80000000 ⇒ − 2³²`, `/ 65536`. |
| 9 | **Schema-Erweiterungen: `last_error` + `time_scale`** | Akzeptanz #8 verlangt "Fehler im State, nie Exceptions" — dafür braucht der State ein Fehlerfeld. `time_scale` macht freeze-Zustand aus dem State ablesbar. |
| 10 | **Hook-Design (3 extern-Funktionen)** | `core_sim.h` / `core_sim_sf.c` waren beim Snapshot-Bau nicht lesbar (nicht in der Sandbox). Die TestAPI ruft `testapi_hook_apply_input`, `testapi_hook_fill_snapshot`, `testapi_hook_load_level` auf — kiwi implementiert sie gegen den echten Header. Eine Datenquelle (fill_snapshot), keine doppelte Wahrheit. |
| 11 | **MCP-Server stdlib-only** | Zielumgebungen ohne pip/Netzwerk. Hand-gerolltes JSON-RPC 2.0 (newline-delimited) deckt den MCP-Grundbedarf ab: initialize, tools/list, tools/call, ping, notifications. |
| 12 | **Test-Client mit Fake-Game** | Die komplette MCP-Schicht (15 Tools, Determinismus, Replay, Conditions) ist **ohne C-Compiler** testbar — der Fake-Game-Thread implementiert exakt die File-Channel-Semantik. So wurde Bug #6 gefunden, bevor je ein MSVC-Build lief. |

## 3. Testergebnisse

- **MCP-End-to-End (`mcp_server/test_client.py`):** 23/23 PASS,
  `ALL TESTS PASSED`. Darin:
  - Determinismus: zwei Runs (Seed 42, identische Inputs, 60 Ticks) →
    identischer `core_sim_hash` (`f6555ead3040…`)
  - Replay: `record_replay(1)` → `play_replay(1)` → `hash_match: true`
  - Velocity-Check: `right` → nach 2 Ticks `velocity_x = 2.0` (Akzeptanz #3)
  - wait_for_condition: löst auf UND liefert Timeout-Fehler (Akzeptanz #2)
  - Alle 15 Tools ohne Exception (Akzeptanz #8)
- **Slim-Snapshot-Pipeline (`build_slim_snapshot.py`):** 44/44 Dateien,
  SHA-256 100 % grün, Injector ~47 KB (Mock-Tree); Hard-Cut-Eskalation
  verifiziert: 980 KB → ① gui_main.c + ② level_data.h 50 % → 417 KB.
  (Echte Größe kommt mit den echten Projektdateien — Tripwire/Hard-Cut
  greifen automatisch.)

## 4. Bekannte Risiken + Gegenmittel

| # | Risiko | Gegenmittel |
|---|---|---|
| 1 | Datei fehlt im Snapshot | MISSING_FILES.md → Mikro-Hotfix (1–3 Dateien, < 20 KB) |
| 2 | SHA-256-Mismatch (Transport) | Injector verweigert mit exaktem Pfad; `wc -c` der .py in VS Code und kiwi vergleichen; neu anhängen, nie raten |
| 3 | MSVC-Build bricht nach Hotfix (kiwi hat keinen Compiler) | HOTFIX.md mit exaktem Build-Befehl; Fallback: git diff + Fehler-Output als Text zurück an kiwi |
| 4 | Latenz reicht nicht | 50 Hz-Dumps + frame-exakt time_step(n); Eskalation: testapi_winsock.c via #ifdef (API identisch) |
| 5 | Sandbox-Wipe in kiwi | Mega-Atomic-Call-Regel (AGENTS.md); jeder Zyklus startet mit Bootstrap aus dem Snapshot |
| 6 | Hook-Signaturen weichen vom echten core_sim.h ab | kiwi-Review-Pflicht (Phase C): Header-Vertragsbrüche gegen strudelforce.h; bei Abweichung liefert kiwi die Korrektur im Hotfix mit |

## 5. Phase-2-Roadmap
- **GUI-Build:** gui_main.c-Patch (Datei ist bewusst im Snapshot, Gruppe B)
- **Screenshot-Tool** (MCP-Tool 16)
- **Winsock-Option:** `#ifdef TESTAPI_WINSOCK`, `testapi_winsock.c` mit
  identischen Kanal-Prims, API unverändert
- Später: Amiga-Backport der TestAPI, prozedurale Biome-Qualität

## 6. Offene [TODO]-Liste
- [ ] Exakte MSVC-Build-Aufrufe (Compiler-Flags, Linker) — fehlt im
      strudelforce-dev-Skill, kommt von Tretboot
- [ ] Cline-UI-Details: MCP-Registrierung + Konfigurations-Speicherort
      (vscode_cline_setup.md §c)
- [ ] Skill-Loader-Unterstützung in Cline prüfen (Fallback: .clinerules-Pointer)
- [ ] referenzdatei.py für den strudelforce-dev-Skill (lokal neuer Stand
      als GitHub v0.3.1)
- [ ] Akzeptanz #7 (Dump-Dauer ≤ 100 ms): Messmethode finalisieren
      (C-Seite gibt Dump-Dauer aus, oder File-Mtime-Median)
