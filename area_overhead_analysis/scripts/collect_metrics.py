#!/usr/bin/env python3
"""Collect post-route area of the complete accelerators (FreePDK45, timing/ flow) into
results/area_results.csv, results/block_area.csv and results/area_tables.md.

Inputs, per design: results/<design>/{postroute_metrics.txt, sta_metrics_*.txt,
synth_stat.rpt, scope_area.tsv} (copied from timing/results/freepdk45/<run> by
run_all.sh; scope_area.tsv from block_area.py). Areas are post-route standard-cell
areas in um^2, fillers excluded."""
import csv
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"

# design id, timing/ run name, label, baseline for the overhead columns
DESIGNS = [
    ("unmasked",         "acc_unmasked",            "Unmasked",                        None),
    ("shared",           "acc_both_masked_nrq1",    "Shared mask",                     "unmasked"),
    ("indep_arr_psum",   "indep_mask_arr_psum",     "Independent mask",                "unmasked"),
    ("indep_arr",        "indep_mask_arr",          "Independent mask, array only",    "unmasked"),
]
# PEs in the array of each design (all 5x5)
N_PE = {"unmasked": 25, "shared": 25, "indep_arr_psum": 25, "indep_arr": 25}
TOP_FILE = {"unmasked": "top.sv", "shared": "top_protected.sv",
            "indep_arr_psum": "top_arr_psum.sv", "indep_arr": "top_arr_only.sv"}

# Blocks, in plot order. 'sub' is the finer row used in the tables.
# Rules: (regex on the RTL instance path, block, sub-block); first match wins.
BLOCKS = [
    "PE array",
    "Array masking support",
    "Mask RNGs",
    "Partial-sum accumulator",
    "Requantizer",
    "Activation + max-pool",
    "Memories",
    "Control, I/O, clock tree",
]
RULES = [
    (r"^u_array\.g_row\[\d+\]\.g_col\[\d+\]\.pe_inst", "PE array", "PEs"),
    (r"^u_array\.g_shadow",                         "Array masking support", "Shadow column (shared-mask PEs)"),
    (r"^u_array\.u_mgen",                           "Mask RNGs", "Weight-mask generator (array)"),
    (r"^u_array$",                                  "Array masking support", "Array edge logic"),
    (r"^u_wrng",                                    "Mask RNGs", "Weight-mask RNG (load path)"),
    (r"^u_weight_masker\.g_rng",                    "Mask RNGs", "Weight-mask RNGs (one per column)"),
    (r"^u_weight_masker",                           "Array masking support", "Weight splitter"),
    (r"^u_rqs\.g_core\[\d+\]\.u_rng",               "Mask RNGs", "Requantizer RNGs"),
    (r"^u_rqs\.g_rfr",                              "Mask RNGs", "Share-refresh RNG"),
    (r"^u_rqs\.g_core\[\d+\]\.u_act",               "Activation + max-pool", "Activation units"),
    (r"^u_rqs\.g_core\[\d+\]\.u_core",              "Requantizer", "Requantizer cores"),
    (r"^u_rqs",                                     "Requantizer", "Share buffer + routing"),
    (r"^g_post\[\d+\]\.u_requant",                  "Requantizer", "Requantizer cores"),
    (r"^u_bscale",                                  "Requantizer", "bias x m0 precompute"),
    (r"^u_psum_accum",                              "Partial-sum accumulator", "Partial-sum accumulator"),
    (r"^g_post\[\d+\]\.u_act",                      "Activation + max-pool", "Activation units"),
    (r"^g_post\[\d+\]\.u_pool",                     "Activation + max-pool", "Max-pool units"),
    (r"^(u_fl_gb|u_fl_gbm|u_if_gb)\b",              "Memories", "Global buffers (weights, inputs)"),
    (r"^(g_act_spad|g_of_spad)",                    "Memories", "Scratchpads (activations, outputs)"),
    (r"^(u_load_ctrl|u_ag)\b",                      "Control, I/O, clock tree", "Load controller + address generator"),
    (r"^<clock_tree>$",                             "Control, I/O, clock tree", "Clock tree"),
    (r"^<(tap|tie)>$",                              "Control, I/O, clock tree", "Well taps + tie cells"),
    (r"^$",                                         "Control, I/O, clock tree", "Top level (registered I/O, glue)"),
]


