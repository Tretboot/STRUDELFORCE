/* ============================================================================
 * STRUDELFORCE — TESTAPI (MCP Playtester-Integration)
 * ----------------------------------------------------------------------------
 * src/testapi.h  —  API-Vertrag (transport-agnostisch)
 *
 * Phase 1 (DATEIKANAL, default):
 *   - State-Dump:  <state_dir>/state.json,  30 Hz,  atomar (tmp + MoveFileExW)
 *   - Input-Queue: <state_dir>/input_queue.json  (LLM schreibt, Spiel liest)
 *   - Ack:         "simulation.last_input_id" im State-Dump
 *
 * Phase 2 (WINSOCK, opt-in):
 *   - #ifdef TESTAPI_WINSOCK  ->  testapi_winsock.c (gleiche API, anderes I/O)
 *
 * Transport-Agnostizitaet:
 *   Alle Funktionen unten sind Kanal-unabhaengig. Der Kanal (Datei vs. Socket)
 *   implementiert NUR die 4 Prims in S6 (testapi_chan_*) und wird via
 *   testapi_bind_channel() eingebunden. Kein Code auerhalb von
 *   testapi_filechan.c / testapi_winsock.c darf Dateinamen oder Ports kennen.
 *
 * Determinismus-Vertrag (Akzeptanz #4, #6):
 *   - Alle Zeit- und RNG-Steuerung laeuft ueber die Kommandos in S4.
 *   - Die TestAPI darf NIEMALS Echtzeit (QueryPerformanceCounter, time(),
 *     GetTickCount) in die Simulation einfließen lassen.
 *   - core_sim_hash (SHA256) wird alle 30 Ticks ueber alle Fixed-Point-Werte,
 *     RNG-State und Entity-Positionen neu berechnet (siehe S5).
 *
 * Schema-Version:  "1.0.0"  (Breaking Change -> Major, z.B. 2.0.0)
 * ==========================================================================*/
#ifndef STRUDELFORCE_TESTAPI_H
#define STRUDELFORCE_TESTAPI_H

#include <stdint.h>
#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ---------------------------------------------------------------------------
 * S0  Konstanten
 * -------------------------------------------------------------------------*/
#define TESTAPI_SCHEMA_VERSION      "1.0.0"

#define TESTAPI_STATE_HZ            50u        /* Projekt-Tickrate (50 Hz)  */
#define TESTAPI_STATE_INTERVAL_FRAMES (50u / 25u)  /* Dump je Tick = 50 Hz (Anforderung: 30 Hz) */
#define TESTAPI_DUMP_DEADLINE_MS    100        /* Akzeptanz #7: <= 100 ms    */
#define TESTAPI_HASH_INTERVAL_TICKS 30u        /* core_sim_hash-Recompute    */
#define TESTAPI_TIME_SCALE_MIN      0u
#define TESTAPI_TIME_SCALE_MAX      4u         /* 0 = freeze (via freeze_time) */

/* Dateinamen (Dateikanal, Phase 1) — zentral hier, nirgends sonst: */
#define TESTAPI_STATE_FILE          "state.json"
#define TESTAPI_STATE_FILE_TMP      "state.json.tmp"
#define TESTAPI_INPUT_FILE          "input_queue.json"

/* JSON-String-Limits (statische Buffer, kein malloc im Hot-Path): */
#define TESTAPI_JSON_BUF_SIZE       (64u * 1024u)
#define TESTAPI_INPUT_BUF_SIZE      (16u * 1024u)
#define TESTAPI_ENTITY_DUMP_MAX     256u       /* mehr Entities -> Truncation + Flag */
#define TESTAPI_EVENT_DUMP_MAX      32u

/* ---------------------------------------------------------------------------
 * S1  Fixed-Point-Format im State-Dump
 * ----------------------------------------------------------------------------
 * Alle 16.16-Fixed-Point-Werte (Positionen, Velocities, Impulse) werden als
 * HEX-STRINGS serialisiert:  "0x00010000"  (exakt 8 Hex-Ziffern, 0x-Prefix).
 *
 * Warum String statt Number:
 *   - JSON-Parser behandeln grosse Ganzzahlen inkonsistent (float-Verlust!)
 *   - 0xFFFE0000 als unsigned = -65536 in 16.16; als Number verliert das
 *     Vorzeichen in vielen JSON-Libraries seinen Sinn.
 *   - Der MCP-Poller (Python) parst mit int(x, 16) -> exakt, deterministisch.
 *
 * Dekodierung (MCP-Seite):  value = int(hexstr, 16); if value >= 0x80000000:
 *   value -= 0x100000000;  float = value / 65536.0
 * -------------------------------------------------------------------------*/
