#!/usr/bin/env python3
"""PolyBench x L1-D$ replacement-policy sweep on Verilator.

Run INSIDE the chipyard container (needs env.sh, make, sbt, riscv gcc, spike):

    python3 -I /workspace/student-work/cache-project/run_sweep.py            # default sweep
    python3 -I .../run_sweep.py --list                                       # show registry
    python3 -I .../run_sweep.py --configs random4 lru4 srrip4 --sizes S1 S2  # pick subset
    python3 -I .../run_sweep.py --steps csv                                  # just rebuild results.csv

Steps (default: all, in order):
    prepare  install SRRIP rocket-chip sources + link student configs into chipyard
    build    `make CONFIG=<X>` once per config (skipped if up to date)
    bins     build every kernel x size RISC-V binary (tests/harness/build.sh)
    check    build array-dump variants; Spike output must equal an x86 host build
    spike    run each binary on Spike: exact instret, used for scheduling and
             as a check that Verilator retires the same instruction count
    run      Verilator, one process per (config, kernel, size), in parallel,
             program fast-loaded with +loadmem (identical cycles, ~2x faster)
    csv      parse every RESULT line under results/raw/ into results/results.csv
    plot     plot_results.py: IEEE-style figures in results/figures/ + summary CSVs

Resumable: a (config, kernel, size) whose raw log already holds a RESULT line
is skipped unless --force.

ADDING A POLICY / CONFIG: add one Cfg(...) line to REGISTRY below (and the Scala
class to a file in CONFIG_SCALA). The default set is the 3 policies x {2,4,8} ways
grid (9 configs, all 8 KiB). srrip16 and baseline are registered but opt-in:
`--configs srrip16`, or `--configs all`.
"""
import argparse
import csv
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent                    # .../student-work/cache-project
HARNESS = HERE / "tests" / "harness"
sys.path.insert(0, str(HARNESS))
import sizes as pbsizes                                    # noqa: E402  (CAPACITY, KERNELS, SIZES)

CHIPYARD = Path(os.environ.get("CHIPYARD", "/workspace/chipyard"))
SIMDIR = CHIPYARD / "sims" / "verilator"
ROCKET_SCALA = CHIPYARD / "generators" / "rocket-chip" / "src" / "main" / "scala"
CONFIG_DST = CHIPYARD / "generators" / "chipyard" / "src" / "main" / "scala" / "config"

OUT = HERE / "results" / "build"                           # binaries, logs, stamps (gitignored)
RAW = HERE / "results" / "raw"                             # one log per (config, kernel, size)
CSV_PATH = HERE / "results" / "results.csv"

# rocket-chip files replaced by the SRRIP implementation (source -> destination)
SRRIP_FILES = {
    HERE / "srrip-src" / "Replacement.scala": ROCKET_SCALA / "util" / "Replacement.scala",
    HERE / "srrip-src" / "DCache.scala": ROCKET_SCALA / "rocket" / "DCache.scala",
}
# student Scala configs linked into chipyard's config package
CONFIG_SCALA = [HERE / "CacheReplacementConfigs.scala", HERE / "SRRIPConfigs.scala"]
# everything whose change must trigger a simulator rebuild
STAMP_INPUTS = list(SRRIP_FILES) + CONFIG_SCALA + [Path("/workspace/course/configs/CourseRocketConfig.scala")]


# --------------------------------------------------------------------------- registry
@dataclass(frozen=True)
class Cfg:
    key: str          # short CLI name
    scala: str        # Chipyard config class (CONFIG=...)
    policy: str       # replacementPolicy string given to DCacheParams
    sets: int
    ways: int
    default: bool = True      # part of the default sweep?
    note: str = ""

    @property
    def capacity(self):
        return self.sets * self.ways * 64


