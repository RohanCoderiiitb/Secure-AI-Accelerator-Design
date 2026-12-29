#!/usr/bin/env python3
"""Does the first-order leak of the masked-weight memory remain without glitches?

Reads traces that count the weight memory only (made by 'make mem_traces') and runs the
first-order TVLA three times on the same traces: total energy, glitch-free energy, glitches only.
Usage: memory_glitch_check.py --npz run.npz --out dir/prefix [--thr 4.5]"""
import argparse
import os
import sys

import numpy as np

from cycle_report import t1

PARTS = (("P_tot", "total"), ("P_func", "without glitches"), ("P_glitch", "glitches only"))
MEMORY = "u_fl_gb"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--npz", required=True)
    ap.add_argument("--out", required=True, help="output prefix (dir/name)")
    ap.add_argument("--thr", type=float, default=4.5)
    a = ap.parse_args()

    d = np.load(a.npz, allow_pickle=False)
    blocks = [str(b) for b in d["block_names"]]
    if blocks != [MEMORY]:
        sys.exit("[FAIL] these traces count %s, not only %s: make them with 'make mem_traces'" % (blocks, MEMORY))
    if "SDF delays" not in str(d["power_model"]):
        sys.exit("[FAIL] these traces were not simulated with gate delays, so they hold no glitches")
    if str(d["mode"]) != "tvla":
        sys.exit("[FAIL] mode is '%s', expected fixed-vs-random traces" % d["mode"])
    lab = d["labels"].astype(int)
    F, R = np.flatnonzero(lab == 0), np.flatnonzero(lab == 1)
    if min(len(F), len(R)) < 4:
        sys.exit("[FAIL] too few traces")
    P = {k: d[k].astype(np.float64) for k, _ in PARTS}
    if not np.allclose(P["P_tot"], P["P_func"] + P["P_glitch"], rtol=1e-9, atol=1e-6):
        sys.exit("[FAIL] total is not glitch-free + glitches")

    # a leak must cross the limit on all traces and, with the same sign, in both halves
    h1 = np.concatenate([F[:len(F) // 2], R[:len(R) // 2]])
    h2 = np.concatenate([F[len(F) // 2:], R[len(R) // 2:]])
    t, leak = {}, {}
    for k, _ in PARTS:
        t[k] = t1(P[k], lab)
        ta, tb = t1(P[k][h1], lab[h1]), t1(P[k][h2], lab[h2])
        leak[k] = ((np.abs(t[k]) > a.thr) & (np.abs(ta) > a.thr) & (np.abs(tb) > a.thr)
                   & (np.sign(ta) == np.sign(tb)))

    def diff(k, c):
        x, y = P[k][F, c], P[k][R, c]
        return x.mean() - y.mean(), 1.96 * np.sqrt(x.var(ddof=1) / len(x) + y.var(ddof=1) / len(y))

    print("Masked-weight memory only: %d fixed + %d random traces, limit |t| = %.1f" % (len(F), len(R), a.thr))
    print("%-18s %8s %6s %11s %11s" % ("energy", "max |t|", "cycle", "over limit", "confirmed"))
    for k, name in PARTS:
        c = int(np.argmax(np.abs(t[k])))
        print("%-18s %8.2f %6d %11d %11d" % (name, abs(t[k][c]), c, int((np.abs(t[k]) > a.thr).sum()),
                                           int(leak[k].sum())))
    pk = int(np.argmax(np.abs(t["P_tot"])))
    print("\nAt cycle %d, where the total leaks most (fixed - random, 95 %% interval):" % pk)
    for k, name in PARTS:
        print("  %-18s t = %7.2f   difference = %8.3f +/- %.3f fJ" % ((name, t[k][pk]) + diff(k, pk)))

    func_over = bool((np.abs(t["P_func"]) > a.thr).any())
    if not leak["P_tot"].any():
        v = "INCONCLUSIVE: the known leak is not confirmed in the total energy. Use more traces."
    elif leak["P_func"].any():
        v = "LEAK REMAINS WITHOUT GLITCHES: glitch-free energy has a confirmed first-order leak."
    elif func_over:
        v = "UNCLEAR: glitch-free energy crosses the limit but not in both halves. Use more traces."
    elif leak["P_glitch"].any():
        v = "CAUSED BY GLITCHES: the leak is in the glitches, none is detected without them."
    else:
        v = "UNCLEAR: the total leaks, but neither part does on its own. Use more traces."
    print("\nVERDICT  " + v)
    if min(len(F), len(R)) < 2500:
        print("NOTE     fewer than 2500 traces per group: this only tests the flow, do not quote it.")

    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out + "_t.csv", "w") as f:
        f.write("cycle,t_total,t_without_glitches,t_glitches_only,diff_total_fJ,diff_without_glitches_fJ,diff_glitches_only_fJ\n")
        for c in range(P["P_tot"].shape[1]):
            f.write("%d,%s,%s\n" % (c, ",".join("%.4f" % t[k][c] for k, _ in PARTS),
                                    ",".join("%.4f" % diff(k, c)[0] for k, _ in PARTS)))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(matplotlib missing: no plot)")
        return
    fig, ax = plt.subplots(3, 1, figsize=(10, 7), sharex=True, sharey=True)
    for x, (k, name) in zip(ax, PARTS):
        x.plot(t[k], lw=1.2)
        for s in (a.thr, -a.thr):
            x.axhline(s, color="r", ls="--", lw=1)
        x.set_title("%s: max |t| = %.2f" % (name[0].upper() + name[1:], np.abs(t[k]).max()), fontsize=10)
        x.set_ylabel("t-value")
        x.grid(alpha=0.3)
    ax[-1].set_xlabel("clock cycle within capture window")
    fig.suptitle("Masked-weight memory, first-order TVLA, %d traces" % len(lab))
    fig.tight_layout()
    fig.savefig(a.out + "_t.png", dpi=150)
    print("-> %s_t.csv, %s_t.png" % (a.out, a.out))


if __name__ == "__main__":
    main()
