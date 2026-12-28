# Analysis script notes

Method notes and usage of the analysis scripts. The scripts themselves carry only one- or two-line comments.

## `gls_sdf/scripts/check_gls.py`

```text
check_gls.py -- the 'make check' verdict. Reads build/<BUILD>/check/:
  rtl.outputs.csv / zd.outputs.csv / sdf.outputs.csv   accelerator outputs
  zd.npz / sdf.npz                                     power traces
PASS needs:
  1. gate-level outputs == RTL outputs (zero delay AND with SDF)
  2. functional energy P_func: SDF run == zero-delay run
     (delays may only change WHEN nets switch, never WHAT they end up at;
      a mismatch = timing violation or a broken SDF annotation)
  3. zero-delay run has no glitch energy, SDF run has some
  4. every SDF entry was applied (no "SDF WARNING" in the SDF run's log)
```

## `gls_sdf/scripts/cycle_report.py`

```text
cycle_report.py -- cycle-by-cycle log of one glitch trace file, to find out
WHERE (which cycle, which block) and HOW (registers, combinational logic,
glitches) a leak happens.

Writes, with prefix OUT:
  OUT_cycles.csv    one row per cycle:
      mean energy of the fixed / random group for P_reg, P_comb, P_tot, P_func,
      P_glitch, P_switch (wire charging only), P_internal (cell internal /
      hidden / clock-pin energy); glitch share of the cycle;
      1st-order t and 2nd-order univariate t for every proxy;
      bivariate 2nd-order (P_tot): max |t| over all pairs that contain the
      cycle, and the partner cycle of that maximum
  OUT_blocks.csv one row per (cycle, block): mean energy fixed / random,
      1st-order t, 2nd-order univariate t (P_block from gls_power.py: one block
      per top-level unit, one per PE / shadow PE inside the array)
  OUT_leaks.txt  plain-language summary: every cycle with |t| > 4.5 in
      any test, and the blocks with the largest |t| in that cycle

Statistics: Welch t between the two groups (labels 0 = fixed, 1 = random).
2nd-order univariate: values centred on their own group mean, then squared.
Bivariate: centred product of two cycles. These are the textbook definitions;
the official plots come from your run_tvla*.py / run_adla.py scripts.

Usage: cycle_report.py --npz run.npz --out dir/prefix [--null] [--thr 4.5]
```

## `gls_sdf/scripts/gen_dump.py`

```text
gen_dump.py -- write dump_scopes.vh for the GLS testbench.

One  $dumpvars(1, <instance>);  line for the top and for every instance of a
module DEFINED IN THE NETLIST (kept hierarchy blocks). Depth 1 = the nets of
that module only, so the dump never enters a standard cell (cell models have
internal nets -- notifier, delayed clock/data -- that would add fake toggles).
A flat netlist (e.g. after OpenROAD) gives a single line for the top.

Usage: gen_dump.py <netlist.v> <top module> <tb scope, e.g. tb.u_top> <out.vh>
```

## `gls_sdf/scripts/glitch_sensitivity.py`

```text
glitch_sensitivity.py -- how small a leak would the GLITCH analysis have caught?

Same idea, same leak models and same detection rules as
../../protected/scripts/calibrate_sensitivity.py (it is imported, not copied),
applied to the gate-level glitch traces (energies in fJ) and evaluated at ONE
trace count only: all traces of the run (40000 = 20000 fixed + 20000 random).

A synthetic leak of KNOWN size is planted at a clean cycle (or a clean pair of
cycles), the exact detection rule of the main analysis is run on it many
times, and the fraction of runs that catch it is the detection probability.
The leak size where that reaches 95 % is the smallest reliably detectable leak.

Tests and leak models
  1st-order TVLA      shift   fixed group + Delta                     (main result)
                      hd      Hamming-distance style leak, mean difference Delta
                      spread  total Delta split over m neighbouring cycles
                      pitfall why the x-axis must be Delta, not a raw scale factor
  2nd-order univariate var    fixed group + (+a or -a, random sign): equal means,
                              variance larger by a^2
  2nd-order bivariate biv     two cycles c1, c2. Both groups get +a1 or -a1 at c1
                              and +a2 or -a2 at c2, so every single cycle looks the
                              same in both groups (same mean, same variance). In the
                              fixed group the two signs are EQUAL (the cycles move
                              together), in the random group they are independent:
                              only the covariance of the two cycles differs, by a1*a2.
                              Each cycle's leak is sized to its own spread
                              (a1 = k sigma1, a2 = k sigma2), so the curve does not
                              depend on how different the two spreads are.
                              x-axis: covariance difference / (sigma1 sigma2) = k^2
  ADLA                shift and var, the same planted leaks as above, so ADLA
                      and the t-tests can be compared on the same leak

Detection rules (identical to the main analysis)
  1st order / 2nd univariate : as calibrate_sensitivity.py (Welch t, |t| > 4.5
                               in both halves, same sign; 2nd order on the
                               centred-squared traces)
  bivariate                  : each group centred on its own mean, product of
                               the two cycles, Welch t, |t| > 4.5 in both halves
                               with the same sign (run_tvla_second_order.py)
  ADLA                       : Anderson-Darling statistic above the permutation
                               threshold in BOTH halves (adla.detect). The two
                               half thresholds are computed once from the real
                               traces, over the whole trace (max statistic), as
                               in the main analysis.

Resampling: the t-test models resample traces with replacement (bootstrap), as
calibrate_sensitivity.py does. ADLA ranks the values and repeated traces would
create artificial ties, so ADLA trials instead reshuffle each group without
replacement (a new random half-split every trial) and plant a new random leak.

Usage
  python3 glitch_sensitivity.py --npz glitch_traces/X.npz --out glitch_outputs/X/sensitivity
          [--proxies P_tot,P_reg,P_comb] [--cycles 33,75,135] [--trials 200]
          [--ad-trials 100] [--ad-perm 250] [--levels 25] [--seed 1] [--part all|tvla|adla]
  python3 glitch_sensitivity.py --self-test
```

