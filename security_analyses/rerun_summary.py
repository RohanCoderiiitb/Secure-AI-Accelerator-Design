#!/usr/bin/env python3
"""End of 'make rerun': steps that failed, main numbers, and old plots that have no new version."""
import csv
import glob
import os
import sys


def rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(l for l in f if not l.startswith("#")))


def main(root):
    logs = sorted(glob.glob(root + "/rerun_logs/*.log"))
    bad = [os.path.basename(p)[:-4] for p in logs if not os.path.exists(p[:-4] + ".done")]
    print("=" * 78 + "\nSUMMARY OF THE RERUN\n" + "=" * 78)
    print("steps finished: %d   not finished: %s" % (len(logs) - len(bad), ", ".join(bad) or "none"))
    for design, log in (("masked accelerator", "gate_setup"), ("independent-mask design", "indep_setup")):
        seeds = root + "/rerun_logs/%s.log" % log
        if os.path.exists(seeds):
            print("mask check of the parallel simulations, %s:" % design)
            print("".join(l for l in open(seeds) if "[masks]" in l and "steps per trace" not in l), end="")

    print("\nADLA, P_tot (leak when A^2 > 11.18)")
    pats = ["unprotected/out/adla_outputs/*.csv", "protected/out/adla_outputs/*.csv",
            "protected/out/adla_outputs/*/*_adla.csv", "gls_sdf/glitch_outputs/*/adla/*_adla.csv"]
    for p in sorted(f for q in pats for f in glob.glob(os.path.join(root, q))):
        for r in rows(p):
            if r["proxy"] == "P_tot":
                name = os.path.basename(r["npz"])[:-4]
                print("  %-52s %6d traces  max A2 %9.2f  %3s of %3s cycles leak"
                      % (name, int(r["n_fixed"]) + int(r["n_random"]), float(r["max_A2"]), r["n_leaking"], r["cycles"]))
    print("\nTVLA of the gate-level traces, P_tot (leak when |t| > 4.5)")
    for p in sorted(glob.glob(root + "/gls_sdf/glitch_outputs/*/*/*_tvla[12].csv")):
        for r in rows(p):
            if r["proxy"] == "P_tot" and not (p.endswith("tvla2.csv") and r.get("order") == "1"):
                print("  %-52s order %-4s max |t| %7.2f at cycle %s" % (os.path.basename(p)[:-4], r.get("order", "1"),
                                                                    float(r["max_abs_t"]), r["argmax_cycle"]))

    old = root + "/old_results"
    miss = []
    for d, _, fs in os.walk(old):
        for f in fs:
            rel = os.path.relpath(os.path.join(d, f), old)
            if f.endswith(".png") and "_sens_tvla_" not in f and not os.path.exists(os.path.join(root, rel)):
                miss.append(rel)
    print("\nold plots without a new version (still in old_results/, old ADLA): %s" % (len(miss) or "none"))
    for m in sorted(miss):
        print("  " + m)


if __name__ == "__main__":
    main(sys.argv[1])
