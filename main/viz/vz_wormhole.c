/*
 * Wormhole: you fly through a bending, colourful tunnel. Rings of wall stream towards
 * you in perspective; the far end slides left, right, up and down so you see each turn
 * coming, into the dark. White lines run along the walls and round every second circle,
 * so you can see it turn and feel the speed.
 *
 * Notes spin the tunnel: a note higher than the last one twists it one way, a lower one
 * the other way, harder for louder notes, and it coasts to a stop between notes. So a
 * tune rocks the tunnel left and right as it climbs and falls.
 *
 * The tunnel runs straight for a few seconds, then turns for a few seconds. The music picks
 * each turn: a rising bass line takes it up, a falling one down, new chords left or right.
 *
 * Drums: the kick fires a shockwave out of the far end that rushes at you and bursts
 * in a flash as it passes, punching the tunnel wide and lurching you forward. The snare
 * and cymbals blast a coloured ring away down the tunnel and wash the walls white.
 *
 * Button 10: wall pattern Rings / Grid / Spiral. Button 11: Rainbow or one colour, or Cycle.
 * Memory only while on screen.
 *
 * Everything moves by the real time since the last frame (in 60ths of a second), so it runs
 * at the same speed whatever frame rate the box manages.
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

#define RINGS   30             /* rings of wall in view */
#define SEGS    32             /* wall pieces round the tunnel */
#define SEAM    2              /* a seam along the wall every this many pieces */
#define FAR_LIN 0.25f          /* rings further than this (1 near .. 0 far) use half the pieces */
#define ZNEAR   0.5f           /* depth of the nearest ring */
#define DZ      0.5f           /* depth between rings */
#define ZFAR    (DZ * (RINGS - 1))
#define ZEND    (ZNEAR + ZFAR * 0.88f)   /* where the walls stop: the dark far end */
#define RX      150.0f         /* tunnel size: screen radius at depth 1 */
#define RY      96.0f
#define BEND_X  170.0f         /* how far the far end can slide, in pixels */
#define BEND_Y  100.0f
#define BASS_TOP 52            /* notes below E3 are the bass */
#define WAVES   4
#define FLASHES 4
#define PI_F    3.14159265f

typedef struct {
    float wave[WAVES];         /* kick shockwaves rushing at you: depth, 0 = free */
    float flash[FLASHES];      /* snare rings travelling away: depth, 0 = free */
    float sinr[SEGS + 1], cosr[SEGS + 1];
    float px[RINGS][SEGS + 1], py[RINGS][SEGS + 1];   /* this frame's wall corners on screen */
    vz_scan_t scan;
} wh_mem_t;

static wh_mem_t *s_m;
static float s_scroll;         /* 0..1: how far the first ring has come towards you */
static int s_ring0;            /* ring number, for the patterns */
static float s_bx, s_by, s_tx, s_ty;   /* bend now and where it is heading (-1..1) */
static float s_wx, s_wy;               /* which way the music wants to go next */
static int s_turning;                  /* straight or turning */
static float s_left;                   /* frames (60ths of a second) left of it */
static int s_kind;                     /* last turn: 0 up/down, 1 left/right, 2 both */
static float s_lastx = 1, s_lasty = 1; /* which way the last turns went */
static float s_boom, s_snare, s_shx, s_shy, s_speed;
static float s_spin, s_twist;  /* how far round the tunnel has turned, and how fast */
static int s_last_bass = -1, s_last_note = -1, s_dir = 1, s_chord;
static int64_t s_now, s_last_us, s_chord_us;
static float s_tick;           /* 60ths of a second, for colour changes */
static uint32_t s_seed = 0x2468ACE1u;

void vz_wormhole_free(void)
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

