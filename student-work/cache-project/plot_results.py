#!/usr/bin/env python3
"""IEEE-style figures and summary tables from results/results.csv.

    python3 -I plot_results.py                          # -> results/figures/*.pdf + *.png
    python3 -I plot_results.py --csv X.csv --outdir D   # other input / output

Needs matplotlib + numpy (container: /opt/conda/bin/python3; or any host python).

Style: IEEE Transactions column widths (3.5 in single, 7.16 in double), 8 pt
Times-compatible serif (STIX), vector PDF with embedded TrueType (Type 42) fonts
plus 600 dpi PNG. Colours are the Okabe-Ito colour-blind-safe set and every
series also differs in marker/hatch and in luminance, so figures stay legible
in grayscale print.

Every point is one deterministic simulation (Random uses Rocket's fixed-seed
LFSR), so there are no error bars. Summary rows across kernels use the
geometric mean of per-kernel ratios.
"""
import argparse
import csv
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent

KERNELS = ["gemm", "2mm", "atax", "bicg", "mvt", "jacobi-2d", "seidel-2d", "lu", "trisolv", "covariance"]
POLICIES = ["random", "lru", "srrip"]
LABEL = {"random": "Random", "lru": "LRU", "srrip": "SRRIP"}
STYLE = {   # colour (Okabe-Ito), marker, hatch
    "random": dict(color="#999999", marker="s", hatch="////"),
    "lru":    dict(color="#0072B2", marker="o", hatch=""),
    "srrip":  dict(color="#D55E00", marker="^", hatch="xxxx"),
}
SIZE_LABEL = {"S1": "0.5×", "S2": "1×", "S3": "2×", "S4": "4×"}   # x D$ capacity
COL1, COL2 = 3.5, 7.16     # IEEE single / double column width, inches


def set_style():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "STIXGeneral", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8,
        "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
        "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
        "xtick.major.size": 2.5, "ytick.major.size": 2.5,
        "lines.linewidth": 1.0, "lines.markersize": 4, "hatch.linewidth": 0.4,
        "axes.grid": True, "grid.linewidth": 0.3, "grid.alpha": 0.5, "axes.axisbelow": True,
        "legend.frameon": False, "legend.handlelength": 1.6, "legend.columnspacing": 1.2,
        "pdf.fonttype": 42, "ps.fonttype": 42, "savefig.dpi": 600,
        "savefig.bbox": "tight", "savefig.pad_inches": 0.02,
    })


def load(path):
    rows = {}
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            key = (r["policy"], int(r["ways"]), r["kernel"], r["size"])
            rows[key] = dict(cycles=int(r["cycles"]), instret=int(r["instret"]),
                             dmiss=int(r["dmiss"]), imiss=int(r["imiss"]),
                             cpi=float(r["cpi"]), dmpki=float(r["dmpki"]))
    if not rows:
        sys.exit(f"{path} has no rows")
    return rows


def gmean(xs):
    xs = [x for x in xs if x and x > 0 and math.isfinite(x)]
    return math.exp(sum(math.log(x) for x in xs) / len(xs)) if xs else float("nan")


def save(fig, outdir, name):
    outdir.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(outdir / f"{name}.{ext}")
    plt.close(fig)
    print("wrote", outdir / f"{name}.pdf")


def axes_of(rows):
    ways = sorted({k[1] for k in rows})
    sizes = sorted({k[3] for k in rows})
    kernels = [k for k in KERNELS if any(x[2] == k for x in rows)]
    pols = [p for p in POLICIES if any(x[0] == p for x in rows)]
    return ways, sizes, kernels, pols


def ratio_vs_lru(rows, policy, w, size, kernels, field, invert=False):
    """Per-kernel ratio policy/LRU (or LRU/policy when invert) -> geometric mean."""
    rs = []
    for k in kernels:
        a, b = rows.get((policy, w, k, size)), rows.get(("lru", w, k, size))
        if a and b and a[field] > 0 and b[field] > 0:
            rs.append(b[field] / a[field] if invert else a[field] / b[field])
    return gmean(rs)


