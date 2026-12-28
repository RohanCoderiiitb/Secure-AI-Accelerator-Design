# Side-channel assessment: protected designs

Run every target from this folder. Results go to `out/`; traces and builds are not tracked.

Result files of the complete accelerator are named `<build>_<acts>_<test>`:

| Part | Values |
|---|---|
| build | `unprotected`, `arr` (masked array), `rq` (masked requantizer), `both` |
| acts | `random` or `fixed` activations; `_arm<n>_salt<m>` marks an RNG experiment |
| test | `tvla1`, `tvla2`, `biv_heatmap`, `biv_maxt`, `adla`, `sens_<tot\|reg\|comb>_<shift\|models\|pitfall\|spread\|var>` |

## Targets that cannot run at the moment

| Target | Reason |
|---|---|
| `requant_tvla` | its testbench was deleted (commit `bebcb39`); the old version does not fit the current `requantize_masked.sv` ports |
| `shuffle_tvla` | `tb/tb_tvla_requantize_shuffled.sv` was never committed |
| `shuffle_cpa`, `shuffle_cpa_only` | `scripts/run_cpa_shuffle.py` was never committed |

## Overview, DUTs and knobs

```text
Side-channel leakage assessment -- PROTECTED designs

Run every target from this directory (security_analyses/protected).

Layout this Makefile expects:
  ../../protected_designs/source/masked_wt_multiplier.sv      weight masked (also holds share_multiplier)
  ../../protected_designs/source/masked_act_multiplier.sv     activation masked
  ../../protected_designs/source/masked_act_wt_multiplier.sv  activation + weight masked
  ../../protected_designs/source/{processing_element,systolic_array}_masked_act.sv, act_masker.sv
                                                        activation-masked PE / array
  ../../protected_designs/source/systolic_array_wmask_shared.sv
                                                        weight-masked array, one share per PE +
                                                        shared random-weight column
  ../unprotected/sca_capture.vh                         shared capture header
  ../unprotected/scripts/{vcd_power,run_tvla,tvla}.py   shared analysis
  ./scripts/run_tvla_second_order.py                    second-order TVLA
  ./tb/tb_tvla_masked_wt_mult.sv                           testbench (weight masked)
  ./tb/tvla_tb_masked_act_multiplier.sv                    testbench (activation masked)
  ./tb/tb_tvla_masked_act_wt_mult.sv                        testbench (act + weight masked)
  ./tb/tb_tvla_masked_act_pe.sv                            testbench (activation-masked PE)
  ./tb/tb_tvla_masked_act_array.sv                         testbench (activation-masked array)
  ./tb/tb_tvla_actlink_masked_array.sv                     testbench (plain-multiplier array, masked activation links)
  ./tb/tb_tvla_wmask_shared_array.sv                       testbench (weight-masked shared-column array)
  ../../protected_designs/sim/tb_func_wmask_shared.sv     functional check vs baseline array (make func)
  ./build ./traces ./out                                generated

Outputs
  out/tvla_outputs/<mult>_multiplier/tvla_<target>/              first-order plots (+ summary.csv)
  out/second_order_tvla_outputs/<mult>_multiplier/tvla_<target>/ second-order plots (+ tvla2_summary.csv)
  out/adla_outputs/<mult>_multiplier/tvla_<target>/              ADLA plots (+ adla_summary.csv)
  <mult> = wt_masked | act_masked | act_wt_masked
  For the PE / array the directory is act_masked_pe/ or act_masked_array<R>x<C>/
  (no "_multiplier" suffix), with the same tvla_act/ sub-folder.

Pick the design with DUT=
  DUT=masked_mult      weight-masked multiplier      (TARGET is wt)
  DUT=masked_act_mult  activation-masked only        (TARGET is act)
  DUT=masked_mult_aw   activation + weight masked    (TARGET=act default, or wt)
  DUT=masked_act_pe    activation-masked PE          (TARGET is act; exhaustive)
  DUT=masked_act_array activation-masked ROWSxCOLS array (TARGET=act default, or row0)
                       ROWS=5 COLS=5; N is the number of traces and is YOURS to pick
  DUT=actlink_masked_array  array of baseline (unmasked) PEs, masking only on the
                       activation links inside the array (TARGET=act default, or row0)
  DUT=wmask_shared_array  weight-masked array: one SW-bit share per PE, a shared
                       random-weight shadow column, recombination at the column
                       outputs (TARGET=wt default, or row0). N default 2000.
                       make func DUT=wmask_shared_array  -> cycle-exact check vs baseline
  e.g.  make all DUT=masked_mult_aw TARGET=act

Recommended order:
  make check
  make tvla2_selftest          second-order script on synthetic data
  make null                    first-order null test   (must PASS)
  make tvla                    first-order fixed vs random
  make tvla2_null              second-order null test  (must PASS)
  make tvla2                   second-order fixed vs random
  make biv_all                 BIVARIATE second order: shared-mask array + complete
                               accelerator, random and fixed activations (section below)
  make maskoff                 sanity: masking OFF, first order MUST detect
  make adla_null / make adla   ADLA (reuses the TVLA datasets, needs null / tvla first)

  make main                    tvla + tvla2 + adla only (no null tests, no maskoff)
  make all                     everything above in that order

COMPLETE ACCELERATOR (weights as the secret) -- protected_designs/complete_accelerator/shared_mask
  make acc_all    func_acc, then acc_random, then acc_fixed, in one command
                  (stops at the first failure); knobs ACC_TRACES, ACC_NRQ as below
  make func_acc   every functional bench (also: make latency)
  make acc_random four builds (unprotected, arr, rq, both), ACTS=random,
                  ACC_TRACES=10000 each: 1st-order TVLA, 2nd-order TVLA, ADLA
  make acc_fixed  same, ACTS=fixed (attacker knows and fixes the inputs), DUMP_TAIL=1
                  plots: ./out/{tvla_outputs,second_order_tvla_outputs,adla_outputs}/
                         complete_accelerator_<build>_<acts>/
  make acc_build ABUILD=<build> ACTS=<acts>   one build (details at the section below)
  make requant_tvla  stand-alone masked requantizer: 1st-order TVLA,
                  2nd-order TVLA and ADLA on acc_in (one dataset):
                    ./out/tvla_outputs/requantize_masked/tvla_act/...t-statistic.png
                  knobs: RQ_N=2000 traces, RQ_MASK_OFF=1 (sanity control)
  make requant_2nd_adla  2nd-order TVLA + ADLA only, reusing the existing
                  traces/requantize_masked_act.npz (no new simulation)
  make shuffle_func  shuffled (unmasked) requantizer, functional check vs
                  requantize + latency + shuffle statistics
                  (protected_designs/source/requantize_shuffled.sv,
                   protected_designs/sim/tb_func_requantize_shuffled.sv)
  make shuffle_tvla  shuffled requantizer: 1st-order TVLA, 2nd-order TVLA
                  and ADLA on acc_in (one dataset, SH_N=10000 traces):
                    ./out/{tvla_outputs,second_order_tvla_outputs,adla_outputs}/
                      requantize_shuffled/tvla_act/
                  knobs: SH_N=10000, SH_OFF=1 (same hardware, shuffling off:
                  the comparison run), SH_INORDER=0 (default: results
                  leave unordered with a slot index; folder
                  requantize_shuffled_ooo) or SH_INORDER=1 (results put
                  back in arrival order; folder requantize_shuffled)
  make shuffle_2nd_adla  2nd-order TVLA + ADLA only, reusing the existing
                  shuffled-requantizer dataset (same SH_OFF / SH_INORDER)
  make shuffle_cpa   does shuffling lower the CORRELATION per cycle?
                  simulates SH_N traces with the value / issue-order log,
                  then correlates the power at every cycle with each value
                  in ARRIVAL order (attacker's view) and in the true ISSUE
                  order, for four leakage models (bit count of acc+bias /
                  of the product, and bit CHANGES from the previous value
                  for both: hd_acc, hd_prod). Plots + per-cycle tables in
                    ./out/cpa_outputs/<requantize_shuffled[_ooo]>/tvla_act/
  make shuffle_cpa_only  same analysis, no new simulation (reuses the npz and
                  _values.csv of the last run); SH_MODELS="hd_acc hd_prod"
  Knobs: ACC_TRACES=10000 traces per build, ACC_NRQ=1, ACC_DOM_REG=1 (0 = low-latency
         requantizer), ACC_KEEP_VCD=0 (requant/shuffle targets), FUNC_NTEST=100, LAT_NBURST=300

Knobs
  N=           traces. Default is per DUT: 131072 for the multipliers and
               masked_act_pe, 2000 for masked_act_array (sampled, not
               exhaustive). Always overridable, e.g. make all DUT=masked_act_array N=10000
               131072 (multiplier/PE). 131072 = exhaustive: random group covers all
               256 x 256 (weight, activation) pairs once; fixed group
               covers every activation 256 times. Smaller N = random
               subset (e.g. N=20000 for a quick run).
  SEED=1
  FIXED_W=-77  fixed-group weight     (signed decimal, TARGET=wt)
  FIXED_A=93   fixed-group activation (signed decimal, TARGET=act)
  REPEATS=20   subsets per point in a TTD sweep
  ROWS=5 COLS=5  array geometry (DUT=masked_act_array)
  KEEP_VCD=1   set 0 to delete each .vcd once its .npz exists (the exhaustive PE
               VCD is ~6 GB per dataset)
  PERM=500     label permutations for the ADLA threshold
  TTD=1        set TTD=0 to skip the TTD sweep (it is the slow part
               of the analysis at N=131072)

Disk: the exhaustive VCD is several hundred MB.
```