static void on_note(int ch, int note, int vel, bool on, void *ctx)
{
    (void)ctx;
    if (!on) {
        return;
    }
    if (ch == 9) {
        if (note == 35 || note == 36) {
            for (int i = 0; i < WAVES; i++) {
                if (s_m->wave[i] <= 0) {
                    s_m->wave[i] = ZEND;
                    break;
                }
            }
        } else if (note == 38 || note == 40 || note == 39 || note == 49 || note == 57 || note == 52 || note == 55) {
            s_snare = 1.0f;
            for (int i = 0; i < FLASHES; i++) {
                if (s_m->flash[i] <= 0) {
                    s_m->flash[i] = ZNEAR + 0.3f;
                    break;
                }
            }
        }
        return;
    }
    /* the bass steers: a rising bass line takes the tunnel up, a falling one down */
    if (note < BASS_TOP) {
        if (s_last_bass >= 0 && note != s_last_bass) {
            float up = note > s_last_bass ? -0.35f : 0.35f;
            s_wy += up;
            s_wy = s_wy > 1 ? 1 : (s_wy < -1 ? -1 : s_wy);
            if (s_turning && s_ty != 0) {   /* during a turn up or down the bass leans it more */
                s_ty += up * 0.4f;
                s_ty = s_ty > 1 ? 1 : (s_ty < -1 ? -1 : s_ty);
            }
        }
        s_last_bass = note;
        return;
    }
    /* spin: up twists one way, down the other; a repeated note keeps the way it was going */
    if (s_last_note >= 0 && note != s_last_note) {
        s_dir = note > s_last_note ? 1 : -1;
    }
    s_twist += (float)s_dir * (0.006f + 0.012f * (float)vel / 127.0f);
    s_twist = s_twist > 0.09f ? 0.09f : (s_twist < -0.09f ? -0.09f : s_twist);
    s_last_note = note;
    /* a new chord swings the tunnel left or right */
    if (s_now - s_chord_us < 67000) {   /* notes within 1/15 s are one chord */
        if (++s_chord == 3) {
            s_wx = (rnd() < 0.5f ? -1.0f : 1.0f) * (0.6f + 0.4f * rnd());
        }
    } else {
        s_chord = 1;
        s_chord_us = s_now;
    }
}

/* screen position of ring point k at depth z; r < 1 is inside the wall */
static void project(float z, int k, float r, float *x, float *y)
{
    z = z < 0.15f ? 0.15f : z;
    float d = (z - ZNEAR) / ZFAR;
    float g = r * (1.0f + 0.11f * s_boom);   /* the kick punches the tunnel wide */
    d = d < 0 ? 0 : d * sqrtf(d);
    *x = VW / 2 + s_bx * BEND_X * d + s_shx + s_m->cosr[k] * RX * g / z;
    *y = VH / 2 + s_by * BEND_Y * d + s_shy + s_m->sinr[k] * RY * g / z;
}

/* a band right round the tunnel from depth z0 to z1 */
static void band(float z0, float z1, float r, uint16_t c)
{
    for (int k = 0; k < SEGS; k++) {
        float qx[4], qy[4];
        project(z0, k, r, &qx[0], &qy[0]);
        project(z0, k + 1, r, &qx[1], &qy[1]);
        project(z1, k + 1, r, &qx[2], &qy[2]);
        project(z1, k, r, &qx[3], &qy[3]);
        viz_quad(qx, qy, c);
    }
}