## `gls_sdf/scripts/gls_power.py`

```text
gls_power.py -- gate-level VCD (with SDF delays) -> glitch-aware power traces.

This is the gate-level counterpart of ../unprotected/scripts/vcd_power.py.
It writes an .npz with the SAME keys (P_reg, P_comb, P_tot, labels, ...), so
run_tvla.py, run_tvla_second_order.py and run_adla.py read it unchanged.

What is different from the RTL proxy
  * every toggle is weighted by the energy it costs:
      switching energy  1/2 * C * VDD^2  (C = wire + input pins of the net)
      + internal energy of the cell driving the net (short-circuit current and
        internal nodes; library internal_power tables, at the driver's input
        transition times and its load), different for a rising / falling edge
      + hidden energy of every cell input the net feeds (library tables)
    and every flip-flop adds its clock-pin energy at each clock edge, which
    depends on its state (D, Q). Needs --lib; without it: switching only.
  * glitches are included: with SDF delays a net can toggle several times
    in one cycle, and every toggle is counted
  * a cycle runs from one rising clock edge to the next, [posedge, posedge+T):
    with real delays all switching caused by an edge happens AFTER it
  * registers vs combinational is decided by the DRIVING CELL (flip-flop or
    not), not by the VCD "reg" type (in a netlist everything is a wire)

Keys written (trace x cycle unless noted; energies in fJ)
  P_reg     energy on flip-flop outputs
  P_comb    energy on combinational nets (functional + glitch)
  P_tot     P_reg + P_comb                      <- the three proxies the
                                                   analysis scripts use
  P_func    energy of the "needed" toggles only (net ends the cycle with a
            new value: one toggle) + flip-flop clock-edge energy. This is what a
            glitch-free simulation sees.
  P_switch  switching part only (1/2 C VDD^2 of every toggle)
  P_internal  P_tot - P_switch: cell internal + hidden + clock-pin energy
  P_glitch  P_tot - P_func: energy of the extra (glitch) toggles
  T_tot     number of toggles,  T_func  number of needed toggles
  E_fine    (trace x cycle x sub-bin) energy in sub-cycle bins (--bin-ps),
            float32, only with --bin-ps > 0
  P_block   (trace x block x cycle) energy per BLOCK, float32. Blocks = the
            top-level instance driving the net (u_rqs, u_psum_accum, ...);
            inside the array, one block per PE and per shadow PE
            (u_array/g_row[r].g_col[c].pe_inst, u_array/g_shadow[r]...)
  block_names  names of those blocks (same order)
  power_model  text: "gate-level, SDF delays (glitches included)"
  labels, clk_period_ns, capture_cycles, dut, mode, tvla_target, seed,
  n_reg_bits, n_comb_bits (here: number of nets), secret_*/context_* (-1)

Usage
  gls_power.py --vcd traces/x.vcd --meta traces/x.meta.csv --caps build/x/caps.txt \
               --clk-ns 10 --capture 167 --out traces/x.npz \
               [--scope REGEX ...] [--vdd 1.1] [--bin-ps 100]
  --vcd can be a named pipe (FIFO): the simulator writes into it and this
        script reads at the same time, so no VCD is ever stored on disk.
        Capture windows are found from the testbench flag sca_win in the VCD;
        the .meta.csv is read only at the end (labels + cross-check).
  --scope: keep only nets whose DRIVING INSTANCE path matches one of the
           regexes (re.match, path like u_array/g_row[0].g_col[0].pe_inst/_12_).
           No --scope = every net driven by a standard cell.
```

## `gls_sdf/scripts/liberty_power.py`

```text
liberty_power.py -- internal (short-circuit + internal-node) energy of standard
cells, from the internal_power tables of a Liberty (.lib) file.

Used by gls_power.py. Three kinds of entries are read:

  output-pin tables  energy inside the cell when its OUTPUT rises / falls,
                     one 2-D table per input pin that can cause it
                     (input transition time x output load capacitance)
  input-pin tables   "hidden" energy when an INPUT rises / falls, also when
                     the output does not change (1-D: input transition time)
  clock-pin tables   flip-flop energy at every clock edge; it depends on the
                     flip-flop's state (D, Q) through the table's "when"

Units follow the library: transition in its time unit (ns), capacitance in
its capacitance unit (fF), energy = capacitance unit x voltage unit^2 (fJ).
```

## `gls_sdf/scripts/merge_npz.py`

```text
merge_npz.py -- join the per-job trace files of one run into one .npz.

Every job of a run used the same fixed weights/activations and its own
random traces (see +JOB in the testbench), so the traces simply stack.
Also warns if two jobs produced bit-identical FIXED-group traces (that would
mean they replayed the same on-chip masks; see the README).

Usage: merge_npz.py out.npz job0.npz job1.npz ...
```

## `gls_sdf/scripts/sdf_for_icarus.py`

