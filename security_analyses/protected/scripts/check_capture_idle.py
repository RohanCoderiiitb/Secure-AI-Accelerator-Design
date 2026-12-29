#!/usr/bin/env python3
"""Capture-window check: exit 1 if any trace still shows activity (P_tot)
in its last --idle captured cycles."""
import argparse
import sys

import numpy as np


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--npz", required=True)
    ap.add_argument("--idle", type=int, default=3, help="trailing cycles that must be idle")
    ap.add_argument("--tol", type=float, default=0.0, help="allowed toggles per idle cycle")
    a = ap.parse_args()

    d = np.load(a.npz, allow_pickle=True)
    P = d["T_tot"] if "T_tot" in d.files else d["P_tot"]     # gate level: the clock always burns energy, so count toggles
    ntr, ncyc = P.shape
    tail = P[:, -a.idle:]
    busy = tail.max(axis=1) > a.tol
    mean = P.mean(axis=0)
    last_active = int(np.nonzero(mean > a.tol)[0].max()) if (mean > a.tol).any() else -1
    print(f"[idle-check] {a.npz}: {ntr} traces x {ncyc} cycles (dut={d['dut']})")
    print("[idle-check] mean activity, last 6 cycles: "
          + " ".join(f"{v:.1f}" for v in mean[-6:]))
    print(f"[idle-check] last cycle with activity (mean over traces): {last_active}")
    if busy.any():
        print(f"[idle-check] FAIL: {int(busy.sum())} of {ntr} traces still active in the last "
              f"{a.idle} captured cycles -- enlarge the capture window")
        sys.exit(1)
    print(f"[idle-check] PASS: every trace idle in its last {a.idle} captured cycles")


if __name__ == "__main__":
    main()