def classify(scope):
    for rx, block, sub in RULES:
        if re.search(rx, scope):
            return block, sub
    return None


def kv_file(path):
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            p = line.split()
            if len(p) >= 2:
                try:
                    out[p[0]] = float(p[1])
                except ValueError:
                    out[p[0]] = p[1]
    return out


def synth_area(path):
    m = re.findall(r"Chip area for (?:top )?module '\\?([^']+)':\s+([\d.]+)", path.read_text())
    return float(m[-1][1]) if m else None


def load_design(did):
    d = RES / did
    m = kv_file(d / "postroute_metrics.txt")
    for c in ("fast", "typ", "slow"):
        m.update({f"{k}_{c}": v for k, v in kv_file(d / f"sta_metrics_{c}.txt").items()})
    m["synth_area"] = synth_area(d / "synth_stat.rpt")
    blocks = defaultdict(lambda: defaultdict(float))   # (block, sub) -> kind -> area
    unmatched = set()
    with open(d / "scope_area.tsv") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            c = classify(r["scope"])
            if c is None:
                unmatched.add(r["scope"])
                c = ("Control, I/O, clock tree", "Top level (registered I/O, glue)")
            blocks[c][r["kind"]] += float(r["area_um2"])
            blocks[c]["cells"] += int(r["cells"])
    if unmatched:
        print(f"{did}: scopes matched by no rule (counted as top level): {sorted(unmatched)[:10]}")
    return m, blocks


def main():
    data = {did: load_design(did) for did, *_ in DESIGNS}
    rows = []
    for did, run, label, base in DESIGNS:
        m, blocks = data[did]
        seq = sum(v.get("seq", 0) for v in blocks.values())
        pnr = sum(v.get("pnr", 0) for v in blocks.values())
        comb = sum(v.get("comb", 0) + v.get("pnr", 0) for v in blocks.values())
        phys = sum(v.get("phys", 0) for v in blocks.values())
        total = seq + comb + phys
        assert abs(total - m["stdcell_area"]) < 1.0, (did, total, m["stdcell_area"])
        r = {
            "design": did, "run": run, "label": label,
            "total_um2": total, "reg_um2": seq, "comb_um2": comb, "phys_um2": phys,
            "pnr_buf_um2": pnr, "clock_tree_um2": m["area_clkbuf"],
            "flops": int(m["count_seq"]), "cells": int(m["stdcell_count"]),
            "synth_um2": m["synth_area"], "die_um2": m["die_area"], "core_util": m["core_util"],
            "setup_wns_slow_ns": m["setup_wns_ns_slow"], "hold_wns_fast_ns": m["hold_wns_ns_fast"],
            "drc": int(m["route_drc_violations"]),
            "n_pe": N_PE[did],
            "pe_array_um2": sum(sum(v.get(x, 0) for x in ("seq", "comb", "pnr"))
                                for (b_, _), v in blocks.items() if b_ == "PE array"),
            "spef": m.get("spef_slow", ""),
        }
        r["pe_array_per_pe_um2"] = r["pe_array_um2"] / r["n_pe"]
        r["rng_um2"] = sum(sum(v.get(x, 0) for x in ("seq", "comb", "pnr"))
                           for (b_, _), v in blocks.items() if b_ == "Mask RNGs")
        rows.append(r)
    by = {r["design"]: r for r in rows}
    for r, (_, _, _, base) in zip(rows, DESIGNS):
        for k in ("total", "reg", "comb", "die"):
            key = "die_um2" if k == "die" else f"{k}_um2"
            r[f"{k}_x"] = r[key] / by[base][key] if base else ""
    keys = list(rows[0].keys())
    with open(RES / "area_results.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})

    with open(RES / "block_area.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["design", "block", "sub_block", "cells", "reg_um2", "comb_um2", "pnr_buf_um2",
                    "phys_um2", "total_um2"])
        for did, *_ in DESIGNS:
            blocks = data[did][1]
            for (b, s), v in sorted(blocks.items(), key=lambda x: (BLOCKS.index(x[0][0]), x[0][1])):
                comb = v.get("comb", 0) + v.get("pnr", 0)
                tot = v.get("seq", 0) + comb + v.get("phys", 0)
                w.writerow([did, b, s, int(v["cells"]), f"{v.get('seq', 0):.4f}", f"{comb:.4f}",
                            f"{v.get('pnr', 0):.4f}", f"{v.get('phys', 0):.4f}", f"{tot:.4f}"])
    write_tables(rows, data)
    print("wrote", RES / "area_results.csv", RES / "block_area.csv", RES / "area_tables.md")


