#!/usr/bin/env python3
"""Verdict of 'make check': gate-level outputs equal RTL, P_func is unchanged by delays,
and glitch energy is zero without delays and positive with SDF."""
import os
import sys

import numpy as np


def main(d):
    ok = True
    w = [l for l in open(os.path.join(d, "sdf.log")) if "SDF WARNING" in l or "SDF ERROR" in l]
    print("  SDF annotation            : %s" % ("all applied" if not w else
          "%d entries NOT applied, e.g. %s" % (len(w), w[0].strip())))
    ok &= not w
    rtl = open(os.path.join(d, "rtl.outputs.csv")).read()
    for m in ("zd", "sdf"):
        same = open(os.path.join(d, m + ".outputs.csv")).read() == rtl
        print("  outputs %-3s == RTL : %s" % (m, "yes" if same else "NO"))
        ok &= same
    zd = np.load(os.path.join(d, "zd.npz"))
    sd = np.load(os.path.join(d, "sdf.npz"))
    rel = np.abs(zd["P_func"] - sd["P_func"]).sum() / max(1e-12, zd["P_func"].sum())
    print("  P_func  SDF vs zero delay : relative difference %.2e %s" % (rel, "" if rel < 1e-3 else "(too large)"))
    # clock-pin energy depends on D at the falling edge, where a long path may still be settling: small difference allowed
    same_t = np.array_equal(zd["T_func"], sd["T_func"])
    print("  needed toggles per cycle  : %s" % ("identical" if same_t else "DIFFERENT"))
    ok &= rel < 1e-3 and same_t
    gz = abs(zd["P_glitch"].sum()) / max(1e-12, zd["P_tot"].sum())
    gs = sd["P_glitch"].sum() / max(1e-12, sd["P_tot"].sum())
    print("  glitch energy share       : zero delay %.2f %%, SDF %.2f %%" % (100 * gz, 100 * gs))
    tz, ts = int(zd["T_tot"].sum()), int(sd["T_tot"].sum())
    print("  toggles in the windows    : zero delay %d, SDF %d (+%.1f %%)" % (tz, ts, 100.0 * (ts - tz) / max(1, tz)))
    ok &= gz < 1e-9 and gs > 0
    print("CHECK %s" % ("PASS" if ok else "FAIL"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main(sys.argv[1])