# Order here is the order rows appear in results.csv.
REGISTRY = [
    Cfg("random2", "Random2WayConfig", "random", 64, 2),
    Cfg("random4", "Random4WayConfig", "random", 32, 4),
    Cfg("random8", "Random8WayConfig", "random", 16, 8),
    Cfg("lru2",    "LRU2WayConfig",    "lru",    64, 2),
    Cfg("lru4",    "LRU4WayConfig",    "lru",    32, 4),
    Cfg("lru8",    "LRU8WayConfig",    "lru",    16, 8),
    Cfg("srrip2",  "SRRIP2WayConfig",  "srrip",  64, 2),
    Cfg("srrip4",  "SRRIP4WayConfig",  "srrip",  32, 4),
    Cfg("srrip8",  "SRRIP8WayConfig",  "srrip",  16, 8),
    Cfg("srrip16", "SRRIP16WayConfig", "srrip",   8, 16, default=False),
    Cfg("baseline", "BaselineConfig",  "random", 64, 1, default=False,
        note="4 KiB direct-mapped; NOT capacity-comparable, reference only"),
]
BY_KEY = {c.key: c for c in REGISTRY}
BY_SCALA = {c.scala: c for c in REGISTRY}

SIZES_ALL = {**pbsizes.SIZES, **pbsizes.EXTRA_SIZES, "E": 0}   # E = Embench (fixed-size, no scaling)

# Embench-iot benchmarks whose data does not fit comfortably in the 8 KiB D$ (screened with
# Spike's cache model, see docs/EMBENCH.md). Kernel name in the sweep is "eb-<name>", size "E".
EMBENCH = ["matmult-int", "nettle-aes", "huffbench", "tarfind", "sglib-combined"]
EB_KERNELS = [f"eb-{k}" for k in EMBENCH]


def is_eb(kernel):
    return kernel.startswith("eb-")
RESULT_RE = re.compile(
    r"RESULT kernel=(\S+) size=(\S+) cycles=(\d+) instret=(\d+) dmiss=(\d+) imiss=(\d+)")
SPIKE_ISA = "rv64imafdc_zicntr_zihpm"     # needs C (toolchain emits RVC) + counter extensions


# --------------------------------------------------------------------------- helpers
def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def sh(cmd, logfile=None, timeout=None, cwd=None):
    """Run a command in a bash shell with chipyard's env.sh sourced."""
    full = f"cd {CHIPYARD} && source env.sh >/dev/null 2>&1 && cd {cwd or CHIPYARD} && {cmd}"
    out = open(logfile, "w") if logfile else subprocess.PIPE
    p = subprocess.run(["bash", "-c", full], stdout=out, stderr=subprocess.STDOUT,
                       text=True, timeout=timeout)
    if logfile:
        out.close()
    return p


def sha_of(paths):
    h = hashlib.sha256()
    for p in paths:
        h.update(str(p.name).encode())
        h.update(p.read_bytes() if p.exists() else b"<missing>")
    return h.hexdigest()


def parse_result(text):
    m = None
    for m in RESULT_RE.finditer(text):
        pass
    if not m:
        return None
    k, s, c, i, d, im = m.groups()
    return dict(kernel=k, size=s, cycles=int(c), instret=int(i), dmiss=int(d), imiss=int(im))


def raw_path(cfg, kernel, size):
    return RAW / cfg.key / f"{kernel}_{size}.log"


def bin_path(kernel, size):
    return OUT / "riscv" / f"{kernel}_{size}.riscv"


def spike_path(kernel, size):
    return OUT / "spike" / f"{kernel}_{size}.log"