def write_tables(rows, data):
    lab = {did: label for did, _, label, _ in DESIGNS}
    L = ["# Post-route area tables (FreePDK45, generated by collect_metrics.py)", ""]
    L += ["## Totals", "",
          "| Design | Total (µm²) | × unmasked | Registers (µm²) | Flip-flops | Combinational (µm²) | "
          "of which P&R buffers | Clock tree + taps (µm²) | Die (µm²) | Yosys area (µm²) |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        x = f"{r['total_x']:.2f}×" if r["total_x"] else "baseline"
        L.append(f"| {r['label']} | {r['total_um2']:,.0f} | {x} | {r['reg_um2']:,.0f} | {r['flops']:,} | "
                 f"{r['comb_um2']:,.0f} | {r['pnr_buf_um2']:,.0f} | {r['phys_um2']:,.0f} | "
                 f"{r['die_um2']:,.0f} | {r['synth_um2']:,.0f} |")
    L += ["", "## Per block (µm²; registers in brackets)", "",
          "| Block | Sub-block | " + " | ".join(lab[d] for d, *_ in DESIGNS) + " |",
          "|---|---|" + "---:|" * len(DESIGNS)]
    subs = []
    for d, *_ in DESIGNS:
        for k in data[d][1]:
            if k not in subs:
                subs.append(k)
    subs.sort(key=lambda k: (BLOCKS.index(k[0]), k[1]))
    for b, s in subs:
        cells = []
        for d, *_ in DESIGNS:
            v = data[d][1].get((b, s))
            if not v:
                cells.append("–")
                continue
            tot = v.get("seq", 0) + v.get("comb", 0) + v.get("pnr", 0) + v.get("phys", 0)
            cells.append(f"{tot:,.0f} ({v.get('seq', 0):,.0f})")
        L.append(f"| {b} | {s} | " + " | ".join(cells) + " |")
    L += ["", "## Per block, grouped (µm², share of the design)", "",
          "| Block | " + " | ".join(lab[d] for d, *_ in DESIGNS) + " |",
          "|---|" + "---:|" * len(DESIGNS)]
    for b in BLOCKS:
        cells = []
        for d, *_ in DESIGNS:
            tot_d = sum(sum(v.get(k, 0) for k in ("seq", "comb", "pnr", "phys")) for v in data[d][1].values())
            a = sum(sum(v.get(k, 0) for k in ("seq", "comb", "pnr", "phys"))
                    for (bb, _), v in data[d][1].items() if bb == b)
            cells.append(f"{a:,.0f} ({100 * a / tot_d:.1f} %)" if a else "–")
        L.append(f"| {b} | " + " | ".join(cells) + " |")
    (RES / "area_tables.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
