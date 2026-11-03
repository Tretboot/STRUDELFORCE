/* sid_player.c - siehe sid_player.h */
#include <string.h>
#include "sid_player.h"

#define PAL_CLK 985248u

static void sid_write(SidPlayer *p, unsigned r, uint8_t v)
{
    p->reg[r] = v;
    p->sid_writes++;
    p->trace_hash = (p->trace_hash ^ (uint32_t)((r << 8) | v)) * 16777619u;
}

static uint8_t rd(SidPlayer *p, uint16_t a)
{
    if (a == 0xD012) return (uint8_t)((p->cycles >> 6) & 0xFF);
    return p->mem[a];
}
static void wr(SidPlayer *p, uint16_t a, uint8_t v)
{
    p->mem[a] = v;
    if (a >= 0xD400 && a <= 0xD41C) sid_write(p, a - 0xD400u, v);
}
static uint8_t f8(SidPlayer *p) { return rd(p, p->pc++); }
static uint16_t f16(SidPlayer *p) { uint16_t lo = f8(p); return (uint16_t)(lo | (f8(p) << 8)); }
static void push(SidPlayer *p, uint8_t v) { p->mem[0x100 + p->sp] = v; p->sp--; }
static uint8_t pull(SidPlayer *p) { p->sp++; return p->mem[0x100 + p->sp]; }
static uint8_t nz(SidPlayer *p, unsigned v) { v &= 0xFF; p->z = (v == 0); p->n = (uint8_t)(v >> 7); return (uint8_t)v; }
static uint8_t getp(SidPlayer *p, int b)
{
    return (uint8_t)(p->c | p->z << 1 | p->i << 2 | p->d << 3 | b << 4 | 0x20 | p->v << 6 | p->n << 7);
}
static void setp(SidPlayer *p, uint8_t v)
{
    p->c = v & 1; p->z = (v >> 1) & 1; p->i = (v >> 2) & 1; p->d = (v >> 3) & 1;
    p->v = (v >> 6) & 1; p->n = v >> 7;
}
static void adc(SidPlayer *p, uint8_t v)
{
    unsigned r = (unsigned)p->a + v + p->c;
    p->v = (uint8_t)((~(p->a ^ v) & (p->a ^ r) & 0x80) != 0);
    p->c = (r > 255);
    p->a = nz(p, r);
}
static void cmp(SidPlayer *p, uint8_t r, uint8_t v)
{
    int t = (int)r - (int)v;
    p->c = (t >= 0);
    nz(p, (unsigned)t);
}
static void branch(SidPlayer *p, int cond)
{
    int8_t o = (int8_t)f8(p);
    if (cond) { p->pc = (uint16_t)(p->pc + o); p->cycles++; }
}
static uint8_t shift(SidPlayer *p, int k, uint8_t v)
{
    uint8_t c = p->c;
    switch (k) {
    case 0: p->c = v >> 7; return nz(p, (unsigned)v << 1);
    case 1: p->c = v >> 7; return nz(p, ((unsigned)v << 1) | c);
    case 2: p->c = v & 1;  return nz(p, v >> 1);
    default: p->c = v & 1; return nz(p, (unsigned)(v >> 1) | ((unsigned)c << 7));
    }
}

/* Effektive Adresse. mode: 0 imm,1 zp,2 zpx,3 zpy,4 abs,5 abx,6 aby,7 inx,8 iny */
static uint16_t ea(SidPlayer *p, int mode)
{
    uint8_t z;
    switch (mode) {
    case 0: return p->pc++;
    case 1: return f8(p);
    case 2: return (uint8_t)(f8(p) + p->x);
    case 3: return (uint8_t)(f8(p) + p->y);
    case 4: return f16(p);
    case 5: return (uint16_t)(f16(p) + p->x);
    case 6: return (uint16_t)(f16(p) + p->y);
    case 7: z = (uint8_t)(f8(p) + p->x); return (uint16_t)(p->mem[z] | (p->mem[(uint8_t)(z + 1)] << 8));
    default: z = f8(p); return (uint16_t)((p->mem[z] | (p->mem[(uint8_t)(z + 1)] << 8)) + p->y);
    }
}

