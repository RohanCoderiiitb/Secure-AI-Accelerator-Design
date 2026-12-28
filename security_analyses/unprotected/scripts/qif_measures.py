#!/usr/bin/env python3
"""Information-theoretic leakage measures on an explicit channel matrix, exact given their input.
Definitions: security_analyses/docs/SCRIPT_NOTES.md."""

import numpy as np

EPS = 1e-300


# Channel hygiene
def normalise_channel(C):
    """Row-normalise a count or probability matrix into a valid channel."""
    C = np.asarray(C, dtype=np.float64)
    if C.ndim != 2:
        raise ValueError("channel must be 2-D, got shape %r" % (C.shape,))
    rs = C.sum(axis=1, keepdims=True)
    if np.any(rs <= 0):
        bad = int(np.sum(rs <= 0))
        raise ValueError("%d secret row(s) have zero total mass -- those "
                         "secrets were never simulated" % bad)
    return C / rs


def uniform_prior(n):
    return np.full(n, 1.0 / n, dtype=np.float64)


def joint(C, prior=None):
    C = np.asarray(C, dtype=np.float64)
    pi = uniform_prior(C.shape[0]) if prior is None else np.asarray(prior, float)
    if pi.shape[0] != C.shape[0]:
        raise ValueError("prior length %d != channel rows %d"
                         % (pi.shape[0], C.shape[0]))
    return C * pi[:, None]


# Entropy and mutual information
def entropy(p):
    """Shannon entropy in bits of a probability vector."""
    p = np.asarray(p, dtype=np.float64)
    p = p[p > 0]
    return float(-np.sum(p * np.log2(p)))


def shannon_mi(C, prior=None):
    """I(S;O) in bits, computed as H(O) - H(O|S)."""
    C = normalise_channel(C)
    pi = uniform_prior(C.shape[0]) if prior is None else np.asarray(prior, float)
    p_o = pi @ C                                  # marginal over observations
    h_o = entropy(p_o)
    h_o_given_s = float(np.sum(pi * np.array([entropy(row) for row in C])))
    # clamp to >= 0; the explicit test avoids printing -0.0
    # for a fully drained cycle
    v = h_o - h_o_given_s
    return v if v > 0.0 else 0.0


def conditional_entropy_secret(C, prior=None):
    """H(S|O) in bits -- the uncertainty an attacker has left."""
    C = normalise_channel(C)
    pi = uniform_prior(C.shape[0]) if prior is None else np.asarray(prior, float)
    return entropy(pi) - shannon_mi(C, pi)


# Bayes vulnerability and min-entropy leakage
def prior_vulnerability(prior=None, n=None):
    if prior is None:
        if n is None:
            raise ValueError("give prior or n")
        return 1.0 / n
    return float(np.max(np.asarray(prior, dtype=np.float64)))


def posterior_vulnerability(C, prior=None):
    """V1(pi > C) = sum_o max_s J[s,o]."""
    J = joint(normalise_channel(C), prior)
    return float(np.sum(np.max(J, axis=0)))


def min_entropy_leakage(C, prior=None):
    """L_min = log2(V1(pi>C) / V1(pi)) in bits.
    Deterministic channel, uniform prior: log2 of the number of reachable observations."""
    C = normalise_channel(C)
    v_post = posterior_vulnerability(C, prior)
    v_pri = prior_vulnerability(prior, n=C.shape[0])
    return float(np.log2(max(v_post, EPS) / max(v_pri, EPS)))


def conditional_min_entropy(C, prior=None):
    """H_inf(S|O) = -log2 V1(pi>C). Reads as 'effective bits remaining'."""
    return float(-np.log2(max(posterior_vulnerability(C, prior), EPS)))


# Specific information (per-secret KL divergence)
def marginal_observation(C, prior=None):
    """P(o) = sum_w pi(w) C[w,o], the attacker's reference/prior distribution
    over observations when the secret is unknown."""
    C = normalise_channel(C)
    pi = uniform_prior(C.shape[0]) if prior is None else np.asarray(prior, float)
    return pi @ C


def pointwise_information(C, prior=None):
    """Signed log2(P(o|w) / P(o)) for every (w, o); do not abs() or clip.
    nan where P(o|w) = 0, +inf where only P(o) = 0 (degenerate prior)."""
    C = normalise_channel(C)
    pi = uniform_prior(C.shape[0]) if prior is None else np.asarray(prior, float)
    p_o = marginal_observation(C, pi)
    p_o_bcast = np.broadcast_to(p_o[None, :], C.shape)

    out = np.full(C.shape, np.nan, dtype=np.float64)
    pos = C > 0
    finite = pos & (p_o_bcast > 0)
    diverge = pos & (p_o_bcast <= 0)
    out[finite] = np.log2(C[finite] / p_o_bcast[finite])
    out[diverge] = np.inf
    return out