```text
sdf_for_icarus.py -- make an OpenSTA SDF usable by Icarus Verilog 12.

Icarus 12 silently skips two things that OpenSTA writes:
  1. COND (conditional) IOPATH entries   -> those cells keep the dummy
                                            0.1 ns delay from stdcells.v
  2. INTERCONNECT (wire) delays           -> wire delays are lost
This script rewrites the SDF so nothing is lost:
  1. Every COND IOPATH becomes a plain IOPATH. If one input->output arc
     has several conditions, the largest delay is kept.
  2. Every wire delay (driver pin -> load pin) is added to the IOPATH
     delays of the LOAD cell that start at that load pin.
     (A wire into a flip-flop clock pin is added to its CK->Q delay.
      A wire into a flip-flop D pin has no IOPATH to go into; it only
      affects setup/hold checks, so it is dropped.)
  3. Icarus cannot resolve an SDF instance whose NAME contains a '.'
     (it reads the dot as a hierarchy step: "Cannot find g_row[0] in scope").
     OpenROAD writes flat netlists with names like
     u_array/g_row[0].g_col[0].pe_inst/_12_ , so with --netlist every
     standard-cell instance is renamed to a plain identifier
     (u_array_g_row_0__g_col_0__pe_inst__12_) in BOTH the SDF and a copy of
     the netlist used for simulation. Only cell INSTANCE names change: net
     names (what the VCD records) stay exactly as they are.
Run OpenSTA with:  write_sdf -include_typ ...   (Icarus needs the typ value)

Usage: python3 sdf_for_icarus.py in.sdf out.sdf [--netlist in.v out_sim.v]
```

## `protected/scripts/array_bivariate.py`

```text
array_bivariate.py -- bivariate 2nd-order analysis of the masked array: R (mask) x (w - R) (share).

SETTING
    Weights are the secret, activations fixed. Array row r stores, for PE (r,c),
        s[r,c] = sext8(w[r,c]) - R[r]   (mod 2^SW),   mask R[r] one per row per tile
    (verified on the RTL: PE(r,c).wt_reg == sext(w[r*5+c]) - R[r] in 300/300 cases).
    The mask R[r] also drives the shadow PE of row r directly.

    IMPORTANT: s is NOT independent of R. The weight has 8 bits, the mask 19, so
    s = w - R ~ -R (within +-128). Even with random weights corr(HW(s), HW(R)) = -0.52.
    Consequences:
      * any window where the share leaks also looks like "the mask leaks";
        windows must be ATTRIBUTED (R, s, or both), not just detected (sub-command scan);
      * Cov(HW(R), HW(w - R)) depends on the weight (about -1.7 .. -4.7 over w), which
        is exactly what a bivariate (2nd-order) test sees.
    (An earlier note in mask_leak_analysis.py said "w - R is independent of R with
    random weights". That is wrong for this design; the first-order mask scan there is
    still valid as a detector, but its attribution statement is not.)

SUB-COMMANDS
    scan     Which cycles depend on R and which on s?  Joint OLS of every cycle on the
             Hamming weights of all 5 masks and all 25 shares (random-weights traces
             only). Reports per-regressor t, classifies each cycle R-only / s-only /
             both, and replicates on a held-out half (--split) so the windows are not
             selected and confirmed on the same data.
    bivar    Bivariate fixed-vs-random weights test: per-group centered product
             Z = (x_i - mean_g)(x_j - mean_g), Welch t on Z between the groups (the same
             statistic as run_tvla_second_order_per_proxy.py).  Family-wise p-value by
             label permutation (max |t| over all tested pairs).  --full tests every cycle
             pair, which needs no window choice at all.  Also reports univariate 1st/2nd-order
             |t| at the cycles involved (a dirty cycle confounds the bivariate result) and,
             with --predict, the covariance contrast PREDICTED from the single-share
             leakage models next to the measured one.
    selftest Synthetic data with a known injected bivariate leak and a null.

INPUT
    --npz FILE        traces (keys: P_tot / P_reg / P_comb / Pch from vcd_to_npz.py, or your own)
    --masklog FILE    masklog.csv from tb_log_masks.sv (weights w0..w24, rflat_hex, eff)
    --prop NAME       P_tot | P_reg | P_comb | main (sum of the 25 main PEs) | shadow (sum of
                      the 5 shadow PEs) | pe:R,C | sh:R   (main/shadow/pe/sh need Pch)
    --rows 5 --cols 5 --sw 19
```

## `protected/scripts/calibrate_sensitivity.py`

```text
calibrate_sensitivity.py -- how small a leak would our TVLA have caught?

A synthetic leak of KNOWN size is planted into the existing traces at one
clean cycle, and the exact same detection rule as the main analysis is
run on it many times (bootstrap resamples). The fraction of runs that
detect it is the detection probability. Plotting it against the leak
size gives the sensitivity curve; the size where it reaches 95% is the
minimum reliably detectable leak (Delta95).

The leak size is ALWAYS the injected group-mean difference Delta (in
toggles), never a raw scale factor: with a fixed secret whose Hamming
weight equals the random-group mean, a scale factor gives no mean
difference at all and a flat, misleading curve (shown in the pitfall
plot).

Leak models (planted at one cycle, added to the raw toggle counts)
  A  shift  : fixed group + Delta                       (main result)
  B  hd     : Hamming-distance leak, leak = k * HD(old, new) = k * (bits that
              flip when a register goes from its old byte to its new byte).
              Fixed group: always OLD_FIX -> NEW_FIX, which flips 6 bits.
              Random group: a random old byte -> a random new byte per trace,
              which flips 4 bits on average.
              k = Delta / (6 - 4)  -> mean difference exactly Delta
  V  var    : fixed group + (+a or -a, random sign)     (second order)
              mean difference 0, variance difference a^2
  S  spread : a total leak Delta (in sigma) split evenly over m neighbouring
              cycles c .. c+m-1; each cycle gets Delta/m of its own sigma as a
              mean shift; detected if ANY of the m cycles passes the rule
              (exactly what the whole-trace TVLA does); m = 1, 2, 4, 8

Detection rule (identical to tvla.detect / run_tvla_second_order.py)
  first order : Welch t, fixed vs random; detected if BOTH halves of the
                (resampled) data give |t| > 4.5 with the same sign
  second order: each group centred on its own mean and squared, then the
                same first-order rule

Usage
  python3 calibrate_sensitivity.py --npz traces/X.npz --out out/sensitivity_outputs/X
          [--ref traces/unprotected.npz] [--cycles 33,75,135] [--proxies P_tot,P_reg]
          [--n 1000,2500,5000] [--trials 200] [--levels 25] [--seed 1] [--snr inf]
          [--spread 1,2,4,8]
  python3 calibrate_sensitivity.py --self-test
```

