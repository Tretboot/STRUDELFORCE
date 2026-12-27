/* ============================================================================
 * STRUDELFORCE — TESTAPI Dateikanal (Phase 1)
 * ----------------------------------------------------------------------------
 * src/testapi_filechan.c
 *
 * Referenz-Implementierung des Dateikanals gemäß testapi.h §6/§7:
 *   - state.json  : 30 Hz, atomar (tmp + MoveFileExW / POSIX-rename)
 *   - input_queue.json : lesen, Monoton-Counter, Ack via last_input_id
 *   - minimal SHA256 (kein OpenSSL) für core_sim_hash
 *   - #ifdef Haken für testapi_winsock.c (Phase 2, API identisch)
 *
 * Build-Notiz (Phase D.2):  Dieses File kommt ins MSVC-Ziel "testapi" OHNE
 * gui_main.c / Audio / Asset-Objekte.  Abhängigkeiten:  nur CRT + testapi.h.
 *
 * WICHTIG (kiwi-Phase C):  Die Hooks testapi_hook_tick(),
 * testapi_hook_apply_input() und testapi_hook_fill_snapshot() sind die
 * NÄHSTELLEN in core_sim_sf.c / game_logic.c.  kiwi patcht core_sim_sf.c
 * so, dass es diese Funktionen aufruft (siehe tests/mcp_test_api.md §Hooks).
 * -------------------------------------------------------------------------*/
#include "testapi.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#  include <windows.h>
#  define TESTAPI_PATH_SEP "\\"
#else
#  define TESTAPI_PATH_SEP "/"
#endif

/* ===========================================================================
 * Minimal-SHA256  (§5 core_sim_hash; ~200 Zeilen, public-domain-Algorithmus)
 * =========================================================================*/
typedef struct {
    uint32_t state[8];
    uint64_t bitlen;
    uint8_t  buf[64];
    size_t   buflen;
} sha256_ctx_t;

static const uint32_t sha256_k[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,
    0x923f82a4,0xab1c5ed5,0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,
    0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,0xe49b69c1,0xefbe4786,
    0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,
    0x06ca6351,0x14292967,0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,
    0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,0xa2bfe8a1,0xa81a664b,
    0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,
    0x5b9cca4f,0x682e6ff3,0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,
    0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
};

static uint32_t rotr32(uint32_t x, uint32_t n) { return (x >> n) | (x << (32 - n)); }

static void sha256_init(sha256_ctx_t *c)
{
    c->state[0]=0x6a09e667; c->state[1]=0xbb67ae85; c->state[2]=0x3c6ef372;
    c->state[3]=0xa54ff53a; c->state[4]=0x510e527f; c->state[5]=0x9b05688c;
    c->state[6]=0x1f83d9ab; c->state[7]=0x5be0cd19;
    c->bitlen = 0; c->buflen = 0;
}

static void sha256_block(sha256_ctx_t *c, const uint8_t *p)
{
    uint32_t w[64], a,b,cc,d,e,f,g,h,t1,t2;
    int i;
    for (i = 0; i < 16; i++) {
        w[i] = ((uint32_t)p[i*4] << 24) | ((uint32_t)p[i*4+1] << 16) |
               ((uint32_t)p[i*4+2] << 8) | (uint32_t)p[i*4+3];
    }
    for (i = 16; i < 64; i++) {
        uint32_t s0 = rotr32(w[i-15],7) ^ rotr32(w[i-15],18) ^ (w[i-15] >> 3);
        uint32_t s1 = rotr32(w[i-2],17) ^ rotr32(w[i-2],19)  ^ (w[i-2] >> 10);
        w[i] = w[i-16] + s0 + w[i-7] + s1;
    }
    a=c->state[0]; b=c->state[1]; cc=c->state[2]; d=c->state[3];
    e=c->state[4]; f=c->state[5]; g=c->state[6]; h=c->state[7];
    for (i = 0; i < 64; i++) {
        uint32_t S1 = rotr32(e,6) ^ rotr32(e,11) ^ rotr32(e,25);
        uint32_t ch = (e & f) ^ (~e & g);
        t1 = h + S1 + ch + sha256_k[i] + w[i];
        uint32_t S0 = rotr32(a,2) ^ rotr32(a,13) ^ rotr32(a,22);
        uint32_t mj = (a & b) ^ (a & cc) ^ (b & cc);
        t2 = S0 + mj;
        h=g; g=f; f=e; e=d+t1; d=cc; cc=b; b=a; a=t1+t2;
    }
    c->state[0]+=a; c->state[1]+=b; c->state[2]+=cc; c->state[3]+=d;
    c->state[4]+=e; c->state[5]+=f; c->state[6]+=g; c->state[7]+=h;
}