def specific_information(C, prior=None):
    """SI(w) = D_KL(P(O|W=w) || P(O)) for every secret, in bits.
    P(O) is built from the same channel over the complete secret space."""
    C = normalise_channel(C)
    pi = uniform_prior(C.shape[0]) if prior is None else np.asarray(prior, float)
    pw = pointwise_information(C, pi)
    pos = C > 0
    terms = np.zeros_like(C)
    terms[pos] = C[pos] * pw[pos]
    return np.sum(terms, axis=1)


def mean_specific_information(C, prior=None):
    """Prior-weighted mean of SI(w); equals shannon_mi(C, prior),
    which makes it a consistency check."""
    C = normalise_channel(C)
    pi = uniform_prior(C.shape[0]) if prior is None else np.asarray(prior, float)
    si = specific_information(C, pi)
    # 0 * inf must count as 0: a secret with zero prior
    # adds nothing to the average
    contrib = np.where(pi > 0, pi * si, 0.0)
    return float(np.sum(contrib))


# Per-secret identifiability (Bayes success)
def bayes_success(C, prior=None):
    """succ(w) = Pr[MAP guess == w | S = w], ties split evenly, in [0, 1]."""
    C = normalise_channel(C)
    pi = uniform_prior(C.shape[0]) if prior is None else np.asarray(prior, float)
    J = joint(C, pi)
    col_max = np.max(J, axis=0)
    is_argmax = np.isclose(J, col_max[None, :], rtol=1e-9, atol=1e-15)
    ties = is_argmax.sum(axis=0).astype(np.float64)
    weight = np.where(is_argmax, 1.0 / ties[None, :], 0.0)
    return np.sum(C * weight, axis=1)


# g-leakage
def g_vulnerability(C, gain, prior=None):
    """Posterior g-vulnerability V_g = sum_o max_w sum_s J[s,o] g(w,s).
    gain: (|W|, |S|) matrix with values in [0, 1]."""
    C = normalise_channel(C)
    J = joint(C, prior)
    G = np.asarray(gain, dtype=np.float64)
    if G.shape[1] != C.shape[0]:
        raise ValueError("gain has %d secret columns, channel has %d rows"
                         % (G.shape[1], C.shape[0]))
    # For each observation o: max over guesses w of sum_s J[s,o] g[w,s]
    return float(np.sum(np.max(G @ J, axis=0)))


def prior_g_vulnerability(gain, prior=None):
    G = np.asarray(gain, dtype=np.float64)
    pi = uniform_prior(G.shape[1]) if prior is None else np.asarray(prior, float)
    return float(np.max(G @ pi))


def g_leakage(C, gain, prior=None):
    """L_g = log2( V_g(pi>C) / V_g(pi) ), bits."""
    v_post = g_vulnerability(C, gain, prior)
    v_pri = prior_g_vulnerability(gain, prior)
    return float(np.log2(max(v_post, EPS) / max(v_pri, EPS)))


# Gain functions
def gain_identity(values):
    """Exact match. Recovers min-entropy leakage."""
    n = len(values)
    return np.eye(n, dtype=np.float64)


def gain_tolerance(values, eps):
    """g(w,s) = 1 iff |w - s| <= eps: weight recovery to within a few LSB."""
    v = np.asarray(values, dtype=np.float64)
    return (np.abs(v[:, None] - v[None, :]) <= eps).astype(np.float64)


def gain_bit(values, k):
    """g(w,s) = 1 iff bit k of w equals bit k of s; comparable to CPA bit recovery."""
    b = np.array([(int(x) >> k) & 1 for x in values])
    return (b[:, None] == b[None, :]).astype(np.float64)


def gain_sign(values):
    """g(w,s) = 1 iff sign(w) == sign(s). One bit; the ReLU oracle."""
    s = np.sign(np.asarray(values, dtype=np.float64))
    return (s[:, None] == s[None, :]).astype(np.float64)


# Convenience bundle
def all_measures(C, prior=None, values=None, width=8, eps_grid=(0, 1, 2, 4, 8)):
    """Every scalar measure for one channel, as a flat dict of bits."""
    C = normalise_channel(C)
    n = C.shape[0]
    out = {
        "n_secrets": int(n),
        "n_observations": int(C.shape[1]),
        "H_prior": entropy(uniform_prior(n) if prior is None else prior),
        "MI": shannon_mi(C, prior),
        "mean_SI": mean_specific_information(C, prior),
        "H_S_given_O": conditional_entropy_secret(C, prior),
        "L_min": min_entropy_leakage(C, prior),
        "H_inf_S_given_O": conditional_min_entropy(C, prior),
        "V1_post": posterior_vulnerability(C, prior),
    }
    if values is not None:
        vals = np.asarray(values)
        out["L_g_sign"] = g_leakage(C, gain_sign(vals), prior)
        for e in eps_grid:
            out["L_g_eps%d" % e] = g_leakage(C, gain_tolerance(vals, e), prior)
        for k in range(min(width, 8)):
            out["L_g_bit%d" % k] = g_leakage(C, gain_bit(vals, k), prior)
    return out
