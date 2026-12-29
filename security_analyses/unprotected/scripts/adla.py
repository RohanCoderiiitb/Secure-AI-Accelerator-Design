#!/usr/bin/env python3
"""Anderson-Darling leakage assessment, as defined in Mikulec, Breier, Hou, arXiv 2603.18647.
Raw two-sample A^2 of Eq. (3), one fixed threshold tau_A = 11.18 at every cycle."""

import numpy as np

# Same pointwise false-alarm rate as |t| > 4.5 (Pearson-curve fit in the paper).
TAU_A = 11.18
ALPHA = 6.8e-6


def _order(N, seed):
    """One random trace order per dataset: breaks ties between equal power values without bias."""
    return np.random.default_rng([seed, 2603, 18647]).permutation(N)


def ad_statistic(A, B, seed=0):
    """Eq. (3) per cycle between A (nA, T) and B (nB, T); nA != nB uses the same formula with N, nA.
    A cycle whose pooled values are all equal carries no information and returns 0."""
    A, B = np.asarray(A, dtype=np.float64), np.asarray(B, dtype=np.float64)
    if A.ndim == 1:
        A, B = A[:, None], B[:, None]
    nA, nB = A.shape[0], B.shape[0]
    N = nA + nB
    o = _order(N, seed)
    X = np.concatenate([A, B], axis=0)[o]
    isA = o < nA
    i = np.arange(1, N, dtype=np.float64)
    w = 1.0 / (i * (N - i))
    out = np.zeros(X.shape[1])
    for t in range(X.shape[1]):
        x = X[:, t]
        if x.min() == x.max():
            continue
        # M_i = number of group-A traces among the i smallest values
        M = np.cumsum(isA[np.argsort(x, kind="stable")])[:-1]
        out[t] = np.sum((N * M - nA * i) ** 2 * w) / (nA * float(nB))
    return out


def detect(P, labels, thr=TAU_A, seed=0):
    """ADLA on all traces: a cycle leaks when A^2 > thr. Result dict is shaped like tvla.detect()."""
    F, R = P[labels == 0], P[labels == 1]
    s = ad_statistic(F, R, seed=seed)
    leaking = s > thr
    return {
        "stat": s,
        "threshold": float(thr),
        "alpha": ALPHA,
        "max_stat": float(s.max()),
        "argmax_cycle": int(s.argmax()),
        "n_samples": s.shape[0],
        "n_leaking": int(leaking.sum()),
        "leaking_cycles": np.flatnonzero(leaking).tolist(),
        "n_fixed": int(F.shape[0]),
        "n_random": int(R.shape[0]),
        "detected": bool(leaking.any()),
        "degenerate": bool(np.all(P.min(axis=0) == P.max(axis=0))),
    }


def null_check(P, labels, thr=TAU_A, seed=0):
    """Fixed-vs-fixed dataset: passes when no cycle exceeds the threshold."""
    res = detect(P, labels, thr=thr, seed=seed)
    res["pass"] = not res["detected"]
    return res


def sweep(P, labels, points=100, thr=TAU_A, seed=0, extra=None):
    """Paper Fig. 1: max A^2 over the trace for growing trace counts (first n of each group).
    extra(F, R) adds a second statistic at the same counts, e.g. max |t|."""
    F, R = P[labels == 0], P[labels == 1]
    nmax = min(F.shape[0], R.shape[0])
    ns = sorted({max(int(round(nmax * k / points)), 10) for k in range(1, points + 1)})
    rows = []
    for n in ns:
        n = min(n, nmax)
        s = ad_statistic(F[:n], R[:n], seed=seed)
        rows.append((2 * n, float(s.max()), None if extra is None else extra(F[:n], R[:n])))
    return rows


def ttd(P, labels, snr=None, thr=TAU_A, n_grid=None, repeats=15, quantile=0.5, seed=0,
        add_noise=None):
    """Smallest traces per group at which at least `quantile` of random subsets are detected."""
    rng = np.random.default_rng(seed)
    idxF, idxR = np.flatnonzero(labels == 0), np.flatnonzero(labels == 1)
    nmax = min(idxF.size, idxR.size)
    if n_grid is None:
        n_grid = sorted({int(x) for x in np.geomspace(10, nmax, num=12).astype(int) if x >= 8})
    curve, found = [], None
    for n in n_grid:
        if n > nmax:
            break
        hits = 0
        for _ in range(repeats):
            sub = np.vstack([P[rng.choice(idxF, n, replace=False)], P[rng.choice(idxR, n, replace=False)]])
            if add_noise is not None and snr is not None:
                sub = add_noise(sub, snr, rng)
            s = ad_statistic(sub[:n], sub[n:], seed=int(rng.integers(1 << 30)))
            hits += int(s.max() > thr)
        rate = hits / repeats
        curve.append((int(n), float(rate)))
        if found is None and rate >= quantile:
            found = int(n)
    return found, curve


