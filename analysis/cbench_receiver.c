/* cbench_receiver.c -- compiled (C) counterpart of the `bin_greedy` receiver arm.
 *
 * Algorithm and arithmetic are the same as analysis/microbench_receiver_v2.py:
 *   decode : 38-byte fixed-layout records -> (x, y, vx, vy) as doubles
 *   assoc  : n x n squared-distance matrix, global ascending order, 5 m gate
 *   update : alpha-beta track update, unmatched detections spawn new tracks
 *
 * Differences from the Python arm, and why they are the point of the exercise:
 *   - the decode writes a flat double array instead of a list of 4-tuples;
 *   - the sort is qsort over one packed array instead of np.argsort over a
 *     materialised matrix;
 *   - there is no interpreter overhead per element.
 * Everything else -- including the order in which the greedy pass breaks at the
 * gate and the order in which unmatched detections are appended -- is identical,
 * so the two arms can be checked for bit-exact agreement (see --check in
 * analysis/microbench_receiver_c.py).
 *
 * The timed region excludes the initial allocation: buffers are sized once per
 * (n, reps) cell and reused, exactly as the Python arm reuses its payload.
 *
 * build: gcc -O2 -ffp-contract=off -fPIC -shared -o libcbench.so analysis/cbench_receiver.c
 *
 * `-ffp-contract=off` is not cosmetic.  AArch64 has a fused multiply-add in its
 * base ISA and GCC defaults to -ffp-contract=fast there, so `tr += ALPHA * r`
 * compiles to a single-rounding fmadd while CPython performs two separately
 * rounded operations.  Without the flag the two arms diverge by one ulp from the
 * first update onward, and the equivalence check in the driver fails at n >= 16.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define REC_BYTES 38
#define CELL_M 5.0
#define GATE2 (CELL_M * CELL_M)
#define ALPHA 0.6
#define BETA 0.2

typedef struct {
    double c;
    int idx;
} pair_t;

/* Sorting.
 *
 * glibc qsort() is deliberately NOT used: its comparator is an indirect call,
 * and at n = 300 that is 90,000 elements and roughly 1.5e6 indirect calls, which
 * costs more than the whole Python arm.  np.argsort is an introsort with the
 * comparison inlined, so an inlined quicksort is the fair compiled counterpart.
 * The sort is only ever applied to distinct random keys, so tie order is
 * irrelevant to the comparison (and the equivalence check confirms it).
 */
static void swap_pair(pair_t *a, pair_t *b)
{
    pair_t t = *a;
    *a = *b;
    *b = t;
}

static void insertion_sort(pair_t *a, int lo, int hi)
{
    for (int i = lo + 1; i <= hi; i++) {
        pair_t v = a[i];
        int j = i - 1;
        while (j >= lo && a[j].c > v.c) {
            a[j + 1] = a[j];
            j--;
        }
        a[j + 1] = v;
    }
}

static void sort_pairs(pair_t *a, int lo, int hi)
{
    while (hi - lo > 16) {
        const int mid = lo + ((hi - lo) >> 1);
        if (a[mid].c < a[lo].c) swap_pair(&a[mid], &a[lo]);
        if (a[hi].c < a[lo].c) swap_pair(&a[hi], &a[lo]);
        if (a[hi].c < a[mid].c) swap_pair(&a[hi], &a[mid]);
        const double pivot = a[mid].c;
        int i = lo;
        int j = hi;
        while (i <= j) {
            while (a[i].c < pivot) i++;
            while (a[j].c > pivot) j--;
            if (i <= j) {
                swap_pair(&a[i], &a[j]);
                i++;
                j--;
            }
        }
        if (j - lo < hi - i) {
            sort_pairs(a, lo, j);
            lo = i;
        } else {
            sort_pairs(a, i, hi);
            hi = j;
        }
    }
    insertion_sort(a, lo, hi);
}

