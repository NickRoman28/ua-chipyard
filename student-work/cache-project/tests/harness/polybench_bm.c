/* Bare-metal replacement for PolyBench's utilities/polybench.c.
 *
 * Built with -DPOLYBENCH_TIME so every kernel's main() calls
 *   polybench_timer_start(); kernel(...); polybench_timer_stop();
 *   polybench_timer_print();
 * Those three hooks are implemented here with CSR reads instead of
 * gettimeofday. Upstream sources are untouched.
 *
 * Required defines: PB_KERNEL (string), PB_SIZE (string).
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "perf.h"

#ifndef PB_POLLUTE_BYTES
#define PB_POLLUTE_BYTES 65536      /* 4x the 16 KiB D$ */
#endif

/* ---- allocation: same 4096-byte alignment as upstream posix_memalign ---- */
/* newlib here has no posix_memalign, so over-allocate and stash the raw
 * pointer just below the aligned block. */
void *polybench_alloc_data(unsigned long long n, int elt_size)
{
    size_t bytes = (size_t)n * elt_size;
    char *raw = malloc(bytes + 4096 + 16);
    if (!raw) { printf("[PolyBench] out of memory\n"); exit(1); }
    uintptr_t a = ((uintptr_t)raw + 8 + 4095) & ~(uintptr_t)4095;
    ((void **)a)[-1] = raw;
    return (void *)a;
}

void polybench_free_data(void *p) { free(((void **)p)[-1]); }

/* ---- measurement ---- */
static volatile char pb_scratch[PB_POLLUTE_BYTES] __attribute__((aligned(64)));
static struct perf_snap pb_t0, pb_t1;

/* Evict whatever init_array() left in the D$ so every policy starts the
 * kernel from a comparable (cold) state. 4x capacity so Random replacement
 * leaves ~1% residue. Runs before the window; never counted. */
static void pb_pollute(void)
{
    unsigned i;
    for (i = 0; i < PB_POLLUTE_BYTES; i += 64) (void)pb_scratch[i];
}

void polybench_timer_start(void)
{
    pb_pollute();
    perf_setup();
    perf_begin(&pb_t0);
}

void polybench_timer_stop(void)
{
    perf_end(&pb_t1);
}

void polybench_timer_print(void)
{
    printf("RESULT kernel=%s size=%s cycles=%lu instret=%lu dmiss=%lu imiss=%lu\n",
           PB_KERNEL, PB_SIZE,
           (unsigned long)(pb_t1.cycles  - pb_t0.cycles),
           (unsigned long)(pb_t1.instret - pb_t0.instret),
           (unsigned long)(pb_t1.dmiss   - pb_t0.dmiss),
           (unsigned long)(pb_t1.imiss   - pb_t0.imiss));
}