## `protected/scripts/check_capture_idle.py`

```text
Capture-window check: the power proxy must be back at idle at the end of
every captured trace.

Reads the .npz written by vcd_power.py and fails (exit 1) if, in ANY trace,
the last IDLE captured cycles (default 3) show any activity in the dumped
scope (P_tot = register Hamming distance + combinational toggles). A
non-zero value there means the window was cut while the design was still
working on the trace, i.e. leakage after the window would be missed.

Usage: check_capture_idle.py --npz traces/x.npz [--idle 3] [--tol 0]
```

## `protected/scripts/mask_leak_analysis.py`

```text
mask_leak_analysis.py -- do the power traces carry information about the array masks R?

WHAT IS TESTED
    Using the per-trace mask log written by tb_log_masks.sv (R per row, per trace)
    and the stored power-proxy matrix X[trace, cycle], three dependence measures
    are computed for every row r and every cycle:
      1. BIT-SPLIT WELCH t   traces split by one mask bit (0/1), |t| > thr.
                             95 splits (5 rows x 19 bits) x cycles: with thr 4.5
                             expect ~0.1 false alarms in total on pure noise.
      2. NICV                between-class variance / total variance, class =
                             Hamming-weight bin of R_row (6 bins). Family-wise
                             p-value from a label-permutation null (max over cycles).
      3. MUTUAL INFORMATION  I(trace value ; HW-bin of R_row) in bits, plug-in with
                             Miller-Madow bias correction, same permutation null.
                             This is the QIF-style number: how many bits per cycle
                             the proxy reveals about the Hamming weight of that mask.

POPULATION (--pop random, the default)
    Only traces with RANDOM weights are used (eff == 1 in the log), so the weight is not
    a constant that makes every share a fixed function of R.

    CORRECTION (earlier versions of this note were wrong): with random weights the share
    s = w - R is uniform on its own, but it is NOT independent of R. The weight has 8 bits
    and the mask 19, so s lies within +-128 of -R and corr(HW(s), HW(R)) is about -0.52.
    Any net that carries the share therefore also shows up as "depends on R". A flag
    here does NOT mean the net carries the mask itself. To tell mask nets from share
    nets use array_bivariate.py scan (joint regression on HW(R) and HW(s), or the
    location-resolved shadow-PE / main-PE channels).

WHAT A POSITIVE MEANS
    Shadow-PE nets carry R directly and are expected to depend on it. A dependence on R
    in a main-PE window usually means the share leaks there (see the correction above).
    This script says WHERE the proxy depends on R and how strongly. Whether R and w - R
    can be COMBINED to recover the weight is a separate question: array_bivariate.py bivar.

LIMITS
    * HW(R_row) and single bits are only two views of R. No dependence on them does
      not prove no dependence on R (e.g. on a product term act*R).
    * Low power with few traces: use sens_calib.py to see what effect size your
      trace count can detect before reading a "nothing found".
    * Dependence is measured on the stored proxy only (zero-delay toggle counts).

INPUT
    --npz FILE --prop P_comb|P_reg|P_tot   traces (keys are listed on load)
    --masklog masklog.csv                  from tb_log_masks.sv (same run order)
    --rows 5 --sw 19                       array rows and mask width of the build
    --meta FILE (optional)                 meta.csv with a begin/start time column:
                                           checked against the log's begin_ps
    --selftest                             synthetic data with injected leaks
```

## `protected/scripts/run_tvla_second_order.py`

```text
run_tvla_second_order.py -- univariate second-order TVLA on .npz traces.

For a first-order masked design with both shares processed in PARALLEL
(the weight-masked multiplier: two share datapaths switch in the same
clock cycle), both shares land in the same time sample. The leakage is
then in the VARIANCE of each sample, not its mean, so the standard
univariate second-order preprocessing is used (Schneider & Moradi,
CHES 2015):

    for each group g separately, at every sample t:
        y = (x - mean_g(t))^2
    then the ordinary Welch t-test on y, |t| > 4.5.

Centering uses each group's OWN mean. Using a pooled mean would let a
first-order mean difference leak into the second-order statistic.

Expected outcome for a correct 2-share design at Tier 0:
    first-order  TVLA : no detection
    second-order TVLA : detection  (a 2-share scheme is only first-order
                        secure; seeing this confirms the masking is
                        active and the analysis can see it)

Noise for TTD is added to the RAW traces before preprocessing, which is
what a real measurement does.

BIVARIATE second order (--bivariate)
    When the two shares switch in DIFFERENT cycles t1 and t2, no single
    sample depends on the secret, so the univariate test above is blind.
    The bivariate test combines the two samples (Schneider & Moradi,
    CHES 2015, centered product):

        for each group g separately, for every pair t1 < t2:
            y = (x(t1) - mean_g(t1)) * (x(t2) - mean_g(t2))
        then the ordinary Welch t-test on y, |t| > 4.5, half-split confirmed.

    All pairs are tested (or only those with lag <= --max-lag). With ~T^2/2
    pairs the per-pair 4.5 threshold is checked against an empirical
    label-permutation null (--biv-perm), and --biv-bonferroni raises the
    threshold for the number of pairs.

Usage
    python3 run_tvla_second_order.py --self-test
    python3 run_tvla_second_order.py --npz X_null.npz --null
    python3 run_tvla_second_order.py --npz X_wt.npz --compare --profile \
        --ttd --plot ../out/second_order_tvla_outputs/X --csv .../summary.csv
    python3 run_tvla_second_order.py --npz X_wt.npz --bivariate --no-univariate \
        --biv-plot ../out/second_order_tvla_outputs/X --csv .../summary.csv
```

