#!/usr/bin/env python3
"""Build channel matrices p(o|s) for qif_measures.py from (secret, context, observable) arrays.
Each channel is flagged exact or sampled."""

import numpy as np


class Channel:
    """A channel matrix plus the provenance needed to interpret it."""

    __slots__ = ("C", "secret_values", "obs_values", "exact", "n_traces",
                 "context_id", "cycle", "proxy", "note")

    def __init__(self, C, secret_values, obs_values, exact, n_traces,
                 context_id=None, cycle=None, proxy=None, note=""):
        self.C = C
        self.secret_values = np.asarray(secret_values)
        self.obs_values = np.asarray(obs_values)
        self.exact = bool(exact)
        self.n_traces = int(n_traces)
        self.context_id = context_id
        self.cycle = cycle
        self.proxy = proxy
        self.note = note

    def __repr__(self):
        return ("Channel(%dx%d, %s, n=%d, cycle=%s, proxy=%s)"
                % (self.C.shape[0], self.C.shape[1],
                   "EXACT" if self.exact else "SAMPLED",
                   self.n_traces, self.cycle, self.proxy))


# Observable preparation
def quantise(obs, n_bins=None):
    """Map observations to contiguous integer indices, keeping every distinct value.
    Pass n_bins only for a continuous observable."""
    obs = np.asarray(obs)
    if n_bins is None:
        vals, idx = np.unique(obs, return_inverse=True)
        return idx, vals
    lo, hi = float(obs.min()), float(obs.max())
    if hi <= lo:
        return np.zeros(obs.size, dtype=int), np.array([lo])
    edges = np.linspace(lo, hi, n_bins + 1)
    idx = np.clip(np.digitize(obs, edges[1:-1]), 0, n_bins - 1)
    centres = 0.5 * (edges[:-1] + edges[1:])
    return idx, centres


def equal_frequency_bins(obs, n_bins, rng=None):
    """Equal-frequency binning for sampled channels: n_bins bins of equal trace count.
    Ties are ordered randomly before cutting."""
    obs = np.asarray(obs, dtype=np.float64)
    n = obs.size
    if n_bins < 1 or n_bins > n:
        raise ValueError("need 1 <= n_bins <= N, got n_bins=%d, N=%d"
                         % (n_bins, n))
    rng = np.random.default_rng(0) if rng is None else rng
    order = np.lexsort((rng.random(n), obs))      # sort by obs, ties random
    rank = np.empty(n, dtype=np.int64)
    rank[order] = np.arange(n)
    return (rank * n_bins) // n


# Channel construction
def build(secret, obs, secret_space=None, n_bins=None, expect_per_secret=None,
          cycle=None, proxy=None, context_id=None):
    """Build one channel from paired (secret, observable) samples.
    secret_space defaults to the observed secrets."""
    secret = np.asarray(secret)
    obs = np.asarray(obs)
    if secret.shape[0] != obs.shape[0]:
        raise ValueError("secret and obs length mismatch: %d vs %d"
                         % (secret.shape[0], obs.shape[0]))

    s_vals = np.unique(secret) if secret_space is None else np.asarray(secret_space)
    s_index = {v: i for i, v in enumerate(s_vals.tolist())}
    o_idx, o_vals = quantise(obs, n_bins)

    n_s, n_o = s_vals.size, o_vals.size
    counts = np.zeros((n_s, n_o), dtype=np.float64)

    rows = np.array([s_index.get(v, -1) for v in secret.tolist()])
    keep = rows >= 0
    np.add.at(counts, (rows[keep], o_idx[keep]), 1.0)

    per_secret = counts.sum(axis=1)
    missing = int(np.sum(per_secret == 0))
    if missing:
        raise ValueError("%d of %d secrets have no traces -- the enumeration "
                         "did not complete" % (missing, n_s))

    if expect_per_secret is None:
        exact = bool(np.all(per_secret == per_secret[0]))
        note = ("balanced, %d traces per secret" % int(per_secret[0])
                if exact else "unbalanced trace counts per secret")
    else:
        exact = bool(np.all(per_secret == expect_per_secret))
        note = ("exhaustive, %d per secret" % expect_per_secret if exact
                else "incomplete: min %d, max %d, expected %d"
                     % (per_secret.min(), per_secret.max(), expect_per_secret))

    C = counts / per_secret[:, None]
    return Channel(C, s_vals, o_vals, exact, secret.shape[0],
                   context_id=context_id, cycle=cycle, proxy=proxy, note=note)


def build_per_cycle(secret, P, secret_space=None, n_bins=None,
                    expect_per_secret=None, proxy=None):
    """One channel per clock cycle from an (N, T) power matrix (leaked bits per cycle)."""
    P = np.asarray(P)
    return [build(secret, P[:, t], secret_space=secret_space, n_bins=n_bins,
                  expect_per_secret=expect_per_secret, cycle=t, proxy=proxy)
            for t in range(P.shape[1])]


# Threat models
def build_conditional(secret, context, P, cycle, secret_space=None,
                      n_bins=None, proxy=None, min_per_secret=1):
    """One exact channel per context value with full secret coverage;
    contexts with incomplete coverage are dropped and reported."""
    secret = np.asarray(secret)
    context = np.asarray(context)
    P = np.asarray(P)
    s_vals = np.unique(secret) if secret_space is None else np.asarray(secret_space)

    out, dropped = [], 0
    for k in np.unique(context):
        m = context == k
        if np.unique(secret[m]).size != s_vals.size:
            dropped += 1
            continue
        cnt = np.bincount(np.searchsorted(s_vals, secret[m]),
                          minlength=s_vals.size)
        out.append(build(secret[m], P[m, cycle], secret_space=s_vals,
                         n_bins=n_bins, expect_per_secret=int(cnt.min()),
                         cycle=cycle, proxy=proxy, context_id=int(k)))
    return out, dropped


def marginal_channel(secret, P, cycle, secret_space=None, n_bins=None,
                     proxy=None):
    """I(S;O) with the context marginalised (weakest attacker).
    Exact only if the context space was enumerated, otherwise marked sampled."""
    ch = build(secret, P[:, cycle], secret_space=secret_space, n_bins=n_bins,
               cycle=cycle, proxy=proxy)
    ch.note += " | context marginalised"
    return ch