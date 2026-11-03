/* sid_rendertest.c - SID-Standalone-Render mit WAV-Export (t_5c8fce8f).
 * Usage: sid_rendertest [file.sid] [song] [seconds] [out.wav]
 * Default: ref/Turrican_1.sid 1 5 sid_turrican1.wav
 * Beweisliefrierung: Peak/RMS/Non-Zero der gerenderten Samples (16574 Hz Mono S16).
 * Die WAV muss nachweislich NICHT stumm sein (Peak > 0). */
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "sid_player.h"

#define MAX_SECS   10
#define RATE       16574u
#define OUT_FRAMES (RATE * MAX_SECS)

static SidPlayer p;
static uint8_t   buf[70000];
static int16_t   out[OUT_FRAMES];

static void put32(FILE *f, uint32_t v) { int i; for (i = 0; i < 4; i++) fputc((int)(v >> (8 * i)), f); }
static void put16(FILE *f, uint16_t v) { int i; for (i = 0; i < 2; i++) fputc((int)(v >> (8 * i)), f); }

static int write_wav(const char *path, const int16_t *d, uint32_t frames, uint32_t rate)
{
    uint32_t bytes = frames * 2u;
    FILE *f = fopen(path, "wb");
    int i;
    if (!f) return -1;
    fputc('R', f); fputc('I', f); fputc('F', f); fputc('F', f);
    put32(f, 36 + bytes);
    fputc('W', f); fputc('A', f); fputc('V', f); fputc('E', f);
    fputc('f', f); fputc('m', f); fputc('t', f); fputc(' ', f);
    put32(f, 16);
    put16(f, 1);            /* PCM */
    put16(f, 1);            /* Mono */
    put32(f, rate);
    put32(f, rate * 2u);    /* byte rate */
    put16(f, 2);            /* block align */
    put16(f, 16);           /* bits/sample */
    fputc('d', f); fputc('a', f); fputc('t', f); fputc('a', f);
    put32(f, bytes);
    for (i = 0; i < (int)frames; i++) {
        fputc((int)(d[i] & 0xFF), f);
        fputc((int)((d[i] >> 8) & 0xFF), f);
    }
    fclose(f);
    return 0;
}

int main(int argc, char **argv)
{
    const char *sid_path = "ref/Turrican_1.sid";
    const char *wav_path = "sid_turrican1.wav";
    int song = 1, secs = 5, i;
    uint32_t frames = 0;
    int32_t minv, maxv, peak, nonzero, rms;
    double sumsq;

    if (argc > 1) sid_path = argv[1];
    if (argc > 2) song = atoi(argv[2]);
    if (argc > 3) { secs = atoi(argv[3]); if (secs < 1) secs = 1; if (secs > MAX_SECS) secs = MAX_SECS; }
    if (argc > 4) wav_path = argv[4];

    {
        FILE *f = fopen(sid_path, "rb");
        int n;
        if (!f) { printf("Cannot open %s\n", sid_path); return 1; }
        n = (int)fread(buf, 1, sizeof(buf), f);
        fclose(f);
        if (sid_player_load(&p, buf, (uint32_t)n) != 0) { printf("Load err\n"); return 2; }
    }
    if (sid_player_start(&p, song, RATE) != 0) { printf("Start err\n"); return 3; }
    frames = (uint32_t)secs * RATE;
    sid_player_render(&p, out, frames);

    minv = 0x7FFFFFFF; maxv = 0; nonzero = 0; sumsq = 0.0;
    for (i = 0; i < (int)frames; i++) {
        int32_t v = out[i];
        if (v < minv) minv = v;
        if (v > maxv) maxv = v;
        if (v != 0) nonzero++;
        sumsq += (double)v * (double)v;
    }
    peak = (maxv > -minv) ? maxv : -minv;
    rms = (int32_t)(sqrt(sumsq / (double)frames) + 0.5);

    printf("%s song=%d (%d sec): min=%d, max=%d, peak=%d, rms=%d, non_zero=%d/%u, "
           "sid_writes=%u, reg18(vol)=%d\n",
           sid_path, song, secs, (int)minv, (int)maxv, (int)peak, (int)rms,
           (int)nonzero, (unsigned)frames, p.sid_writes, p.reg[0x18]);
    if (peak <= 0) { printf("FAIL: Output STUMM\n"); return 4; }

    if (write_wav(wav_path, out, frames, RATE) != 0) {
        printf("FAIL: WAV-Write %s\n", wav_path);
        return 5;
    }
    printf("WAV written: %s (%u frames, %u Hz mono s16)\n", wav_path, frames, RATE);
    return 0;
}

