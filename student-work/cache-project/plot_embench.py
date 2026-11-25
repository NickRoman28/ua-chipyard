#!/usr/bin/env python3
"""IEEE-style figures for the Embench-iot sweep (results/results_embench.csv).

    python3 -I plot_embench.py        # -> results/figures_embench/*.pdf + *.png

Reuses the style of plot_results.py. Embench has one fixed problem size per
benchmark, so figures are per benchmark and per associativity (no size axis).
Every point is one deterministic simulation; no error bars.
"""
import argparse
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import matplotlib                                  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                    # noqa: E402
import numpy as np                                 # noqa: E402
import plot_results as pr                          # noqa: E402

ORDER = ["eb-nettle-aes", "eb-huffbench", "eb-tarfind", "eb-sglib-combined", "eb-matmult-int"]


def pretty(k):
    return k[3:]


def bench_list(rows):
    return [k for k in ORDER if any(x[2] == k for x in rows)]


def fig_summary(rows, outdir):
    ways = sorted({k[1] for k in rows})
    ks = bench_list(rows)
    fig, axs = plt.subplots(1, 2, figsize=(pr.COL2, 2.0))
    for ax, field, invert, yl in ((axs[0], "dmpki", False, "D$ MPKI rel. to LRU"),
                                  (axs[1], "cycles", True, "Speedup over LRU")):
        ax.axhline(1.0, color="k", lw=0.8, ls="--", label="LRU (reference = 1)", zorder=1)
        for p in ("random", "srrip"):
            ys = [pr.ratio_vs_lru(rows, p, w, "E", ks, field, invert) for w in ways]
            ax.plot(ways, ys, label=pr.LABEL[p], color=pr.STYLE[p]["color"],
                    marker=pr.STYLE[p]["marker"], zorder=3)
        ax.set_xscale("log", base=2)
        ax.set_xticks(ways)
        ax.set_xticklabels([str(w) for w in ways])
        ax.set_xlabel("Associativity (ways)")
        ax.set_ylabel(yl)
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.08))
    fig.tight_layout()
    pr.save(fig, outdir, "eb_fig1_summary_vs_lru")


def bars(rows, outdir, name, field, ylabel, invert_ratio=None):
    ways = sorted({k[1] for k in rows})
    ks = bench_list(rows)
    pols = [p for p in pr.POLICIES if any(x[0] == p for x in rows)
            and not (invert_ratio is not None and p == "lru")]   # LRU is the 0% reference
    fig, axs = plt.subplots(len(ways), 1, figsize=(pr.COL2, 1.5 * len(ways) + 0.4), sharex=True)
    axs = np.atleast_1d(axs)
    width = 0.8 / len(pols)
    for ax, w in zip(axs, ways):
        for i, p in enumerate(pols):
            ys = []
            for k in ks:
                a, b = rows.get((p, w, k, "E")), rows.get(("lru", w, k, "E"))
                if not a or not b:
                    ys.append(np.nan)
                elif invert_ratio is None:
                    ys.append(a[field])
                else:   # speedup over LRU, in percent
                    ys.append((b["cycles"] / a["cycles"] - 1) * 100)
            ax.bar(np.arange(len(ks)) + (i - (len(pols) - 1) / 2) * width, ys, width * 0.92,
                   color=pr.STYLE[p]["color"], hatch=pr.STYLE[p]["hatch"], edgecolor="k",
                   linewidth=0.4, label=pr.LABEL[p], zorder=3)
        if invert_ratio is not None:
            ax.axhline(0, color="k", lw=0.6)
        ax.set_ylabel(f"{w}-way\n{ylabel}")
    axs[-1].set_xticks(np.arange(len(ks)))
    axs[-1].set_xticklabels([pretty(k) for k in ks])
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=3, bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout()
    pr.save(fig, outdir, name)


def write_table(rows, resdir):
    ways = sorted({k[1] for k in rows})
    ks = bench_list(rows)
    out = resdir / "summary_embench_vs_lru.csv"
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["policy", "ways", "kernel", "dmpki", "cpi", "dmpki_ratio_vs_lru", "speedup_vs_lru"])
        for p in pr.POLICIES:
            for wy in ways:
                for k in ks:
                    a, b = rows.get((p, wy, k, "E")), rows.get(("lru", wy, k, "E"))
                    if a and b:
                        w.writerow([p, wy, pretty(k), a["dmpki"], a["cpi"],
                                    round(a["dmiss"] / b["dmiss"], 4) if b["dmiss"] else "",
                                    round(b["cycles"] / a["cycles"], 4)])
    print("wrote", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(HERE / "results" / "results_embench.csv"))
    ap.add_argument("--outdir", default=None)
    a = ap.parse_args()
    csv_path = Path(a.csv)
    outdir = Path(a.outdir) if a.outdir else csv_path.parent / "figures_embench"
    pr.set_style()
    rows = pr.load(csv_path)
    fig_summary(rows, outdir)
    bars(rows, outdir, "eb_fig2_mpki_per_benchmark", "dmpki", "D$ MPKI")
    bars(rows, outdir, "eb_fig3_speedup_per_benchmark", "cycles", "speedup vs LRU (%)", invert_ratio=True)
    write_table(rows, csv_path.parent)


if __name__ == "__main__":
    main()
