/* ============================================================================
 * sfx.c - STRUDELFORCE Amiga-Port: Paula SFX engine (channel 3, DMA loops)
 * ----------------------------------------------------------------------------
 * See sfx.h for the verified hardware model (HRM 3rd ed. App. A/B/C).
 *
 * Sound model per effect: a chain of segments. Each segment loops one
 * chip-RAM waveform (square or noise) at a per-tick period table (sweep)
 * or a static period, for N ticks (50 Hz frames), at a volume percentage
 * of the calibrated reference volume. Segment end -> next segment or stop.
 *
 * No division at runtime: all period tables are compile-time constants.
 * Noise uses a fixed-seed LCG (unsigned arithmetic, deterministic).
 * No malloc, no floats - Amiga-First law.
 * ============================================================================
 */
#include "support/gcc8_c_support.h"
#include "sfx.h"
#include <stdint.h>

/* ---- Custom-chip registers (offsets from $DFF000; same convention as main.c) */
#define CUSTOM_BASE   0xDFF000UL
#define REG16(off)    (*(volatile uint16_t *)(CUSTOM_BASE + (off)))

#define R_AUD3LCH     0x0D0   /* channel 3 location counter high            */
#define R_AUD3LCL     0x0D2   /* channel 3 location counter low             */
#define R_AUD3LEN     0x0D4   /* channel 3 block length (words)             */
#define R_AUD3PER     0x0D6   /* channel 3 period                           */
#define R_AUD3VOL     0x0D8   /* channel 3 volume (HRM: 7 bit, 65 levels)   */
#define R_DMACON      0x096
#define DMACON_AUD3   0x0008  /* DMA enable, audio channel 3                */

/* Volume reference reads (ThePlayer's music channels - audible by definition) */
#define R_AUD0VOL     0x0A8
#define R_AUD1VOL     0x0B8
#define R_AUD2VOL     0x0C8

/* Escape hatch: if emulator/hardware testing shows the volume scale runs
 * backwards (0 = loudest), set to 1. Calibration + DMACON gating normally
 * make this unnecessary. */
#define SFX_VOL_INVERTED 0

/* Wave bank layout in chip RAM (words = 16-bit units) */
#define WAVE_SQUARE_WORDS  1    /* one word = 2 samples (+A,-A) = 1 cycle   */
#define WAVE_NOISE_WORDS   32   /* 64 pseudo-random samples                 */
#define WAVE_BANK_WORDS    (WAVE_SQUARE_WORDS + WAVE_NOISE_WORDS)
#define SFX_CHIP_BYTES     (WAVE_BANK_WORDS * 2u + 16u)  /* +align margin   */

#define SQ_AMPLITUDE 70         /* square wave sample amplitude (+-70, weicher als +-100) */
#define NOISE_SEED   0x5EEDCAFEu /* fixed seed -> deterministic noise bank  */

extern void *sys_alloc_chip(unsigned long bytes);
extern void  sys_free_chip(void *ptr, unsigned long bytes);

/* ---- Segment description -------------------------------------------------- */
typedef struct {
    const uint16_t *pers;   /* PER per tick (sweep); NULL -> per_static     */
    uint16_t        per_static;
    uint8_t         wave;   /* 0 = square, 1 = noise                        */
    uint8_t         ticks;  /* duration in 50 Hz frames                     */
    uint8_t         vol_pct; /* volume as % of calibrated reference (0-100) */
} SfxSeg;

/* ---- Period tables (PER = 1773446/Hz - 1; f = 3546893/(2*(PER+1))) --------
 * v2 (2026-12-27): musikalisch auf A-Moll-Pentatonik abgestimmt (Konsonanz
 * gegenueber der Musik, kein "gequalter" wilder Sweep mehr):
 * A3=220 C4=262 D4=294 E4=330 G4=392 A4=440 C5=523 D5=587 E5=659 G5=784
 * A5=880 C6=1047 E6=1319 G6=1568 A6=1760 C7=2093 */
