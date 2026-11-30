/*
 * Skyline: a city at night across the whole screen. Two rows of buildings (the back row
 * darker) under a sky with stars and a moon. Each song gets a new city, which stays still
 * for the whole song (and when you come back to Skyline during it).
 *
 * Notes switch windows on: each note always lands on the same building (its note name and
 * channel pick which), low notes light the low floors and high notes the top floors,
 * louder notes light more windows. Lit windows fade off slowly, so a busy song leaves the
 * city glowing and a quiet part lets it go dark.
 *
 * The stars twinkle with the music: each note sparkles its own star, the kick makes them
 * all shine brighter and the moon (or the setting sun) swell and glow on the beat, the
 * snare sparkles a handful at once.
 *
 * Now and then a storm comes for about 15 seconds: the stars fade behind the cloud, the
 * kick lights the whole sky like sheet lightning behind the buildings and the snare and
 * cymbals crack bolts of lightning down from the top of the sky. Then it clears again
 * for half a minute to a minute.
 *
 * Every now and then a plane (with blinking lights) or a few birds cross the sky.
 *
 * Button 10: sky Night / Sunset / Neon. Button 11: window colour Warm (default), the 8
 * colours, Rainbow (a colour per building) or Cycle. Memory only while on screen.
 * Everything fades by real time (60ths of a second), whatever the frame rate.
 */
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "esp_timer.h"
#include "monitor.h"
#include "theme.h"
#include "gfx.h"
#include "viz_common.h"
#include "vz.h"

#define BLD      32            /* buildings kept per row (a screen holds about 20) */
#define WCOLS    8             /* most window columns in a front building */
#define WROWS    24            /* most window rows */
#define WIN      3             /* window size, pixels */
#define WSTEP    5             /* window pitch */
#define TOWER    95            /* front buildings this tall or more are towers */
#define STREET   6             /* street height at the bottom */
#define GROUND   (VH - STREET)
#define KEEP_LEVEL 120          /* brightness of the windows that are always on */
#define STARS    60
#define STORM    900           /* a storm lasts 15 s (in 60ths of a second) */
#define BOLTS    3
#define BOLT_PTS 10            /* points down a bolt */
#define PI_F     3.14159265f

typedef struct {
    float x;                   /* left edge in the row's own world */
    uint8_t w, h;
    uint8_t cols, rows;
    uint8_t roof;              /* 0 flat, 1 step, 2 spire, 3 antenna */
    uint8_t hue;               /* for Rainbow and Neon */
    uint8_t win[WROWS][WCOLS]; /* window brightness 0..255 (front row only) */
    uint8_t keep[4], nkeep;    /* windows always on (row * WCOLS + column), so no building is dark */
} bld_t;

typedef struct {
    float life;                /* 1..0 */
    int16_t x[BOLT_PTS], y[BOLT_PTS];   /* the jagged line from the top of the sky down */
    int8_t branch;             /* point a fork leaves from, -1 none */
    int16_t bx, by;            /* where the fork ends */
} bolt_t;

typedef struct {
    bld_t front[BLD], back[BLD];
    int nf, nb;
    bolt_t bolt[BOLTS];
    uint16_t sky[VH];
    int sky_for;               /* which sky the gradient was made for */
    uint8_t sx[STARS], sy[STARS], sp[STARS];
    float tw[STARS];           /* each star's sparkle from the music, 0..1 */
    vz_scan_t scan;
} sk_mem_t;

static sk_mem_t *s_m;
static float s_flash, s_moon, s_tick;
static int s_sky;              /* the sky now, for where the moon is */
static float s_shine;          /* the kick makes every star shine brighter */
static bool s_storm;
static float s_storm_left;     /* frames left of the storm, or of the calm before the next */
static float s_cloud;          /* 0 clear .. 1 stormy: fades the stars */
/* something crossing the sky: 0 none, 1 plane, 2 birds */
static int s_fly, s_fly_n;
static float s_fly_x, s_fly_y, s_fly_dir, s_fly_wait;   /* how lit the sky is (the kick's sheet lightning) */
static int64_t s_last_us;
static uint32_t s_seed = 0x13579BDFu;
/* the city: built from its own seed, kept while Skyline is off screen, so the same song
 * always shows the same city; a new song (g_mon.song) picks a new seed */