static void sha256_update(sha256_ctx_t *c, const uint8_t *p, size_t n)
{
    size_t i = 0;
    c->bitlen += (uint64_t)n * 8;
    while (n > 0) {
        size_t take = 64 - c->buflen;
        if (take > n) take = n;
        memcpy(c->buf + c->buflen, p + i, take);
        c->buflen += take; i += take; n -= take;
        if (c->buflen == 64) { sha256_block(c, c->buf); c->buflen = 0; }
    }
}

static void sha256_final(sha256_ctx_t *c, uint8_t out[32])
{
    uint64_t bits = c->bitlen;
    uint8_t pad = 0x80;
    sha256_update(c, &pad, 1);
    uint8_t z = 0;
    while (c->buflen != 56) sha256_update(c, &z, 1);
    uint8_t lenb[8];
    for (int i = 0; i < 8; i++) lenb[i] = (uint8_t)(bits >> (56 - i*8));
    sha256_update(c, lenb, 8);
    for (int i = 0; i < 8; i++) {
        out[i*4]   = (uint8_t)(c->state[i] >> 24);
        out[i*4+1] = (uint8_t)(c->state[i] >> 16);
        out[i*4+2] = (uint8_t)(c->state[i] >> 8);
        out[i*4+3] = (uint8_t)(c->state[i]);
    }
}

static void sha256_hex(const uint8_t d[32], char *out, size_t out_len)
{
    static const char *hx = "0123456789abcdef";
    if (out_len < 65) { out[0] = 0; return; }
    for (int i = 0; i < 32; i++) { out[i*2] = hx[d[i] >> 4]; out[i*2+1] = hx[d[i] & 0xf]; }
    out[64] = 0;
}

/* ===========================================================================
 * Fixed-Point-Helper  (§1)
 * =========================================================================*/
uint32_t testapi_fp16_to_hexstr(uint32_t fixed16, char *out, size_t out_len)
{
    if (out_len < 10) { if (out_len) out[0] = 0; return 0; }
    snprintf(out, out_len, "0x%08X", (unsigned)fixed16);
    return 8;
}

uint32_t testapi_fp16_from_hexstr(const char *s)
{
    if (!s) return 0;
    if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) s += 2;
    return (uint32_t)strtoul(s, NULL, 16);
}

/* ===========================================================================
 * Dateikanal  (Phase 1)
 * =========================================================================*/
typedef struct {
    char state_path[512];
    char state_tmp_path[512];
    char input_path[512];
    char dir[448];
} filechan_impl_t;

static void fc_join(const char *dir, const char *name, char *out, size_t n)
{
    snprintf(out, n, "%s%s%s", dir, TESTAPI_PATH_SEP, name);
}

/* Atomares Schreiben:  vollständig nach .tmp, dann MoveFileExW / rename.
 * KEIN direktes Schreiben nach state.json — ein abgebrochenes Schreiben
 * darf dem MCP-Poller nie eine halbe Datei zeigen (Risiko #2 im Plan). */
