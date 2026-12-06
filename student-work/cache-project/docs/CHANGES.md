# Cache-replacement project: what changed since PolyBench was added

This is a plain-language history of the major changes on the `polybench`
branch, in the order they happened, and why each was made. Commit hashes refer
to `git log` on this branch.

## Goal

Compare three L1 D-cache replacement policies on a Rocket core:
**Random, LRU and the project's own SRRIP**, each at **2, 4 and 8 ways**
(9 configurations), using PolyBench/C 4.2.1 kernels as the workload.
Only the D-cache is studied.

## 1. PolyBench added as a bare-metal suite (50a0ed1, d09433f, 044ec6a)

- PolyBench/C 4.2.1 is a git **submodule** under `tests/polybench`, pinned to
  one commit. Upstream sources are never edited.
- Ten kernels: gemm, 2mm, atax, bicg, mvt, jacobi-2d, seidel-2d, lu, trisolv,
  covariance.
- A small **harness** (`tests/harness/`) replaces PolyBench's timer:
  - `perf.h` reads `mcycle`, `minstret`, `mhpmcounter3` (D$ misses) and
    `mhpmcounter4` (I$ misses) only around the kernel call.
  - The event codes were checked against the rocket-chip source:
    D$ miss = `0x202`, I$ miss = `0x102`.
  - Each run prints one line:
    `RESULT kernel=... size=... cycles=... instret=... dmiss=... imiss=...`.
- A **cache-pollution pass** reads 4x the cache capacity before the timed
  region, so every policy starts from a comparable cache state.

## 2. Integer data instead of floating point

The Rocket config used (`BaselineConfig`) has **no FPU**, and the installed
toolchain only provides the hard-float multilib. So the kernels are built with
4-byte integer data (`-DDATA_TYPE_IS_INT`, `-fwrapv`) using the course flags.
Consequences and fixes:

- Five kernels (gemm, 2mm, atax, bicg, mvt) initialised their data with
  divisions that become zero in integer math, which would make the check
  meaningless. Small **patch files** (`tests/harness/patches/`) change the
  initialisation; the patch is applied to a *copy* at build time.
- jacobi-2d multiplied by `0.2`, which would pull in the FPU; its patch uses
  `/ 5` instead.

## 3. Correctness check

Each kernel's output arrays are dumped on **Spike** and on the host (x86) and
must match exactly. All 30 kernel/size combinations pass. Spike is also used
for exact instruction counts, which every simulator run is checked against.

## 4. Dataset sizes tied to the cache size (044ec6a, 3bd6620)

`tests/harness/sizes.py` picks each kernel's matrix size `n` so that its data
footprint is a chosen multiple of the D-cache capacity:

| Tag | Footprint / D$ capacity |
|-----|-------------------------|
| S1  | 0.5x |
| S2  | 1x |
| S3  | 2x |
| S4  | 4x (opt-in only; removed from the default sweep because it is too slow) |

The stencil kernels run 4 time steps. The 4096-byte alignment PolyBench uses
equals one cache way, so arrays all start at set 0 and conflict; this is left
as is and documented.

## 5. Simulation speed fixes

- Loading the program over the simulator's TSI link cost about 50 s per run;
  `+loadmem=<elf>` loads it directly and gives identical cycle counts.
- The default 128 KiB heap was too small for lu/trisolv at the largest size, so
  the heap was raised to 1 MiB (77dd660).
- A race in the build script (different sizes of one kernel patching the same
  file) was fixed by using one work directory per size.

## 6. Sweep automation (5084547, 73d1b5f, 5541fa7)

`run_sweep.py` does everything: install the SRRIP sources, build the
Verilator simulators, build binaries, run Spike, check correctness, run the
simulators in parallel, write `results.csv`, and make the plots. It is
restartable (finished runs are skipped) and has a `--dry-run`.

## 7. Cache geometry: why every config is 8 KiB (4f4bf3d)

The first plan used 16 KiB caches. Building a 16 KiB 2-way cache failed:
Rocket requires `sets x block size <= 4 KiB` (the set index must fit in the
page offset), which means **at most 64 sets with 64-byte blocks**. A 2-way
cache is therefore capped at 8 KiB. (The course comment saying the limit grew
with the number of ways was wrong.)

All configurations were changed to the same capacity, 8 KiB, so that
associativity and policy are the only variables:

| Ways | Sets | Size |
|------|------|------|
| 2 | 64 | 8 KiB |
| 4 | 32 | 8 KiB |
| 8 | 16 | 8 KiB |

Changes were made in `CacheReplacementConfigs.scala` (Random, LRU) and
`SRRIPConfigs.scala` (SRRIP; a 16-way 8 KiB config is also defined but not in
the default sweep). `sizes.py` capacity was updated to 8192 bytes, the
pollution buffer to 32 KiB, and the dataset sizes were re-derived.

## 8. Results and plots (a40cf00, 6aea601)

- 270 runs completed (9 configs x 10 kernels x 3 sizes). Every run's
  instruction count matches Spike.
- The nine `lu` S3 runs first hit a 4-hour timeout; they were rerun with an
  8-hour limit and took about 144 minutes each.
- `results/results.csv` is the raw table (plus CPI and D$ MPKI);
  `results_wide.csv` and `summary_vs_lru.csv` are derived.
- `results/figures/` has IEEE-style PDF and PNG plots (fig1 to fig4).

## Headline findings

- SRRIP has 5-7% fewer D$ misses than LRU at 2-way, 3% fewer at 4-way and
  about equal at 8-way (geomean over the 10 kernels).
- Random has 5-55% more misses than LRU on average.
- Runtime differences are under 1% on average because the 1-bit multiplier
  gives a CPI of about 5. The exception is `lu` at 2x capacity, where SRRIP is
  1.8-4.6% faster than LRU.
- Each point is one deterministic simulation (Random uses a fixed seed), so
  there are no error bars.
