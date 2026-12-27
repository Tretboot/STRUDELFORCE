/*
 * ============================================================================
 *  STRUDELFORCE // drift_test.c   (KIWI Workload A — Qwen 27B FP8, 2026-11-04)
 * ----------------------------------------------------------------------------
 *  16.16 Fixed-Point Drift-Test: Referenz-Run (ALT: SF_TICK_FRAC=1311) vs.
 *  Test-Run (FIX: 1342177 >> 26) ueber 10.000 Ticks (200 s @ 50 Hz).
 *
 *  SELBSTSTAENDIG: eigene main(), keine Projekt-Symbole, keine Stubs noetig.
 *  C89, nur <stdio.h> + <stdint.h>. Null float/double/sin/malloc (Test ist
 *  reine Ganzzahl-Mathematik — Amiga-First-Gesetz).
 *
 *  BUILD (MSVC):   cl /nologo /W3 /std:c89 drift_test.c
 *  BUILD (gcc):    gcc -std=c89 -O2 -o drift_test drift_test.c
 *  LAUF:           drift_test        (Exit 0 = PASS, 1 = FAIL)
 *
 *  METHODE:
 *   - x ist fix16_t (int32_t), Start x0 = 640 px (World-Mitte, 16.16).
 *   - Pro Tick: x += step(vx), mit exakt der Arithmetik aus core_sim_sf.c
 *     (int64-Produkt, arithmetischer Rechts-Shift, int32-Trunkierung):
 *        step_ALT(v) = (int32)((int64)v * 1311    >> 16)   [unmodifiziert]
 *        step_FIX(v) = (int32)((int64)v * 1342177 >> 26)   [Fix]
 *   - Ideal (ohne Trunkierung): x_ideal(t+1) = x0 + vx*(t+1)/50 (64-bit exakt),
 *     gemessen NACH dem Step (Semantik = Python-Oracle, bit-exakt verifiziert).
 *   - Gemessen: max |x - x_ideal| ueber alle Ticks, pro vx.
 *   - vx-Klassen: alle Sim-Relevanz-Geschwindigkeiten in beide Richtungen
 *     (Spieler 160, Gegner 20/40/60, Bullets 240/320/480 px/s). Negative Werte
 *     pruefen die Rundung des arithmetischen Rechts-Shifts.
 *
 *  AKZEPTANZ (Brief: "Drift ~0 innerhalb Simulationsgenauigkeit"):
 *   PASS  wenn  max|FIX-ideal| <= 10000 ulp  (0.153 px ueber 200 s)
 *     UND  max|FIX-ideal| <= max|ALT-ideal| / 10
 *   (1 ulp = 1/65536 px = 0.0156 px)
 * ============================================================================ */
#include <stdio.h>
#include <stdint.h>

#define TICKS         10000
#define X0_PX         640

/* ALT (unmodifiziert): core_sim_sf.c vor dem Fix */
static int32_t step_alt(int32_t v) { return (int32_t)(((int64_t)v * 1311) >> 16); }
/* FIX: mirrors sf_tick_step(), including symmetric truncation toward zero. */
static int32_t step_fix(int32_t v)
{
    int64_t product = (int64_t)v * 1342177;
    if (product < 0) return (int32_t)(-((-product) >> 26));
    return (int32_t)(product >> 26);
}

/* vx in px/s -> 16.16 */
static int32_t f16(int v) { return (int32_t)((int64_t)v * 65536); }

/* |ulp| -> "px.nnnn" als vier Ganzzahlfelder (Float-frei) */
static void px10k(int32_t ulp_abs, int32_t *p, int32_t *f)
{
    int32_t t = (int32_t)(((int64_t)ulp_abs * 10000) / 65536);
    *p = t / 10000;
    *f = t % 10000;
}

typedef struct { int vx_px; const char *name; } Case;

int main(void)
{
    static const Case cases[] = {
        { 160, "Spieler (SF_WALK_SPEED)" },
        {-160, "Spieler links" },
        {  20, "Gegner voxel-golem" },
        { -20, "Gegner links 20" },
        {  40, "Gegner grunt" },
        { -40, "Gegner links 40" },
        {  60, "Gegner flyer" },
        { -60, "Gegner links 60" },
        { 240, "Bullet surround" },
        {-240, "Bullet links 240" },
        { 320, "Bullet bounce" },
        {-320, "Bullet links 320" },
        { 480, "Bullet laser" },
        {-480, "Bullet links 480" },
    };
    int n = (int)(sizeof cases / sizeof cases[0]);
    int i, fail = 0;

    printf("=== STRUDELFORCE drift_test — 16.16 Fixed-Point, %d Ticks (200 s @ 50 Hz) ===\n", TICKS);
    printf("x0 = %d px, vx konstant | Referenz=ALT (1311>>16), Test=FIX (1342177>>26)\n", X0_PX);
    printf("Ideal: x0 + vx*(t+1)/50 in exakter 64-Bit-Arithmetik (bit-exakte Replikation der C-Mathematik)\n\n");

    for (i = 0; i < n; ++i) {
        const Case *c = &cases[i];
        int32_t vx    = f16(c->vx_px);
        int64_t x0    = (int64_t)X0_PX * 65536;
        int64_t x_a = x0, x_f = x0, m_a = 0, m_f = 0, t;
        int64_t d_a, d_f;
        int32_t e_d32, d_abs;
        int32_t ap, af, fp, ff, dp, df;
        int ok;

        for (t = 0; t < TICKS; ++t) {
            x_a += step_alt(vx);
            x_f += step_fix(vx);
            /* Semantik = Python-Oracle (bit-exakt verifiziert 2026-11-04):
             * Messung NACH dem Step gegen Ideal bei Zeit t+1:
             *   ideal_{t+1} = x0 + vx*(t+1)/50   (exakt 64-bit) */
            {
                int64_t ideal_t1 = x0 + (int64_t)vx * (t + 1) / 50;
                d_a = x_a - ideal_t1; if (d_a < 0) d_a = -d_a;
                d_f = x_f - ideal_t1; if (d_f < 0) d_f = -d_f;
                if (d_a > m_a) m_a = d_a;
                if (d_f > m_f) m_f = d_f;
            }
        }
        e_d32 = (int32_t)(x_a - x_f);
        d_abs = e_d32 < 0 ? -e_d32 : e_d32;
        px10k((int32_t)m_a, &ap, &af);
        px10k((int32_t)m_f, &fp, &ff);
        px10k(d_abs, &dp, &df);
        ok = ((int32_t)m_f <= 10000) && ((m_f * 10) <= m_a);

        printf("%-24s vx=%4d px/s | max|ALT-ideal|=%7d ulp (%d.%04d px) | "
               "max|FIX-ideal|=%7d ulp (%d.%04d px) | ALT-FIX(end)=%7d ulp (%d.%04d px) | %s\n",
               c->name, c->vx_px,
               (int32_t)m_a, ap, af,
               (int32_t)m_f, fp, ff,
               d_abs, dp, df,
               ok ? "PASS" : "FAIL");
        if (!ok) fail = 1;
    }

    printf("\nAKZEPTANZ: max|FIX-ideal| <= 10000 ulp (0.153 px) UND <= ALT/10\n");
    printf("ERGEBNIS: %s\n", fail ? "FAIL" : "PASS");
    return fail;
}