## `protected/scripts/vcd_to_npz.py`

```text
vcd_to_npz.py -- build the per-trace, per-cycle power-proxy matrices from a TVLA VCD.

    P_reg[trace, cycle]   bit toggles on nets declared `reg`
    P_comb[trace, cycle]  bit toggles on all other nets (wires)
    P_tot                 their sum

Location-resolved channels are also written (array build only): Pch[trace, cycle, ch] with
ch = r*5+c for main PE (r,c) and 25+r for shadow PE r, so a window can be attributed to
mask-only nets (shadow PEs) or share nets (main PEs) instead of guessed.

Toggle = Hamming distance between a signal's previous and new value; changes from or
to x/z are not counted. A net that is declared under several scopes (port aliases share
one VCD id) is counted once, attributed to its `reg` declaration if it has one.
Cycle i of a trace = [begin + i*clk, begin + (i+1)*clk), where begin is the time of
the edge that opens the window (begin_ps column of the mask log written by
tb_log_masks.sv, or any CSV with a begin_ps column).

This is a STAND-ALONE re-implementation for checking. It will not reproduce the
P_reg / P_comb definitions of your own flow exactly; the cycle structure (which
cycle does what) is the same because it is set by the RTL timing.

    python vcd_to_npz.py run.vcd masklog.csv --ncycles 119 --clk-ns 10 --out run_traces.npz
```

## `unprotected/scripts/adla.py`

```text
adla.py -- Anderson-Darling Leakage Assessment.

Drop-in distributional alternative to Welch's t-test, operating on the
SAME fixed-vs-random dataset that tvla.py consumes. No re-simulation is
needed: ADLA is a different statistic on the same two populations.

WHY BOTHER, GIVEN TVLA ALREADY FIRES
------------------------------------
Welch's t compares MEANS. Two populations can have identical means and
still be trivially distinguishable if they differ in variance, skew, or
tail behaviour. That is precisely the regime a first-order masked design
lands in: masking equalises the first moment by construction, so TVLA
goes quiet while the distributions remain different.

Anderson-Darling compares the full empirical CDFs, weighted to be
sensitive in the tails:

    A^2 = n * integral [ (F_A(x) - F_B(x))^2 / (F(x)(1-F(x))) ] dF(x)

so it detects variance, bimodality and tail differences that a mean-based
test cannot see. On UNPROTECTED hardware both tests will scream, and ADLA
adds little; its value is (a) establishing the baseline correspondence now
so the masked comparison later is apples-to-apples, and (b) flagging
cycles where leakage is distributional rather than mean-shifted.

TIES ARE NOT A DETAIL HERE
--------------------------
Toggle counts are small integers. A capture window typically yields only
20-60 distinct values per cycle, so the pooled sample is dominated by
ties. The textbook Anderson-Darling formula assumes continuous data and
gives wrong values under ties. This module implements the Scholz &
Stephens (1987) midrank-corrected k-sample statistic, which handles ties
properly:

    A^2_akN = (N-1)/N * sum_i (1/n_i) * sum_j (l_j/N)
              * (N*M_ij - n_i*B_j)^2 / (B_j*(N-B_j) - N*l_j/4)

with midrank definitions B_j = (count below z_j) + l_j/2 and likewise
M_ij. Verified to <1e-13 against scipy.stats.anderson_ksamp(midrank=True)
across tied, untied, and unbalanced samples.

scipy is NOT used directly because it raises ValueError when the pooled
sample has a single distinct value -- which is exactly what a correct
noiseless RTL null dataset produces. That case is handled here as A^2 = 0.

THRESHOLDS
----------
There is no ADLA equivalent of the universal |t| > 4.5. The standardised
statistic's null distribution is not normal, and published critical value
tables stop around alpha = 0.001 -- far short of TVLA's 1e-5. Extrapolating
them is not defensible. This module therefore derives the threshold by
LABEL PERMUTATION on the actual data, which sidesteps both the tabulation
gap and the discreteness problem. Check the convention in your reference
[2] before quoting a fixed critical value in the paper.
```

## `unprotected/scripts/analyze_all_weights.py`