static void cpu_step(SidPlayer *p)
{
    uint8_t op = f8(p), v, t;
    unsigned cc = op & 3, bbb = (op >> 2) & 7, aaa = op >> 5;
    uint16_t a;
    p->cycles += 2;

    switch (op) {
    case 0x00: p->pc++; push(p, (uint8_t)(p->pc >> 8)); push(p, (uint8_t)p->pc); push(p, getp(p, 1));
               p->i = 1; p->pc = (uint16_t)(p->mem[0xFFFE] | (p->mem[0xFFFF] << 8)); return;
    case 0x20: a = f16(p); t = 0; (void)t; { uint16_t r = (uint16_t)(p->pc - 1); push(p, (uint8_t)(r >> 8)); push(p, (uint8_t)r); } p->pc = a; return;
    case 0x40: setp(p, pull(p)); { uint8_t lo = pull(p); p->pc = (uint16_t)(lo | (pull(p) << 8)); } return;
    case 0x60: { uint8_t lo = pull(p); p->pc = (uint16_t)((lo | (pull(p) << 8)) + 1); } return;
    case 0x4C: p->pc = f16(p); return;
    case 0x6C: a = f16(p); p->pc = (uint16_t)(p->mem[a] | (p->mem[(a & 0xFF00) | ((a + 1) & 0xFF)] << 8)); return;
    case 0x08: push(p, getp(p, 1)); return;
    case 0x28: setp(p, pull(p)); return;
    case 0x48: push(p, p->a); return;
    case 0x68: p->a = nz(p, pull(p)); return;
    case 0x88: p->y = nz(p, p->y - 1u); return;
    case 0xA8: p->y = nz(p, p->a); return;
    case 0xC8: p->y = nz(p, p->y + 1u); return;
    case 0xE8: p->x = nz(p, p->x + 1u); return;
    case 0x18: p->c = 0; return;
    case 0x38: p->c = 1; return;
    case 0x58: p->i = 0; return;
    case 0x78: p->i = 1; return;
    case 0xB8: p->v = 0; return;
    case 0xD8: p->d = 0; return;
    case 0xF8: p->d = 1; return;
    case 0x8A: p->a = nz(p, p->x); return;
    case 0x98: p->a = nz(p, p->y); return;
    case 0xAA: p->x = nz(p, p->a); return;
    case 0xBA: p->x = nz(p, p->sp); return;
    case 0x9A: p->sp = p->x; return;
    case 0xCA: p->x = nz(p, p->x - 1u); return;
    case 0xEA: return;
    default: break;
    }
    if ((op & 0x1F) == 0x10) {
        int cond = 0;
        switch (op >> 5) {
        case 0: cond = !p->n; break; case 1: cond = p->n; break;
        case 2: cond = !p->v; break; case 3: cond = p->v; break;
        case 4: cond = !p->c; break; case 5: cond = p->c; break;
        case 6: cond = !p->z; break; default: cond = p->z; break;
        }
        branch(p, cond);
        return;
    }
    if (cc == 1) {
        static const signed char m1[8] = {7, 1, 0, 4, 8, 2, 6, 5};
        if (aaa == 4) {
            if (bbb == 2) { p->error = 1; return; }
            wr(p, ea(p, m1[bbb]), p->a);
            return;
        }
        v = rd(p, ea(p, m1[bbb]));
        switch (aaa) {
        case 0: p->a = nz(p, p->a | v); break;
        case 1: p->a = nz(p, p->a & v); break;
        case 2: p->a = nz(p, p->a ^ v); break;
        case 3: adc(p, v); break;
        case 5: p->a = nz(p, v); break;
        case 6: cmp(p, p->a, v); break;
        default: adc(p, (uint8_t)(v ^ 0xFF)); break;
        }
        return;
    }
    if (cc == 2) {
        int mode;
        if (bbb == 2) { if (aaa < 4) { p->a = shift(p, (int)aaa, p->a); return; } }
        switch (bbb) {
        case 0: mode = 0; break; case 1: mode = 1; break; case 3: mode = 4; break;
        case 5: mode = (aaa == 4 || aaa == 5) ? 3 : 2; break;
        case 7: mode = (aaa == 5) ? 6 : 5; break;
        default: p->error = 1; return;
        }
        if (aaa == 4) { wr(p, ea(p, mode), p->x); return; }
        if (aaa == 5) { v = rd(p, ea(p, mode)); p->x = nz(p, v); return; }
        a = ea(p, mode); v = rd(p, a);
        if (aaa == 6) t = nz(p, v - 1u);
        else if (aaa == 7) t = nz(p, v + 1u);
        else t = shift(p, (int)aaa, v);
        wr(p, a, t);
        return;
    }
    if (cc == 0) {
        int mode;
        switch (bbb) {
        case 0: mode = 0; break; case 1: mode = 1; break; case 3: mode = 4; break;
        case 5: mode = 2; break; case 7: mode = 5; break;
        default: p->error = 1; return;
        }
        if (aaa == 1) { v = rd(p, ea(p, mode)); p->z = ((p->a & v) == 0); p->n = v >> 7; p->v = (v >> 6) & 1; return; }
        if (aaa == 4) { wr(p, ea(p, mode), p->y); return; }
        if (aaa >= 5) {
            v = rd(p, ea(p, mode));
            if (aaa == 5) p->y = nz(p, v);
            else if (aaa == 6) cmp(p, p->y, v);
            else cmp(p, p->x, v);
            return;
        }
    }
    p->error = 1;
}