# --------------------------------------------------------------------------- steps
def step_prepare(cfgs):
    # 1. SRRIP sources into rocket-chip (idempotent; original saved once)
    backup = OUT / "orig"
    backup.mkdir(parents=True, exist_ok=True)
    for src, dst in SRRIP_FILES.items():
        if not dst.exists():
            sys.exit(f"missing rocket-chip file {dst} - is CHIPYARD={CHIPYARD} right?")
        if not (backup / dst.name).exists():
            shutil.copy2(dst, backup / dst.name)
        if dst.read_bytes() != src.read_bytes():
            shutil.copyfile(src, dst)
            log(f"prepare: installed {src.name} -> {dst.relative_to(CHIPYARD)}")
        else:
            log(f"prepare: {dst.name} already up to date")
    # 2. student configs into chipyard's config package
    for f in CONFIG_SCALA:
        dst = CONFIG_DST / f.name
        if dst.is_symlink() or dst.exists():
            if dst.is_symlink() and dst.resolve() == f.resolve():
                continue
            dst.unlink()
        try:
            dst.symlink_to(f)
        except OSError:
            shutil.copyfile(f, dst)
        log(f"prepare: linked {f.name}")
    # 3. every selected config class must exist in the Scala we just linked
    text = "".join(f.read_text() for f in CONFIG_SCALA) + \
        Path("/workspace/course/configs/CourseRocketConfig.scala").read_text()
    for c in cfgs:
        if not re.search(rf"class\s+{c.scala}\b", text):
            sys.exit(f"config class {c.scala} (key {c.key}) not found in the Scala sources")


def step_build(cfgs, build_jobs, force):
    stamp_dir = OUT / "stamps"
    stamp_dir.mkdir(parents=True, exist_ok=True)
    want = sha_of(STAMP_INPUTS)
    for c in cfgs:
        sim = SIMDIR / f"simulator-chipyard.harness-{c.scala}"
        stamp = stamp_dir / f"{c.scala}.sha"
        if not force and sim.exists() and stamp.exists() and stamp.read_text() == want:
            log(f"build: {c.scala} up to date")
            continue
        logf = OUT / "logs" / f"build_{c.scala}.log"
        logf.parent.mkdir(parents=True, exist_ok=True)
        log(f"build: {c.scala} (-j{build_jobs}) -> {logf}")
        t0 = time.time()
        p = sh(f"make CONFIG={c.scala} -j{build_jobs}", logfile=logf, cwd=SIMDIR)
        if p.returncode != 0 or not sim.exists():
            sys.exit(f"build of {c.scala} failed, see {logf}")
        stamp.write_text(want)
        log(f"build: {c.scala} done in {(time.time() - t0) / 60:.1f} min")


def _bin_inputs_mtime():
    files = [HARNESS / n for n in ("build.sh", "build_embench.sh", "sizes.py", "perf.h", "pb_int.h",
                                   "polybench_bm.c", "embench_bm.c")]
    files += list((HARNESS / "patches").glob("*.patch"))
    return max(f.stat().st_mtime for f in files)


def step_bins(kernels, sizes, jobs):
    (OUT / "riscv").mkdir(parents=True, exist_ok=True)
    newest = _bin_inputs_mtime()
    todo = [(k, s) for k in kernels for s in sizes
            if not bin_path(k, s).exists() or bin_path(k, s).stat().st_mtime < newest]
    log(f"bins: {len(todo)} to build, {len(kernels) * len(sizes) - len(todo)} up to date")

    def one(ks):
        k, s = ks
        p = sh(f"OUT={OUT} PY=python3 {HARNESS}/build.sh riscv {k} {s}")
        if p.returncode != 0 or not bin_path(k, s).exists():
            raise RuntimeError(f"build failed for {k} {s}:\n{p.stdout}")
    with ThreadPoolExecutor(max_workers=min(jobs, 8)) as ex:
        for f in as_completed([ex.submit(one, t) for t in todo]):
            f.result()


def step_spike(kernels, sizes, jobs):
    (OUT / "spike").mkdir(parents=True, exist_ok=True)

    def one(ks):
        k, s = ks
        lp = spike_path(k, s)
        if lp.exists() and lp.stat().st_mtime > bin_path(k, s).stat().st_mtime and parse_result(lp.read_text()):
            return
        p = sh(f"timeout 600 spike --isa={SPIKE_ISA} {bin_path(k, s)}")
        lp.write_text(p.stdout)
        if not parse_result(p.stdout):
            raise RuntimeError(f"spike produced no RESULT for {k} {s}:\n{p.stdout[-500:]}")
    with ThreadPoolExecutor(max_workers=min(jobs, 8)) as ex:
        for f in as_completed([ex.submit(one, (k, s)) for k in kernels for s in sizes]):
            f.result()
    log("spike: all kernel/size binaries run and report RESULT")