/* fire spread: 659 -> 523 Hz (E5->C5, kurzer weicher Abfall) */
static const uint16_t per_fire_spread[] = { 2690, 3390 };
/* laser: 2093 -> 587 Hz (C7->D5, absteigender Sweep) */
static const uint16_t per_fire_laser[]  = { 847, 1344, 2015, 3020 };
/* bounce boing: E6->A6->E6 */
static const uint16_t per_fire_bounce[] = { 1344, 1007, 1344 };
/* jump: A4->D5->G5 aufsteigend */
static const uint16_t per_jump[]        = { 4030, 3020, 2261 };
/* explosion: fallender Noise 784->100 Hz */
static const uint16_t per_expl[]        = { 2261, 3390, 5373, 8060, 12000 };
/* WUG charge: 220->880 Hz aufsteigend (A3->A5) */
static const uint16_t per_wug_charge[]  = { 8060, 6768, 6031, 5373, 4523, 4030,
                                            3390, 3020, 2690, 2261, 2015 };
/* game over: 784->150 Hz absteigend */
static const uint16_t per_gameover[]    = { 2261, 2690, 3390, 4523, 6031, 8060 };

/* ---- Effect definitions (segment chains) ---------------------------------- */
#define SEG_SWEEP(wave, tbl, ticks, vol)   { tbl, 0, wave, ticks, vol }
#define SEG_STATIC(wave, per, ticks, vol)  { 0, per, wave, ticks, vol }

static const SfxSeg segs_fire_spread[] = {
    SEG_SWEEP(0, per_fire_spread, 2, 45)
};
static const SfxSeg segs_fire_laser[] = {
    SEG_SWEEP(0, per_fire_laser, 4, 50)
};
static const SfxSeg segs_fire_bounce[] = {
    SEG_SWEEP(0, per_fire_bounce, 3, 45)
};
static const SfxSeg segs_jump[] = {
    SEG_SWEEP(0, per_jump, 3, 40)
};
static const SfxSeg segs_hit[] = {
    SEG_STATIC(1, 400, 2, 55)     /* heller Noise-Hiss (~8.9 kHz Rate) */
};
static const SfxSeg segs_hit_tank[] = {
    SEG_STATIC(1, 900, 3, 65)     /* dunkler Noise (~3.9 kHz Rate)     */
};
static const SfxSeg segs_explosion[] = {
    SEG_SWEEP(1, per_expl, 5, 70)
};
static const SfxSeg segs_crystal[] = {
    SEG_STATIC(0, 1130, 2, 40),   /* 1568 Hz (G6) */
    SEG_STATIC(0, 847,  3, 32)    /* 2093 Hz (C7) - Decay */
};
static const SfxSeg segs_pickup[] = {
    SEG_STATIC(0, 3390, 2, 40),   /* 523 Hz (C5)  */
    SEG_STATIC(0, 2690, 2, 36),   /* 659 Hz (E5)  */
    SEG_STATIC(0, 2261, 3, 32)    /* 784 Hz (G5) - Decay */
};
static const SfxSeg segs_chest[] = {
    SEG_STATIC(0, 4523, 3, 45),   /* 392 Hz (G4) */
    SEG_STATIC(0, 3390, 3, 42),   /* 523 Hz     */
    SEG_STATIC(0, 2690, 3, 40),   /* 659 Hz     */
    SEG_STATIC(0, 2261, 5, 38)    /* 784 Hz - Decay */
};
static const SfxSeg segs_wug_charge[] = {
    SEG_SWEEP(0, per_wug_charge, 11, 50)
};
static const SfxSeg segs_gameover[] = {
    SEG_SWEEP(0, per_gameover, 6, 55)
};
static const SfxSeg segs_victory[] = {
    SEG_STATIC(0, 4523, 3, 45),
    SEG_STATIC(0, 3390, 3, 42),
    SEG_STATIC(0, 2690, 3, 40),
    SEG_STATIC(0, 2261, 3, 38),
    SEG_STATIC(0, 2261, 7, 35)    /* lange finale Note */
};
static const SfxSeg segs_menu_move[] = {
    SEG_STATIC(0, 1130, 1, 30)    /* 1568 Hz (G6) Blip */
};
static const SfxSeg segs_menu_ok[] = {
    SEG_STATIC(0, 1344, 1, 35),   /* 1319 Hz (E6) */
    SEG_STATIC(0, 847,  2, 30)    /* 2093 Hz (C7) */
};

