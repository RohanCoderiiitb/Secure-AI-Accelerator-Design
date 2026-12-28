#!/usr/bin/env python3
"""Build per-trace, per-cycle toggle matrices (P_reg, P_comb, P_tot) from a TVLA VCD.
For the array build it also writes location-resolved channels Pch."""
import argparse, bisect, csv, re, sys
import numpy as np

TS = {"s": 1e12, "ms": 1e9, "us": 1e6, "ns": 1e3, "ps": 1.0, "fs": 1e-3}


RE_PE = re.compile(r"g_row\[(\d+)\]\.g_col\[(\d+)\]\.pe_inst")
RE_SH = re.compile(r"g_shadow\[(\d+)\]\.sh_inst")


def channel_of(path, cols=5, rows=5):
    m = RE_PE.search(path)
    if m:
        return int(m.group(1)) * cols + int(m.group(2))
    m = RE_SH.search(path)
    if m:
        return rows * cols + int(m.group(1))
    return -1


def parse_header(f):
    scope, decls, tick = [], {}, 1.0
    while True:
        line = f.readline()
        if not line:
            sys.exit("VCD ended before $enddefinitions")
        t = line.split()
        if not t:
            continue
        k = t[0]
        if k == "$timescale":
            body = " ".join(t[1:])
            while "$end" not in body:
                body += " " + f.readline().strip()
            m = re.search(r"(\d+)\s*(s|ms|us|ns|ps|fs)", body)
            tick = int(m.group(1)) * TS[m.group(2)]
        elif k == "$scope":
            scope.append(t[2])
        elif k == "$upscope":
            scope.pop()
        elif k == "$var":
            vid, isreg = t[3], (t[1] == "reg")
            old = decls.get(vid)
            ch = channel_of(".".join(scope))
            # keep one declaration per id: a known channel beats unknown, then reg beats net
            rank = lambda d: (d[1] >= 0, d[0])
            cand = (isreg, ch)
            if old is None or rank(cand) > rank(old):
                decls[vid] = cand
        elif k == "$enddefinitions":
            return tick, decls


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("vcd"); ap.add_argument("masklog")
    ap.add_argument("--ncycles", type=int, required=True)
    ap.add_argument("--clk-ns", type=float, default=10.0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-traces", type=int, default=0, help="use only the first N traces (e.g. truncated VCD)")
    a = ap.parse_args()

    with open(a.masklog, newline="") as fh:
        rows = list(csv.DictReader(fh))
    if a.max_traces:
        rows = rows[:a.max_traces]
    begins = np.array([float(r["begin_ps"]) for r in rows])
    order = np.argsort(begins)
    assert (order == np.arange(len(begins))).all(), "begin_ps must be increasing"
    bl = begins.tolist()
    clk_ps = a.clk_ns * 1000.0
    T, C = len(bl), a.ncycles
    span = C * clk_ps
    P = np.zeros((2, T, C), dtype=np.int32)        # [reg/comb, trace, cycle]
    NCH = 30
    Pch = np.zeros((T, C, NCH), dtype=np.int16)    # per main PE (0..24) and shadow PE (25..29)

    with open(a.vcd, "r") as f:
        tick, decls = parse_header(f)
        last = {}
        cur_w, cur_cyc = -1, 0
        for line in f:
            c0 = line[0]
            if c0 == "#":
                t = int(line[1:]) * tick
                i = bisect.bisect_right(bl, t) - 1
                if i >= 0 and t < bl[i] + span:
                    cur_w, cur_cyc = i, int((t - bl[i]) // clk_ps)
                else:
                    cur_w = -1
                continue
            if c0 == "b" or c0 == "B":
                parts = line[1:].split()
                if len(parts) != 2:          # truncated / malformed line (e.g. the end of an interrupted run)
                    continue
                val, vid = parts
                val = val.lower()
            elif c0 in "01xzXZ":
                vid, val = line[1:].strip(), c0.lower()
            else:
                continue
            old = last.get(vid)
            last[vid] = val
            if cur_w < 0 or old is None or old == val:
                continue
            if len(old) == 1 and len(val) == 1:
                d = 1 if (old in "01" and val in "01") else 0
            else:
                lo, lv = len(old), len(val)
                if lo < lv:
                    old = (old[0] if old[0] in "xz" else "0") * (lv - lo) + old
                elif lv < lo:
                    val = (val[0] if val[0] in "xz" else "0") * (lo - lv) + val
                d = 0
                for x, y in zip(old, val):
                    if x != y and x in "01" and y in "01":
                        d += 1
            if d:
                isreg, ch = decls[vid]
                P[0 if isreg else 1, cur_w, cur_cyc] += d
                if ch >= 0:
                    Pch[cur_w, cur_cyc, ch] += d

    out = dict(P_reg=P[0].astype(np.float64), P_comb=P[1].astype(np.float64),
               P_tot=(P[0] + P[1]).astype(np.float64), Pch=Pch)
    for k in ("grp", "eff"):
        if k in rows[0]:
            out[k] = np.array([int(r[k]) for r in rows])
    np.savez(a.out, **out)
    print("wrote %s: %d traces x %d cycles; mean toggles/cycle reg %.1f comb %.1f"
          % (a.out, T, C, P[0].mean(), P[1].mean()))


if __name__ == "__main__":
    main()