static uint32_t s_city_seed;
static uint16_t s_city_song;
static bool s_city_made;

void vz_skyline_free(void)
{
    free(s_m);
    s_m = NULL;
}

static float rnd(void)
{
    s_seed = s_seed * 1664525u + 1013904223u;
    return (float)(s_seed >> 8) / 16777216.0f;
}

static uint16_t scale(uint16_t c, float k)
{
    k = k < 0 ? 0 : (k > 1 ? 1 : k);
    return gfx_blend(c, 0x0000, (uint8_t)(k * 255));
}

static float clamp1(float v)
{
    return v < 0 ? 0 : (v > 1 ? 1 : v);
}

/* a new building at x in a row */
static void make(bld_t *b, float x, bool front, bool after_tower)
{
    memset(b, 0, sizeof(*b));
    b->x = x;
    if (front) {
        b->w = (uint8_t)(20 + rnd() * 22);
        /* mostly medium, some low, some towers (never two towers side by side) */
        float k = rnd();
        if (!after_tower && k < 0.25f) {
            b->h = (uint8_t)(TOWER + rnd() * 25);        /* tower 95-120 */
        } else if (k < 0.5f) {
            b->h = (uint8_t)(45 + rnd() * 15);           /* low 45-60 */
        } else {
            b->h = (uint8_t)(60 + rnd() * 30);           /* medium 60-90 */
        }
    } else {
        b->w = (uint8_t)(14 + rnd() * 20);
        b->h = (uint8_t)(35 + rnd() * 50);
    }
    b->cols = (uint8_t)((b->w - 4) / WSTEP);
    b->cols = b->cols > WCOLS ? WCOLS : b->cols;
    b->rows = (uint8_t)((b->h - 8) / WSTEP);
    b->rows = b->rows > WROWS ? WROWS : b->rows;
    float r = rnd();
    b->roof = r < 0.5f ? 0 : (r < 0.7f ? 1 : (r < 0.85f ? 2 : 3));
    b->hue = (uint8_t)(rnd() * 255);
    if (front && b->rows && b->cols) {   /* 2-4 windows always on, on the lower floors */
        int low = b->rows < 14 ? b->rows : 14;
        b->nkeep = (uint8_t)(2 + rnd() * 3);
        for (int i = 0; i < b->nkeep; i++) {
            b->keep[i] = (uint8_t)((int)(rnd() * low) * WCOLS + (int)(rnd() * b->cols));
        }
    }
}

/* the moon's place on each sky (Night and Neon on the right, Sunset on the left) */
static int moon_x(int sky) { return sky == 1 ? 90 : 340; }
static int moon_y(int sky) { return sky == 1 ? 17 : 22; }

/* how a building stands now: those under the current moon are lowered, with a plain
 * roof, so the moon stays clear even at its biggest beat; the rest keep their height */
static void shape(const bld_t *b, int sky, int *h, int *rows, int *roof_type)
{
    *h = b->h;
    *rows = b->rows;
    *roof_type = b->roof;
    int mx = moon_x(sky), half = sky == 1 ? 12 : 16;
    if (b->x + b->w > mx - half && b->x < mx + half) {
        int top = moon_y(sky) + (sky == 1 ? 9 : 13) + 3;   /* below the moon at its biggest */
        int most = GROUND - top;
        if (*h > most) {
            *h = most;
        }
        int rw = (*h - 8) / WSTEP;
        *rows = rw < *rows ? rw : *rows;
        *roof_type = 0;
    }
}

/* keep a row filled from the left edge of the view to just past the right */
static void fill_row(bld_t *row, int *n, float view, bool front)
{
    /* drop buildings gone off the left */
    int drop = 0;
    while (drop < *n && row[drop].x + row[drop].w < view - 2) {
        drop++;
    }
    if (drop) {
        memmove(row, row + drop, sizeof(bld_t) * (size_t)(*n - drop));
        *n -= drop;
    }
    while (*n < BLD) {
        float x = *n ? row[*n - 1].x + row[*n - 1].w + (front ? (rnd() < 0.3f ? 2 + rnd() * 6 : 0) : rnd() * 3) : view - 10;
        if (x > view + VW + 4) {
            break;
        }
        make(&row[*n], x, front, *n && row[*n - 1].h >= TOWER);
        (*n)++;
    }
}