def step_check(kernels, sizes, jobs):
    """Correctness: array dump from Spike must equal an x86 host build, byte for byte."""
    (OUT / "check").mkdir(parents=True, exist_ok=True)

    def one(ks):
        k, s = ks
        if is_eb(k):     # Embench checks its own result: require VERIFY ok=1 on Spike
            r = sh(f"timeout 600 spike --isa={SPIKE_ISA} {bin_path(k, s)}")
            return k, s, None if f"VERIFY kernel={k} ok=1" in r.stdout else "Embench verify_benchmark failed"
        sp = sh(f"OUT={OUT} PY=python3 {HARNESS}/build.sh riscv-dump {k} {s} && "
                f"OUT={OUT} PY=python3 {HARNESS}/build.sh host-dump {k} {s}")
        if sp.returncode != 0:
            return k, s, f"build failed: {sp.stdout[-400:]}"
        h = subprocess.run([str(OUT / "host" / f"{k}_{s}")], capture_output=True, text=True, timeout=300)
        r = sh(f"timeout 600 spike --isa={SPIKE_ISA} {OUT}/riscv/{k}_{s}_dump.riscv")
        spike_dump = "".join(l + "\n" for l in r.stdout.splitlines() if not l.startswith("RESULT"))
        if h.returncode != 0:
            return k, s, f"host build exited {h.returncode}"
        if "".join(h.stderr) != spike_dump:
            (OUT / "check" / f"{k}_{s}.host").write_text(h.stderr)
            (OUT / "check" / f"{k}_{s}.spike").write_text(spike_dump)
            return k, s, "DUMP MISMATCH (see results/build/check/)"
        n = sum(1 for t in h.stderr.split() if re.fullmatch(r"-?[1-9]\d*", t))
        if n == 0:
            return k, s, "dump is all zeros - check is vacuous"
        return k, s, None

    bad = []
    with ThreadPoolExecutor(max_workers=min(jobs, 8)) as ex:
        for f in as_completed([ex.submit(one, (k, s)) for k in kernels for s in sizes]):
            k, s, err = f.result()
            if err:
                bad.append((k, s, err))
                log(f"check: FAIL {k} {s}: {err}")
    if bad:
        sys.exit(f"check: {len(bad)} kernel/size combinations failed correctness")
    log(f"check: correctness verified for all {len(kernels) * len(sizes)} kernel/size combinations "
        "(PolyBench: Spike == x86 host; Embench: built-in verify)")


def spike_instret(k, s):
    r = parse_result(spike_path(k, s).read_text()) if spike_path(k, s).exists() else None
    return r["instret"] if r else None


