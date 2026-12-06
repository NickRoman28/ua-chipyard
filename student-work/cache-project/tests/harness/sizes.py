#!/usr/bin/env python3
"""Per-kernel PolyBench dimensions so the working set is 0.5x/1x/2x/4x the
L1 D$ capacity.

    python3 sizes.py table            # show the sizing math for every kernel
    python3 sizes.py defs gemm S1     # -D flags for one kernel/size
    python3 sizes.py path gemm        # kernel .c path relative to polybench/

Capacity = sets * ways * block = 8192 B: every config compared is 8 KiB
(Rocket caps the D$ at 64 sets, so a 2-way cache cannot exceed 8 KiB). Element = int = 4 B. footprint(n) counts every byte the kernel
touches; n is the integer that puts footprint(n) closest to ratio * capacity.
Tags: S1=0.5x  S2=1x  S3=2x  (default sweep).  S4=4x is opt-in (EXTRA_SIZES):
it adds ~20M instructions per config (lu S4 alone is ~77 min in Verilator).
"""
import sys

CAPACITY = 32 * 4 * 64
E = 4
TSTEPS = 4
SIZES = {"S1": 0.5, "S2": 1.0, "S3": 2.0}      # default sweep
EXTRA_SIZES = {"S4": 4.0}                        # opt-in, build.sh/defs still accept it

def sq(*names):
    return lambda n: {k: n for k in names}

# name: (path, defines(n), footprint_bytes(n), description of footprint)
KERNELS = {
    "gemm":       ("linear-algebra/blas/gemm/gemm.c",
                   sq("NI", "NJ", "NK"),
                   lambda n: 3 * n * n * E, "A+B+C = 3 n^2 e"),
    "2mm":        ("linear-algebra/kernels/2mm/2mm.c",
                   sq("NI", "NJ", "NK", "NL"),
                   lambda n: 5 * n * n * E, "A+B+C+D+tmp = 5 n^2 e"),
    "atax":       ("linear-algebra/kernels/atax/atax.c",
                   sq("M", "N"),
                   lambda n: (n * n + 3 * n) * E, "A + x,y,tmp = (n^2+3n) e"),
    "bicg":       ("linear-algebra/kernels/bicg/bicg.c",
                   sq("M", "N"),
                   lambda n: (n * n + 4 * n) * E, "A + s,q,p,r = (n^2+4n) e"),
    "mvt":        ("linear-algebra/kernels/mvt/mvt.c",
                   sq("N"),
                   lambda n: (n * n + 4 * n) * E, "A + x1,x2,y1,y2 = (n^2+4n) e"),
    "jacobi-2d":  ("stencils/jacobi-2d/jacobi-2d.c",
                   lambda n: {"N": n, "TSTEPS": TSTEPS},
                   lambda n: 2 * n * n * E, "A+B = 2 n^2 e (TSTEPS=%d)" % TSTEPS),
    "seidel-2d":  ("stencils/seidel-2d/seidel-2d.c",
                   lambda n: {"N": n, "TSTEPS": TSTEPS},
                   lambda n: n * n * E, "A = n^2 e (TSTEPS=%d)" % TSTEPS),
    "lu":         ("linear-algebra/solvers/lu/lu.c",
                   sq("N"),
                   lambda n: n * n * E, "A = n^2 e"),
    "trisolv":    ("linear-algebra/solvers/trisolv/trisolv.c",
                   sq("N"),
                   lambda n: (n * (n + 1) // 2 + 2 * n) * E,
                   "lower-tri L + x,b = (n(n+1)/2+2n) e"),
    "covariance": ("datamining/covariance/covariance.c",
                   sq("M", "N"),
                   lambda n: (2 * n * n + n) * E, "data+cov+mean = (2n^2+n) e"),
}

def pick_n(kernel, ratio):
    fp = KERNELS[kernel][2]
    target = ratio * CAPACITY
    return min(range(4, 1024), key=lambda n: abs(fp(n) - target))

def defs(kernel, size):
    n = pick_n(kernel, {**SIZES, **EXTRA_SIZES}[size])
    return KERNELS[kernel][1](n)

if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "defs":
        print(" ".join("-D%s=%d" % kv for kv in sorted(defs(sys.argv[2], sys.argv[3]).items())))
    elif cmd == "path":
        print(KERNELS[sys.argv[2]][0])
    elif cmd == "kernels":
        print(" ".join(KERNELS))
    elif cmd == "table":
        print("capacity = %d B, element = %d B\n" % (CAPACITY, E))
        print("%-11s %-5s %6s %5s %9s %6s   %s" % ("kernel", "size", "target", "n", "footprint", "ratio", "formula"))
        for k, (p, d, fp, desc) in KERNELS.items():
            for s, r in SIZES.items():
                n = pick_n(k, r)
                print("%-11s %-5s %6d %5d %9d %6.2f   %s" % (k, s, r * CAPACITY, n, fp(n), fp(n) / CAPACITY, desc))