static void on_note(int ch, int note, int vel, bool on, void *ctx)
{
    (void)ctx;
    if (!on) {
        return;
    }
    if (ch == 9) {
        if (note == 35 || note == 36) {
            s_moon = 1.0f;
            if (s_storm) {
                s_flash = 1.0f;
            } else {
                s_shine = 1.0f;
            }
        } else if (note == 38 || note == 40 || note == 39 || note == 49 || note == 57 || note == 52 || note == 55) {
            if (!s_storm) {   /* a handful of stars sparkle at once */
                for (int i = 0; i < 6; i++) {
                    s_m->tw[(int)(rnd() * STARS)] = 1.0f;
                }
                return;
            }
            /* a bolt of lightning from the top of the sky, ending above the rooftops */
            for (int i = 0; i < BOLTS; i++) {
                bolt_t *b = &s_m->bolt[i];
                if (b->life > 0) {
                    continue;
                }
                float x = 20 + rnd() * (VW - 40), y = 0;
                float end = 40 + rnd() * 45;
                for (int p = 0; p < BOLT_PTS; p++) {
                    b->x[p] = (int16_t)x;
                    b->y[p] = (int16_t)y;
                    x += (rnd() - 0.5f) * 22;
                    y += end / (BOLT_PTS - 1) * (0.6f + 0.8f * rnd());
                }
                b->branch = rnd() < 0.7f ? (int8_t)(2 + rnd() * 5) : -1;
                if (b->branch >= 0) {
                    b->bx = (int16_t)(b->x[b->branch] + (rnd() < 0.5f ? -1 : 1) * (15 + rnd() * 25));
                    b->by = (int16_t)(b->y[b->branch] + 12 + rnd() * 20);
                }
                b->life = 1.0f;
                s_flash = s_flash > 0.6f ? s_flash : 0.6f;
                break;
            }
        }
        return;
    }
    /* its own star sparkles */
    s_m->tw[((note % 24) * 7 + ch * 13) % STARS] = 1.0f;
    /* which building: the note name and channel pick one of those on screen */
    int vis[BLD], nv = 0;
    for (int i = 0; i < s_m->nf; i++) {
        float x = s_m->front[i].x;
        if (x + s_m->front[i].w > 0 && x < VW && s_m->front[i].cols && s_m->front[i].rows) {
            vis[nv++] = i;
        }
    }
    if (!nv) {
        return;
    }
    bld_t *b = &s_m->front[vis[((note % 12) * 7 + ch * 5) % nv]];
    /* low notes low floors, high notes high floors */
    float f = clamp1((float)(note - 28) / 68.0f);
    int h, rows, rt;
    shape(b, s_sky, &h, &rows, &rt);   /* no windows above a lowered roof */
    if (rows < 1) {
        return;
    }
    int row = (int)(f * (float)(rows - 1) + 0.5f);
    int n = 2 + vel / 32;
    for (int i = 0; i < n; i++) {
        int r = row + (i >= 3 ? (i & 1 ? 1 : -1) : 0);
        r = r < 0 ? 0 : r;
        r = r >= rows ? rows - 1 : r;
        b->win[r][(int)(rnd() * b->cols)] = 255;
    }
}

/* a filled circle */
static void disc(int cx, int cy, float r, uint16_t c)
{
    int ri = (int)r;
    for (int y = -ri; y <= ri; y++) {
        int w = (int)(sqrtf(r * r - (float)(y * y)) + 0.5f);
        viz_fill(cx - w, cy + y, w * 2 + 1, 1, c);
    }
}

/* window colour choice i for a building: Warm, the 8 colours, or Rainbow (its own colour).
 * In the Neon sky, Warm gives every building its own colour too */
static uint16_t win_col(int i, int sky, uint8_t hue)
{
    if (i == 9 || (i == 0 && sky == 2)) {
        return viz_rainbow(hue);
    }
    return i >= 1 && i <= 8 ? viz_col(i - 1) : RGB(255, 200, 90);
}

/* build the city from its seed (the stars and storms keep their own randomness) */
static void city_build(void)
{
    uint32_t keep = s_seed;
    s_seed = s_city_seed;
    s_m->nf = s_m->nb = 0;
    fill_row(s_m->front, &s_m->nf, 0, true);
    fill_row(s_m->back, &s_m->nb, 0, false);
    s_seed = keep;
}