def step_run(cfgs, kernels, sizes, jobs, force, timeout_s, dry):
    jobs_list = []
    for c in cfgs:
        for k in kernels:
            for s in sizes:
                lp = raw_path(c, k, s)
                if not force and lp.exists() and parse_result(lp.read_text()):
                    continue
                jobs_list.append((c, k, s))
    # longest first (spike instret as cost proxy) so the long pole starts immediately
    jobs_list.sort(key=lambda j: -(spike_instret(j[1], j[2]) or 0))
    log(f"run: {len(jobs_list)} simulations, {jobs} in parallel")
    if dry:
        for c, k, s in jobs_list:
            print(f"  {c.key:8s} {k:11s} {s}  spike_instret={spike_instret(k, s)}")
        return
    done = [0]
    lock = threading.Lock()
    procs = set()
    failures = []

    def one(job):
        c, k, s = job
        elf = bin_path(k, s)
        sim = SIMDIR / f"simulator-chipyard.harness-{c.scala}"
        lp = raw_path(c, k, s)
        lp.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        # +loadmem backdoors the ELF into DRAM; cycle counts are identical to the TSI load
        cmd = [str(sim), "+permissive", f"+loadmem={elf}", "+permissive-off", str(elf)]
        with open(lp, "w") as fh:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT,
                                 cwd=SIMDIR, start_new_session=True)
            with lock:
                procs.add(p)
            try:
                rc = p.wait(timeout=timeout_s)
            except subprocess.TimeoutExpired:
                p.kill()
                rc = "timeout"
            finally:
                with lock:
                    procs.discard(p)
        text = lp.read_text(errors="replace")
        r = parse_result(text)
        dt = time.time() - t0
        ref = spike_instret(k, s)
        with lock:
            done[0] += 1
            n = done[0]
        if r is None or rc not in (0,):
            failures.append(job)
            log(f"[{n}/{len(jobs_list)}] FAIL {c.key} {k} {s} rc={rc} ({dt / 60:.1f} min) see {lp}")
            return
        warn = "" if ref is None or ref == r["instret"] else f"  WARN instret {r['instret']} != spike {ref}"
        log(f"[{n}/{len(jobs_list)}] ok   {c.key:8s} {k:11s} {s}  cycles={r['cycles']} "
            f"dmiss={r['dmiss']} ({dt / 60:.1f} min){warn}")

    ex = ThreadPoolExecutor(max_workers=jobs)
    try:
        futs = [ex.submit(one, j) for j in jobs_list]
        for f in as_completed(futs):
            f.result()
    except KeyboardInterrupt:
        log("interrupted - killing running simulators")
        with lock:
            for p in procs:
                p.kill()
        ex.shutdown(wait=False, cancel_futures=True)
        raise
    ex.shutdown()
    if failures:
        log(f"run: {len(failures)} simulation(s) failed: " +
            ", ".join(f"{c.key}/{k}/{s}" for c, k, s in failures))


def step_plot(suite="polybench"):
    if suite == "polybench":
        script, csv_in = "plot_results.py", CSV_PATH
    else:
        script, csv_in = "plot_embench.py", CSV_PATH.with_name("results_embench.csv")
    p = subprocess.run([sys.executable, "-I", str(HERE / script), "--csv", str(csv_in)],
                       capture_output=True, text=True)
    if p.returncode != 0:
        log("plot: FAILED (is matplotlib installed for this python?): " + p.stderr[-600:])
    else:
        log("plot: figures and summary tables written under results/")