```text
analyze_all_weights.py -- cumulative leakage of ALL 25 weights of the
5x5 systolic array from the random-trace run of tb_qif_systolic.sv.

WHY A BRACKET, NOT ONE NUMBER
-----------------------------
With all 25 weights secret the secret space is 2^200. Every trace has a
different secret, so an enumerated channel matrix p(o|s) has one sample
per row and plug-in I(S;O) collapses to H(O) whatever the true leakage
is. That number is meaningless, so it is never computed here.

What CAN be measured soundly, because the 25 weights are iid by
construction (independent draws from the testbench PRNG):

  chain rule:    I(W1..W25 ; O) = sum_i I(Wi ; O | W1..W(i-1))
  independence:  I(Wi ; O | W<i) >= I(Wi ; O)        (Wi indep. of W<i)
  =>  LOWER BOUND   I(W ; O)  >=  sum_i I(Wi ; O)
      UPPER BOUND   I(W ; O)  <=  H(O)

for a single observation O (one cycle of one toggle-count proxy), with
the activations and the other weights marginalised out.

Every quantity is computed on a quantile-binned copy of O. Coarsening
O can only lose information (data-processing inequality), so all
numbers are statements about the binned observable and the true
leakage through the unbinned observable is at least as large. Binning
is what keeps the estimator usable: with 256 secret values and ~1700
distinct raw observations the plug-in MI is dominated by estimator
bias (see qif_estimate.py's header).

BIAS HANDLING
-------------
Per weight and per cycle, secret labels are permuted n_perm times and
the MI recomputed. The null MEAN is subtracted (bias-corrected excess),
and a weight only counts toward the lower bound if its plug-in MI
exceeds the null 99th percentile at that cycle. Everything else
contributes 0, which keeps the lower bound conservative.

LIMITS OF THE BRACKET (read before quoting a number)
----------------------------------------------------
* Sum-of-marginals can be far below the true joint leakage when many
  weights contribute redundantly to the same scalar (see --selftest
  scenario A, where it recovers well under a sixth of the truth).
* H(O) is a ceiling on any scalar observation, not an estimate of
  leakage; here O also depends on the marginalised activations.
* Both ends describe ONE scalar toggle-count sample per cycle, with
  unknown activations. An attacker who knows the activations, or who
  measures per-PE power, gets more.
```

## `unprotected/scripts/gen_psum_space.py`

```text
gen_psum_space.py -- exhaustive secret space for SECRET=psum on the
centre PE of the 5x5 array.

The partial sum entering the centre PE (row 2, col 2) in one tile is

    w[0][2]*a0 + w[1][2]*a1        (INT8 weights and activations)

so it lies in [-32512, 32768]. Not every integer in that range is a sum
of two INT8 products: only the reachable values are part of the secret
space -- enumerating unreachable ones would put probability mass on
states the hardware never occupies.

Writes one 32-bit two's-complement hex value per line, ascending, for
$readmemh in tb_qif_array_centre.sv.

    python3 gen_psum_space.py --rows-above 2 --out ../build/psum_space.hex
```

## `unprotected/scripts/qif_channel.py`

```text
qif_channel.py -- build p(o|s) from enumerated simulation traces.

Turns the (secret, context, observable) arrays produced by the capture
layer into channel matrices that qif_measures.py can consume.

THE EXACTNESS FLAG IS THE POINT OF THIS MODULE
----------------------------------------------
A channel is EXACT when every secret in the declared secret space was
simulated the full number of times the enumeration schedule promised. In
zero-delay RTL the map from inputs to toggle count is deterministic, so
an exhaustively enumerated channel is the TRUE channel, not an estimate
of it, and the resulting MI carries no estimator bias whatsoever.

A channel is SAMPLED when the context space had to be subsampled. Then
p(o|s) is an estimate and everything downstream inherits estimator bias,
which qif_estimate.py corrects and bounds.

That distinction is the difference between reporting a bound and
reporting a guess, so it is tracked per channel and propagated all the
way to the output CSV. Never merge exact and sampled numbers into one
column without the flag.

THREAT MODEL: MARGINAL ONLY
---------------------------
The observable depends on the full input state, O = f(S, K), where K is
public context. The attacker is assumed to know NEITHER the secret nor
the context, so K is marginalised out of p(o|s) rather than conditioned
on, and its variation acts as algorithmic noise. This is the
conservative, weakest-attacker assumption.

Marginalising still REQUIRES the context to be enumerated in the
capture: I(S;O) integrates K out, so complete coverage is what makes the
integration exact rather than sampled. Contexts are summed into the same
channel rows, never split across them.

build_conditional() is retained for diagnostics only -- nothing in the
reporting path calls it. Conditioning on K would describe a stronger
attacker and is deliberately out of scope.
```

## `unprotected/scripts/qif_estimate.py`

```text
qif_estimate.py -- estimation machinery for channels that cannot be
enumerated exhaustively.

Deliberately separate from qif_measures.py so the exact path can never
accidentally route through an estimator. Only sampled channels come here.

THE BIAS IS NOT SMALL
---------------------
Plug-in mutual information is biased UPWARD by roughly

    (m_so - m_s - m_o + 1) / (2 N ln 2)

With |S| = 256, around 40 distinct toggle counts and 2000 traces, that is
on the order of a full bit. Reported uncorrected, it is leakage that does
not exist. Miller-Madow is the minimum defensible correction.

Correction alone is not enough, because the correction is itself
approximate. The permutation null is what makes a number actionable:
shuffle the secret labels, recompute MI, repeat, and take an upper
percentile. Measured MI is only meaningful relative to that floor. This
is the same discipline that made the TVLA and ADLA null tests
trustworthy, and it answers the "no universal threshold" problem
directly -- the threshold is derived from the data.

NOISY CHANNELS ARE STILL SEMI-ANALYTIC
--------------------------------------
When Gaussian measurement noise is added, p(o|s) becomes a finite mixture
of Gaussians whose component means are the enumerated toggle counts and
whose weights are known exactly. MI then follows from 1-D quadrature over
o, with no estimator at all. gaussian_mixture_mi() does that, so the
MI-vs-SNR curve stays exact for the enumerable blocks.
```

## `unprotected/scripts/qif_measures.py`

