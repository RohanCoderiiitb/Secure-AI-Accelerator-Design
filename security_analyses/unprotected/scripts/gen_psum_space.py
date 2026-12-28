#!/usr/bin/env python3
"""Write every reachable partial sum entering the centre PE of the 5x5 array
(w0*a0 + w1*a1, INT8), the exhaustive secret space for SECRET=psum."""
import argparse
import os

import numpy as np


def reachable_sums(rows_above, width=8):
    v = np.arange(-(1 << (width - 1)), 1 << (width - 1))
    prods = np.unique(np.outer(v, v))
    lo, hi = int(prods.min()), int(prods.max())
    ind = np.zeros(hi - lo + 1, dtype=np.int64)
    ind[prods - lo] = 1
    acc, off = np.array([1], dtype=np.int64), 0
    for _ in range(rows_above):
        acc = np.minimum(np.convolve(acc, ind), 1)
        off += lo
    return np.nonzero(acc)[0] + off


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows-above", type=int, default=2,
                    help="PEs above the target PE in its column (2 for the 5x5 centre)")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    vals = reachable_sums(args.rows_above)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w") as fh:
        for x in vals.tolist():
            fh.write("%08x\n" % (x & 0xFFFFFFFF))
    span = int(vals.max() - vals.min() + 1)
    print("[psum] %d reachable values in [%d, %d] (%d unreachable in that range) -> %s"
          % (vals.size, vals.min(), vals.max(), span - vals.size, args.out))


if __name__ == "__main__":
    main()