typedef struct { const SfxSeg *segs; uint8_t nsegs; } SfxDef;

static const SfxDef sfx_defs[SFX_COUNT] = {
    { 0, 0 },                                /* SFX_NONE */
    { segs_fire_spread, 1 },
    { segs_fire_laser,  1 },
    { segs_fire_bounce, 1 },
    { segs_jump,        1 },
    { segs_hit,         1 },
    { segs_hit_tank,    1 },
    { segs_explosion,   1 },
    { segs_crystal,     2 },
    { segs_pickup,      3 },
    { segs_chest,       4 },
    { segs_wug_charge,  1 },
    { segs_gameover,    1 },
    { segs_victory,     5 },
    { segs_menu_move,   1 },
    { segs_menu_ok,     2 }
};

/* ---- Engine state ---------------------------------------------------------- */
static uint16_t *s_chip;        /* wave bank in chip RAM (word aligned)  */
static unsigned long s_chip_bytes;
static const SfxSeg *s_segs;
static uint8_t  s_nsegs, s_seg, s_t, s_active;
static uint16_t s_vol_seen;     /* sticky max of music-channel volumes   */
static uint16_t s_vol_ref;      /* calibrated reference (default 48)     */

/* ---- Volume ---------------------------------------------------------------- */
/* Calibrate from ThePlayer's channels: readable per HRM, audible by proof
 * (the music works). Sticky max across ticks catches the loudest value the
 * replayer ever writes; before that, a safe mid default (48/64). */
static void sfx_calibrate(void)
{
    uint16_t v = REG16(R_AUD0VOL) & 0x7F;
    uint16_t w = REG16(R_AUD1VOL) & 0x7F;
    uint16_t x = REG16(R_AUD2VOL) & 0x7F;
    if (w > v) v = w;
    if (x > v) v = x;
    if (v > s_vol_seen) s_vol_seen = v;
    if (s_vol_seen > 64) s_vol_seen = 64;   /* clamp HRM 7-bit range */
    s_vol_ref = s_vol_seen ? s_vol_seen : 48;
}

static void sfx_set_vol(uint8_t pct)
{
    uint16_t v;
    sfx_calibrate();
    /* (ref * pct) / 100 - max 64*100 = 6400, fits 16 bit; divuw = 68000 DIVU */
    v = (uint16_t)divuw((uint32_t)((uint32_t)s_vol_ref * (uint32_t)pct), 100);
#if SFX_VOL_INVERTED
    v = (uint16_t)(64 - (v > 64 ? 64 : v));
#endif
    if (v > 64) v = 64;
    REG16(R_AUD3VOL) = v;
}

/* ---- Wave bank generation (deterministic) ---------------------------------- */
static void sfx_gen_waves(void)
{
    uint32_t lcg = NOISE_SEED;
    int i;
    /* Square: one word = high byte +A, low byte -A (high byte first per HRM
     * 8-bit mode; signed two's complement, full scale would be +-127) */
    s_chip[0] = (uint16_t)(((SQ_AMPLITUDE) << 8) |
                           ((uint16_t)(-(int)SQ_AMPLITUDE) & 0xFF));
    for (i = 0; i < WAVE_NOISE_WORDS; i++) {
        int16_t hi, lo;
        lcg = lcg * 1103515245u + 12345u;
        hi = (int16_t)((int)((lcg >> 16) % 121u) - 60);   /* -60..+60 (weicher) */
        lcg = lcg * 1103515245u + 12345u;
        lo = (int16_t)((int)((lcg >> 16) % 121u) - 60);
        s_chip[WAVE_SQUARE_WORDS + i] =
            (uint16_t)(((uint16_t)hi << 8) | ((uint16_t)lo & 0xFF));
    }
}