# --------------------------------------------------------------------------- figures
def fig_summary(rows, outdir):
    """2 x len(sizes): geomean MPKI relative to LRU (top) and speedup over LRU (bottom)."""
    ways, sizes, kernels, pols = axes_of(rows)
    fig, axs = plt.subplots(2, len(sizes), figsize=(COL2, 3.0), sharex=True, squeeze=False)
    for j, sz in enumerate(sizes):
        for i, (field, invert, ylab) in enumerate([("dmpki", False, "D$ MPKI rel. to LRU"),
                                                   ("cycles", True, "Speedup over LRU")]):
            ax = axs[i][j]
            ax.axhline(1.0, color="k", lw=0.5, ls="--", zorder=1, label="LRU (reference = 1)")
            for p in pols:
                ys = [ratio_vs_lru(rows, p, w, sz, kernels, field, invert) if p != "lru" else 1.0 for w in ways]
                if p == "lru":
                    continue
                st = STYLE[p]
                ax.plot(ways, ys, color=st["color"], marker=st["marker"], label=LABEL[p], zorder=3)
            ax.set_xscale("log", base=2)
            ax.set_xticks(ways)
            ax.set_xticklabels([str(w) for w in ways])
            ax.minorticks_off()
            if j == 0:
                ax.set_ylabel(ylab)
            if i == 0:
                ax.set_title(f"Working set = {SIZE_LABEL.get(sz, sz)} D$ capacity")
            if i == 1:
                ax.set_xlabel("Associativity (ways)")
    h, l = axs[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=len(l), bbox_to_anchor=(0.5, 1.07))
    fig.tight_layout(h_pad=0.6, w_pad=0.8)
    save(fig, outdir, "fig1_summary_vs_lru")