/* the sky: 0 Night, 1 Sunset, 2 Neon */
static void make_sky(int sky)
{
    for (int y = 0; y < VH; y++) {
        float t = (float)y / (float)(VH - 1);   /* 0 top .. 1 bottom */
        uint16_t c;
        if (sky == 0) {
            c = gfx_blend(RGB(30, 40, 90), RGB(4, 6, 22), (uint8_t)(t * t * 255));
        } else if (sky == 1) {
            c = t < 0.55f ? gfx_blend(RGB(200, 60, 110), RGB(40, 20, 80), (uint8_t)(t / 0.55f * 255))
                          : gfx_blend(RGB(255, 170, 60), RGB(200, 60, 110), (uint8_t)((t - 0.55f) / 0.45f * 255));
        } else {
            c = gfx_blend(RGB(20, 0, 30), RGB(0, 0, 0), (uint8_t)(t * 255));
        }
        s_m->sky[y] = c;
    }
    s_m->sky_for = sky;
}

static void roof(const bld_t *b, int type, int x, int top, uint16_t c)
{
    switch (type) {
    case 1:
        viz_fill(x + b->w / 4, top - 5, b->w / 2, 5, c);
        break;
    case 2: {
        float qx[4] = { (float)(x + b->w / 2 - 3), (float)(x + b->w / 2 + 3), (float)(x + b->w / 2 + 1), (float)(x + b->w / 2 - 1) };
        float qy[4] = { (float)top, (float)top, (float)(top - 12), (float)(top - 12) };
        viz_quad(qx, qy, c);
        break;
    }
    case 3:
        viz_fill(x + b->w / 3, top - 9, 1, 9, c);
        break;
    default:
        break;
    }
}

