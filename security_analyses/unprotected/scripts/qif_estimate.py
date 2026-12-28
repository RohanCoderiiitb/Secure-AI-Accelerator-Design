#!/usr/bin/env python3
"""Estimators for sampled channels (bias correction, permutation null, noisy-channel MI).
Exact channels use qif_measures.py; see security_analyses/docs/SCRIPT_NOTES.md."""

import numpy as np

import qif_measures as qm


# Bias correction
def miller_madow_entropy(counts):
    """Plug-in entropy plus the (m_hat - 1) / (2N) correction, in bits."""
    counts = np.asarray(counts, dtype=np.float64)
    N = counts.sum()
    if N <= 0:
        return 0.0
    p = counts[counts > 0] / N
    h = float(-np.sum(p * np.log2(p)))
    m_hat = int(np.sum(counts > 0))
    return h + (m_hat - 1) / (2.0 * N * np.log(2.0))


def mi_miller_madow(counts_2d):
    """Miller-Madow corrected MI, H(S) + H(O) - H(S,O), from a raw joint count matrix."""
    J = np.asarray(counts_2d, dtype=np.float64)
    N = J.sum()
    if N <= 0:
        return 0.0
    h_s = miller_madow_entropy(J.sum(axis=1))
    h_o = miller_madow_entropy(J.sum(axis=0))
    h_so = miller_madow_entropy(J.ravel())
    return float(h_s + h_o - h_so)


def mi_plugin(counts_2d):
    """Uncorrected plug-in MI, for reporting the size of the correction."""
    J = np.asarray(counts_2d, dtype=np.float64)
    N = J.sum()
    if N <= 0:
        return 0.0
    p = J / N
    ps = p.sum(axis=1, keepdims=True)
    po = p.sum(axis=0, keepdims=True)
    nz = p > 0
    return float(np.sum(p[nz] * np.log2(p[nz] / (ps @ po)[nz])))


def analytic_bias(counts_2d):
    """Leading-order upward bias of the plug-in estimator, in bits."""
    J = np.asarray(counts_2d, dtype=np.float64)
    N = J.sum()
    if N <= 0:
        return 0.0
    m_so = int(np.sum(J > 0))
    m_s = int(np.sum(J.sum(axis=1) > 0))
    m_o = int(np.sum(J.sum(axis=0) > 0))
    return float((m_so - m_s - m_o + 1) / (2.0 * N * np.log(2.0)))


# Permutation null
def permutation_null(secret, obs, n_perm=300, seed=0, corrected=True,
                     n_bins=None):
    """Empirical null distribution of MI for this dataset under secret-label shuffling."""
    from qif_channel import quantise
    secret = np.asarray(secret)
    o_idx, o_vals = quantise(np.asarray(obs), n_bins)
    s_vals, s_idx = np.unique(secret, return_inverse=True)

    rng = np.random.default_rng(seed)
    vals = np.empty(n_perm, dtype=np.float64)
    perm = s_idx.copy()
    shape = (s_vals.size, o_vals.size)
    for i in range(n_perm):
        rng.shuffle(perm)
        J = np.zeros(shape, dtype=np.float64)
        np.add.at(J, (perm, o_idx), 1.0)
        vals[i] = mi_miller_madow(J) if corrected else mi_plugin(J)
    return vals


def null_summary(secret, obs, n_perm=300, seed=0, n_bins=None):
    """Measured MI, the null floor, and the excess above it."""
    from qif_channel import quantise
    o_idx, o_vals = quantise(np.asarray(obs), n_bins)
    s_vals, s_idx = np.unique(np.asarray(secret), return_inverse=True)
    J = np.zeros((s_vals.size, o_vals.size), dtype=np.float64)
    np.add.at(J, (s_idx, o_idx), 1.0)

    mi_c = mi_miller_madow(J)
    mi_p = mi_plugin(J)
    null = permutation_null(secret, obs, n_perm=n_perm, seed=seed,
                            n_bins=n_bins)
    p99 = float(np.percentile(null, 99))
    return {
        "mi_plugin": mi_p,
        "mi_corrected": mi_c,
        "analytic_bias": analytic_bias(J),
        "null_p50": float(np.percentile(null, 50)),
        "null_p99": p99,
        "excess_over_null": mi_c - p99,
        "significant": bool(mi_c > p99),
        "n_traces": int(J.sum()),
    }


