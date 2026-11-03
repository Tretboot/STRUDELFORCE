/* sid_hashtest.c - Trace-Hash des SID-Players (gegen tools/sid_oracle.py).
 * Usage: sid_hashtest file.sid [song] [frames] */
#include <stdio.h>
#include <stdlib.h>
#include "sid_player.h"

static SidPlayer g_p;

int main(int argc, char **argv)
{
    FILE *f; static uint8_t buf[70000]; size_t n; int song, frames, k;
    if (argc < 2) return 2;
    f = fopen(argv[1], "rb"); if (!f) return 3;
    n = fread(buf, 1, sizeof(buf), f); fclose(f);
    song = argc > 2 ? atoi(argv[2]) : 1;
    frames = argc > 3 ? atoi(argv[3]) : 500;
    if (sid_player_load(&g_p, buf, (uint32_t)n)) return 4;
    g_p.rate = 44100;
    /* Start ohne Synth: init + N play-Frames, Hash ueber Writes der Play-Frames */
    g_p.mem[0xFFFF] = 0x60; g_p.sp = 0xFF; g_p.trace_hash = 2166136261u;
    sid_player_start(&g_p, song, 44100);
    g_p.trace_hash = 2166136261u; g_p.sid_writes = 0;
    for (k = 0; k < frames; k++) sid_player_run_frame(&g_p);
    printf("%s song=%d frames=%d sid-writes=%u hash=%08X err=%d\n", argv[1], song, frames,
           (unsigned)g_p.sid_writes, (unsigned)g_p.trace_hash, g_p.error);
    return 0;
}

