/* Bare-metal runtime for Embench-iot under the same perf harness as PolyBench.
 *
 * Replaces Embench's support/main.c and board.c. The benchmark's own
 * benchmark() call is the only thing inside the counter window. Embench's
 * warm_caches() is NOT called; instead a read-scan of 4x D$ capacity runs
 * first (same pollution pass as polybench_bm.c) so the cache state at the
 * start of the window is comparable across replacement policies.
 */
#include <stdio.h>
#include "support.h"
#include "perf.h"

#ifndef PB_POLLUTE_BYTES
#define PB_POLLUTE_BYTES 32768
#endif
#ifndef PB_KERNEL
#define PB_KERNEL "unknown"
#endif

static volatile char pb_scratch[PB_POLLUTE_BYTES];
static struct perf_snap s0, s1;

static void pb_pollute(void)
{
    unsigned sink = 0;
    for (unsigned i = 0; i < PB_POLLUTE_BYTES; i += 64) sink += pb_scratch[i];
    asm volatile("" :: "r"(sink));
}

void initialise_board(void) {}
void start_trigger(void) { pb_pollute(); perf_setup(); perf_begin(&s0); }
void stop_trigger(void)  { perf_end(&s1); }

int main(void)
{
    volatile int result;
    initialise_board();
    initialise_benchmark();
    start_trigger();
    result = benchmark();
    stop_trigger();
    int ok = verify_benchmark(result);
    printf("RESULT kernel=%s size=E cycles=%lu instret=%lu dmiss=%lu imiss=%lu\n",
           PB_KERNEL, (unsigned long)(s1.cycles - s0.cycles),
           (unsigned long)(s1.instret - s0.instret),
           (unsigned long)(s1.dmiss - s0.dmiss),
           (unsigned long)(s1.imiss - s0.imiss));
    printf("VERIFY kernel=%s ok=%d\n", PB_KERNEL, ok);
    return 0;
}