static int fc_write_state(testapi_channel_t *ch, const char *json, size_t len)
{
    filechan_impl_t *fc = (filechan_impl_t *)ch->impl;
#ifdef _WIN32
    wchar_t tmp_w[520], dst_w[520];
    DWORD error;
    int attempt;
#endif
    FILE *f = fopen(fc->state_tmp_path, "wb");
    if (!f) return -1;
    if (len && fwrite(json, 1, len, f) != len) { fclose(f); return -2; }
    if (fclose(f) != 0) return -3;

#ifdef _WIN32
    /* UTF-16-Pfade für Windows (exakte Vorgabe aus dem Plan): */
    MultiByteToWideChar(CP_UTF8, 0, fc->state_tmp_path, -1, tmp_w, 520);
    MultiByteToWideChar(CP_UTF8, 0, fc->state_path,    -1, dst_w, 520);
    for (attempt = 0; attempt < 50; ++attempt) {
        if (MoveFileExW(tmp_w, dst_w, MOVEFILE_REPLACE_EXISTING)) return 0;
        error = GetLastError();
        if (error != ERROR_ACCESS_DENIED && error != ERROR_SHARING_VIOLATION) return -4;
        Sleep(2);
    }
    return -4;
#else
    if (rename(fc->state_tmp_path, fc->state_path) != 0) return -4;
#endif
    return 0;
}

/* Atomares Lesen:  Datei komplett in Puffer; fehlt → out_len=0 (kein Fehler,
 * der LLM hat schlicht noch nichts geschickt).  Teilweise/geöffnete Datei
 * erkennt man an fehlendem JSON-Ende ("]" bzw. "}") → ignorieren. */
static int fc_read_inputs(testapi_channel_t *ch, char *buf, size_t buf_len,
                          size_t *out_len)
{
    filechan_impl_t *fc = (filechan_impl_t *)ch->impl;
    FILE *f = fopen(fc->input_path, "rb");
    *out_len = 0;
    if (!f) return 0;
    size_t n = fread(buf, 1, buf_len - 1, f);
    fclose(f);
    if (n == 0) return 0;
    buf[n] = 0;
    /* Konsistenz-Check:  muss mit '}' enden (nach Whitespace). */
    size_t i = n;
    while (i > 0 && (buf[i-1] == ' ' || buf[i-1] == '\n' ||
                     buf[i-1] == '\r' || buf[i-1] == '\t')) i--;
    if (i == 0 || buf[i-1] != '}') return 0;   /* halbe Datei → ignorieren */
    if (n >= buf_len - 1) return -1;           /* zu groß → truncated-Flag  */
    *out_len = n;
    return 0;
}

static int fc_open(testapi_channel_t *ch, const char *dir)
{
    filechan_impl_t *fc = (filechan_impl_t *)ch->impl;
    snprintf(fc->dir, sizeof(fc->dir), "%s", dir);
    fc_join(fc->dir, TESTAPI_STATE_FILE,     fc->state_path,     sizeof fc->state_path);
    fc_join(fc->dir, TESTAPI_STATE_FILE_TMP, fc->state_tmp_path, sizeof fc->state_tmp_path);
    fc_join(fc->dir, TESTAPI_INPUT_FILE,     fc->input_path,     sizeof fc->input_path);
    return 0;
}

static void fc_close(testapi_channel_t *ch)
{
    (void)ch;
    /* Datein werden bewusst NICHT gelöscht (Vertrag §3.7). */
}

testapi_channel_t *testapi_filechan_create(void)
{
    /* Statisch:  genau ein Dateikanal pro Prozess (Test-Setup). */
    static testapi_channel_t chan;
    static filechan_impl_t   impl;
    memset(&chan, 0, sizeof chan);
    memset(&impl, 0, sizeof impl);
    chan.impl        = &impl;
    chan.open        = fc_open;
    chan.close       = fc_close;
    chan.write_state = fc_write_state;
    chan.read_inputs = fc_read_inputs;
    return &chan;
}