static void cpu_call(SidPlayer *p, uint16_t addr, uint8_t a)
{
    uint32_t n = 0;
    p->a = a; p->x = 0; p->y = 0;
    push(p, 0xFF); push(p, 0xFE);
    p->pc = addr;
    while (p->pc != 0xFFFF && !p->error) {
        cpu_step(p);
        if (++n > 200000u) { p->error = 2; break; }
    }
}

int sid_player_load(SidPlayer *p, const uint8_t *buf, uint32_t size)
{
    uint32_t off, load, len;
    if (size < 0x7C || buf[0] != 'P' || buf[1] != 'S' || buf[2] != 'I' || buf[3] != 'D') return -1;
    memset(p, 0, sizeof(*p));
    off = (uint32_t)((buf[6] << 8) | buf[7]);
    load = (uint32_t)((buf[8] << 8) | buf[9]);
    p->init_addr = (uint16_t)((buf[10] << 8) | buf[11]);
    p->play_addr = (uint16_t)((buf[12] << 8) | buf[13]);
    p->songs = buf[15];
    p->start_song = buf[17];
    if (off >= size) return -2;
    if (load == 0) {
        if (off + 2 > size) return -2;
        load = (uint32_t)(buf[off] | (buf[off + 1] << 8));
        off += 2;
    }
    len = size - off;
    if (load + len > 65536u) len = 65536u - load;
    memcpy(p->mem + load, buf + off, len);
    return 0;
}

void sid_player_run_frame(SidPlayer *p)
{
    uint16_t pl = p->play_addr;
    if (pl == 0) pl = (uint16_t)(p->mem[0x314] | (p->mem[0x315] << 8)); /* IRQ-Vektor-Tune */
    cpu_call(p, pl, 0);
}

int sid_player_start(SidPlayer *p, int song, uint32_t rate)
{
    int k;
    p->rate = rate;
    p->tick_frac = 0;
    p->error = 0; p->sp = 0xFF; p->sid_writes = 0; p->trace_hash = 2166136261u;
    for (k = 0; k < 3; k++) { p->acc[k] = 0; p->noise[k] = 0x7FFFF8u; p->env[k] = 0; p->egstate[k] = 0; p->gate_prev[k] = 0; }
    p->flt_lo = p->flt_bp = 0;
    memset(p->reg, 0, sizeof(p->reg));
    p->mem[0xFFFF] = 0x60;
    if (song <= 0) song = p->start_song;
    cpu_call(p, p->init_addr, (uint8_t)(song - 1));
    return p->error;
}

/* ADSR-Zeiten in ms (Attack); Decay/Release = 3x */
static const uint16_t ATK_MS[16] = {2, 8, 16, 24, 38, 56, 68, 80, 100, 250, 500, 800, 1000, 3000, 5000, 8000};

static int32_t env_step(const SidPlayer *p, uint32_t ms)
{
    uint32_t n = (ms * p->rate) / 1000u;
    if (n < 1) n = 1;
    return (int32_t)(16711680u / n);
}