static uint64_t now_ns(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

/* One full receiver step: decode -> associate -> update.
 * trk holds `nt` tracks of 5 doubles (x, y, vx, vy, age); capacity is 2n.
 * Returns the number of matches made in this step. */
static int step(int n, const unsigned char *recbytes, double *trk, int *nt,
                double *d4, double *cost, pair_t *order, int *mti, int *mdi,
                unsigned char *used_t, unsigned char *used_d)
{
    /* ---- decode (zero-copy in spirit: read the fields where they lie) ---- */
    for (int i = 0; i < n; i++) {
        const unsigned char *p = recbytes + (size_t)i * REC_BYTES;
        float fx, fy, fvx, fvy;
        memcpy(&fx, p + 4, 4);
        memcpy(&fy, p + 8, 4);
        memcpy(&fvx, p + 12, 4);
        memcpy(&fvy, p + 16, 4);
        d4[4 * i + 0] = (double)fx;
        d4[4 * i + 1] = (double)fy;
        d4[4 * i + 2] = (double)fvx;
        d4[4 * i + 3] = (double)fvy;
    }

    /* ---- association: full cost matrix, then one global ascending pass ---- */
    int m = 0;
    for (int ti = 0; ti < n; ti++) {
        const double tx = trk[5 * ti + 0];
        const double ty = trk[5 * ti + 1];
        for (int di = 0; di < n; di++) {
            const double dx = tx - d4[4 * di + 0];
            const double dy = ty - d4[4 * di + 1];
            const double c = dx * dx + dy * dy;
            cost[(size_t)ti * n + di] = c;
            order[m].c = c;
            order[m].idx = ti * n + di;
            m++;
        }
    }
    sort_pairs(order, 0, m - 1);

    memset(used_t, 0, (size_t)n);
    memset(used_d, 0, (size_t)n);
    int nm = 0;
    for (int k = 0; k < m; k++) {
        /* Cost is ascending, so the first entry above the gate ends the pass.
         * Any entry above the gate is necessarily unmatched, hence checking the
         * gate before the used-flags is equivalent to the Python order. */
        if (order[k].c > GATE2) break;
        const int flat = order[k].idx;
        const int ti = flat / n;
        const int di = flat - ti * n;
        if (used_t[ti] || used_d[di]) continue;
        used_t[ti] = 1;
        used_d[di] = 1;
        mti[nm] = ti;
        mdi[nm] = di;
        nm++;
    }

    /* ---- update: matched tracks move, unmatched detections spawn tracks ---- */
    for (int k = 0; k < nm; k++) {
        const int ti = mti[k];
        const int di = mdi[k];
        const double rx = d4[4 * di + 0] - trk[5 * ti + 0];
        const double ry = d4[4 * di + 1] - trk[5 * ti + 1];
        trk[5 * ti + 0] += ALPHA * rx;
        trk[5 * ti + 1] += ALPHA * ry;
        trk[5 * ti + 2] += BETA * rx;
        trk[5 * ti + 3] += BETA * ry;
    }
    int nt2 = *nt;
    for (int di = 0; di < n; di++) {
        if (used_d[di]) continue;
        trk[5 * nt2 + 0] = d4[4 * di + 0];
        trk[5 * nt2 + 1] = d4[4 * di + 1];
        trk[5 * nt2 + 2] = d4[4 * di + 2];
        trk[5 * nt2 + 3] = d4[4 * di + 3];
        trk[5 * nt2 + 4] = 1.0;
        nt2++;
    }
    if (nt2 > n) nt2 = n;   /* tracks = update(...)[:n] */
    *nt = nt2;
    return nm;
}

/* Run `warmup` untimed steps followed by `reps` timed steps.
 *   recbytes : n * 38 bytes, the encoded record array
 *   tracks0  : n * 5 doubles, the initial track state
 *   out_ns   : reps entries, per-repetition wall time in ns
 *   trk_out  : n * 5 doubles, final track state (for the equivalence check)
 * Returns 0 on success, negative on allocation failure. */
int cbench(int n, int reps, int warmup,
           const unsigned char *recbytes, const double *tracks0,
           uint64_t *out_ns, double *trk_out)
{
    if (n <= 0 || reps <= 0) return -1;
    const int cap = 2 * n;
    const size_t m = (size_t)n * (size_t)n;

    double *trk = (double *)malloc(sizeof(double) * 5 * (size_t)cap);
    double *d4 = (double *)malloc(sizeof(double) * 4 * (size_t)n);
    double *cost = (double *)malloc(sizeof(double) * m);
    pair_t *order = (pair_t *)malloc(sizeof(pair_t) * m);
    int *mti = (int *)malloc(sizeof(int) * (size_t)n);
    int *mdi = (int *)malloc(sizeof(int) * (size_t)n);
    unsigned char *used_t = (unsigned char *)malloc((size_t)n);
    unsigned char *used_d = (unsigned char *)malloc((size_t)n);
    if (!trk || !d4 || !cost || !order || !mti || !mdi || !used_t || !used_d) {
        free(trk); free(d4); free(cost); free(order);
        free(mti); free(mdi); free(used_t); free(used_d);
        return -2;
    }

    memcpy(trk, tracks0, sizeof(double) * 5 * (size_t)n);
    int nt = n;

    for (int w = 0; w < warmup; w++)
        (void)step(n, recbytes, trk, &nt, d4, cost, order, mti, mdi, used_t, used_d);

    for (int r = 0; r < reps; r++) {
        const uint64_t t0 = now_ns();
        (void)step(n, recbytes, trk, &nt, d4, cost, order, mti, mdi, used_t, used_d);
        const uint64_t t1 = now_ns();
        out_ns[r] = t1 - t0;
    }

    if (trk_out) memcpy(trk_out, trk, sizeof(double) * 5 * (size_t)n);

    free(trk); free(d4); free(cost); free(order);
    free(mti); free(mdi); free(used_t); free(used_d);
    return 0;
}

/* Number of matches and total matched cost for a single step, used by the
 * equivalence check against the Python arm. */
int cbench_matches(int n, const double *tracks0, const unsigned char *recbytes,
                   int *out_ti, int *out_di, double *out_cost)
{
    const size_t m = (size_t)n * (size_t)n;
    double *trk = (double *)malloc(sizeof(double) * 5 * (size_t)(2 * n));
    double *d4 = (double *)malloc(sizeof(double) * 4 * (size_t)n);
    double *cost = (double *)malloc(sizeof(double) * m);
    pair_t *order = (pair_t *)malloc(sizeof(pair_t) * m);
    int *mti = (int *)malloc(sizeof(int) * (size_t)n);
    int *mdi = (int *)malloc(sizeof(int) * (size_t)n);
    unsigned char *used_t = (unsigned char *)malloc((size_t)n);
    unsigned char *used_d = (unsigned char *)malloc((size_t)n);
    if (!trk || !d4 || !cost || !order || !mti || !mdi || !used_t || !used_d) {
        free(trk); free(d4); free(cost); free(order);
        free(mti); free(mdi); free(used_t); free(used_d);
        return -1;
    }
    memcpy(trk, tracks0, sizeof(double) * 5 * (size_t)n);
    int nt = n;
    int nm = step(n, recbytes, trk, &nt, d4, cost, order, mti, mdi, used_t, used_d);
    double tot = 0.0;
    for (int k = 0; k < nm; k++) {
        out_ti[k] = mti[k];
        out_di[k] = mdi[k];
        /* cost[] still holds the pre-update matrix, so this is the matched cost */
        tot += cost[(size_t)mti[k] * n + mdi[k]];
    }
    *out_cost = tot;
    free(trk); free(d4); free(cost); free(order);
    free(mti); free(mdi); free(used_t); free(used_d);
    return nm;
}
