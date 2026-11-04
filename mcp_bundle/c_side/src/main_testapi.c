/* ============================================================================
 * STRUDELFORCE — TESTAPI Main (Headless)
 * ----------------------------------------------------------------------------
 * src/main_testapi.c
 *
 * Thin-Wrapper, der die Core-Sim (core_sim.h / core_sim_sf.c) OHNE
 * main_pc.c / gui_main.c lauffähig macht.  Kein GUI, kein Audio, keine
 * Asset-Header — nur Sim + TestAPI-Dateikanal.
 *
 * CLI-Args (Phase D.3 Smoke-Test):
 *   strudelforce_testapi.exe --seed 42 --frames 300 --state-dump out/state_0299.json
 *   strudelforce_testapi.exe --seed 1337 --frames 600 --level 2
 *
 *   --seed N           RNG-Seed (default 42)
 *   --frames N         exakt N Ticks simulieren (default 0 = interactive loop)
 *   --state-dump PFAD  finalen State als JSON an PFAD schreiben (optional)
 *   --level N          Level-ID (default 0, level_data.h = Quelle der Wahrheit)
 *   --state-dir DIR    TestAPI-Kanal-Verzeichnis (default ".")
 *   --help             diese Hilfe
 *
 * Exit-Codes:
 *   0 = OK (alle Frames gesimuliert, Dump geschrieben)
 *   1 = CLI-Fehler
 *   2 = Sim-Initialisierung fehlgeschlagen
 *   3 = Dump-Fehler
 *
 * Build (Phase D.2, build_msvc.bat Ziel "testapi"):
 *   main_testapi.c + core_sim_sf.c + game_logic.c + testapi_filechan.c
 *   OHNE gui_main.c / Audio / Asset-Objekte → strudelforce_testapi.exe
 * -------------------------------------------------------------------------*/
#include "testapi.h"
#include "core_sim.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#  include <direct.h>
#  define TESTAPI_MKDIR(p) (_mkdir(p) == 0 || 1)
#else
#  include <sys/stat.h>
#  define TESTAPI_MKDIR(p) (mkdir(p, 0755) == 0 || 1)
#endif

static void print_help(const char *argv0)
{
    printf("STRUDELFORCE TestAPI (headless core-sim)\n");
    printf("Usage: %s --seed N --frames N [--state-dump PFAAD] [--level N]\n", argv0);
    printf("  --seed N           RNG-Seed (default 42)\n");
    printf("  --frames N         exakt N Ticks (default 0 = interactive)\n");
    printf("  --state-dump PFAAD finalen State als JSON nach PFAAD\n");
    printf("  --level N          Level-ID (default 0)\n");
    printf("  --state-dir DIR    TestAPI-Kanal-Verzeichnis (default \".\")\n");
}

int main(int argc, char **argv)
{
    uint64_t seed = 42;
    uint32_t frames = 0;
    uint32_t level = 0;
    const char *state_dump = NULL;
    const char *state_dir = ".";

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--help") == 0) { print_help(argv[0]); return 0; }
        else if (strcmp(argv[i], "--seed") == 0 && i + 1 < argc)
            seed = strtoull(argv[++i], NULL, 0);
        else if (strcmp(argv[i], "--frames") == 0 && i + 1 < argc)
            frames = (uint32_t)strtoul(argv[++i], NULL, 0);
        else if (strcmp(argv[i], "--level") == 0 && i + 1 < argc)
            level = (uint32_t)strtoul(argv[++i], NULL, 0);
        else if (strcmp(argv[i], "--state-dump") == 0 && i + 1 < argc)
            state_dump = argv[++i];
        else if (strcmp(argv[i], "--state-dir") == 0 && i + 1 < argc)
            state_dir = argv[++i];
        else {
            fprintf(stderr, "Unbekanntes Argument: %s\n", argv[i]);
            print_help(argv[0]);
            return 1;
        }
    }

    /* 1) Verzeichnis sicherstellen (state.json / input_queue.json leben dort) */
    if (!TESTAPI_MKDIR(state_dir)) {
        /* Existiert vermutlich schon — nicht fatal. */
    }

    /* 2) TestAPI-Kanal initialisieren */
    static testapi_ctx_t ctx;
    if (testapi_init(&ctx, state_dir) != 0) {
        fprintf(stderr, "FATAL: testapi_init fehlgeschlagen (%s)\n",
                ctx.last_error);
        return 2;
    }

    /* 3) Core-Sim initialisieren (core_sim.h — exakte Init-Sequenz steht in
     *    core_sim.h; kiwi bestätigt die Signatur im Snapshot).
     *    Fallback-Stub, falls die Headless-Init noch fehlt:  Hook-Name
     *    testapi_hook_load_level() wird von core_sim_sf.c implementiert. */
    if (core_sim_init_headless((unsigned)seed) != 0) {
        fprintf(stderr, "FATAL: core_sim_init_headless(seed=%llu) fehlgeschlagen\n",
                (unsigned long long)seed);
        testapi_shutdown(&ctx);
        return 2;
    }

    /* 4) Run starten:  Seed-Isolation + Level-Load (level_data.h) */
    testapi_start_run(&ctx, seed, level);

    /* 5) Simulation:
     *    --frames N  →  exakt N Ticks, deterministisch, dann finaler Dump.
     *    --frames 0  →  50 Hz-Loop (20 ms), bis die Input-Queue ein
     *                   end_run schickt (MCP-Modus; der Poller steuert
     *                   time_step/freeze). */
    if (frames > 0) {
        for (uint32_t i = 0; i < frames; i++)
            testapi_tick(&ctx);
        testapi_end_run(&ctx);
    } else {
        /* Interactive-Loop:  50 Hz real (20 ms).  Bewusst so einfach wie
         * möglich — der Determinismus kommt aus time_step(n), nicht aus
         * diesem Loop. */
        for (;;) {
            testapi_tick(&ctx);
            if (!ctx.active) break;   /* end_run via Input-Queue */
#ifdef _WIN32
            Sleep(20);
#else
            struct timespec ts = { 0, 20 * 1000 * 1000 };
            nanosleep(&ts, NULL);
#endif
        }
    }

    /* 6) Optional:  finalen State-Dump an expliziten PFAD schreiben
     *    (Phase D.3: --state-dump out/state_0299.json). */
    if (state_dump) {
        FILE *f = fopen(state_dump, "wb");
        if (!f) {
            fprintf(stderr, "FATAL: kann %s nicht schreiben\n", state_dump);
            testapi_shutdown(&ctx);
            return 3;
        }
        /* Dump neu erzeugen, damit er den FINALEN Zustand zeigt. */
        testapi_dump_state(&ctx);
        size_t len = strlen(ctx.state_buf);
        if (len && fwrite(ctx.state_buf, 1, len, f) != len) {
            fclose(f);
            fprintf(stderr, "FATAL: Write-Error bei %s\n", state_dump);
            testapi_shutdown(&ctx);
            return 3;
        }
        fclose(f);
        printf("OK: %u Ticks, seed=%llu, level=%u → %s\n",
               (unsigned)ctx.tick_count, (unsigned long long)ctx.seed,
               (unsigned)ctx.level_id, state_dump);
    } else {
        printf("OK: %u Ticks, seed=%llu, level=%u (state.json in %s)\n",
               (unsigned)ctx.tick_count, (unsigned long long)ctx.seed,
               (unsigned)ctx.level_id, state_dir);
    }

    testapi_shutdown(&ctx);
    return 0;
}