void vz_skyline_draw(int colour, int opt, bool active, bool fresh)
{
    if (!s_m) {
        if (!(s_m = viz_alloc(sizeof(sk_mem_t)))) {
            viz_clear(C_BG);
            return;
        }
        fresh = true;
    }
    int sky = opt % 3;
    s_sky = sky;
    if (fresh) {
        memset(s_m, 0, sizeof(*s_m));
        s_m->sky_for = -1;
        for (int i = 0; i < STARS; i++) {
            s_m->sx[i] = (uint8_t)(rnd() * 255);
            s_m->sy[i] = (uint8_t)(rnd() * (GROUND - 45));
            s_m->sp[i] = (uint8_t)(rnd() * 255);
        }
        vz_scan_reset(&s_m->scan);
        s_flash = s_moon = s_shine = s_cloud = 0;
        s_storm = false;
        s_storm_left = 1200 + rnd() * 1200;   /* the first storm after 20-40 s */
        s_fly = 0;
        s_fly_wait = 180 + rnd() * 300;   /* the first one after 3-8 seconds */
        if (!s_city_made) {
            s_city_made = true;
            s_city_song = g_mon.song;
            s_city_seed = s_seed ^ 0x9E3779B9u;
        }
        city_build();
    }
    if (g_mon.song != s_city_song) {   /* a new song: a new city */
        s_city_song = g_mon.song;
        s_city_seed = (uint32_t)(rnd() * 16777216.0f) * 2654435761u + s_city_song;
        city_build();
    }
    if (s_m->sky_for != sky) {
        make_sky(sky);
    }
    int64_t now = esp_timer_get_time();
    float dt = (float)(now - s_last_us) / 16667.0f;
    s_last_us = now;
    if (fresh || dt <= 0 || dt > 6) {
        dt = 1;
    }
    s_tick += dt;

    (void)active;
    vz_scan(&s_m->scan, on_note, NULL);

    /* window colour: Warm (0), the 8 colours (1..8), Rainbow (9), Cycle (10) fading
     * through all of them */
    int ca = colour, cb = colour;
    uint8_t ct = 0;
    if (colour >= 10) {
        viz_get_cycle(&ca, &cb, &ct);
    }

    /* sky, lit up by the lightning: brightest high up, flickering as it fades */
    float fl = s_flash * (0.75f + 0.25f * sinf(s_tick * 2.3f));
    uint16_t lit = sky == 1 ? RGB(255, 220, 230) : (sky == 2 ? RGB(200, 160, 255) : RGB(170, 185, 255));
    uint16_t row[GROUND];   /* the sky colour on each line now */
    for (int y = 0; y < GROUND; y++) {
        float k = fl * (1.0f - 0.5f * (float)y / GROUND);
        row[y] = k > 0.02f ? gfx_blend(lit, s_m->sky[y], (uint8_t)(clamp1(k) * 235)) : s_m->sky[y];
        viz_fill(0, y, VW, 1, row[y]);
    }
    /* stars: a gentle twinkle of their own, sparkling with the music, faded by a storm */
    {
        float clear = 1.0f - 0.85f * s_cloud, sp = powf(0.93f, dt);
        for (int i = 0; i < STARS; i++) {
            int x = (int)((float)s_m->sx[i] * VW / 255.0f), y = s_m->sy[i];
            if (sky == 1 && y > 45) {
                continue;   /* at sunset only the darker top of the sky has stars */
            }
            float tw = 0.5f + 0.5f * sinf(s_tick * 0.05f + (float)s_m->sp[i]);
            float b = (0.2f + 0.25f * tw + 0.8f * s_m->tw[i] + 0.35f * s_shine) * clear;
            s_m->tw[i] *= sp;
            uint16_t c = gfx_blend(0xFFFF, row[y], (uint8_t)(clamp1(b) * 255));
            viz_px(x, y, c);
            if (b > 0.7f) {   /* a bright sparkle: a little cross */
                uint16_t c2 = gfx_blend(0xFFFF, row[y], (uint8_t)(clamp1((b - 0.7f) * 2.0f) * 255));
                viz_px(x - 1, y, c2);
                viz_px(x + 1, y, c2);
                viz_px(x, y - 1, c2);
                viz_px(x, y + 1, c2);
            }
        }
    }
    /* the moon, on every sky: swells and glows on the kick. At sunset it is smaller and
     * paler, high in the darker sky; in Neon it has a glowing ring in the neon colour */
    {
        int mx = moon_x(sky), my = moon_y(sky);
        float rad = (sky == 1 ? 6.0f : 9.0f) + (sky == 1 ? 3.0f : 4.0f) * s_moon;
        uint16_t face = sky == 1 ? RGB(250, 225, 220) : RGB(235, 235, 210);
        if (sky == 2) {
            uint16_t ring = gfx_blend(win_col(cb, sky, 150), win_col(ca, sky, 150), ct);
            disc(mx, my, rad + 3.0f + 3.0f * s_moon, ring);
            disc(mx, my, rad + 1.5f, row[my]);
        } else if (s_moon > 0.05f) {   /* a soft glow round it */
            disc(mx, my, rad + 6.0f * s_moon, gfx_blend(face, row[my], (uint8_t)(s_moon * 110)));
        }
        disc(mx, my, rad, gfx_blend(0xFFFF, face, (uint8_t)(s_moon * 200)));
    }
    if (sky == 1) {   /* the sun going down: swells on the kick */
        int sr = (int)(26.0f + 5.0f * s_moon);
        for (int y = 0; y < sr; y++) {
            int w = (int)sqrtf((float)(sr * sr - (sr - y) * (sr - y)));
            if ((y / 3) % 3 == 2 && y > 12) {
                continue;   /* stripes across the low half */
            }
            viz_fill(300 - w, GROUND - sr + y, w * 2, 1, gfx_blend(RGB(255, 230, 120), RGB(255, 90, 80), (uint8_t)(255 - y * 255 / sr)));
        }
    }
    /* a plane or birds crossing, now and then */
    if (!s_fly) {
        s_fly_wait -= dt;
        if (s_fly_wait <= 0) {
            s_fly = rnd() < 0.5f ? 1 : 2;
            s_fly_dir = rnd() < 0.5f ? -1.0f : 1.0f;
            s_fly_x = s_fly_dir > 0 ? -20.0f : VW + 20.0f;
            s_fly_y = s_fly == 1 ? 8 + rnd() * 18 : 20 + rnd() * 30;
            s_fly_n = 3 + (int)(rnd() * 3);
        }
    } else {
        s_fly_x += s_fly_dir * (s_fly == 1 ? 0.8f : 0.9f) * dt;
        int x = (int)s_fly_x, y = (int)s_fly_y;
        if (s_fly == 1) {   /* plane: a dark shape with a red light and a white strobe */
            uint16_t body = sky == 1 ? RGB(40, 20, 50) : RGB(115, 120, 150);
            int d = s_fly_dir > 0 ? 1 : -1;
            viz_fill(x - 4, y, 9, 1, body);              /* fuselage */
            viz_fill(x, y - 2, 1, 5, body);              /* wings */
            viz_px(x - 4 * d, y - 1, body);              /* tail */
            viz_px(x - 4 * d, y - 2, body);
            if (((int)(s_tick / 30.0f)) & 1) {
                viz_px(x, y + 2, RGB(255, 40, 40));
            }
            if (((int)s_tick % 70) < 4) {
                viz_px(x + 4 * d, y, 0xFFFF);
                viz_px(x, y - 2, 0xFFFF);
            }
        } else {             /* birds: a loose flock of little flapping Vs */
            uint16_t bc = sky == 1 ? RGB(30, 10, 30) : RGB(150, 155, 185);
            for (int i = 0; i < s_fly_n; i++) {
                int bx = x - (int)s_fly_dir * (i * 9 + (i & 1) * 3);
                int by = y + (i * 5) % 11 - 4 + (int)(1.5f * sinf(s_tick * 0.08f + (float)i));
                bool up = ((int)(s_tick / 9.0f) + i) & 1;
                viz_px(bx, by, bc);
                viz_px(bx - 1, by - (up ? 1 : 0), bc);
                viz_px(bx + 1, by - (up ? 1 : 0), bc);
                viz_px(bx - 2, by - (up ? 2 : 0), bc);
                viz_px(bx + 2, by - (up ? 2 : 0), bc);
                viz_px(bx - 3, by - (up ? 3 : 0), bc);
                viz_px(bx + 3, by - (up ? 3 : 0), bc);
            }
        }
        if (s_fly_x < -60 || s_fly_x > VW + 60) {
            s_fly = 0;
            s_fly_wait = 600 + rnd() * 900;   /* the next one 10-25 seconds later */
        }
    }

    /* lightning bolts, behind the buildings: white-hot, with a glow, flickering out */
    for (int i = 0; i < BOLTS; i++) {
        bolt_t *b = &s_m->bolt[i];
        if (b->life <= 0) {
            continue;
        }
        b->life -= 0.05f * dt;
        if (b->life > 0.35f || ((int)(s_tick * 0.5f) & 1)) {
            uint16_t core = scale(0xFFFF, 0.5f + 0.5f * b->life);
            uint16_t glow = gfx_blend(lit, s_m->sky[20], (uint8_t)(clamp1(b->life) * 160));
            for (int p = 0; p + 1 < BOLT_PTS; p++) {
                viz_line(b->x[p] - 1, b->y[p], b->x[p + 1] - 1, b->y[p + 1], glow);
                viz_line(b->x[p] + 2, b->y[p], b->x[p + 1] + 2, b->y[p + 1], glow);
                viz_line(b->x[p], b->y[p], b->x[p + 1], b->y[p + 1], core);
                viz_line(b->x[p] + 1, b->y[p], b->x[p + 1] + 1, b->y[p + 1], core);
            }
            if (b->branch >= 0) {
                viz_line(b->x[b->branch], b->y[b->branch], b->bx, b->by, core);
            }
        }
    }

    float flare = s_flash * 0.5f;   /* the lightning catches the buildings a little */
    /* back row: dark, a few windows on, slow */
    uint16_t backc = sky == 1 ? RGB(82, 38, 82) : (sky == 2 ? RGB(0, 0, 0) : RGB(34, 40, 72));
    /* Night and Sunset: a soft outline round every building so they show on the screen */
    uint16_t edge_f = sky == 1 ? RGB(150, 75, 120) : RGB(62, 68, 95);
    uint16_t edge_b = gfx_blend(edge_f, backc, 140);
    backc = gfx_blend(RGB(120, 120, 160), backc, (uint8_t)(flare * 60));
    for (int i = 0; i < s_m->nb; i++) {
        const bld_t *b = &s_m->back[i];
        int x = (int)b->x, bh, rows, rt;
        shape(b, sky, &bh, &rows, &rt);
        int top = GROUND - bh;
        if (x + b->w < 0 || x >= VW) {
            continue;
        }
        viz_fill(x, top, b->w, bh, backc);
        roof(b, rt, x, top, backc);
        if (sky != 2) {
            viz_fill(x, top, b->w, 1, edge_b);
            viz_fill(x, top, 1, bh, edge_b);
            viz_fill(x + b->w - 1, top, 1, bh, edge_b);
        }
        if (sky == 2) {
            uint16_t oc = scale(viz_rainbow(b->hue), 0.45f);
            viz_fill(x, top, b->w, 1, oc);
            viz_fill(x, top, 1, bh, oc);
            viz_fill(x + b->w - 1, top, 1, bh, oc);
        }
        /* a scatter of dim windows that stay on */
        uint16_t dw = scale(gfx_blend(win_col(cb, sky, b->hue), win_col(ca, sky, b->hue), ct), 0.3f + 0.2f * flare);
        for (int r = 0; r < rows; r += 2) {
            for (int c = 0; c < b->cols; c++) {
                if (((b->hue + r * 7 + c * 13) % 9) == 0) {
                    viz_fill(x + 3 + c * WSTEP, top + 5 + r * WSTEP, 2, 2, dw);
                }
            }
        }
    }
    /* front row */
    uint16_t frontc = sky == 1 ? RGB(46, 20, 52) : (sky == 2 ? RGB(0, 0, 0) : RGB(20, 24, 46));
    frontc = gfx_blend(RGB(90, 90, 130), frontc, (uint8_t)(flare * 70));
    float fade = powf(0.992f, dt);   /* lit windows go out over a few seconds */
    for (int i = 0; i < s_m->nf; i++) {
        bld_t *b = &s_m->front[i];
        int x = (int)b->x, bh, rows, rt;
        shape(b, sky, &bh, &rows, &rt);
        int top = GROUND - bh;
        if (x + b->w < 0 || x >= VW) {
            continue;
        }
        viz_fill(x, top, b->w, bh, frontc);
        roof(b, rt, x, top, frontc);
        uint16_t bc = gfx_blend(win_col(cb, sky, b->hue), win_col(ca, sky, b->hue), ct);
        uint16_t edge = sky == 2 ? bc : edge_f;
        viz_fill(x, top, b->w, 1, edge);
        viz_fill(x, top, 1, bh, edge);
        viz_fill(x + b->w - 1, top, 1, bh, edge);
        uint16_t unlit = gfx_blend(scale(bc, 0.2f), frontc, 255);
        for (int r = 0; r < rows; r++) {
            int wy = GROUND - 4 - WIN - r * WSTEP;   /* row 0 is the bottom floor */
            for (int c = 0; c < b->cols; c++) {
                uint8_t v = b->win[r][c];
                for (int k = 0; k < b->nkeep; k++) {   /* always on: a steady softer glow */
                    if (b->keep[k] == r * WCOLS + c && v < KEEP_LEVEL) {
                        v = KEEP_LEVEL;
                    }
                }
                int wx = x + 3 + c * WSTEP;
                if (v > 8) {
                    float k = (float)v / 255.0f;
                    uint16_t lc = k > 0.85f ? gfx_blend(0xFFFF, bc, (uint8_t)((k - 0.85f) * 6 * 160)) : bc;
                    viz_fill(wx, wy, WIN, WIN, scale(lc, 0.15f + 0.85f * k + flare * 0.3f));
                    b->win[r][c] = (uint8_t)((float)b->win[r][c] * fade);
                } else {
                    viz_fill(wx, wy, WIN, WIN, scale(unlit, 1.0f + flare));
                }
            }
        }
    }
    /* street, with lamps */
    viz_fill(0, GROUND, VW, STREET, RGB(10, 10, 14));
    for (int x = 6; x < VW; x += 24) {
        viz_fill(x, GROUND + 1, 2, 2, RGB(255, 200, 110));
    }
    s_flash *= powf(0.88f, dt);
    s_shine *= powf(0.9f, dt);
    /* storms come and go */
    s_storm_left -= dt;
    if (s_storm_left <= 0) {
        s_storm = !s_storm;
        s_storm_left = s_storm ? STORM : 1800 + rnd() * 1800;   /* then clear for 30-60 s */
    }
    s_cloud += ((s_storm ? 1.0f : 0.0f) - s_cloud) * clamp1(0.02f * dt);
    s_moon *= powf(0.86f, dt);
}