## Complete accelerator

```text
Complete accelerator, weights as the secret: four builds, two attacker
models. All RTL and the functional / TVLA testbenches live in
protected_designs/complete_accelerator/shared_mask/ (5x5 array, WAVES = 4).

  make func_acc      every functional bench (prints PASS/FAIL, latency,
                     throughput): tb_accel_func (both / rq-only / arr-only,
                     rq and both for NRQ = 1 2 5), tb_requant_latency,
                     tb_func_wmask_shared (accelerator copies of the arrays)
  make acc_random    ACTS=random (new random activations every trace, both
                     groups), DUMP_TAIL=0, all four builds
  make acc_fixed     ACTS=fixed (one activation tile drawn once, used in every
                     trace of both groups: the attacker knows and fixes the
                     inputs), DUMP_TAIL=1, all four builds
  make acc_build ABUILD=unprotected|arr|rq|both ACTS=random|fixed   one build

Capture window: from the start pulse (weight load included) until the design is
back to idle, measured per build (94 / 100 / 137 / 143 cycles at NRQ = 1).
Each build: one simulation of ACC_TRACES traces -> power proxy (npz) ->
VCD deleted -> capture-window check (last 3 captured cycles idle, else the
make stops) -> 1st-order TVLA, 2nd-order TVLA, ADLA on the same dataset.
Only the t-statistic and adla__statistic plots are kept:
  out/tvla_outputs/complete_accelerator_<build>_<acts>/              <build>_<acts>_tvla1.png
  out/second_order_tvla_outputs/complete_accelerator_<build>_<acts>/ <build>_<acts>_tvla2.png
  out/adla_outputs/complete_accelerator_<build>_<acts>/              <build>_<acts>_adla.png
Knobs: ACC_TRACES=10000  ACC_NRQ=1 (shared masked requantizer cores in the
       rq / both builds)  ACC_DOM_REG=1  SEED=1  PERM=500
       ARM=0..3  SALT=0 (RNG experiment compile-time settings)
       DUMP_TAIL (default 1 for ACTS=fixed, 0 for ACTS=random)
       FUNC_NTEST=100 LAT_NBURST=300 NTILES=200
```

