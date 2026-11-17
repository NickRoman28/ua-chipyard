/* Minimal perf harness for the PolyBench runs.
 *
 * Counters: mcycle, minstret, mhpmcounter3 (D$ miss), mhpmcounter4 (I$ miss).
 *
 * Event encoding, verified against rocket-chip (generators/rocket-chip/src/
 * main/scala/rocket/{RocketCore,Events}.scala, chipyard 1.14.0):
 *   perfEvents(2) = EventSet(I$ miss, D$ miss, D$ release, ITLB miss, ...)
 *   mhpmevent[7:0]  = event-set index   (eventSetIdBits = log2Ceil(3) = 2)
 *   mhpmevent[63:8] = bitmask of events within that set
 *   => I$ miss = (1 << (0+8)) | 2 = 0x102
 *      D$ miss = (1 << (1+8)) | 2 = 0x202
 * "D$ miss" is io.dmem.perf.acquire, i.e. one count per L1 refill request.
 *
 * Needs the core built with WithNPerfCounters(>=2). Without it these CSRs
 * read as zero (Spike also reads zero) - the binary still runs.
 */
#ifndef PB_PERF_H
#define PB_PERF_H

#include <stdint.h>

#define PERF_EVT_DMISS 0x202ull
#define PERF_EVT_IMISS 0x102ull

struct perf_snap { uint64_t cycles, instret, dmiss, imiss; };

static inline void perf_setup(void)
{
    asm volatile("csrw mhpmevent3, %0" :: "r"(PERF_EVT_DMISS));
    asm volatile("csrw mhpmevent4, %0" :: "r"(PERF_EVT_IMISS));
}

/* mcycle is read last at begin and first at end, so the other CSR reads sit
 * outside the cycle window. asm volatile keeps the order. */
static inline void perf_begin(struct perf_snap *s)
{
    asm volatile("csrr %0, mhpmcounter3" : "=r"(s->dmiss));
    asm volatile("csrr %0, mhpmcounter4" : "=r"(s->imiss));
    asm volatile("csrr %0, minstret"     : "=r"(s->instret));
    asm volatile("csrr %0, mcycle"       : "=r"(s->cycles));
}

static inline void perf_end(struct perf_snap *s)
{
    asm volatile("csrr %0, mcycle"       : "=r"(s->cycles));
    asm volatile("csrr %0, minstret"     : "=r"(s->instret));
    asm volatile("csrr %0, mhpmcounter3" : "=r"(s->dmiss));
    asm volatile("csrr %0, mhpmcounter4" : "=r"(s->imiss));
}

#endif
