/* sid_player.h - PSID-Player: 6502-Emulation + 3-Stimmen-SID-Synth (C89, ohne Float, ohne malloc).
 * Oracle: tools/sid_oracle.py (gleiche CPU-Logik, SID-Write-Trace).
 * Hinweis: Dezimalmodus (D-Flag) wird binaer behandelt (Turrican nutzt ihn nicht kritisch). */
#ifndef SID_PLAYER_H
#define SID_PLAYER_H
#include <stdint.h>

typedef struct {
    uint8_t  mem[65536];
    uint16_t pc;
    uint8_t  a, x, y, sp, c, z, i, d, v, n;
    uint32_t cycles;
    uint16_t init_addr, play_addr;
    uint8_t  songs, start_song;
    uint8_t  reg[32];                 /* SID-Register $D400-$D41C */
    /* Synth */
    uint32_t acc[3];                  /* 24-Bit Phasenakku */
    uint32_t noise[3];                /* LFSR 23 Bit */
    int32_t  env[3];                  /* 16.16, 0..255<<16 */
    uint8_t  egstate[3];              /* 0=release 1=attack 2=decay/sustain */
    uint8_t  gate_prev[3];
    int32_t  flt_lo, flt_bp;
    uint32_t rate;
    uint32_t tick_frac;               /* Akku fuer 50-Hz-Play-Aufruf */
    uint32_t sid_writes;              /* Debug/Oracle-Vergleich */
    uint32_t trace_hash;              /* FNV-1a ueber (reg<<8|val) */
    int      error;                   /* != 0: illegaler Opcode */
} SidPlayer;

int      sid_player_load(SidPlayer *p, const uint8_t *buf, uint32_t size);   /* 0 = ok */
int      sid_player_start(SidPlayer *p, int song, uint32_t rate);           /* song 1-basiert, 0 = Default */
uint32_t sid_player_render(SidPlayer *p, int16_t *out, uint32_t frames);    /* mono S16 */
void     sid_player_run_frame(SidPlayer *p);                                 /* nur CPU (Oracle-Test) */

#endif