def fig_kernel_bars(rows, outdir, size):
    """Grouped bars: D$ MPKI per kernel, one panel per associativity."""
    ways, _, kernels, pols = axes_of(rows)
    fig, axs = plt.subplots(len(ways), 1, figsize=(COL2, 1.25 * len(ways) + 0.6), sharex=True, squeeze=False)
    width = 0.8 / len(pols)
    x = np.arange(len(kernels))
    for i, w in enumerate(ways):
        ax = axs[i][0]
        for n, p in enumerate(pols):
            ys = [rows.get((p, w, k, size), {}).get("dmpki", np.nan) for k in kernels]
            st = STYLE[p]
            ax.bar(x + (n - (len(pols) - 1) / 2) * width, ys, width * 0.92, label=LABEL[p],
                   color=st["color"], edgecolor="k", linewidth=0.4, hatch=st["hatch"], zorder=3)
        ax.set_ylabel(f"{w}-way\nD$ MPKI")
        ax.set_xlim(-0.6, len(kernels) - 0.4)
    axs[-1][0].set_xticks(x)
    axs[-1][0].set_xticklabels(kernels, rotation=30, ha="right")
    h, l = axs[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=len(l), bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout(h_pad=0.4)
    save(fig, outdir, f"fig2_kernel_mpki_{size}")


def fig_heatmap(rows, outdir, pol, ref="lru"):
    """kernel x (size, ways) heat map of MPKI(pol)/MPKI(ref)."""
    ways, sizes, kernels, _ = axes_of(rows)
    cols = [(s, w) for s in sizes for w in ways]
    M = np.full((len(kernels), len(cols)), np.nan)
    for i, k in enumerate(kernels):
        for j, (s, w) in enumerate(cols):
            a, b = rows.get((pol, w, k, s)), rows.get((ref, w, k, s))
            if a and b and a["dmpki"] > 0 and b["dmpki"] > 0:
                M[i, j] = a["dmpki"] / b["dmpki"]
    fig, ax = plt.subplots(figsize=(COL2, 0.22 * len(kernels) + 0.9))
    lim = max(1.05, np.nanmax(np.abs(np.log2(M)))) if np.isfinite(M).any() else 1.0
    im = ax.imshow(np.log2(M), cmap="RdBu_r", vmin=-lim, vmax=lim, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            if np.isfinite(M[i, j]):
                ax.text(j, i, f"{M[i, j]:.2f}", ha="center", va="center", fontsize=5.5,
                        color="w" if abs(np.log2(M[i, j])) > 0.6 * lim else "k")
    ax.set_xticks(range(len(cols)))
    ax.set_xticklabels([f"{w}" for _, w in cols])
    ax.set_yticks(range(len(kernels)))
    ax.set_yticklabels(kernels)
    ax.grid(False)
    for g in range(1, len(sizes)):
        ax.axvline(g * len(ways) - 0.5, color="k", lw=0.8)
    for g, s in enumerate(sizes):
        ax.text((g + 0.5) * len(ways) - 0.5, -0.9, f"{SIZE_LABEL.get(s, s)} capacity", ha="center", va="bottom", fontsize=7)
    ax.set_xlabel("Associativity (ways), grouped by working-set size")
    cb = fig.colorbar(im, ax=ax, pad=0.01, fraction=0.025)
    ticks = [t for t in (0.5, 0.7, 1, 1.4, 2) if abs(math.log2(t)) <= lim]
    cb.set_ticks([math.log2(t) for t in ticks])
    cb.set_ticklabels([f"{t:g}" for t in ticks])
    cb.set_label(f"D$ MPKI, {LABEL[pol]} / {LABEL[ref]}")
    fig.tight_layout()
    save(fig, outdir, f"fig3_heatmap_{pol}_vs_{ref}")


def fig_size_scaling(rows, outdir, ways_sel):
    """Absolute geomean-normalised MPKI growth vs working set, per policy (shows where policies diverge)."""
    ways, sizes, kernels, pols = axes_of(rows)
    fig, axs = plt.subplots(1, len(ways_sel), figsize=(COL2, 2.0), sharey=True, squeeze=False)
    xs = [float(SIZE_LABEL[s][:-1]) for s in sizes]
    for j, w in enumerate(ways_sel):
        ax = axs[0][j]
        for p in pols:
            ys = [gmean([rows.get((p, w, k, s), {}).get("dmpki", np.nan) for k in kernels]) for s in sizes]
            st = STYLE[p]
            ax.plot(xs, ys, color=st["color"], marker=st["marker"], label=LABEL[p])
        ax.set_xscale("log", base=2)
        ax.set_xticks(xs)
        ax.set_xticklabels([f"{x:g}×" for x in xs])
        ax.minorticks_off()
        ax.set_title(f"{w}-way")
        ax.set_xlabel("Working set / D$ capacity")
    axs[0][0].set_ylabel("D$ MPKI (geometric mean)")
    h, l = axs[0][0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=len(l), bbox_to_anchor=(0.5, 1.08))
    fig.tight_layout()
    save(fig, outdir, "fig4_mpki_vs_working_set")


# --------------------------------------------------------------------------- tables
def write_tables(rows, resdir):
    ways, sizes, kernels, pols = axes_of(rows)
    with open(resdir / "summary_vs_lru.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["policy", "ways", "size", "ws_over_capacity", "gmean_dmpki_ratio_vs_lru",
                    "gmean_speedup_vs_lru", "gmean_dmpki", "gmean_cpi"])
        for p in pols:
            for wy in ways:
                for s in sizes:
                    w.writerow([p, wy, s, SIZE_LABEL.get(s, s)[:-1],
                                round(ratio_vs_lru(rows, p, wy, s, kernels, "dmpki"), 4),
                                round(ratio_vs_lru(rows, p, wy, s, kernels, "cycles", invert=True), 4),
                                round(gmean([rows.get((p, wy, k, s), {}).get("dmpki") for k in kernels]), 4),
                                round(gmean([rows.get((p, wy, k, s), {}).get("cpi") for k in kernels]), 4)])
    # wide per-kernel table: one row per kernel/size/ways, one column per policy
    with open(resdir / "results_wide.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["kernel", "size", "ways"] + [f"{p}_{m}" for m in ("dmpki", "cycles") for p in pols])
        for k in kernels:
            for s in sizes:
                for wy in ways:
                    vals = [rows.get((p, wy, k, s), {}) for p in pols]
                    w.writerow([k, s, wy] + [v.get("dmpki", "") for v in vals] + [v.get("cycles", "") for v in vals])
    print("wrote", resdir / "summary_vs_lru.csv", "and", resdir / "results_wide.csv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(HERE / "results" / "results.csv"))
    ap.add_argument("--outdir", default=None, help="default: <csv dir>/figures")
    a = ap.parse_args()
    csv_path = Path(a.csv)
    outdir = Path(a.outdir) if a.outdir else csv_path.parent / "figures"
    set_style()
    rows = load(csv_path)
    ways, sizes, kernels, pols = axes_of(rows)
    print(f"{len(rows)} rows; policies={pols} ways={ways} sizes={sizes} kernels={len(kernels)}")
    fig_summary(rows, outdir)
    for s in sizes:
        fig_kernel_bars(rows, outdir, s)
    for p in pols:
        if p != "lru":
            fig_heatmap(rows, outdir, p, "lru")
    fig_size_scaling(rows, outdir, ways)
    write_tables(rows, csv_path.parent if not a.outdir else outdir)


if __name__ == "__main__":
    main()
