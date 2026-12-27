/* ============================================================================
 * sfx.h - STRUDELFORCE Amiga-Port: Paula SFX engine (channel 3)
 * ----------------------------------------------------------------------------
 * Hardware-verified design (Amiga Hardware Reference Manual 3rd ed.,
 * Appendix A/B/C, cross-checked against ThePlayer 6.1a binary and the
 * NanoMig HRM-conformance suite):
 *
 *   AUD3BASE = $DFF0D0:
 *     +$00 AUD3LCH  location counter HIGH (chip-RAM address bits, OCS: 3 bit)
 *     +$02 AUD3LCL  location counter LOW  (address bits 15:0)
 *     +$04 AUD3LEN  block length in 16-bit WORDS (DMA restarts here)
 *     +$06 AUD3PER  period: sample interval; f = 3546893 / (2*(PER+1)) Hz
 *                   for a 2-sample-per-cycle square wave (ProTracker table:
 *                   PER 213 -> 8287 Hz, verified)
 *     +$08 AUD3VOL  volume, HRM: 7 bit / 65 levels (Table 5-9, p.163)
 *     +$0A AUD3DAT  data (8-bit mode: high byte first, 2 samples per word,
 *                   signed -128..+127)
 *
 * Playback model: 8-bit DMA waveform loop. The chip-RAM wave bank holds a
 * 1-word square (+A/-A) and a 32-word pseudo-random noise block (fixed-seed
 * LCG -> deterministic). Hardware DMA loops the LEN-word block until the
 * channel is stopped; on/off gating uses DMACON bit 3 (AUD3 DMA enable),
 * whose semantics are unambiguous - so silence is guaranteed under ANY
 * volume-register interpretation.
 *
 * Volume calibration: ThePlayer's active music channels prove audible VOL
 * values at runtime (registers are readable per HRM). sfx mirrors the
 * sticky-max of AUD0/1/2VOL, scaled per effect. If an emulator/hardware test
 * shows inverted behavior, flip SFX_VOL_INVERTED in sfx.c.
 *
 * Determinism (Iron Law 1): the engine only READS GameState, never writes.
 * The simulation stays bit-identical with or without SFX.
 *
 * Build: amiga/ (m68k-amiga-elf-gcc, -nostdlib). Linked via Makefile.
 * ============================================================================
 */
#ifndef SFX_H
#define SFX_H

typedef enum {
    SFX_NONE = 0,
    SFX_FIRE_SPREAD,   /* spread shot: quick descending blip          */
    SFX_FIRE_LASER,    /* laser: sharp 2500->600 Hz sweep             */
    SFX_FIRE_BOUNCE,   /* bounce 2.0: FM-pluck boing                  */
    SFX_JUMP,          /* jump: rising 400->800 Hz                    */
    SFX_HIT,           /* player/enemy hit: bright noise burst        */
    SFX_HIT_TANK,      /* heavy hit: dark noise burst                 */
    SFX_EXPLOSION,     /* kill: falling-pitch noise                   */
    SFX_CRYSTAL,       /* crystal pickup: two-tone ding               */
    SFX_PICKUP,        /* level up / pickup arpeggio                  */
    SFX_CHEST,         /* great-bath chest fanfare                    */
    SFX_WUG_CHARGE,    /* WUG laser telegraph: 200->3000 Hz rising    */
    SFX_GAMEOVER,      /* game over: descending dirge                 */
    SFX_VICTORY,       /* victory fanfare                             */
    SFX_MENU_MOVE,     /* menu cursor move blip                       */
    SFX_MENU_OK,       /* menu confirm two-tone                       */
    SFX_COUNT
} SfxId;

/* Allocate + generate the chip-RAM wave bank, silence channel 3.
 * Call AFTER sys_take()/DMACON init (needs chip RAM + custom registers). */
void sfx_init(void);

/* Start/override the one-shot voice (single voice: latest event wins). */
void sfx_play(SfxId id);

/* Advance the effect by one 50 Hz tick (call s_dt times per frame,
 * right after the p61_music() loop). Handles sweeps + segment chains. */
void sfx_tick(void);

/* Stop playback and free the chip-RAM wave bank. Call before sys_free(). */
void sfx_shutdown(void);

#endif /* SFX_H */