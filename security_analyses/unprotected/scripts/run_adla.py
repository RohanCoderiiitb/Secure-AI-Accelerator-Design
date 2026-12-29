#!/usr/bin/env python3
"""Driver: .npz power traces -> Anderson-Darling leakage report.
Example: run_adla.py --npz ../traces/pe_act.npz --compare --profile --plot ../out/pe_act"""

import argparse
import csv
import fcntl
import os

import numpy as np

import adla
import tvla
from plot_names import plot_title

PROXIES = ("P_reg", "P_comb", "P_tot")
DEFAULT_SNRS = [np.inf, 100.0, 10.0, 1.0, 0.1]


def load(npz_path):
    d = np.load(npz_path, allow_pickle=False)
    meta = {
        "dut": str(d["dut"]),
        "mode": str(d["mode"]),
        "tvla_target": str(d["tvla_target"]),
        "clk_period_ns": float(d["clk_period_ns"]),
        "capture_cycles": int(d["capture_cycles"]),
        "n_reg_bits": int(d["n_reg_bits"]),
        "n_comb_bits": int(d["n_comb_bits"]),
    }
    return d, meta


def do_plots(outprefix, ad_by, t_by, ttd_by, thr_t, npz="", sweep_by=None):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("[plot] matplotlib not available, skipping plots")
        return

    os.makedirs(os.path.dirname(os.path.abspath(outprefix)) or ".", exist_ok=True)

    # --- AD statistic profile ---
    fig, axes = plt.subplots(len(PROXIES), 1, figsize=(9, 8), sharex=True)
    n = ad_by[PROXIES[0]]["n_samples"]
    cycles = np.arange(n)
    for ax, p in zip(np.atleast_1d(axes), PROXIES):
        r = ad_by[p]
        s = np.maximum(r["stat"], 0.0)
        ax.plot(cycles, s, lw=1.4, color="darkorange")
        ax.axhline(r["threshold"], color="r", ls="--", lw=1.0,
                   label="thr = %.2f" % r["threshold"])
        ax.fill_between(cycles, r["threshold"], s, where=(s > r["threshold"]),
                        alpha=0.25, color="red", label="detected")
        ax.set_ylabel("$A^2$ (%s)" % p)
        ax.set_ylim(bottom=0)
        ax.legend(fontsize=7, loc="upper right")
        ax.grid(alpha=0.3)
    np.atleast_1d(axes)[-1].set_xlabel("clock cycle within capture window")
    fig.suptitle(plot_title(npz, "ADLA, Anderson-Darling statistic",
                            "Anderson-Darling statistic, fixed vs random"))
    fig.tight_layout()
    fig.savefig(outprefix + "_adla.png", dpi=140)
    plt.close(fig)

    # --- ADLA vs TVLA overlay, normalised to each test's own threshold ---
    if t_by:
        fig, axes = plt.subplots(len(PROXIES), 1, figsize=(9, 8), sharex=True)
        for ax, p in zip(np.atleast_1d(axes), PROXIES):
            r = ad_by[p]
            ad_n = np.maximum(r["stat"], 0.0) / r["threshold"]
            t_n = np.abs(t_by[p]["t"]) / thr_t
            ax.plot(cycles, t_n, lw=1.3, label="TVLA  |t|/4.5", color="steelblue")
            ax.plot(cycles, ad_n, lw=1.3, label="ADLA  $A^2$/thr", color="darkorange")
            ax.axhline(1.0, color="r", ls="--", lw=1.0)
            ax.set_ylabel(p)
            ax.set_yscale("log")
            ax.legend(fontsize=7, loc="upper right")
            ax.grid(alpha=0.3, which="both")
        np.atleast_1d(axes)[-1].set_xlabel("clock cycle within capture window")
        fig.suptitle("Detection strength relative to each test's own threshold\n"
                     "(> 1 means detected; where the orange line rises above "
                     "blue, leakage is distributional rather than mean-shifted)",
                     fontsize=10)
        fig.tight_layout()
        fig.savefig(outprefix + "_adla_vs_tvla.png", dpi=140)
        plt.close(fig)

    # --- TTD vs SNR ---
    if ttd_by:
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for p in PROXIES:
            rows = ttd_by.get(p) or []
            xs = [r["snr"] for r in rows if np.isfinite(r["snr"]) and r["ttd"]]
            ys = [r["ttd"] for r in rows if np.isfinite(r["snr"]) and r["ttd"]]
            if xs:
                ax.loglog(xs, ys, "o-", label=p)
        ax.set_xlabel("SNR  (data-dependent variance / noise variance)")
        ax.set_ylabel("traces to detection, per group")
        ax.invert_xaxis()
        ax.grid(alpha=0.3, which="both")
        ax.legend()
        ax.set_title("ADLA traces to detection")
        fig.tight_layout()
        fig.savefig(outprefix + "_adla_ttd.png", dpi=140)
        plt.close(fig)

    # --- paper Fig. 1: maximum over the trace against the number of traces ---
    if sweep_by:
        fig, axes = plt.subplots(len(PROXIES), 1, figsize=(9, 8), sharex=True)
        for ax, p in zip(np.atleast_1d(axes), PROXIES):
            x, a, t = (np.array(v, dtype=float) for v in zip(*sweep_by[p]))
            ax.plot(x, t / thr_t, lw=1.3, label="TVLA  max |t|/4.5", color="steelblue")
            ax.plot(x, a / ad_by[p]["threshold"], lw=1.3, label="ADLA  max $A^2$/thr", color="darkorange")
            ax.axhline(1.0, color="r", ls="--", lw=1.0)
            ax.set_ylabel(p)
            ax.set_ylim(bottom=0)
            ax.legend(fontsize=7, loc="upper left")
            ax.grid(alpha=0.3)
        np.atleast_1d(axes)[-1].set_xlabel("number of traces (fixed + random)")
        fig.suptitle(plot_title(npz, "ADLA and TVLA maximum against the number of traces",
                                "ADLA and TVLA maximum against the number of traces"))
        fig.tight_layout()
        fig.savefig(outprefix + "_adla_sweep.png", dpi=140)
        plt.close(fig)

    print("[plot] wrote %s_adla*.png" % outprefix)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--npz", required=True)
    ap.add_argument("--null", action="store_true")
    ap.add_argument("--sweep", type=int, default=0,
                    help="also plot max A^2 at this many trace counts (the paper uses 100)")
    ap.add_argument("--compare", action="store_true",
                    help="also run Welch's t and report cycle-by-cycle agreement")
    ap.add_argument("--ttd", action="store_true")
    ap.add_argument("--snrs", type=float, nargs="*", default=None)
    ap.add_argument("--repeats", type=int, default=15)
    ap.add_argument("--noise-snr", type=float, default=None)
    ap.add_argument("--profile", action="store_true")
    ap.add_argument("--plot", default=None)
    ap.add_argument("--csv", default=None)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    d, meta = load(args.npz)
    labels = d["labels"]
    T = meta["capture_cycles"]

    print("=" * 76)
    print("ADLA  dut=%s  mode=%s  target=%s" % (meta["dut"], meta["mode"],
                                                meta["tvla_target"]))
    print("      %d cycles @ %.1f ns, %d fixed / %d random traces"
          % (T, meta["clk_period_ns"], int((labels == 0).sum()),
             int((labels == 1).sum())))
    print("      statistic: raw two-sample A^2, Eq. (3) of arXiv 2603.18647, all traces")
    print("      threshold: tau_A = %.2f at every cycle (alpha = %.1e, same as |t| > 4.5)"
          % (adla.TAU_A, adla.ALPHA))
    print("=" * 76)

    rng = np.random.default_rng(args.seed)
    P_by = {}
    for p in PROXIES:
        P = d[p].astype(np.float64)
        if args.noise_snr is not None:
            P = tvla.add_noise(P, args.noise_snr, rng)
        P_by[p] = P

    ad_by = {}
    if args.null:
        print("\nNULL TEST (fixed vs fixed)")
        ok = True
        degen = False
        for p in PROXIES:
            r = adla.null_check(P_by[p], labels, seed=args.seed)
            ad_by[p] = r
            print("  %-8s max A2 = %9.2f   threshold = %7.2f   "
                  "%d/%d samples over   [%s]"
                  % (p, r["max_stat"], r["threshold"], r["n_leaking"],
                     r["n_samples"], "PASS" if r["pass"] else "FAIL"))
            ok &= r["pass"]
            degen |= r["degenerate"]

        if degen:
            print("\n  A proxy has the same value in every trace, so A^2 = 0 by definition there.\n"
                  "  Re-run with --noise-snr 1 to exercise the statistic itself.")
        print("\n  %s" % ("Null test PASSES." if ok else
                          "NULL TEST FAILS -- do not interpret fixed-vs-random."))
    else:
        print("\nFIXED vs RANDOM")
        for p in PROXIES:
            r = adla.detect(P_by[p], labels, seed=args.seed)
            ad_by[p] = r
            print(adla.format_report(p, r))
            if r["detected"]:
                print("           leaking cycles: %s" % r["leaking_cycles"])

    # ---- side-by-side with Welch's t on the identical data ----
    t_by = {}
    if args.compare and not args.null:
        print("\nAGREEMENT WITH TVLA (same traces, same cycles)")
        thr_t = tvla.threshold_for(T)
        for p in PROXIES:
            tr = tvla.detect(P_by[p], labels, thr=thr_t)
            t_by[p] = tr
            cmp = adla.compare_with_tvla(ad_by[p], tr, thr_t=thr_t)
            print("  %-8s both=%-3d  ADLA-only=%-3d  TVLA-only=%-3d  neither=%-3d"
                  % (p, len(cmp["both"]), len(cmp["adla_only"]),
                     len(cmp["tvla_only"]), len(cmp["neither"])))
            if cmp["adla_only"]:
                print("           ADLA-only cycles %s -- distributional leakage "
                      "with no mean shift" % cmp["adla_only"])
        print("\n  On unprotected hardware ADLA-only is normally near-empty: both\n"
              "  tests see the same strong mean difference. That column is the one\n"
              "  to watch once masking is applied, where it becomes the result.")

    if args.profile:
        for p in PROXIES:
            print("\n  A^2 profile, %s:" % p)
            print(adla.stat_profile_ascii(ad_by[p]["stat"], ad_by[p]["threshold"]))

    ttd_by = {}
    if args.ttd and not args.null:
        snrs = args.snrs if args.snrs else DEFAULT_SNRS
        print("\nADLA TRACES TO DETECTION vs SNR (per group, %d subsets each)"
              % args.repeats)
        print("  %-10s %-12s %-12s %-12s" % ("SNR", "P_reg", "P_comb", "P_tot"))
        for p in PROXIES:
            rows = []
            for i, s in enumerate(snrs):
                n, curve = adla.ttd(P_by[p], labels, snr=s, repeats=args.repeats,
                                    seed=args.seed + i, add_noise=tvla.add_noise)
                rows.append({"snr": s, "ttd": n, "curve": curve})
            ttd_by[p] = rows
        for i, s in enumerate(snrs):
            cells = [str(ttd_by[p][i]["ttd"]) if ttd_by[p][i]["ttd"]
                     else "> %d" % int((labels == 0).sum()) for p in PROXIES]
            print("  %-10s %-12s %-12s %-12s"
                  % ("inf" if not np.isfinite(s) else "%g" % s, *cells))

    sweep_by = {}
    if args.sweep and not args.null:
        for p in PROXIES:
            sweep_by[p] = adla.sweep(P_by[p], labels, points=args.sweep, seed=args.seed,
                                     extra=lambda F, R: float(np.nanmax(np.abs(tvla.welch_t(F, R)[0]))))
        if args.plot:
            with open(args.plot + "_adla_sweep.csv", "w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["proxy", "traces", "max_A2", "max_abs_t"])
                for p in PROXIES:
                    w.writerows([p, n, "%.4f" % a, "%.4f" % t] for n, a, t in sweep_by[p])

    if args.plot:
        do_plots(args.plot, ad_by, t_by, ttd_by,
                 tvla.threshold_for(T), args.npz, sweep_by)

    if args.csv:
        with open(args.csv, "a", newline="") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)          # several runs may append at the same time
            fh.seek(0, os.SEEK_END)
            w = csv.writer(fh)
            if fh.tell() == 0:
                w.writerow(["npz", "dut", "mode", "target", "proxy", "n_fixed",
                            "n_random", "cycles", "alpha", "threshold",
                            "max_A2", "argmax_cycle", "n_leaking", "degenerate"])
            for p in PROXIES:
                r = ad_by[p]
                w.writerow([args.npz, meta["dut"], meta["mode"],
                            meta["tvla_target"], p, r["n_fixed"], r["n_random"],
                            r["n_samples"], "%.1e" % adla.ALPHA, "%.4f" % r["threshold"],
                            "%.4f" % r["max_stat"], r["argmax_cycle"],
                            r["n_leaking"], int(r["degenerate"])])
        print("[csv] appended to %s" % args.csv)


if __name__ == "__main__":
    main()