/* Phase 2-Haken:  #ifdef TESTAPI_WINSOCK  →  testapi_winsock.c liefert
 * testapi_winsock_create() mit identischen Kanal-Prims.  main_testapi.c
 * wählt über -DTESTAPI_WINSOCK; die API (testapi.h) bleibt unverändert.  */

/* ===========================================================================
 * Input-Queue-Verarbeitung  (§3)
 * =========================================================================*/
/* Minimal-JSON-Extraktion für das Input-Format (flaches Array, feste Keys).
 * Bewusst kein generischer Parser:  das Format ist unser eigener Vertrag. */
static const char *jstr(const char *json, const char *key,
                        const char **val, size_t *vlen)
{
    char pat[64];
    snprintf(pat, sizeof pat, "\"%s\"", key);
    const char *p = strstr(json, pat);
    if (!p) return NULL;
    p += strlen(pat);
    while (*p && *p != ':') p++;
    if (*p != ':') return NULL;
    p++;
    while (*p == ' ' || *p == '\t') p++;
    if (*p == '"') {
        p++;
        const char *s = p;
        while (*p && *p != '"') p++;
        *val = s; *vlen = (size_t)(p - s);
    } else {
        const char *s = p;
        while (*p && *p != ',' && *p != '}' && *p != ']' &&
               *p != ' ' && *p != '\n' && *p != '\r') p++;
        *val = s; *vlen = (size_t)(p - s);
    }
    return p;
}

/* Ein einzelnes Input-Event anwenden.  Rückgabe: 1 = verarbeitet.
 * Hook testapi_hook_apply_input() wird von core_sim_sf.c implementiert:
 *   void testapi_hook_apply_input(const char *action, uint32_t frames); */
extern void testapi_hook_apply_input(const char *action, uint32_t frames);

static int process_inputs(testapi_ctx_t *ctx)
{
    size_t n = 0;
    int rc = ctx->chan->read_inputs(ctx->chan, ctx->input_buf,
                                    sizeof ctx->input_buf, &n);
    if (rc == -1) {
        snprintf(ctx->last_error, sizeof ctx->last_error,
                 "input_truncated>16KB");
        return 0;
    }
    if (rc != 0 || n == 0) return 0;

    /* Events zwischen '{' '}' in der "inputs"-Liste durchlaufen. */
    const char *p = ctx->input_buf;
    const char *end = ctx->input_buf + n;
    while ((p = strchr(p, '{')) != NULL && p < end) {
        const char *obj_end = strchr(p, '}');
        if (!obj_end || obj_end > end) break;
        const char *val; size_t vlen;

        if (!jstr(p, "id", &val, &vlen)) { p = obj_end + 1; continue; }
        uint64_t id = strtoull(val, NULL, 10);

        /* Monoton-Counter:  bereits acked → überspringen (idempotent). */
        if (id <= ctx->last_input_id) { p = obj_end + 1; continue; }

        const char *action = "";
        uint32_t frames = 1;
        if (jstr(p, "action", &val, &vlen)) {
            action = val;
        }
        if (jstr(p, "frames", &val, &vlen)) {
            frames = (uint32_t)strtoul(val, NULL, 10);
            if (frames == 0) frames = 1;
        }

        if (strncmp(action, "cmd", 3) == 0 && jstr(p, "cmd", &val, &vlen)) {
            const char *cmd = val;
            uint64_t arg = 0;
            int have_arg = jstr(p, "arg", &val, &vlen) != NULL;
            if (have_arg) arg = strtoull(val, NULL, 0);

            if (strcmp(cmd, "set_seed") == 0 && have_arg)
                testapi_set_seed(ctx, (uint64_t)arg);
            else if (strcmp(cmd, "set_level") == 0 && have_arg)
                testapi_set_level(ctx, (uint32_t)arg);
            else if (strcmp(cmd, "time_step") == 0 && have_arg)
                testapi_time_step(ctx, (uint32_t)arg);
            else if (strcmp(cmd, "freeze_time") == 0)
                testapi_freeze_time(ctx);
            else if (strcmp(cmd, "unfreeze_time") == 0)
                testapi_unfreeze_time(ctx);
            else if (strcmp(cmd, "set_time_scale") == 0 && have_arg)
                testapi_set_time_scale(ctx, (uint32_t)arg);
            else if (strcmp(cmd, "dump_state") == 0)
                testapi_dump_state(ctx);
            else if (strcmp(cmd, "start_run") == 0 && have_arg)
                testapi_start_run(ctx, (uint64_t)arg, ctx->level_id);
            else if (strcmp(cmd, "end_run") == 0)
                testapi_end_run(ctx);
            else
                snprintf(ctx->last_error, sizeof ctx->last_error,
                         "cmd:%s:unknown", cmd);
        } else {
            /* Normaler Input:  im selben Tick anwenden (Akzeptanz #3:
             * velocity_x ≤ 2 Ticks sichtbar — Hook läuft SOFORT). */
            testapi_hook_apply_input(action, frames);
        }
        ctx->last_input_id = id;   /* ACK — erscheint im nächsten Dump */
        p = obj_end + 1;
    }
    return 0;
}