## Bivariate second-order TVLA

```text
BIVARIATE second-order TVLA (two shares leaking in DIFFERENT cycles)
  make arr_biv ACTS=random|fixed   shared-mask array (DUT=wmask_shared_array):
       new dataset of BIV_N traces with the shadow column dumped (+DUMP_SHADOW=1,
       both shares in the traces); 1st order + univariate + bivariate 2nd order
  make acc_biv ABUILD=both ACTS=random|fixed   complete accelerator: bivariate on
       the existing traces/complete_accelerator_<build>_<acts>.npz (no new simulation)
  make arr_biv_all / acc_biv_all   both activation cases;  make biv_all   all four
  make biv_full BIV_N=40000   array AND complete accelerator both simulated at BIV_N traces
  knobs: BIV_N=10000 traces (array), BIV_PERM=100 label shuffles for the null,
         BIV_MAXLAG= (empty = every pair of cycles)
  plots: out/second_order_tvla_outputs/<design>/..._biv_{heatmap,maxt}.png
```

## Shuffled requantizer

```text
Shuffled (unmasked) requantizer -- protected_designs/source/
  make shuffle_func        functional check + latency + shuffle statistics
  make shuffle_tvla        1st-order TVLA, 2nd-order TVLA, ADLA (SH_N traces)
  make shuffle_2nd_adla    2nd-order TVLA + ADLA on the existing dataset
Knobs: SH_N=10000  SH_OFF=0|1  SH_INORDER=0|1 (default 0)  SH_NTEST=300
```