```text
qif_measures.py -- information-theoretic leakage measures on a channel.

Pure functions over an explicit channel matrix. No estimation logic lives
here: everything in this module is exact given its inputs, which is what
makes it testable against closed-form answers (see qif_validate.py).
Estimator machinery is deliberately quarantined in qif_estimate.py so the
exact path can never accidentally route through it.

CHANNEL REPRESENTATION
----------------------
    C[s, o] = p(o | s)      rows sum to 1
    prior[s] = pi(s)        defaults to uniform
    J[s, o] = pi(s) C[s, o] joint

WHY MORE THAN ONE MEASURE
-------------------------
Shannon MI is an AVERAGE reduction in uncertainty. Smith (2009) showed
that averaging can be badly misleading for confidentiality: two channels
can carry identical MI while one hands the attacker the secret on the
first guess and the other does not. Bayes vulnerability and min-entropy
leakage measure exactly that one-guess probability, and g-leakage
generalises to partial or approximate guesses.

For an AI accelerator the g-leakage generalisation is not a refinement,
it is the point. Exact-match min-entropy asks "can the attacker recover
w exactly?" -- but an attacker who recovers every weight to within a
couple of LSB has a functionally equivalent clone of the model. The
tolerance gain function below measures that directly, and no
mean-based test (TVLA, ADLA) can express it at all.

MEASURES
--------
    I(S;O)      Shannon mutual information, bits
    V1(pi)      prior Bayes vulnerability, max_s pi(s)
    V1(pi > C)  posterior Bayes vulnerability, sum_o max_s J[s,o]
    L_mult      multiplicative Bayes leakage V1(pi>C)/V1(pi)
    L_min       min-entropy leakage, log2(L_mult)
    H_inf(S|O)  conditional min-entropy, -log2 V1(pi>C)   "bits remaining"
    L_g         g-leakage for a gain function g(w, s)

For a uniform prior, L_min also equals the channel's min-capacity (the
maximum of min-entropy leakage over all priors), so the uniform-prior
number is simultaneously the worst-case-over-priors bound. Worth stating
explicitly when reporting: it means the figure cannot be argued down by
claiming a more favourable weight distribution.
```

## `unprotected/scripts/qif_validate.py`

```text
qif_validate.py -- analytic gate for the QIF measures.

QIF is easy to implement plausibly and wrongly. Every function in
qif_measures.py is checked here against a channel whose answer is known
in closed form. Run this BEFORE any RTL touches the pipeline, and re-run
it after any edit to qif_measures.py.

    python3 qif_validate.py

The headline check is the Hamming-weight channel. For a uniform 8-bit
secret, HW(S) is Binomial(8, 1/2), and

    H(HW) = -sum_k C(8,k)/256 * log2( C(8,k)/256 ) = 2.544213... bits

Since HW is a deterministic function of S, I(S;HW) = H(HW) exactly. If
this returns anything but 2.5442, nothing downstream is trustworthy and
there is no point running a single simulation.
```

## `unprotected/scripts/run_adla.py`

```text
run_adla.py -- driver: .npz power traces -> Anderson-Darling leakage report.

Consumes exactly the same .npz files run_tvla.py does. No re-simulation.

    python3 run_adla.py --npz ../traces/pe_act.npz --compare --profile \
                        --plot ../out/pe_act --csv ../out/adla_summary.csv

Run the null dataset through it first, same discipline as TVLA:

    python3 run_adla.py --npz ../traces/pe_null.npz --null
```

## `unprotected/scripts/run_qif.py`

```text
run_qif.py -- driver: enumerated .npz -> quantitative leakage report.

    python3 qif_validate.py                       # ALWAYS first
    python3 run_qif.py --npz ../traces/qif_pe.npz --snr
    python3 run_qif.py --npz ../traces/qif_mult_wt.npz \
        --si --si-out ../out/specific_inf_outputs/qif_mult_wt \
        --si-snrs 100 10 1 0.1

CHANGES (SI extension, on top of the validated MI path -- MI outputs,
CSV columns and --plot are untouched):
  * fix: the SI profile plot used to pick its own peak cycle instead of
    the report cycle `cyc`, so the plot and the printed text could
    disagree. Both now use `cyc`.
  * --si now also writes one all-cycle heatmap (cycle x secret value,
    SI, P_tot) and records each secret's max-over-cycles SI (elementwise
    max, never summed across cycles) in the SI json/npz.
  * --si now also reports per-secret Bayes success succ(w) -- the
    probability a MAP attacker's guess equals w when S=w, ties split
    evenly -- next to SI in the report and in the SI json/npz.
  * new --si-snrs flag: per-secret SI under additive Gaussian noise,
    by quadrature over the same known Gaussian-mixture components used
    by qif_estimate.mi_vs_snr (no sampling), at the report cycle.
  * the SI report (text and json) now states the prior, the report
    cycle, EXACT/SAMPLED per proxy, that PE figures are conditional on
    psum_in = 0, and that zero-delay HD proxies have no glitches -- so
    SI values are a lower bound on gate-level leakage and an upper
    bound with respect to measurement noise.

Reports, per power proxy:
  * per-cycle MI  -- literally the "leaked bits per clock cycle" figure
  * L_min, H_inf(S|O)  -- one-guess vulnerability and bits remaining
  * three threat models when a context column is present
  * g-leakage vs tolerance eps -- the neural-network IP curve
  * MI vs SNR, computed semi-analytically rather than estimated
  * --si: per-secret Specific Information SI(w) and Bayes success
    succ(w), the per-cycle channels already built for the MI table,
    reused rather than rebuilt. Files (json/npz/png) are written under
    --si-out, kept separate from --plot so SI artifacts never land in
    the QIF output directory.
  * --si-snrs: per-secret SI under Gaussian measurement noise, exact by
    quadrature, at the report cycle.

Every number is tagged EXACT or SAMPLED. Exact means the input space was
enumerated exhaustively, the channel is the true channel, and the figure
is a bound. Never merge the two in one column without the tag.
```

## `unprotected/scripts/run_qif_centre.py`