/* ===========================================================================
 * State-Dump  (§2, §5)
 * =========================================================================*/
/* core_sim_sf.c implementiert:
 *   void testapi_hook_fill_snapshot(testapi_ctx_t *ctx,
 *                                   testapi_sim_snapshot_t *out);
 * Es füllt die Struktur aus der Live-Simulation (einziger Datenpfad). */
extern void testapi_hook_fill_snapshot(testapi_ctx_t *ctx,
                                       testapi_sim_snapshot_t *out);

static void hash_update_le64(sha256_ctx_t *c, uint64_t v)
{
    uint8_t b[8];
    for (int i = 0; i < 8; i++) b[i] = (uint8_t)(v >> (i * 8));
    sha256_update(c, b, 8);
}
static void hash_update_le32(sha256_ctx_t *c, uint32_t v)
{
    uint8_t b[4];
    for (int i = 0; i < 4; i++) b[i] = (uint8_t)(v >> (i * 8));
    sha256_update(c, b, 4);
}
static void hash_update_cstr(sha256_ctx_t *c, const char *s)
{
    sha256_update(c, (const uint8_t *)s, strlen(s) + 1);
}

/* §5:  kanonisches Byte-Image → SHA256.  Sortierung der Entities erfolgt
 * IM HOOK (testapi_hook_fill_snapshot liefert sie bereits id-sorted —
 * Review-Pflicht kiwi, Off-by-One-Gefahr bei qsort-Ende). */
static void recompute_hash(testapi_ctx_t *ctx,
                           const testapi_sim_snapshot_t *s)
{
    sha256_ctx_t c;
    sha256_init(&c);
    hash_update_le64(&c, s->tick_count);
    hash_update_le64(&c, s->game_clock_ms);
    if (s->rng_state && s->rng_state_bytes)
        sha256_update(&c, (const uint8_t *)s->rng_state, s->rng_state_bytes);
    hash_update_le32(&c, (uint32_t)s->player.position_x);
    hash_update_le32(&c, (uint32_t)s->player.position_y);
    hash_update_le32(&c, s->player.velocity_x);
    hash_update_le32(&c, s->player.velocity_y);
    hash_update_le32(&c, s->player.health);
    hash_update_cstr(&c, s->player.state ? s->player.state : "");
    for (uint32_t i = 0; i < s->entity_count; i++) {
        const testapi_entity_state_t *e = &s->entities[i];
        hash_update_cstr(&c, e->id);
        hash_update_cstr(&c, e->type);
        hash_update_le32(&c, (uint32_t)e->position_x);
        hash_update_le32(&c, (uint32_t)e->position_y);
        hash_update_le32(&c, e->health);
        hash_update_cstr(&c, e->state ? e->state : "");
    }
    hash_update_le32(&c, s->level.enemies_killed);
    hash_update_le32(&c, s->level.items_collected);
    hash_update_le32(&c, s->level.current_section);
    uint8_t d[32];
    sha256_final(&c, d);
    sha256_hex(d, ctx->hash, sizeof ctx->hash);
}

