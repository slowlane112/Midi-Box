/* A* search for route.py (built to astar.so by build.sh).
 *
 * The grid has two layers (0 = top, 1 = bottom) of nx * ny cells. A state is
 * a cell plus the direction we arrived in, so turns can cost extra: this
 * gives straight runs with 45 degree corners instead of zig-zags.
 */
#include <stdlib.h>
#include <string.h>
#include <math.h>

static const int DX[8] = {1, 1, 0, -1, -1, -1, 0, 1};
static const int DY[8] = {0, 1, 1, 1, 0, -1, -1, -1};

typedef struct { float f; int s; } item;
static item *heap; static int hn, hcap;
static void push(float f, int s) {
    if (hn == hcap) { hcap = hcap ? hcap * 2 : 1 << 16; heap = realloc(heap, hcap * sizeof(item)); }
    int i = hn++;
    while (i) { int p = (i - 1) / 2; if (heap[p].f <= f) break; heap[i] = heap[p]; i = p; }
    heap[i].f = f; heap[i].s = s;
}
static item pop(void) {
    item top = heap[0], last = heap[--hn];
    int i = 0;
    for (;;) {
        int c = 2 * i + 1; if (c >= hn) break;
        if (c + 1 < hn && heap[c + 1].f < heap[c].f) c++;
        if (heap[c].f >= last.f) break;
        heap[i] = heap[c]; i = c;
    }
    heap[i] = last;
    return top;
}

/* free:  2*N bytes, 1 where a track centre may go on that layer
 * vfree: N bytes, 1 where a via may go
 * under: N bytes, 1 where the bottom side lies under a fast line
 * src, tgt: 2*N bytes, start and goal cells
 * tx, ty, nt: goal centres for the estimate
 * cost: {via, bottom, under, turn45, turn90}
 * out: cells of the path (layer*N + y*nx + x), start to goal
 * returns path length, 0 if none */
int astar(int nx, int ny, const unsigned char *freec, const unsigned char *vfree,
          const unsigned char *under, const unsigned char *src, const unsigned char *tgt,
          const int *tx, const int *ty, int nt, const float *cost, int *out, int maxlen)
{
    int N = nx * ny, S = 2 * N * 9;
    float *dist = malloc(sizeof(float) * S);
    int *prev = malloc(sizeof(int) * S);
    unsigned char *done = calloc(S, 1);
    for (int i = 0; i < S; i++) dist[i] = 1e30f;
    hn = 0;
    float via = cost[0], bottom = cost[1], undc = cost[2], t45 = cost[3], t90 = cost[4];
#define H(c) ({ int _r = (c) % N, _x = _r % nx, _y = _r / nx; float _b = 1e30f; \
    for (int _k = 0; _k < nt; _k++) { int _dx = abs(_x - tx[_k]), _dy = abs(_y - ty[_k]); \
      float _v = (_dx > _dy ? _dx : _dy) + 0.414f * (_dx < _dy ? _dx : _dy); if (_v < _b) _b = _v; } _b; })
    for (int c = 0; c < 2 * N; c++)
        if (src[c] && !tgt[c]) { int s = c * 9 + 8; dist[s] = 0; prev[s] = -1; push(H(c), s); }
    int hit = -1;
    while (hn) {
        item it = pop();
        int s = it.s;
        if (done[s]) continue;
        done[s] = 1;
        int c = s / 9, d = s % 9;
        if (tgt[c]) { hit = s; break; }
        int l = c / N, r = c % N, x = r % nx, y = r / nx;
        float g = dist[s];
        for (int k = 0; k < 8; k++) {
            if (d < 8) {
                int t = abs(k - d); if (t > 4) t = 8 - t;
                if (t > 2) continue;           /* no sharp turns */
            }
            int xx = x + DX[k], yy = y + DY[k];
            if (xx < 0 || yy < 0 || xx >= nx || yy >= ny) continue;
            int r2 = yy * nx + xx, c2 = l * N + r2;
            if (!freec[c2]) continue;
            float step = 1.0f;
            if (k & 1) {
                if (!freec[l * N + y * nx + xx] || !freec[l * N + yy * nx + x]) continue;
                step = 1.414f;
            }
            if (l == 1) { step *= bottom; if (under[r2]) step *= undc; }
            if (d < 8 && d != k) { int t = abs(k - d); if (t > 4) t = 8 - t; step += t == 1 ? t45 : t90; }
            int s2 = c2 * 9 + k;
            float nd = g + step;
            if (nd < dist[s2]) { dist[s2] = nd; prev[s2] = s; push(nd + H(c2), s2); }
        }
        if (vfree[r]) {
            int c2 = (1 - l) * N + r, s2 = c2 * 9 + d;
            if (freec[c2]) {
                float nd = g + via * (under[r] ? undc : 1.0f);
                if (nd < dist[s2]) { dist[s2] = nd; prev[s2] = s; push(nd + H(c2), s2); }
            }
        }
    }
    int n = 0;
    if (hit >= 0) {
        int m = 0;
        for (int s = hit; s >= 0; s = prev[s]) m++;
        if (m <= maxlen) {
            n = m;
            int i = m - 1;
            for (int s = hit; s >= 0; s = prev[s]) out[i--] = s / 9;
        }
    }
    free(dist); free(prev); free(done);
    return n;
}
