#!/usr/bin/env python3
"""Plots of the post-route accelerator area (results/area_results.csv, results/block_area.csv):
  area_postroute.png         total / register / combinational area per accelerator
  block_area.png             composition of each accelerator by block
  overhead_by_block.png      where the extra area of each masked accelerator goes
  block_overhead_factor.png  masked / unmasked area of every block (total and registers)
  implementation_cost.png    flip-flops, die, P&R buffers, clock tree, synthesis-to-route growth, slack
"""
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, LogNorm
from matplotlib.ticker import FuncFormatter

RES = Path(__file__).resolve().parent.parent / "results"

# Reference categorical palette (light mode), slots in fixed order.
SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
REG, COMB = SLOTS[0], SLOTS[1]
TOTAL, BASE = "#3d3c39", "#a3a29e"
SURFACE, INK, INK2, GRID = "#ffffff", "#0b0b0b", "#52514e", "#e4e3df"
SEQ_RAMP = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

BLOCKS = ["PE array", "Array masking support", "Mask RNGs", "Partial-sum accumulator",
          "Requantizer", "Activation + max-pool", "Memories", "Control, I/O, clock tree"]
TINY = {"unmasked": "Unmasked", "shared": "Shared\nmask", "indep_arr_psum": "Indep.\nmask", "indep_arr": "Indep.,\narray only"}
BLOCK_NOTE = {
    "Array masking support": "shadow column, edge logic",
    "Requantizer": "shared mask: incl. bias×m0 precompute and share buffer",
    "Memories": "flip-flop global buffers + scratchpads",
}
BCOL = dict(zip(BLOCKS, SLOTS))
FS = 11


def clean(ax, grid="y"):
    ax.set_facecolor(SURFACE)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=FS - 1, length=0)
    if grid:
        getattr(ax, f"{grid}axis").grid(True, color=GRID, linewidth=0.9)
    ax.set_axisbelow(True)


def k(v):
    return f"{v / 1000:,.1f}k" if abs(v) >= 1000 else f"{v:,.0f}"


def title(fig, text, sub, y=0.985, ysub=None):
    fig.suptitle(text, x=0.01, y=y, ha="left", fontsize=FS + 4, color=INK, fontweight="bold")
    fig.text(0.01, ysub if ysub else y - 0.05, sub, fontsize=FS - 1, color=INK2, va="top")


def load():
    rows = list(csv.DictReader(open(RES / "area_results.csv")))
    blocks = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    for r in csv.DictReader(open(RES / "block_area.csv")):
        b = blocks[r["design"]][r["block"]]
        b["total"] += float(r["total_um2"])
        b["reg"] += float(r["reg_um2"])
        b["comb"] += float(r["comb_um2"])
    return rows, blocks


def short(r):
    return r["label"].replace(", array only", ",\narray only").replace(" (", "\n(")


