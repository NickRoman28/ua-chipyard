# Embench-iot: a second workload for "big scan + hot data" behaviour

## Why a second suite

PolyBench (dense linear algebra and stencils) showed SRRIP beating LRU mainly
on `lu` and a few 2-way cases, with under 1% speedup elsewhere. SRRIP is
designed for access patterns that mix a **hot, reused set** with **large
one-pass scans**. PolyBench has few of those, so a workload with that shape
was needed.

## What was considered

| Candidate | Shape | Verdict |
|---|---|---|
| **Embench-iot** (embench/embench-iot) | 22 small C programs, bare-metal friendly, self-verifying, integer ones need no FPU | **Chosen.** Already a Chipyard submodule, builds with the same toolchain. |
| riscv-tests `spmv` | CSR scan + gathers from a hot vector | Good shape, but input is a fixed header file and too small to pressure 8 KiB. Kept as a possible follow-up. |
| riscv-tests `vvadd`, `memcpy`, STREAM | pure streaming | No hot data, so every policy ties. Not informative. |
| CoreMark, Dhrystone | tiny working set | Fits in the cache, only compulsory misses. |
| GAP / graph suites, SPEC | right shape | Need an OS, C++ or gigabyte inputs. Not runnable on this bare-metal core. |

## How the Embench programs were screened

All 17 integer Embench programs were built with the same counter harness as
PolyBench and run on Spike's cache model (`--dc`), which reports misses without
needing a hardware simulation. (`wikisort` does not link bare-metal and was
dropped; the floating-point programs need an FPU this core lacks.)
Misses per 1000 instructions for the whole program, including start-up, so
about 0.3 is the floor:

| Benchmark | Instr (K) | 8 KiB 4-way | 8 KiB 2-way | 64 KiB 4-way |
|---|---|---|---|---|
| matmult-int | 3181 | **4.96** | 4.76 | 0.37 |
| nettle-aes | 5028 | **2.80** | 2.39 | 0.17 |
| huffbench | 3013 | **1.40** | 1.35 | 0.33 |
| tarfind | 2494 | **1.29** | 1.27 | 0.35 |
| sglib-combined | 2572 | **1.14** | 1.13 | 0.34 |
| statemate | 1376 | 0.79 | 0.79 | 0.49 |
| aha-mont64, nsichneu, ud, primecount, slre, qrduino, edn, md5sum, picojpeg, crc32, nettle-sha256 | 1900-4300 | 0.25-0.56 | | |

A benchmark is only useful here if it misses much more at 8 KiB than at
64 KiB, because that gap is capacity pressure that a replacement policy can
change. Five programs show it; the rest fit in the cache.

## Which fit the "scan + hot data" shape best

1. **nettle-aes**: AES with lookup tables. The tables are hot and reused on
   every block while the plaintext and ciphertext buffers stream through once.
   This is the textbook case SRRIP targets. Best fit.
2. **huffbench**: Huffman coding. Hot tree and frequency tables, with the input
   scanned. Good fit.
3. **tarfind**: scans a large buffer for a pattern while the pattern and
   state stay hot. Good fit, mostly scan.
4. **sglib-combined**: list, tree and hash-table operations. Pointer chasing
   over reused structures. Moderate fit.
5. **matmult-int**: dense matrix multiply, the same behaviour as PolyBench
   `gemm`. Included as a control that should look like the existing results.

## Caveats

- Embench problem sizes are fixed (they are meant for microcontrollers), so
  there is no 0.5x/1x/2x scaling as with PolyBench. Each benchmark runs once
  per configuration (size tag `E`).
- Their miss rates (1 to 5 MPKI) are much lower than PolyBench's, so expect
  smaller absolute differences between policies.
- The cache-pollution pass and counter window are the same as for PolyBench;
  Embench's own `warm_caches` is not used.
- Embench is built unmodified; only a new `main` and trigger functions
  (`tests/harness/embench_bm.c`) are supplied.

## How to run

```
python3 -I run_sweep.py --suite embench                 # 5 benchmarks x 9 configs
python3 -I run_sweep.py --suite embench --configs lru4 --kernels eb-nettle-aes
```

Results go to `results/results_embench.csv` (separate from the PolyBench
`results.csv`). Correctness is Embench's built-in `verify_benchmark`, checked
on Spike, and every simulator run's instruction count is compared to Spike.
