#!/usr/bin/env python3
"""Prove that no two traces, of any parallel job, used the same on-chip masks or the same data stream.
check_masks.py --vh mask_seeds.vh [--traces N] [--outputs REF] <run>_j0.masks.csv <run>_j1.masks.csv ..."""
import argparse
import re
import sys

import numpy as np

U = np.uint64


def die(msg):
    sys.exit("  [FAIL] masks: " + msg)


def step(x):
    """one step of the shared-mask design's generators"""
    x = x ^ (x << U(13))
    x = x ^ (x >> U(7))
    return x ^ (x << U(17))


def data_step(x):
    """one step of the testbench generator, and of the independent-mask design's generators"""
    x = x ^ (x >> U(12))
    x = x ^ (x << U(25))
    return x ^ (x >> U(27))


def read(path):
    """-> (seed, job, fixed operands, trace ids, data states, generator words [trace, word])"""
    head, ids, data, words = None, [], [], []
    for line in open(path):
        if line.startswith("#"):
            head = re.match(r"# seed=(-?\d+) job=(\d+) fixed=(\w+)", line)
        elif line[0] in "-0123456789":
            i, d, q = line.strip().split(",")
            if re.search("[^0-9a-f]", d + q):
                die("undefined (x) generator bits in %s, trace %s" % (path, i))
            ids.append(int(i))
            data.append(int(d, 16))
            words.append([int(q[k:k + 16], 16) for k in range(len(q) - 16, -1, -16)])
    if head is None or len(ids) < 2:
        die("%s is empty or incomplete" % path)
    return int(head[1]), int(head[2]), head[3], ids, np.array(data, U), np.array(words, U)


def distinct(a, what):
    a = np.asarray(a).ravel()
    n = np.unique(a).size
    if n != a.size:
        die("%d of %d %s are repeated" % (a.size - n, a.size, what))
    return a.size


def check(files, names, ntraces=None, quiet=False):
    """all states of all jobs distinct; returns (jobs, traces, generator words)"""
    runs = [read(f) for f in files]
    if len({r[1] for r in runs}) != len(files):
        die("two files come from the same job")
    if len({(r[0], r[2]) for r in runs}) != 1:
        die("the jobs do not share the same seed and fixed weights / activations")
    for f, r in zip(files, runs):
        if r[3] != list(range(-1, len(r[3]) - 1)) or (ntraces and len(r[3]) != ntraces + 1):
            die("%s holds %d traces%s" % (f, len(r[3]) - 1, ", expected %d" % ntraces if ntraces else ""))
        if r[5].shape[1] != len(names):
            die("%s has %d generator words, expected %d" % (f, r[5].shape[1], len(names)))
        if not r[5].all():
            die("a generator of %s is stuck at zero" % f)
    W = np.concatenate([r[5] for r in runs])                 # (jobs*(traces+1), words)
    for k, nm in enumerate(names):
        distinct(W[:, k], "states of generator %s" % nm)
    distinct(W, "generator states (all generators together)")
    distinct(np.concatenate([r[4] for r in runs]), "states of the data generator")
    ntr = sum(len(r[3]) - 1 for r in runs)
    if not quiet:
        print("  [masks] %d jobs, %d traces, %d generator words: every start state differs"
              % (len(files), ntr, len(names)))
    return runs


def steps_per_trace(runs, k, f, col, must=True):
    """number of generator steps between two traces, measured on the real states"""
    seen = set()
    for r in runs:
        s = r[col][:, k] if col == 5 else r[col]
        x = s[:-1].copy()
        left = np.ones(x.size, bool)
        for n in range(1, 4000):
            x = f(x)
            hit = left & (x == s[1:])
            if hit.any():
                seen.add(n)
                left &= ~hit
            if not left.any():
                break
        if left.any() and not must:
            return 0
        if left.any():
            die("generator %d does not follow its own sequence" % k)
    return max(seen)


def full_model(runs, names, ntraces):
    """replay the complete sequences of all jobs over ntraces traces and look for any shared state"""
    allx = []
    for k, nm in enumerate(names):
        f = step
        n = steps_per_trace(runs, k, f, 5, must=False)
        if not n:
            f = data_step
            n = steps_per_trace(runs, k, f, 5)
        x = np.array([r[5][0, k] for r in runs], U)
        seq = np.empty((n * (ntraces + 1), len(runs)), U)
        for i in range(seq.shape[0]):
            seq[i] = x
            x = f(x)
        distinct(seq, "states in the full sequences of %s" % nm)
        print("  [masks]   %-34s %4d steps per trace, %10d states, no repeat" % (nm, n, seq.size))
        allx.append(seq.ravel())
    masks = np.concatenate(allx)
    n = distinct(masks, "states in the full sequences of all generators")
    print("  [masks] full run of %d jobs x %d traces: %d mask-generator states, all different" % (len(runs), ntraces, n))
    n = steps_per_trace(runs, 0, data_step, 4)
    x = np.array([r[4][0] for r in runs], U)
    seq = np.empty((n * (ntraces + 1), len(runs)), U)
    for i in range(seq.shape[0]):
        seq[i] = x
        x = data_step(x)
    print("  [masks] random weights / activations: %d generator states, all different"
          % distinct(seq, "states of the data generator in the full run"))
    if np.isin(seq.ravel(), masks).any():
        die("a mask generator and the data generator share states")


def word_names(vh):
    return re.findall(r"^// word \d+ = (.*)$", open(vh).read(), re.M)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vh", required=True)
    ap.add_argument("--traces", type=int, default=0, help="also replay the sequences for this many traces per job")
    ap.add_argument("--outputs", default="", help="compare <file>.outputs.csv with this RTL prefix (…_j<N>)")
    ap.add_argument("files", nargs="+")
    a = ap.parse_args()
    names = word_names(a.vh)
    runs = check(a.files, names)
    if a.traces:
        full_model(runs, names, a.traces)
    if a.outputs:
        n = 0
        for f, r in zip(a.files, runs):
            g, w = open(f.replace(".masks.csv", ".outputs.csv")).read(), open("%s_j%d.outputs.csv" % (a.outputs, r[1])).read()
            if g != w or not g:
                die("job %d: accelerator outputs differ from the RTL" % r[1])
            n += g.count("\n")
        print("  [masks] %d accelerator outputs equal the RTL in all %d jobs" % (n, len(runs)))
    print("  [masks] PASS")


if __name__ == "__main__":
    main()