/* ---- Playback ---------------------------------------------------------------- */
static void sfx_apply_seg(void)
{
    const SfxSeg *g = &s_segs[s_seg];
    uint32_t addr;
    uint16_t len;

    /* Guaranteed silence while re-arming: DMA off, then program, then on. */
    REG16(R_DMACON) = (uint16_t)(REG16(R_DMACON) & (uint16_t)~DMACON_AUD3);

    addr = (uint32_t)(uintptr_t)(s_chip + (g->wave ? WAVE_SQUARE_WORDS : 0));
    len  = (uint16_t)(g->wave ? WAVE_NOISE_WORDS : WAVE_SQUARE_WORDS);

    REG16(R_AUD3LCH) = (uint16_t)((addr >> 16) & 0x1Fu);
    REG16(R_AUD3LCL) = (uint16_t)(addr & 0xFFFFu);
    REG16(R_AUD3LEN) = len;
    REG16(R_AUD3PER) = g->pers ? g->pers[0] : g->per_static;
    sfx_set_vol(g->vol_pct);

    REG16(R_DMACON) = (uint16_t)(REG16(R_DMACON) | DMACON_AUD3);
}

static void sfx_stop(void)
{
    /* DMACON gating = silence under ANY volume interpretation. */
    REG16(R_DMACON) = (uint16_t)(REG16(R_DMACON) & (uint16_t)~DMACON_AUD3);
    s_active = 0;
}

void sfx_init(void)
{
    void *mem;
    s_active = 0;
    s_seg = 0;
    s_t = 0;
    s_nsegs = 0;
    s_segs = 0;
    s_vol_seen = 0;
    s_vol_ref = 48;

    mem = sys_alloc_chip(SFX_CHIP_BYTES);
    if (!mem) return;                       /* no chip RAM -> silent, no crash */
    s_chip = (uint16_t *)(((uintptr_t)mem + 1u) & ~1u);  /* word align */
    s_chip_bytes = SFX_CHIP_BYTES;
    sfx_gen_waves();

    /* Channel 3 idle + DMA off until first sfx_play(). */
    REG16(R_AUD3VOL) = 0;
    REG16(R_DMACON) = (uint16_t)(REG16(R_DMACON) & (uint16_t)~DMACON_AUD3);
}

void sfx_play(SfxId id)
{
    const SfxDef *d;
    if (!s_chip) return;                   /* not initialized -> ignore */
    if ((int)id <= SFX_NONE || (int)id >= SFX_COUNT) return;
    d = &sfx_defs[id];
    if (!d->segs || !d->nsegs) return;
    s_segs = d->segs;
    s_nsegs = d->nsegs;
    s_seg = 0;
    s_t = 0;
    s_active = 1;
    sfx_apply_seg();
}

void sfx_tick(void)
{
    const SfxSeg *g;
    if (!s_active) return;
    g = &s_segs[s_seg];
    s_t++;
    if (s_t >= g->ticks) {
        s_seg++;
        if (s_seg >= s_nsegs) { sfx_stop(); return; }
        s_t = 0;
        sfx_apply_seg();
    } else if (g->pers) {
        REG16(R_AUD3PER) = g->pers[s_t];   /* live sweep */
    }
}

void sfx_shutdown(void)
{
    sfx_stop();
    if (s_chip) {
        sys_free_chip((void *)s_chip, s_chip_bytes);
        s_chip = 0;
    }
}