void vz_wormhole_draw(int colour, int opt, bool active, bool fresh)
{
    if (!s_m) {
        if (!(s_m = viz_alloc(sizeof(wh_mem_t)))) {
            viz_clear(C_BG);
            return;
        }
        fresh = true;
    }
    if (fresh) {
        memset(s_m->wave, 0, sizeof(s_m->wave));
        memset(s_m->flash, 0, sizeof(s_m->flash));
        vz_scan_reset(&s_m->scan);
        s_boom = s_snare = s_twist = 0;
        s_turning = 0;
        s_left = 90;
        s_tx = s_ty = 0;
    }
    /* time since the last frame, in 60ths of a second; a long gap (just switched to this
     * visualiser, or a stall) counts as one frame */
    s_now = esp_timer_get_time();
    float dt = (float)(s_now - s_last_us) / 16667.0f;
    s_last_us = s_now;
    if (fresh || dt <= 0 || dt > 6) {
        dt = 1;
    }
    vz_scan(&s_m->scan, on_note, NULL);
    s_tick += dt;

    /* how busy the music is sets the speed; the kick's blast lurches you forward */
    float busy = 0;
    for (int n = 24; n < 108; n++) {
        busy += (float)g_mon.energy[n];
    }
    busy = clamp1(busy / 900.0f);
    float want = active ? 0.09f + 0.3f * busy : 0.03f;
    s_speed += (want - s_speed) * clamp1(0.05f * dt);
    float speed = s_speed + 0.35f * s_boom;
    s_scroll += speed * dt;
    while (s_scroll >= 1.0f) {
        s_scroll -= 1.0f;
        s_ring0++;
    }
    /* straight for a few seconds, then a turn for a few seconds, and so on. The music picks
     * each turn: the bass up or down, chords left or right; some turns are only up or down,
     * some only left or right, some both */
    s_left -= dt;
    if (s_left <= 0) {
        s_turning = !s_turning;
        if (!s_turning) {
            s_tx = s_ty = 0;
            s_left = 120 + rnd() * 150;
        } else {
            /* never the same kind of turn twice running */
            s_kind = (s_kind + 1 + (rnd() < 0.5f ? 1 : 0)) % 3;
            /* the music's way if it has one, else mostly the other way from last time */
            float sx = s_wx != 0 ? s_wx : (rnd() < 0.7f ? -s_lastx : s_lastx) * (0.7f + 0.3f * rnd());
            float sy = (s_wy > 0.2f || s_wy < -0.2f) ? (s_wy > 0 ? 1.0f : -1.0f) : (rnd() < 0.7f ? -s_lasty : s_lasty);
            s_tx = s_kind == 0 ? 0 : sx;
            s_ty = s_kind == 1 ? 0 : sy * (0.8f + 0.2f * rnd());
            if (s_tx != 0) {
                s_lastx = s_tx > 0 ? 1.0f : -1.0f;
            }
            if (s_ty != 0) {
                s_lasty = s_ty > 0 ? 1.0f : -1.0f;
            }
            s_wx = s_wy = 0;
            s_left = 120 + rnd() * 120;
        }
    }
    s_bx += (s_tx - s_bx) * clamp1(0.03f * dt);
    s_by += (s_ty - s_by) * clamp1(0.03f * dt);
    /* the spin coasts to a stop */
    s_spin += s_twist * dt;
    s_twist *= powf(0.95f, dt);
    if (s_spin > 2 * PI_F) {
        s_spin -= 2 * PI_F;
    } else if (s_spin < 0) {
        s_spin += 2 * PI_F;
    }
    for (int k = 0; k <= SEGS; k++) {
        float a = 2 * PI_F * (float)k / SEGS + s_spin;
        s_m->sinr[k] = sinf(a);
        s_m->cosr[k] = cosf(a);
    }
    s_shx = (rnd() - 0.5f) * 6.0f * s_boom;
    s_shy = (rnd() - 0.5f) * 4.0f * s_boom;

    /* colours: Rainbow (0), one of the 8 colours (1..8), Cycle (9) */
    uint16_t solid = 0;
    bool rainbow = colour == 0;
    if (colour >= 1 && colour <= 8) {
        solid = viz_col(colour - 1);
    } else if (colour > 8) {
        int a, b;
        uint8_t t;
        viz_get_cycle(&a, &b, &t);
        if (a == 0 || b == 0) {
            rainbow = true;   /* fading to or from Rainbow: stay rainbow */
        } else {
            solid = gfx_blend(viz_col(b - 1), viz_col(a - 1), t);
        }
    }

    /* move the shockwaves and snare rings */
    for (int i = 0; i < WAVES; i++) {
        if (s_m->wave[i] > 0) {
            /* shrinks its depth by the same share each frame, so it grows steadily on the
             * screen as it comes: about half a second from the far end to you */
            s_m->wave[i] *= powf(0.903f, dt);
            if (s_m->wave[i] < 0.6f) {
                s_m->wave[i] = 0;
                s_boom = 1.0f;               /* it hits you */
            }
        }
    }
    for (int i = 0; i < FLASHES; i++) {
        if (s_m->flash[i] > 0) {
            s_m->flash[i] += 0.25f * dt;
            if (s_m->flash[i] > ZEND) {
                s_m->flash[i] = 0;
            }
        }
    }

    /* every wall corner on screen, once per frame (each is shared by four pieces) */
    {
        float g = 1.0f + 0.11f * s_boom;   /* the kick punches the tunnel wide */
        for (int j = 0; j < RINGS; j++) {
            float z = ZNEAR + DZ * (j - s_scroll);
            z = z < 0.15f ? 0.15f : z;
            float d = (z - ZNEAR) / ZFAR;
            d = d < 0 ? 0 : d * sqrtf(d);
            float cx = VW / 2 + s_bx * BEND_X * d + s_shx, cy = VH / 2 + s_by * BEND_Y * d + s_shy;
            float rx = RX * g / z, ry = RY * g / z;
            for (int k = 0; k <= SEGS; k++) {
                s_m->px[j][k] = cx + s_m->cosr[k] * rx;
                s_m->py[j][k] = cy + s_m->sinr[k] * ry;
            }
        }
    }

    viz_clear(0x0000);
    /* walls far to near, each with what is on it, so nearer walls hide what is round a bend */
    uint8_t wash = (uint8_t)(clamp1(s_snare * 0.45f + s_boom * 0.35f) * 255);
    for (int i = RINGS - 2; i >= 0; i--) {
        float zr = ZNEAR + DZ * (i - s_scroll);   /* nearer edge of this ring */
        float z0 = zr < 0.15f ? 0.15f : zr;
        if (z0 > ZEND) {
            continue;   /* lost in the dark */
        }
        int ring = s_ring0 + i;
        float lin = clamp1(1.0f - (z0 - ZNEAR) / ZFAR);   /* 1 near .. 0 far */
        float fog = 0.08f + 0.92f * lin;
        uint16_t bc = rainbow ? viz_rainbow((uint8_t)(ring * 13)) : solid;
        uint16_t seam = scale(gfx_blend(0xFFFF, bc, 210), 0.3f + 0.7f * fog);
        uint16_t circ = scale(0xFFFF, 0.3f + 0.7f * fog);
        int step = lin < FAR_LIN ? 2 : 1;   /* far away the pieces are tiny: half as many */
        for (int k = 0; k < SEGS; k += step) {
            int k2 = k + step;
            float qx[4] = { s_m->px[i][k], s_m->px[i][k2], s_m->px[i + 1][k2], s_m->px[i + 1][k] };
            float qy[4] = { s_m->py[i][k], s_m->py[i][k2], s_m->py[i + 1][k2], s_m->py[i + 1][k] };
            /* off the screen (most of the nearest ring): nothing to draw */
            float x0 = qx[0], x1 = qx[0], y0 = qy[0], y1 = qy[0];
            for (int q = 1; q < 4; q++) {
                x0 = qx[q] < x0 ? qx[q] : x0;
                x1 = qx[q] > x1 ? qx[q] : x1;
                y0 = qy[q] < y0 ? qy[q] : y0;
                y1 = qy[q] > y1 ? qy[q] : y1;
            }
            if (x1 < -2 || x0 > VW + 2 || y1 < -2 || y0 > VH + 2) {
                continue;
            }
            bool lit;
            switch (opt % 3) {
            case 0: lit = (ring & 1) != 0; break;                       /* Rings */
            case 1: lit = ((ring + k) & 1) != 0; break;                 /* Grid */
            default: lit = (((ring + k) % 6) < 3); break;               /* Spiral */
            }
            /* light from one side so the walls look round; it turns with the tunnel */
            float shade = 0.72f + 0.28f * (s_m->sinr[k] * -0.6f + s_m->cosr[k] * -0.4f);
            float b = fog * shade * (lit ? 1.0f : 0.45f) * (1.0f + 0.8f * s_boom);
            uint16_t c = scale(bc, b);
            if (wash) {
                c = gfx_blend(0xFFFF, c, (uint8_t)(wash * fog));
            }
            viz_quad(qx, qy, c);
            /* a line round every second circle, so you can feel the speed. It goes on the far
             * edge of the ring: the near edge gets painted over by the next ring in */
            if ((ring & 1) == 0) {
                viz_line((int)qx[3], (int)qy[3], (int)qx[2], (int)qy[2], circ);
                viz_line((int)qx[3], (int)qy[3] + 1, (int)qx[2], (int)qy[2] + 1, circ);
                if (lin > 0.6f) {   /* thicker close up */
                    viz_line((int)qx[3], (int)qy[3] - 1, (int)qx[2], (int)qy[2] - 1, circ);
                }
            }
            /* a seam along the wall, so you can see the tunnel turn */
            if (k % SEAM == 0) {
                viz_line((int)qx[0], (int)qy[0], (int)qx[3], (int)qy[3], seam);
                if (lin > 0.6f) {   /* thicker close up */
                    viz_line((int)qx[0] + 1, (int)qy[0], (int)qx[3] + 1, (int)qy[3], seam);
                    viz_line((int)qx[0], (int)qy[0] + 1, (int)qx[3], (int)qy[3] + 1, seam);
                }
            }
        }
        /* a shockwave rushing at you: a thick white band, several times a grid line */
        for (int w = 0; w < WAVES; w++) {
            float z = s_m->wave[w];
            if (z > 0 && z >= zr && z < zr + DZ) {
                band(z, z * 1.2f, 0.96f, 0xFFFF);
            }
        }
        /* snare rings flying away */
        for (int f = 0; f < FLASHES; f++) {
            float z = s_m->flash[f];
            if (z > 0 && z >= zr && z < zr + DZ) {
                float ff = clamp1(1.0f - (z - ZNEAR) / ZFAR);
                uint16_t fc = rainbow ? viz_rainbow((uint8_t)(int)(s_tick * 5 + 128)) : solid;
                band(z, z + 0.22f, 0.97f, scale(gfx_blend(0xFFFF, fc, 150), 0.4f + 0.6f * ff));
            }
        }
    }
    s_boom *= powf(0.905f, dt);    /* the hit lasts about a quarter of a second */
    s_snare *= powf(0.885f, dt);
}