uint32_t testapi_dump_state(testapi_ctx_t *ctx)
{
    /* ms-Timer:  bewusst nur für die Akzeptanzmessung #7, NIE in die Sim. */
    uint32_t t0 = 0, t1 = 0;
#ifdef _WIN32
    LARGE_INTEGER freq, c0, c1;
    if (QueryPerformanceFrequency(&freq) && QueryPerformanceCounter(&c0))
        t0 = (uint32_t)(c0.QuadPart * 1000 / freq.QuadPart);
#else
    struct { long long v; } c0, c1;
    (void)c0; (void)c1;
#endif

    testapi_sim_snapshot_t s;
    memset(&s, 0, sizeof s);
    testapi_hook_fill_snapshot(ctx, &s);

    if (s.tick_count % TESTAPI_HASH_INTERVAL_TICKS == 0 ||
        ctx->hash[0] == 0)
        recompute_hash(ctx, &s);

    char *o = ctx->state_buf;
    char *e = o + sizeof ctx->state_buf;
    int truncated_entities = 0;

    o += snprintf(o, (size_t)(e - o),
        "{\"schema_version\":\"%s\","
        "\"game_clock_ms\":%llu,\"seed\":%llu,\"level_id\":%u,"
        "\"biome_type\":\"%s\",\"player\":{",
        TESTAPI_SCHEMA_VERSION,
        (unsigned long long)s.game_clock_ms,
        (unsigned long long)s.seed, s.level_id,
        s.biome_type ? s.biome_type : "unknown");

    const testapi_player_state_t *pl = &s.player;
    char hx[16], hx2[16];
    testapi_fp16_to_hexstr(pl->velocity_x, hx, sizeof hx);
    testapi_fp16_to_hexstr(pl->velocity_y, hx2, sizeof hx2);

    o += snprintf(o, (size_t)(e - o),
        "\"position_x\":%d,\"position_y\":%d,"
        "\"velocity_x\":\"%s\",\"velocity_y\":\"%s\","
        "\"health\":%u,\"max_health\":%u,\"state\":\"%s\",\"state_flags\":[",
        pl->position_x, pl->position_y, hx, hx2,
        pl->health, pl->max_health, pl->state ? pl->state : "idle");
    for (uint32_t i = 0; i < pl->state_flags_count && o + 48 < e; i++)
        o += snprintf(o, (size_t)(e - o), "%s\"%s\"", i ? "," : "",
                      pl->state_flags[i]);
    o += snprintf(o, (size_t)(e - o), "],\"weapon_damage\":%u,\"ammo\":%u,"
        "\"inventory\":[", pl->weapon_damage, pl->ammo);
    for (uint32_t i = 0; i < pl->inventory_count && o + 48 < e; i++)
        o += snprintf(o, (size_t)(e - o), "%s\"%s\"", i ? "," : "",
                      pl->inventory[i]);

    o += snprintf(o, (size_t)(e - o),
        "]},"
        "\"level_progress\":{\"checkpoint_reached\":%s,"
        "\"enemies_killed\":%u,\"items_collected\":%u,"
        "\"current_section\":%u,\"total_sections\":%u},"
        "\"entities\":[",
        s.level.checkpoint_reached ? "true" : "false",
        s.level.enemies_killed, s.level.items_collected,
        s.level.current_section, s.level.total_sections);

    uint32_t en = s.entity_count;
    if (en > TESTAPI_ENTITY_DUMP_MAX) { en = TESTAPI_ENTITY_DUMP_MAX; truncated_entities = 1; }
    for (uint32_t i = 0; i < en && o + 160 < e; i++) {
        const testapi_entity_state_t *et = &s.entities[i];
        o += snprintf(o, (size_t)(e - o),
            "%s{\"id\":\"%s\",\"type\":\"%s\",\"position_x\":%d,"
            "\"position_y\":%d,\"health\":%u,\"state\":\"%s\"}",
            i ? "," : "", et->id, et->type, et->position_x, et->position_y,
            et->health, et->state ? et->state : "idle");
    }

    o += snprintf(o, (size_t)(e - o), "],\"events\":[");
    uint32_t ev = s.event_count;
    if (ev > TESTAPI_EVENT_DUMP_MAX) ev = TESTAPI_EVENT_DUMP_MAX;
    for (uint32_t i = 0; i < ev && o + 64 < e; i++)
        o += snprintf(o, (size_t)(e - o),
            "%s{\"type\":\"%s\",\"triggered\":%s}", i ? "," : "",
            s.event_types[i], s.event_triggered[i] ? "true" : "false");

    o += snprintf(o, (size_t)(e - o),
        "],\"simulation\":{\"tick_count\":%llu,"
        "\"core_sim_hash\":\"%s\",\"paused\":%s,"
        "\"last_input_id\":%llu,\"time_scale\":%u,"
        "\"input_truncated\":false,\"entity_truncated\":%s,"
        "\"last_error\":\"%s\"}}",
        (unsigned long long)s.tick_count, ctx->hash[0] ? ctx->hash : "0",
        ctx->paused ? "true" : "false",
        (unsigned long long)ctx->last_input_id, ctx->time_scale,
        truncated_entities ? "true" : "false",
        ctx->last_error[0] ? ctx->last_error : "");

    size_t len = (size_t)(o - ctx->state_buf);
    int rc = ctx->chan->write_state(ctx->chan, ctx->state_buf, len);
    if (rc != 0)
        snprintf(ctx->last_error, sizeof ctx->last_error, "state_write_fail:%d", rc);

#ifdef _WIN32
    if (QueryPerformanceFrequency(&freq) && QueryPerformanceCounter(&c1))
        t1 = (uint32_t)(c1.QuadPart * 1000 / freq.QuadPart);
#endif
    return t1 >= t0 ? t1 - t0 : 0;
}