def format_report(name, res):
    return ("  %-8s max A2 = %9.2f at cycle %-3d  (%d/%d cycles > %.2f)"
            % (name, res["max_stat"], res["argmax_cycle"], res["n_leaking"], res["n_samples"],
               res["threshold"]))


def compare_with_tvla(ad_res, t_res, thr_t=4.5):
    """Cycle-by-cycle agreement between ADLA and TVLA."""
    a = ad_res["stat"] > ad_res["threshold"]
    t = np.abs(t_res["t"]) > thr_t
    return {
        "both": np.flatnonzero(a & t).tolist(),
        "adla_only": np.flatnonzero(a & ~t).tolist(),
        "tvla_only": np.flatnonzero(~a & t).tolist(),
        "neither": np.flatnonzero(~a & ~t).tolist(),
    }


def stat_profile_ascii(s, thr, width=52):
    """Compact per-cycle bar chart of A^2."""
    hi = max(s.max(), thr * 1.2)
    out = []
    for i, v in enumerate(s):
        bar = ("#" if v > thr else "-") * int(round(width * v / hi))
        out.append("    cyc %3d | %-*s %9.2f%s" % (i, width, bar, v, "  <== " if v > thr else ""))
    return "\n".join(out)


def cumulants():
    """First four cumulants of the limiting A^2 distribution, as given in the paper."""
    p = np.pi
    return 1.0, 2 * p**2 / 3 - 6, 80 - 8 * p**2, 16 * p**4 / 15 + 160 * p**2 - 1680


def paper_threshold(alpha=ALPHA):
    """Recompute tau_A: Pearson curve through the four cumulants, upper tail alpha (needs scipy)."""
    from scipy import integrate, optimize
    k1, k2, k3, k4 = cumulants()
    g1, b2 = k3 / k2**1.5, k4 / k2**2 + 3
    b1 = g1 * g1
    D = 10 * b2 - 12 * b1 - 18
    c0, c1, c2 = (4 * b2 - 3 * b1) / D, g1 * (b2 + 3) / D, (2 * b2 - 3 * b1 - 6) / D
    lo, up = sorted(np.roots([c2, c1, c0]).real)
    a_lo, a_up = -(lo + c1) / (c2 * (lo - up)), -(up + c1) / (c2 * (up - lo))

    def pdf(x):
        return np.exp(a_lo * np.log((x - lo) / -lo) + a_up * np.log((x - up) / -up))

    def tail(x):
        return integrate.quad(pdf, x, np.inf, limit=500)[0]
    total = integrate.quad(pdf, up, 0, limit=500)[0] + tail(0)
    q = optimize.brentq(lambda x: np.log(tail(x) / total / alpha), 3, 40)
    return k1 + np.sqrt(k2) * q


def self_test():
    """Checks Eq. (3), the threshold, false alarms on tied data and detection of planted leaks."""
    rng = np.random.default_rng(1)
    n = 40
    a, b = rng.normal(size=n), rng.normal(0.3, 1, n)
    z, s = np.sort(np.r_[a, b]), 0.0
    for i in range(1, 2 * n):
        s += (2 * n * np.sum(a <= z[i - 1]) - n * i) ** 2 / (i * (2 * n - i))
    got = ad_statistic(a, b)[0]
    print("  Eq. (3) written out: %.10f   adla.py: %.10f" % (s / n**2, got))
    assert abs(s / n**2 - got) < 1e-9
    try:
        thr = paper_threshold()
        print("  threshold from the paper's four cumulants: %.3f (paper: %.2f)" % (thr, TAU_A))
        assert abs(thr - TAU_A) < 0.01
    except ImportError:
        print("  scipy not installed: threshold recomputation skipped")
    for name, draw in (("continuous", lambda m: rng.normal(size=m)),
                       ("30 levels", lambda m: rng.binomial(60, 0.5, m)),
                       ("2 levels", lambda m: rng.integers(0, 2, m))):
        P = np.stack([draw(4000) for _ in range(600)], 1)
        s0 = ad_statistic(P[:2000], P[2000:])
        print("  no leak, %-10s: mean A2 %.2f (theory 1), max of 600 cycles %.2f, > 2.49: %.1f %% (theory 5)"
              % (name, s0.mean(), s0.max(), 100 * np.mean(s0 > 2.492)))
        assert abs(s0.mean() - 1) < 0.15 and s0.max() < TAU_A and 0.02 < np.mean(s0 > 2.492) < 0.09
    F, R = rng.normal(0, 1.3, 4000), rng.normal(0, 1.0, 4000)
    s1, s2 = ad_statistic(rng.normal(0.2, 1, 4000), R)[0], ad_statistic(F, R)[0]
    print("  planted mean leak A2 = %.1f, planted variance leak A2 = %.1f (both must exceed %.2f)"
          % (s1, s2, TAU_A))
    assert s1 > TAU_A and s2 > TAU_A
    print("[SELF-TEST] PASS")


if __name__ == "__main__":
    self_test()