def fig_area(rows):
    bars = [("Total", "total_um2", TOTAL), ("Register", "reg_um2", REG),
            ("Combinational", "comb_um2", COMB)]
    w = 0.26
    fig, ax = plt.subplots(figsize=(13, 6.2), facecolor=SURFACE)
    top = max(float(r["total_um2"]) for r in rows)
    for i, (label, key, col) in enumerate(bars):
        xs = [j + (i - 1) * w for j in range(len(rows))]
        v = [float(r[key]) for r in rows]
        ax.bar(xs, v, width=w * 0.92, color=col, label=label)
        for x, vi in zip(xs, v):
            ax.text(x, vi + top * 0.012, f"{vi:,.0f}", ha="center", va="bottom", fontsize=FS - 2, color=INK)
    ticks = [f"{short(r)}\n" + (f"{float(r['total_x']):.2f}× total area" if r["total_x"] else "baseline")
             for r in rows]
    ax.set_xticks(range(len(rows)), ticks, fontsize=FS - 0.5)
    for lbl, r in zip(ax.get_xticklabels(), rows):
        lbl.set_color(INK if r["total_x"] else INK2)
        lbl.set_fontweight("bold" if r["total_x"] else "normal")
    ax.set_ylim(0, top * 1.13)
    ax.set_ylabel("Area (µm²)", fontsize=FS - 0.5, color=INK2)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_title("Complete accelerator, 5×5 array", fontsize=FS + 2, color=INK, loc="left",
                 fontweight="bold", pad=10)
    clean(ax)
    fig.legend(*ax.get_legend_handles_labels(), loc="upper right", bbox_to_anchor=(0.99, 0.86), ncol=3,
               frameon=False, fontsize=FS, handlelength=1.2, columnspacing=2.0, labelcolor=INK)
    title(fig, "Post-route area: unmasked vs. masked accelerators — FreePDK45, 100 MHz",
          "Total = register + combinational (incl. P&R buffers) + clock tree / well taps / tie cells "
          "(≤ 3 % of total, not drawn separately).\nSame flow, 5×5 array and 50 % target utilisation for all "
          "four; timing signed off with parasitics extracted from the detailed routes.",
          y=0.985, ysub=0.925)
    fig.subplots_adjust(left=0.07, right=0.99, top=0.76, bottom=0.14)
    fig.savefig(RES / "area_postroute.png", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_blocks(rows, blocks):
    fig, ax = plt.subplots(figsize=(14, 5.8), facecolor=SURFACE)
    ys = list(range(len(rows)))[::-1]
    xmax = max(float(r["total_um2"]) for r in rows)
    for y, r in zip(ys, rows):
        left = 0.0
        tot = float(r["total_um2"])
        for b in BLOCKS:
            v = blocks[r["design"]][b]["total"]
            if v <= 0:
                continue
            ax.barh(y, v, left=left, height=0.62, color=BCOL[b], edgecolor=SURFACE, linewidth=2)
            share = 100 * v / tot
            if v / xmax > 0.045:
                txtcol = "white" if b in ("PE array", "Mask RNGs", "Control, I/O, clock tree") else INK
                ax.text(left + xmax * 0.006, y, f"{share:.0f}%", ha="left", va="center",
                        fontsize=FS - 1.5, color=txtcol, fontweight="bold")
            left += v
        ax.text(left + xmax * 0.01, y, f"{tot:,.0f} µm²", ha="left", va="center", fontsize=FS - 0.5, color=INK)
    ax.set_yticks(ys, [short(r).replace("\n", " ") for r in rows], fontsize=FS)
    ax.set_xlim(0, xmax * 1.13)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_xlabel("Post-route standard-cell area (µm²)", fontsize=FS - 0.5, color=INK2)
    clean(ax, grid="x")
    handles = [plt.Rectangle((0, 0), 1, 1, color=BCOL[b]) for b in BLOCKS]
    labels = [b + (f"  ({BLOCK_NOTE[b]})" if b in BLOCK_NOTE else "") for b in BLOCKS]
    fig.legend(handles, labels, loc="lower left", bbox_to_anchor=(0.01, 0.0), ncol=3, frameon=False,
               fontsize=FS - 1.5, handlelength=1.2, columnspacing=1.6, labelcolor=INK)
    title(fig, "What each accelerator is made of — post-route area by block",
          "Share of each design's area printed inside the block (blocks under ~4.5 % of the largest design "
          "are unlabelled; see results/area_tables.md).", y=0.985, ysub=0.93)
    fig.subplots_adjust(left=0.20, right=0.98, top=0.86, bottom=0.25)
    fig.savefig(RES / "block_area.png", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_overhead(rows, blocks):
    masked = [r for r in rows if r["total_x"]]
    fig, axes = plt.subplots(1, len(masked), figsize=(16, 6.4), sharey=True, facecolor=SURFACE)
    deltas = {r["design"]: [blocks[r["design"]][b]["total"] - blocks["unmasked"][b]["total"] for b in BLOCKS]
              for r in masked}
    lo = min(min(v) for v in deltas.values())
    hi = max(max(v) for v in deltas.values())
    span = hi - min(lo, 0)
    ys = list(range(len(BLOCKS)))[::-1]
    for ax, r in zip(axes, masked):
        d = deltas[r["design"]]
        net = float(r["total_um2"]) - float(rows[0]["total_um2"])
        ax.barh(ys, d, height=0.66, color=[BCOL[b] for b in BLOCKS])
        for y, v in zip(ys, d):
            if abs(v) < 1:
                continue
            pc = 100 * abs(v) / net
            txt = f"{'+' if v > 0 else '−'}{k(abs(v))}  ({'<1' if pc < 1 else f'{pc:.0f}'} %)"
            ax.text(v + (span * 0.015 if v >= 0 else -span * 0.015), y, txt, ha="left" if v >= 0 else "right",
                    va="center", fontsize=FS - 2, color=INK)
        ax.axvline(0, color=INK2, linewidth=1.0)
        ax.set_xlim(min(lo, 0) - span * 0.30, hi + span * 0.42)
        ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: k(v)))
        ax.set_title(f"{r['label']}\n+{net:,.0f} µm² ({float(r['total_x']):.2f}×)", fontsize=FS + 0.5,
                     color=INK, loc="left", fontweight="bold")
        ax.set_xlabel("Δ area vs. unmasked (µm²)", fontsize=FS - 1, color=INK2)
        clean(ax, grid="x")
    axes[0].set_yticks(ys, BLOCKS, fontsize=FS)
    title(fig, "Where the masking overhead goes — Δ post-route area per block vs. the unmasked accelerator",
          "Percent = share of that design's net overhead (size of the bar). Negative = the block is smaller than in the "
          "unmasked design.\nThe independent-mask requantizer is not masked: its growth comes from its 32-bit datapath "
          "(vs. 19/16-bit), not from masking.",
          y=0.985, ysub=0.925)
    fig.subplots_adjust(left=0.15, right=0.99, top=0.76, bottom=0.10, wspace=0.10)
    fig.savefig(RES / "overhead_by_block.png", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_factor(rows, blocks):
    masked = [r for r in rows if r["total_x"]]
    cmap = LinearSegmentedColormap.from_list("seq", SEQ_RAMP)
    norm = LogNorm(vmin=1.0, vmax=12.0)
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.8), facecolor=SURFACE)
    names = BLOCKS + ["Whole accelerator"]
    for ax, (metric, label) in zip(axes, [("total", "Total area"), ("reg", "Register area")]):
        ax.set_facecolor(SURFACE)
        for j, r in enumerate(masked):
            for i, b in enumerate(names):
                if b == "Whole accelerator":
                    key = {"total": "total_um2", "reg": "reg_um2"}[metric]
                    m, u = float(r[key]), float(rows[0][key])
                else:
                    m, u = blocks[r["design"]][b][metric], blocks["unmasked"][b][metric]
                y = len(names) - 1 - i
                if u < 300:          # (almost) absent in the unmasked design: no meaningful ratio
                    face, txt, col = "#f3f2ef", (f"new\n+{k(m - u)} µm²" if m - u >= 1 else "–"), INK2
                else:
                    x = m / u
                    face = cmap(norm(max(min(x, 12.0), 1.0))) if x >= 1 else "#efefef"
                    txt = f"{x:.2f}×\n{k(u)} → {k(m)}"
                    col = "white" if x >= 3.0 else INK
                ax.add_patch(plt.Rectangle((j + 0.03, y + 0.05), 0.94, 0.9, color=face))
                ax.text(j + 0.5, y + 0.5, txt, ha="center", va="center", fontsize=FS - 1.5, color=col,
                        fontweight="bold" if b == "Whole accelerator" else "normal")
        ax.set_xlim(0, len(masked))
        ax.set_ylim(0, len(names))
        ax.set_xticks([j + 0.5 for j in range(len(masked))], [short(r) for r in masked], fontsize=FS - 0.5)
        ax.xaxis.tick_top()
        ax.set_yticks([len(names) - 1 - i + 0.5 for i in range(len(names))], names, fontsize=FS)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(colors=INK2, length=0)
        ax.set_title(label + "  (masked ÷ unmasked)", fontsize=FS + 1.5, color=INK, loc="left",
                     fontweight="bold", pad=42)
        ax.axhline(1.0, color=INK2, linewidth=1.0)
    title(fig, "Masking overhead factor per block",
          "Each cell: masked ÷ unmasked, and unmasked → masked area (µm²). Darker = larger factor (log scale, "
          "capped at 12×). \"new\" = block (almost) absent in the unmasked design.", y=0.985, ysub=0.935)
    fig.subplots_adjust(left=0.17, right=0.99, top=0.76, bottom=0.03, wspace=0.42)
    fig.savefig(RES / "block_overhead_factor.png", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def fig_impl(rows):
    panels = [
        ("Flip-flops", lambda r: float(r["flops"]), lambda v: f"{v:,.0f}"),
        ("Die area (mm²)", lambda r: float(r["die_um2"]) / 1e6, lambda v: f"{v:.3f}"),
        ("P&R-inserted buffer area (µm²)\nrepair_design / repair_timing / hold",
         lambda r: float(r["pnr_buf_um2"]), lambda v: f"{v:,.0f}"),
        ("Clock-tree cell area (µm²)", lambda r: float(r["clock_tree_um2"]), lambda v: f"{v:,.0f}"),
        ("Post-route ÷ Yosys area\n(growth from placement and timing repair)",
         lambda r: float(r["total_um2"]) / float(r["synth_um2"]), lambda v: f"{v:.2f}×"),
        ("Slow-corner setup slack (ns), RCX\n0.95 V, 125 °C, 10 ns clock",
         lambda r: float(r["setup_wns_slow_ns"]), lambda v: f"{v:+.2f}"),
        ("PE-array area per PE (µm²)\nPE array block ÷ 25",
         lambda r: float(r["pe_array_per_pe_um2"]), lambda v: f"{v:,.0f}"),
        ("Mask RNG area (µm²)\nall mask generators",
         lambda r: float(r["rng_um2"]), lambda v: f"{v:,.0f}"),
    ]
    fig, axes = plt.subplots(2, 4, figsize=(19, 8.8), facecolor=SURFACE, gridspec_kw={"hspace": 0.70})
    for ax, (ttl, f, fmt) in zip(axes.flat, panels):
        v = [f(r) for r in rows]
        cols = [BASE if not r["total_x"] else REG for r in rows]
        ax.bar(range(len(rows)), v, width=0.62, color=cols)
        top = max(v)
        for x, vi in enumerate(v):
            ax.text(x, vi + top * 0.02, fmt(vi), ha="center", va="bottom", fontsize=FS - 1.5, color=INK)
        ax.set_ylim(0, top * 1.18)
        ax.set_xticks(range(len(rows)), [TINY.get(r["design"], r["label"]) for r in rows], fontsize=FS - 1.5)
        ax.set_title(ttl, fontsize=FS, color=INK, loc="left", fontweight="bold")
        ax.set_yticks([])
        clean(ax, grid=None)
    title(fig, "Implementation cost beyond cell area",
          "Gray = unmasked baseline, blue = masked designs. Same flow and constraints for all four. "
          "Indep. = independent mask (with masked partial-sum accumulator); Indep., array only = masked array only.",
          y=0.985, ysub=0.94)
    fig.subplots_adjust(left=0.02, right=0.99, top=0.84, bottom=0.10, wspace=0.15)
    fig.savefig(RES / "implementation_cost.png", dpi=200, facecolor=SURFACE)
    plt.close(fig)


def main():
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK})
    rows, blocks = load()
    fig_area(rows)
    fig_blocks(rows, blocks)
    fig_overhead(rows, blocks)
    fig_factor(rows, blocks)
    fig_impl(rows)
    print("wrote", ", ".join(p.name for p in sorted(RES.glob("*.png"))))


if __name__ == "__main__":
    main()