```text
run_qif_centre.py -- QIF on the CENTRE PE of the 5x5 systolic array.

    python3 qif_validate.py                                # ALWAYS first
    python3 run_qif_centre.py --npz ../traces/qif_centre_wt_b32.npz \
        --bins 32 --secret-name Weight \
        --plot ../out/qif_outputs/qif_centre_wt_b32 \
        --csv  ../out/qif_outputs/qif_centre_summary.csv

WHY THE CENTRE PE
-----------------
The full array cannot be enumerated: 25 INT8 weights is 2^200 cases. The
centre PE (row 2, col 2) receives its activation from a west neighbour
and its partial sum from a north neighbour. Its weight, its incoming
activation, or its incoming partial sum is the secret (raw value, whole
secret space); everything else in the array is random plaintext.

PIPELINE
--------
  3. leakage extraction  L(t): per-cycle power proxy of the centre PE
  4. equal-frequency binning into B bins (B = 32 or 64)
  5. joint matrix        P(S, L_binned)
  6. MI                  I(S;L), entropy sum
  7. convergence curve   shuffle the traces, MI on 10%, 20%, ... 100%

PI's suggestion, run alongside the convergence curve:
  null test              shuffle the secret labels against the traces and
                         recompute MI. A correct estimator returns about
                         zero; whatever it returns is the bias floor the
                         real MI is reported against.

TRACE COUNT
-----------
Each bin should hold at least 100-200 traces of every secret class:
N >= n_classes x B x 100. The report prints whether the run meets it.
```

## `unprotected/scripts/run_tvla.py`

```text
run_tvla.py -- driver: .npz power traces -> TVLA report.

Runs the Welch test on all three power proxies (P_reg, P_comb, P_tot),
prints the per-cycle t profile, computes TTD as a function of SNR, and
optionally writes plots and a CSV of the results.

Typical sequence for one DUT:

    # 1. null test FIRST -- infrastructure validation
    vvp build/tb_pe.vvp +NTRACES=2000 +MODE=null +TAG=pe_null
    python3 py/vcd_power.py --vcd traces/pe_null.vcd \
                            --meta traces/pe_null.meta.csv \
                            --out traces/pe_null.npz
    python3 py/run_tvla.py --npz traces/pe_null.npz --null

    # 2. only if the null test passes:
    vvp build/tb_pe.vvp +NTRACES=2000 +MODE=tvla +TAG=pe_tvla
    python3 py/vcd_power.py --vcd traces/pe_tvla.vcd \
                            --meta traces/pe_tvla.meta.csv \
                            --out traces/pe_tvla.npz
    python3 py/run_tvla.py --npz traces/pe_tvla.npz --ttd --plot out/pe
```

## `unprotected/scripts/tvla.py`

```text
tvla.py -- Welch's t-test leakage assessment on power-proxy traces.

Implements the fixed-vs-random test from the proposal:

        t = (mu_F - mu_R) / sqrt( s_F^2/n_F + s_R^2/n_R )

evaluated independently at every time sample, with the |t| > 4.5
detection threshold. 4.5 corresponds to a two-tailed p < 1e-5 and is
the conventional Goodwill et al. threshold; note it is a per-sample
threshold, so with T samples the family-wise false-positive rate is
approximately T * 1e-5. Use --bonferroni to raise the threshold
accordingly, which matters once T gets into the hundreds.

Three things here are not optional decoration:

1. NOISE INJECTION. An RTL toggle count is a noiseless observable. Real
   measurements are not. Without added noise, TTD collapses to a handful
   of traces and the number is meaningless. TTD is reported as a
   FUNCTION OF SNR, never as a single figure.

2. THE NULL TEST. Fixed-vs-fixed must be run through this exact same
   code path and must stay below threshold. If it does not, the
   detection is an artefact of the capture infrastructure, not of the
   design. Never report a fixed-vs-random result whose matching null
   test was not run.

3. HALF-SPLIT CONFIRMATION. A sample is only accepted as leaking if
   both independent halves of the dataset exceed threshold there with
   the same sign. This suppresses the isolated per-sample excursions
   that a raw max|t| criterion happily reports as leakage.
```

## `unprotected/scripts/vcd_power.py`

```text
vcd_power.py -- streaming VCD -> per-cycle power-proxy traces.

Single parse pass over the VCD produces three proxies simultaneously:

    P_reg   Hamming Distance on sequential elements only.
            sum over registers of popcount(v_new XOR v_old), accumulated
            per clock cycle. This is the classical HD model and is the
            proxy that transfers most directly to a gate-level result,
            because flip-flop output transitions dominate switched
            capacitance in a datapath.

    P_comb  Toggle count on every internal combinational net in the
            dumped scope. Captures the multiplier array's internal
            switching, which HD-on-registers is blind to. In a Baugh-
            Wooley array this is where most of the activity lives.

    P_tot   P_reg + P_comb. Composite proxy.

All three are unweighted bit counts. No net capacitance weighting is
applied, because at RTL there is no capacitance to weight with -- a
fanout- or width-weighted proxy at this tier would be a fabricated
precision. Weighting belongs at Tier 1 (Joules, post-layout parasitics).

KNOWN AND LOAD-BEARING LIMITATION
---------------------------------
Zero-delay RTL simulation collapses every combinational transition in a
cycle onto a single timestamp. Glitches -- the dominant leakage source
in unprotected arithmetic, and the mechanism that breaks most first-order
masking schemes -- are therefore invisible to P_comb. A Tier 0 result
showing no leakage means the *infrastructure* works. It is not evidence
that a design is secure, and must never be reported as such. Security
claims require Tier 1: gate-level simulation with SDF back-annotation
and pulse filtering disabled.

Usage
-----
    python3 vcd_power.py --vcd traces/pe.vcd --meta traces/pe.meta.csv \
                         --out traces/pe.npz
```