uint32_t testapi_fp16_to_hexstr(uint32_t fixed16, char *out, size_t out_len);
uint32_t testapi_fp16_from_hexstr(const char *s);

/* ---------------------------------------------------------------------------
 * S2  State-Dump-JSON-Schema  (schema_version "1.0.0")
 * ----------------------------------------------------------------------------
 * {
 *   "schema_version": "1.0.0",
 *   "game_clock_ms": 12500,                 /* uint64, simuliert, nie Echtzeit */
 *   "seed": 1337,
 *   "level_id": 2,
 *   "biome_type": "volcanic_ash",
 *   "player": {
 *     "position_x": 450,                    /* int, Welt-Koordinate (px)   */
 *     "position_y": 128,
 *     "velocity_x": "0x00010000",           /* 16.16 Fixed-Point Hex-String */
 *     "velocity_y": "0xFFFE0000",
 *     "health": 100,
 *     "max_health": 100,
 *     "state": "idle",                      /* idle|run|jump|fall|dead|... */
 *     "state_flags": ["grounded"],
 *     "weapon_damage": 25,
 *     "ammo": 50,
 *     "inventory": ["powerup_shield"]
 *   },
 *   "level_progress": {
 *     "checkpoint_reached": true,
 *     "enemies_killed": 12,
 *     "items_collected": 5,
 *     "current_section": 3,
 *     "total_sections": 8
 *   },
 *   "entities": [
 *     { "id": "enemy_001", "type": "firebat",
 *       "position_x": 520, "position_y": 115,
 *       "health": 45, "state": "patrol" }
 *   ],
 *   "events": [
 *     { "type": "player_died",    "triggered": false },
 *     { "type": "level_complete", "triggered": false }
 *   ],
 *   "simulation": {
 *     "tick_count": 750,
 *     "core_sim_hash": "a3f5c8b2...",       /* SHA256 hex, 64 Zeichen       */
 *     "paused": false,
 *     "last_input_id": 42,                  /* ACK: hoechste verarbeitete ID */
 *     "time_scale": 1,
 *     "input_truncated": false,             /* true -> Queue > 16 KB        */
 *     "entity_truncated": false,            /* true -> > 256 Entities       */
 *     "last_error": ""                      /* "" = OK, sonst Fehlerstring  */
 *   }
 * }
 *
 * Feld-Vertraege (fuer den Reviewer, kiwi-Phase C):
 *   - position_x / position_y:  Integer (px), abgerundet aus 16.16.
 *     Velocities bleiben 16.16-Hex, damit der LLM exakte Delta-Checks
 *     (Akzeptanz #3: velocity_x aendert sich bei "right" <= 2 Ticks)
 *     fahren kann.
 *   - last_input_id:  Monoton steigend, startet bei 0 = "keine Inputs".
 *                     Der MCP-Poller wartet auf last_input_id >= gesendete ID.
 *   - core_sim_hash:  SHA256 ueber (siehe S5), NEU berechnet alle 30 Ticks,
 *                     dazwischen unveraendert wiederholt.
 *   - events:         Statisch bekannte Event-Typen, "triggered" flippt
 *                     einmalig auf true und bleibt true (Run-Ende relevant).
 *   - entities[].id:  Stabil innerhalb eines Runs ("enemy_001", "item_014").
 *                     Kein Re-Indexing nach Tod — tote Entities verschwinden
 *                     erst beim naechsten Level-Reload (sonst bricht Replay).
 * -------------------------------------------------------------------------*/

/* ---------------------------------------------------------------------------
 * S3  Input-Queue-Protokoll  (input_queue.json)
 * ----------------------------------------------------------------------------
 * Der MCP-Server (LLM) schreibt, das Spiel liest. Ein JSON-Objekt mit einem
 * Array von Input-Events, geordnet nach id (aufsteigend):
 *
 * {
 *   "queue_version": 1,
 *   "run_id": 7,                              /* optional; bindet an start_run */
 *   "inputs": [
 *     { "id": 41, "action": "right",  "frames": 30 },
 *     { "id": 42, "action": "jump",   "frames": 10 },
 *     { "id": 43, "action": "release_right" }
 *   ]
 * }
 *
 * Regeln:
 *   1. id:  uint64, monoton steigend pro Run (start_run setzt Zaehler auf 0).
 *           Das Spiel verarbeitet NICHT in Reihenfolge der Datei, sondern
 *           sortiert nach id und ueberspringt bereits verarbeitete
 *           (id <= last_input_id). Das macht Doppel-Schreiben idempotent.
 *   2. action:  "left" | "right" | "up" | "down" | "jump" | "fire"
 *               | "pause" | "unpause" | "release_left" | "release_right"
 *               | "release_up" | "release_down" | "release_jump" | "release_fire"
 *               | "cmd"  (Kommando-Event, s. S4)
 *   3. frames:  Optional. Ohne "frames" = Edge-Event (1 Tick). Mit "frames"
 *               = das Spiel haelt den Input n Ticks gedruckt (fuer
 *               inject_input("jump", frames=10) aus dem MCP-Vertrag).
 *   4. Timing:  Inputs werden beim naechsten Simulationstick ANGEWENDET.
 *               Guarantee: ein "right" ist in velocity_x <= 2 Ticks sichtbar
 *               (Akzeptanz #3) — d.h. der Applikations-Hook in game_logic.c
 *               muss im selben Tick laufen, in dem die ID acked wird.
 *   5. Grosse:  > TESTAPI_INPUT_BUF_SIZE -> Spiel ignoriert die Datei, setzt
 *              "input_truncated": true im naechsten Dump (kein Crash, kein
 *              Partial-Apply — entweder ganz oder garnicht pro Event).
 *   6. Atomari-
 *              taet:  Der MCP-Server schreibt atomar (tmp + rename),
 *              exakt wie das Spiel bei state.json. Beide Seiten duerfen
 *              nie eine halbe Datei lesen.
 *   7. Loeschen:  Das Spiel loescht input_queue.json NICHT. Der MCP-Server
 *              darf die Datei nach Ack (last_input_id == max(id)) leeren,
 *              muss es aber nicht.
 *
 * Replay-Format (record_replay / play_replay):
 *   replay_<run_id>.json:
 *   { "schema_version": "1.0.0", "run_id": 7, "seed": 42, "level_id": 2,
 *     "frames": 300, "final_hash": "<core_sim_hash am Ende>",
 *     "inputs": [ { "id": 1, "action": "right", "frames": 30 }, ... ] }
 *   play_replay laedt seed+level, spielt die Input-Liste tick-exakt ab und
 *   vergleicht core_sim_hash mit dem gespeicherten "final_hash".
 * -------------------------------------------------------------------------*/

/* ---------------------------------------------------------------------------
 * S4  Kommandos (MCP-Tool -> TestAPI)
 * ----------------------------------------------------------------------------
 * Alle Kommandos sind Zustandsoperationen auf der Sim-Kontext-Struktur
 * (testapi_ctx_t). Der LLM-Agent spricht NUR ueber Input-Queue-Events
 * (action "cmd" mit "cmd" + "arg"-Feld); das CLI in main_testapi.c dient
 * nur fuer Smoke-Tests (Phase D.3).
 *
 *   Kommando        Argumente        Wirkung
 *   --------------  ---------------  ----------------------------------------
 *   set_seed        seed:uint64      RNG neu saeen. NUR erlaubt, wenn keine
 *                                     aktive Simulation laeuft (oder zusammen
 *                                     mit start_run). Seed-Isolation:
 *                                     zwei Runs mit Seed 42 -> identisch (#6).
 *   set_level       level_id:uint    Level laden (level_data.h ist die
 *                                     einzige Quelle der Wahrheit).
 *                                     Reset der Entities, KPIs bleiben.
 *   time_step       n:uint32         Sim exakt n Ticks weitlaufen
 *                                     (deterministisch, blockierend im
 *                                     Main-Loop) + Folge-Dump.
 *                                     Frame-exakte Warte-Logik des MCP-
 *                                     Pollers: time_step(n) + Check im
 *                                     Folge-Dump.
 *   freeze_time     (kein Arg)       time_scale = 0, paused = true.
 *   unfreeze_time   (kein Arg)       time_scale auf letztes non-zero zurueck.
 *   set_time_scale  scale:0..4       0 nur via freeze_time; 1 = normal.
 *   dump_state      (kein Arg)       Sofort-Dump erzwingen (sonst 30 Hz).
 *   start_run       seed:uint64      Run initialisieren: RNG saeen, Level
 *                                     laden, Ticks=0, Event-Flags reset,
 *                                     Input-ID-Zaehler=0, run_id++.
 *   end_run         (kein Arg)       Run finalisieren: finaler Dump,
 *                                     Replay-Datei schreiben (wenn
 *                                     record_replay aktiv), KPI-Summe.
 *
 * Input-Queue-Event-Form fuer Kommandos:
 *   { "id": 44, "action": "cmd", "cmd": "time_step", "arg": 60 }
 *   { "id": 45, "action": "cmd", "cmd": "set_seed",  "arg": 1337 }
 *
 * Fehler-Vertrag:  Unbekanntes Kommando / Argument -> Spiel ignoriert das
 * Event, ackt es trotzdem (id zaehlt weiter), und setzt im naechsten Dump
 * "simulation.last_error": "cmd:time_step:arg_missing" (max. 64 Zeichen).
 * Der LLM sieht den Fehler im State, nie via Exception (Akzeptanz #8).
 * -------------------------------------------------------------------------*/

/* ---------------------------------------------------------------------------
 * S5  core_sim_hash  (Determinismus-Fingerabdruck)
 * ----------------------------------------------------------------------------
 * SHA256 ueber ein kanonisches Byte-Image, alle TESTAPI_HASH_INTERVAL_TICKS
 * (30) Ticks neu berechnet:
 *
 *   1. tick_count            (8 Byte LE)
 *   2. game_clock_ms         (8 Byte LE)
 *   3. RNG-State             (RNG_STATE_BYTES, exakt wie in strudelforce.h
 *                             definiert — kein eigener RNG-Zustand!)
 *   4. Player: pos_x, pos_y, vel_x, vel_y, health, state  (16.16 als
 *      uint32 LE, ints als uint32/uint64 LE)
 *   5. Entities (sortiert nach id-String, ASCII-Byte-Reihenfolge):
 *      pro Entity: id (NULL-terminiert), type, pos_x, pos_y, health, state
 *   6. Level-KPIs: enemies_killed, items_collected, current_section
 *
 *   KEIN Einfließen von:  Pointer-Werten, Zeitstempeln, Memory-Adressen,
 *   Floats (nur Fixed-Point!), GUI-Zustand, Audio.
 *
 *   Implementierung:  SHA256 ueber testapi_hash_digest() in
 *   testapi_filechan.c (Phase 1 bringt ein minimal-SHA256 mit, ~200 Zeilen,
 *   kein OpenSSL).  Hash wird als 64-zeichen Hex-String im Dump gespeichert.
 * -------------------------------------------------------------------------*/

/* ---------------------------------------------------------------------------
 * S6  Kanal-Prims  (die EINZIGE Nahtstelle zwischen Logik und Transport)
 * ----------------------------------------------------------------------------
 * Ein Kanal implementiert genau diese 4 Funktionen. Phase 1: Datei.
 * Phase 2: Winsock (gleiche Signaturen, anderes I/O).
 * -------------------------------------------------------------------------*/
typedef struct testapi_channel testapi_channel_t;

typedef int  (*testapi_chan_write_state_fn)(testapi_channel_t *ch,
                                            const char *json, size_t len);
typedef int  (*testapi_chan_read_inputs_fn)(testapi_channel_t *ch,
                                            char *buf, size_t buf_len,
                                            size_t *out_len);
typedef int  (*testapi_chan_open_fn)(testapi_channel_t *ch,
                                     const char *dir_or_endpoint);
typedef void (*testapi_chan_close_fn)(testapi_channel_t *ch);

struct testapi_channel {
    void *impl;                                   /* Kanal-interne Daten   */
    testapi_chan_open_fn        open;
    testapi_chan_close_fn       close;
    testapi_chan_write_state_fn write_state;      /* atomar!               */
    testapi_chan_read_inputs_fn read_inputs;      /* atomares Lesen        */
};

/* Phase 1:  testapi_filechan.c liefert diesen (extern, nicht inline): */
testapi_channel_t *testapi_filechan_create(void);

/* Phase 2 (#ifdef TESTAPI_WINSOCK, testapi_winsock.c): */
#ifdef TESTAPI_WINSOCK
testapi_channel_t *testapi_winsock_create(void);
#endif

/* ---------------------------------------------------------------------------
 * S7  Haupt-API  (wird von main_testapi.c + core_sim_sf.c + game_logic.c
 *     verwendet; Implementierung in testapi_filechan.c, Phase 1)
 * -------------------------------------------------------------------------*/
typedef struct testapi_ctx {
    testapi_channel_t *chan;
    uint64_t tick_count;
    uint64_t game_clock_ms;
    uint64_t seed;
    uint32_t level_id;
    uint32_t time_scale;
    uint32_t last_time_scale_nonzero;
    uint64_t last_input_id;
    uint64_t run_id;
    int      paused;
    int      active;                 /* start_run..end_run laeuft           */
    char     last_error[65];
    char     hash[65];               /* aktueller core_sim_hash (hex)       */
    /* Dump-Buffer (statisch, kein malloc im Hot-Path): */
    char     state_buf[TESTAPI_JSON_BUF_SIZE];
    char     input_buf[TESTAPI_INPUT_BUF_SIZE];
} testapi_ctx_t;

/* Init/Shutdown. dir_or_endpoint: Phase 1 = Verzeichnis (Pfad), Phase 2 =
 * "127.0.0.1:9761". Rueckgabe 0 = OK, <0 = Fehler (siehe last_error). */
int  testapi_init(testapi_ctx_t *ctx, const char *dir_or_endpoint);
void testapi_shutdown(testapi_ctx_t *ctx);

/* Pro-Simulationstick aufzurufen (Hook in core_sim_sf.c / game_logic.c).
 * Liest die Input-Queue, wendet an, zaehlt Ticks, triggert Dump + Hash. */
void testapi_tick(testapi_ctx_t *ctx);

/* Sofort-Dump (dump_state-Kommando). Rueckgabe: ms-Aufwand (Akzeptanz #7). */
uint32_t testapi_dump_state(testapi_ctx_t *ctx);

/* Kommandos (von CLI und Input-Queue-Events aufgerufen): */
int testapi_set_seed(testapi_ctx_t *ctx, uint64_t seed);
int testapi_set_level(testapi_ctx_t *ctx, uint32_t level_id);
int testapi_time_step(testapi_ctx_t *ctx, uint32_t n);
int testapi_freeze_time(testapi_ctx_t *ctx);
int testapi_unfreeze_time(testapi_ctx_t *ctx);
int testapi_set_time_scale(testapi_ctx_t *ctx, uint32_t scale);
int testapi_start_run(testapi_ctx_t *ctx, uint64_t seed, uint32_t level_id);
int testapi_end_run(testapi_ctx_t *ctx);

/* State-Export-Hook: core_sim_sf.c füllt die Struktur, testapi serialisiert.
 * Dient als einziger Datenpfad Simulation -> JSON (keine doppelte Wahrheit). */
typedef struct testapi_player_state {
    int32_t  position_x, position_y;
    uint32_t velocity_x, velocity_y;      /* 16.16 */
    uint32_t health, max_health;
    const char *state;
    const char *const *state_flags;  uint32_t state_flags_count;
    uint32_t weapon_damage, ammo;
    const char *const *inventory;    uint32_t inventory_count;
} testapi_player_state_t;

typedef struct testapi_entity_state {
    const char *id;
    const char *type;
    int32_t  position_x, position_y;
    uint32_t health;
    const char *state;
} testapi_entity_state_t;

typedef struct testapi_level_state {
    int      checkpoint_reached;
    uint32_t enemies_killed, items_collected;
    uint32_t current_section, total_sections;
} testapi_level_state_t;

typedef struct testapi_sim_snapshot {
    uint64_t tick_count, game_clock_ms, seed;
    uint32_t level_id;
    const char *biome_type;
    testapi_player_state_t player;
    testapi_level_state_t  level;
    const testapi_entity_state_t *entities; uint32_t entity_count;
    const char *const *event_types;         /* statische Typ-Liste        */
    const int      *event_triggered;        /* parallel zu event_types    */
    uint32_t event_count;
    /* Fuer S5-Hash: rohe Werte, exakt wie in der Sim gehalten */
    const void *rng_state;  size_t rng_state_bytes;
} testapi_sim_snapshot_t;

/* core_sim_sf.c ruft das pro Dump (und pro Hash-Recompute) auf: */
void testapi_export_snapshot(testapi_ctx_t *ctx,
                             const testapi_sim_snapshot_t *snap);

#ifdef __cplusplus
}
#endif
#endif /* STRUDELFORCE_TESTAPI_H */