/* ===========================================================================
 * Haupt-API
 * =========================================================================*/
int testapi_init(testapi_ctx_t *ctx, const char *dir_or_endpoint)
{
    memset(ctx, 0, sizeof *ctx);
    ctx->time_scale = 1;
    ctx->last_time_scale_nonzero = 1;
    ctx->hash[0] = '0';
    ctx->hash[1] = 0;
    ctx->chan = testapi_filechan_create();
    if (ctx->chan->open(ctx->chan, dir_or_endpoint) != 0) return -1;
    return 0;
}

void testapi_shutdown(testapi_ctx_t *ctx)
{
    if (ctx->chan) {
        ctx->chan->close(ctx->chan);
        ctx->chan = NULL;
    }
}

void testapi_tick(testapi_ctx_t *ctx)
{
    uint64_t prev_id = ctx->last_input_id;
    process_inputs(ctx);
    if (ctx->paused) {
        /* ACK-Vertrag:  auch eingefroren muss eine geänderte
         * last_input_id sofort im State-Dump ankommen (sonst wartet
         * der MCP-Poller ewig auf start_run & Co.). */
        if (ctx->last_input_id != prev_id)
            testapi_dump_state(ctx);
        return;
    }
    ctx->tick_count += 1;
    ctx->game_clock_ms += 20u;    /* 50 Hz-Basis → 20 ms/Tick */
    if ((ctx->tick_count % TESTAPI_STATE_INTERVAL_FRAMES) == 0)
        testapi_dump_state(ctx);
}