# Noisy channel, computed rather than estimated
def _mixture_p_o_given_s(obs, secret, s_vals, sigma, n_grid):
    """Quadrature grid, spacing and p(o|s) mixture shared by gaussian_mixture_mi / _si.
    Returns None when sigma is too small for the grid budget."""
    n_s = s_vals.size
    # the grid needs about 4 points per sigma, otherwise the narrow
    # components fall between grid points and MI collapses to zero
    lo = obs.min() - 6.0 * sigma
    hi = obs.max() + 6.0 * sigma
    # bound the grid memory; at such a small sigma the components
    # no longer overlap and the noiseless channel is the right answer
    MAX_CELLS = 20_000_000
    max_grid = max(4096, MAX_CELLS // max(n_s, 1))
    need = int(np.ceil((hi - lo) / (sigma / 4.0))) + 1
    if need > max_grid:
        return None
    n_grid = int(max(n_grid, need))

    grid = np.linspace(lo, hi, n_grid)
    dx = grid[1] - grid[0]
    inv = 1.0 / (sigma * np.sqrt(2.0 * np.pi))

    p_o_given_s = np.empty((n_s, n_grid), dtype=np.float64)
    for i, s in enumerate(s_vals):
        comp = obs[secret == s]
        d = (grid[None, :] - comp[:, None]) / sigma
        p_o_given_s[i] = inv * np.exp(-0.5 * d * d).mean(axis=0)
    return grid, dx, p_o_given_s


def _mixture_pointwise_integrand(p_o_given_s, pi):
    """log2(p(o|s)/p(o)) * p(o|s) per (s, o) cell,
    dividing only where the densities have not underflowed to zero."""
    p_o = pi @ p_o_given_s
    mask = p_o_given_s > 0
    ratio = np.ones_like(p_o_given_s)
    np.divide(p_o_given_s, np.where(p_o > 0, p_o, 1.0)[None, :],
              out=ratio, where=mask)
    ratio = np.where(ratio > 0, ratio, 1.0)
    return np.where(mask, p_o_given_s * np.log2(ratio), 0.0)


def gaussian_mixture_mi(secret, obs, sigma, prior=None, n_grid=2048):
    """I(S;O + N) for Gaussian noise of std sigma, computed by quadrature over the
    finite mixture p(o|s), without sampling."""
    secret = np.asarray(secret)
    obs = np.asarray(obs, dtype=np.float64)
    s_vals = np.unique(secret)
    n_s = s_vals.size
    pi = np.full(n_s, 1.0 / n_s) if prior is None else np.asarray(prior, float)

    from qif_channel import build
    if sigma <= 0:
        return qm.shannon_mi(build(secret, obs).C, pi)

    built = _mixture_p_o_given_s(obs, secret, s_vals, sigma, n_grid)
    if built is None:
        return qm.shannon_mi(build(secret, obs).C, pi)
    grid, dx, p_o_given_s = built
    integ = _mixture_pointwise_integrand(p_o_given_s, pi)
    mi = float(np.sum(pi[:, None] * integ) * dx)
    if not np.isfinite(mi):
        return qm.shannon_mi(build(secret, obs).C, pi)
    return max(mi, 0.0)


def gaussian_mixture_si(secret, obs, sigma, prior=None, n_grid=2048):
    """Per-secret SI under the noise model of gaussian_mixture_mi, same quadrature,
    so its prior-weighted mean equals that MI."""
    secret = np.asarray(secret)
    obs = np.asarray(obs, dtype=np.float64)
    s_vals = np.unique(secret)
    n_s = s_vals.size
    pi = np.full(n_s, 1.0 / n_s) if prior is None else np.asarray(prior, float)

    from qif_channel import build
    if sigma <= 0:
        return qm.specific_information(build(secret, obs).C, pi)

    built = _mixture_p_o_given_s(obs, secret, s_vals, sigma, n_grid)
    if built is None:
        return qm.specific_information(build(secret, obs).C, pi)
    grid, dx, p_o_given_s = built
    integ = _mixture_pointwise_integrand(p_o_given_s, pi)
    si = np.sum(integ, axis=1) * dx
    if not np.all(np.isfinite(si)):
        return qm.specific_information(build(secret, obs).C, pi)
    return np.maximum(si, 0.0)


def mi_vs_snr(secret, obs, snrs, prior=None, n_grid=2048):
    """MI as a function of measurement SNR (same SNR definition as tvla.add_noise)."""
    obs = np.asarray(obs, dtype=np.float64)
    sp = float(np.var(obs, ddof=1))
    out = []
    for s in snrs:
        sigma = 0.0 if (s is None or not np.isfinite(s)) else np.sqrt(sp / s)
        out.append({"snr": s, "sigma": sigma,
                    "mi": gaussian_mixture_mi(secret, obs, sigma, prior,
                                              n_grid)})
    return out


# Centre-PE estimator for the 5x5 array: equal-frequency binning, joint counts,
# plug-in MI per cycle, with a convergence curve and a shuffled-label null.
def binned_joint_counts(secret, obs, n_bins, rng=None):
    """Joint count matrix J[s, b] after equal-frequency binning of obs."""
    from qif_channel import equal_frequency_bins
    b_idx = equal_frequency_bins(obs, n_bins, rng)
    s_vals, s_idx = np.unique(np.asarray(secret), return_inverse=True)
    J = np.zeros((s_vals.size, n_bins), dtype=np.float64)
    np.add.at(J, (s_idx, b_idx), 1.0)
    return J, s_idx, b_idx, s_vals


def binned_mi(secret, obs, n_bins, seed=0):
    """MI in bits from the equal-frequency-binned joint matrix."""
    J, _, _, _ = binned_joint_counts(secret, obs, n_bins,
                                     np.random.default_rng(seed))
    return mi_plugin(J)


def null_test(secret, obs, n_bins, seed=0):
    """Shuffle the secret labels and recompute MI; the result is the bias floor."""
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(np.asarray(secret))
    return binned_mi(shuffled, obs, n_bins, seed=seed)


def convergence_curve(secret, obs, n_bins, fractions, seed=0):
    """MI on growing fractions of the shuffled dataset.
    Returns a list of (fraction, n_traces, MI)."""
    secret = np.asarray(secret)
    obs = np.asarray(obs, dtype=np.float64)
    order = np.random.default_rng(seed).permutation(secret.size)
    out = []
    for f in fractions:
        n = max(int(round(f * secret.size)), n_bins)
        sel = order[:n]
        out.append((float(f), n, binned_mi(secret[sel], obs[sel], n_bins,
                                           seed=seed)))
    return out