static int32_t voice_sample(SidPlayer *p, int k)
{
    const uint8_t *r = p->reg + k * 7;
    uint32_t freq = (uint32_t)(r[0] | (r[1] << 8));
    uint32_t ctrl = r[4], inc, ph, old;
    int32_t w = 0, e;
    int gate = ctrl & 1;

    /* Huellkurve */
    if (gate && !p->gate_prev[k]) p->egstate[k] = 1;
    if (!gate && p->gate_prev[k]) p->egstate[k] = 0;
    p->gate_prev[k] = (uint8_t)gate;
    if (p->egstate[k] == 1) {
        p->env[k] += env_step(p, ATK_MS[r[5] >> 4]);
        if (p->env[k] >= (255 << 16)) { p->env[k] = 255 << 16; p->egstate[k] = 2; }
    } else if (p->egstate[k] == 2) {
        int32_t sus = (int32_t)((r[6] >> 4) * 17) << 16;
        if (p->env[k] > sus) { p->env[k] -= env_step(p, ATK_MS[r[5] & 15] * 3u); if (p->env[k] < sus) p->env[k] = sus; }
    } else {
        p->env[k] -= env_step(p, ATK_MS[r[6] & 15] * 3u);
        if (p->env[k] < 0) p->env[k] = 0;
    }
    e = p->env[k] >> 16;

    old = p->acc[k];
    inc = (freq * ((PAL_CLK << 8) / p->rate)) >> 8;
    if (ctrl & 8) { p->acc[k] = 0; p->noise[k] = 0x7FFFF8u; }   /* TEST */
    else p->acc[k] = (old + inc) & 0xFFFFFFu;
    ph = p->acc[k];

    if ((ph ^ old) & 0x080000u) {   /* Rausch-LFSR bei Bit-19-Flanke */
        uint32_t s = p->noise[k];
        uint32_t bit = ((s >> 22) ^ (s >> 17)) & 1u;
        p->noise[k] = ((s << 1) | bit) & 0x7FFFFFu;
    }
    if (ctrl & 0x10) {              /* Dreieck */
        int32_t t = (int32_t)((ph >> 11) & 0x1FFF);
        if (ph & 0x800000u) t = 0x1FFF - t;
        w = (t << 1) - 0x1FFF;
    } else if (ctrl & 0x20) {       /* Saege */
        w = (int32_t)(ph >> 11) - 0x1FFF;
    } else if (ctrl & 0x40) {       /* Puls */
        uint32_t pw = (uint32_t)(r[2] | ((r[3] & 15) << 8)) << 12;
        w = (ph >= pw) ? 0x1FFF : -0x1FFF;
    } else if (ctrl & 0x80) {       /* Rauschen */
        w = (int32_t)((p->noise[k] >> 7) & 0xFFF) * 2 - 0x1FFF;
    }
    return (w * e) >> 8;            /* +-8191 */
}

uint32_t sid_player_render(SidPlayer *p, int16_t *out, uint32_t frames)
{
    uint32_t i, per = p->rate / 50u;
    for (i = 0; i < frames; i++) {
        int32_t v[3], fin = 0, dry = 0, mix, hp, k;
        uint8_t fr = p->reg[0x17], mv = p->reg[0x18];
        if (p->tick_frac == 0) { if (!p->error) sid_player_run_frame(p); p->tick_frac = per; }
        p->tick_frac--;
        for (k = 0; k < 3; k++) {
            v[k] = voice_sample(p, k);
            if (k == 2 && (mv & 0x80) && !(fr & 4)) continue;   /* Voice 3 aus */
            if (fr & (1 << k)) fin += v[k]; else dry += v[k];
        }
        if (mv & 0x70) {
            uint32_t cut = (uint32_t)(p->reg[0x15] & 7) | ((uint32_t)p->reg[0x16] << 3);
            uint32_t fc = 30u + cut * 5u, f;
            int32_t damp = 92000 - (int32_t)(fr >> 4) * 5500;
            if (fc > 6000u) fc = 6000u;
            f = (fc * (411775u / 16u)) / (p->rate / 16u);
            if (f > 40000u) f = 40000u;
            p->flt_lo += (int32_t)(((int64_t)f * p->flt_bp) >> 16);
            hp = fin - p->flt_lo - (int32_t)(((int64_t)damp * p->flt_bp) >> 16);
            p->flt_bp += (int32_t)(((int64_t)f * hp) >> 16);
            mix = dry;
            if (mv & 0x10) mix += p->flt_lo;
            if (mv & 0x20) mix += p->flt_bp;
            if (mv & 0x40) mix += hp;
        } else {
            mix = dry + fin;
        }
        mix = (mix * (mv & 15)) / 15;     /* Master-Volume */
        mix = mix * 2;                    /* 3 x 8191 -> S16-Bereich (mit Headroom) */
        if (mix > 32767) mix = 32767;
        if (mix < -32768) mix = -32768;
        out[i] = (int16_t)mix;
    }
    return frames;
}