int testapi_set_seed(testapi_ctx_t *ctx, uint64_t seed)
{
    if (ctx->active) {
        /* Seed-Isolation:  während eines Runs erlauben wir es nur zusammen
         * mit start_run — sonst bricht Akzeptanz #6.  Hook:  kiwi muss
         * core_sim_sf.c so patchen, dass der RNG-Seed aus ctx->seed kommt. */
        snprintf(ctx->last_error, sizeof ctx->last_error,
                 "set_seed:run_active");
        return -1;
    }
    ctx->seed = seed;
    return 0;
}

int testapi_set_level(testapi_ctx_t *ctx, uint32_t level_id)
{
    ctx->level_id = level_id;
    /* Hook:  core_sim_sf.c lädt das Level (level_data.h = Quelle der Wahrheit)
     * und resetet Entities.  kiwi implementiert testapi_hook_load_level(). */
    extern void testapi_hook_load_level(uint32_t level_id);
    testapi_hook_load_level(level_id);
    return 0;
}

int testapi_time_step(testapi_ctx_t *ctx, uint32_t n)
{
    /* Blockierend & deterministisch:  exakt n Ticks, keine Echtzeit.
     * Forced Ticks umgehen die Pause — das ist das frame-exakte
     * Warte-Primitive des MCP-Pollers (time_step(n) + Folge-Dump). */
    int was_paused = ctx->paused;
    ctx->paused = 0;
    for (uint32_t i = 0; i < n; i++) testapi_tick(ctx);
    ctx->paused = was_paused;
    testapi_dump_state(ctx);   /* Folge-Dump für den MCP-Poller */
    return 0;
}

int testapi_freeze_time(testapi_ctx_t *ctx)
{
    if (ctx->time_scale != 0) ctx->last_time_scale_nonzero = ctx->time_scale;
    ctx->time_scale = 0;
    ctx->paused = 1;
    return 0;
}

int testapi_unfreeze_time(testapi_ctx_t *ctx)
{
    ctx->time_scale = ctx->last_time_scale_nonzero ? ctx->last_time_scale_nonzero : 1;
    ctx->paused = 0;
    return 0;
}

int testapi_set_time_scale(testapi_ctx_t *ctx, uint32_t scale)
{
    if (scale == 0) return testapi_freeze_time(ctx);
    if (scale > TESTAPI_TIME_SCALE_MAX)
        scale = TESTAPI_TIME_SCALE_MAX;
    ctx->time_scale = scale;
    ctx->last_time_scale_nonzero = scale;
    ctx->paused = 0;
    return 0;
}

int testapi_start_run(testapi_ctx_t *ctx, uint64_t seed, uint32_t level_id)
{
    ctx->run_id += 1;
    ctx->seed = seed;
    ctx->level_id = level_id;
    ctx->tick_count = 0;
    ctx->game_clock_ms = 0;
    ctx->last_input_id = 0;
    ctx->time_scale = 1;
    ctx->last_time_scale_nonzero = 1;
    ctx->paused = 0;
    ctx->active = 1;
    ctx->hash[0] = 0;
    ctx->last_error[0] = 0;
    extern void testapi_hook_load_level(uint32_t level_id);
    testapi_hook_load_level(level_id);
    testapi_dump_state(ctx);
    return 0;
}

int testapi_end_run(testapi_ctx_t *ctx)
{
    testapi_dump_state(ctx);
    ctx->active = 0;
    return 0;
}

void testapi_export_snapshot(testapi_ctx_t *ctx,
                             const testapi_sim_snapshot_t *snap)
{
    /* Externer Dump (CLI / Debug):  Hash aktuell halten, dann dumpen. */
    (void)ctx; (void)snap;
    testapi_dump_state(ctx);
}