def step_csv(cfgs, suite):
    kernel_order = {k: i for i, k in enumerate(list(pbsizes.KERNELS) + EB_KERNELS)}
    size_order = {s: i for i, s in enumerate(SIZES_ALL)}
    rows = []
    for ci, c in enumerate(cfgs):
        for lp in sorted((RAW / c.key).glob("*.log")) if (RAW / c.key).exists() else []:
            r = parse_result(lp.read_text(errors="replace"))
            if not r or is_eb(r["kernel"]) != (suite == "embench"):
                continue    # each suite has its own CSV
            ins = r["instret"]
            rows.append(dict(
                config=c.scala, policy=c.policy, ways=c.ways, kernel=r["kernel"], size=r["size"],
                cycles=r["cycles"], instret=ins, dmiss=r["dmiss"], imiss=r["imiss"],
                cpi=round(r["cycles"] / ins, 4) if ins else "",
                dmpki=round(r["dmiss"] * 1000 / ins, 4) if ins else "",
                _k=(ci, kernel_order.get(r["kernel"], 99), size_order.get(r["size"], 99))))
    rows.sort(key=lambda r: r["_k"])
    cols = ["config", "policy", "ways", "kernel", "size", "cycles", "instret", "dmiss", "imiss", "cpi", "dmpki"]
    out = CSV_PATH if suite == "polybench" else CSV_PATH.with_name("results_embench.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    log(f"csv: {len(rows)} rows -> {out}")


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--configs", nargs="+", default=None,
                    help="registry keys (see --list) or 'all'; default = every default=True entry")
    ap.add_argument("--suite", choices=["polybench", "embench"], default="polybench",
                    help="which benchmark suite sets the default --kernels/--sizes and the output CSV")
    ap.add_argument("--kernels", nargs="+", default=None,
                    help="default: all PolyBench kernels, or the screened Embench set with --suite embench")
    ap.add_argument("--sizes", nargs="+", default=None,
                    help="PolyBench default S1 S2 S3 (S4 = 4x is opt-in); Embench is always E")
    ap.add_argument("--steps", default="prepare,build,bins,spike,check,run,csv,plot")
    ap.add_argument("--jobs", type=int, default=max(1, min(16, (os.cpu_count() or 8) - 4)),
                    help="parallel simulations")
    ap.add_argument("--build-jobs", type=int, default=10, help="make -j for simulator builds")
    ap.add_argument("--timeout-hours", type=float, default=4.0, help="per-simulation timeout")
    ap.add_argument("--force", action="store_true", help="rebuild simulators / rerun finished simulations")
    ap.add_argument("--dry-run", action="store_true", help="with run: list the jobs and stop")
    ap.add_argument("--list", action="store_true", help="show the registry and exit")
    a = ap.parse_args()

    if a.list:
        print(f"{'key':9s} {'class':20s} {'policy':7s} {'sets':>4s} {'ways':>4s} {'KiB':>4s}  default")
        for c in REGISTRY:
            print(f"{c.key:9s} {c.scala:20s} {c.policy:7s} {c.sets:4d} {c.ways:4d} {c.capacity // 1024:4d}  "
                  f"{'yes' if c.default else 'no'}  {c.note}")
        return

    keys = [c.key for c in REGISTRY if c.default] if a.configs is None else \
        ([c.key for c in REGISTRY] if a.configs == ["all"] else a.configs)
    bad = [k for k in keys if k not in BY_KEY]
    if bad:
        sys.exit(f"unknown config(s) {bad}; known: {list(BY_KEY)}")
    cfgs = [BY_KEY[k] for k in keys]
    if a.kernels is None:
        a.kernels = EB_KERNELS if a.suite == "embench" else list(pbsizes.KERNELS)
    if a.sizes is None:
        a.sizes = ["E"] if a.suite == "embench" else list(pbsizes.SIZES)
    for k in a.kernels:
        if k not in pbsizes.KERNELS and not (is_eb(k) and k[3:] in EMBENCH):
            sys.exit(f"unknown kernel {k}")
    for s in a.sizes:
        if s not in SIZES_ALL:
            sys.exit(f"unknown size {s}; known: {list(SIZES_ALL)}")
    for c in cfgs:   # dataset sizes are derived from one capacity; comparing others is invalid
        if c.capacity != pbsizes.CAPACITY:
            log(f"WARNING: {c.scala} D$ is {c.capacity} B but datasets are sized for "
                f"{pbsizes.CAPACITY} B - its results are not comparable")

    steps = a.steps.split(",")
    for s in steps:
        if s not in ("prepare", "build", "bins", "spike", "check", "run", "csv", "plot"):
            sys.exit(f"unknown step {s}")
    if a.dry_run and "run" in steps:
        steps = [s for s in steps if s in ("bins", "spike", "run")]   # just enough to rank jobs
    log(f"configs={[c.key for c in cfgs]} kernels={len(a.kernels)} sizes={a.sizes} steps={steps}")

    if "prepare" in steps:
        step_prepare(cfgs)
    if "build" in steps:
        step_build(cfgs, a.build_jobs, a.force)
    if "bins" in steps:
        step_bins(a.kernels, a.sizes, a.jobs)
    if "spike" in steps:
        step_spike(a.kernels, a.sizes, a.jobs)
    if "check" in steps:
        step_check(a.kernels, a.sizes, a.jobs)
    if "run" in steps:
        step_run(cfgs, a.kernels, a.sizes, a.jobs, a.force, a.timeout_hours * 3600, a.dry_run)
    if "csv" in steps:
        step_csv(cfgs if a.configs is not None else REGISTRY, a.suite)
    if "plot" in steps:
        step_plot(a.suite)


if __name__ == "__main__":
    main()
