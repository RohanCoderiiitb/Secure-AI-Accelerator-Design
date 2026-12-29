# Timing check, FreePDK45: unmasked, shared-mask and independent-mask accelerators (5×5)

**Technology:** FreePDK45 + NanGate Open Cell Library (`pdk/freepdk-45nm`), three corners:
fast `stdcells-bc` (1.25 V, 0 °C), typ `stdcells` (1.10 V, 25 °C), slow `stdcells-wc` (0.95 V, 125 °C).
**Constraint:** `timing/constraints.sdc`: 100 MHz (10 ns), 20 % input/output delay, 5 fF output load.
**Flow:** Yosys 0.69 → OpenROAD (P&R, two-scene setup/hold repair) → OpenRCX extraction from the detailed
routes → OpenSTA 3.1 on the routed netlist and the extracted SPEF.
**Run:** 2026-12-29, results in `timing/results/freepdk45/<design>/`.

| Design | Source | Top | Configuration |
|---|---|---|---|
| `acc_unmasked` | `complete_accelerator/shared_mask` (`top.sv`) | `flexnn_top` | 5×5 array, no masking |
| `acc_both_masked_nrq1` | `complete_accelerator/shared_mask` (`top_protected.sv`) | `flexnn_top_protected` | 5×5 array, masked array + masked requantizer, NRQ = 1 |
| `indep_mask_arr_psum` | `complete_accelerator/independent_mask` (`top_arr_psum.sv`) | `flexnn_top` | 5×5 array (RTL default 4×4, overridden), masked array + masked psum accumulator, unmasked 32-bit requantizer |
| `indep_mask_arr` | `complete_accelerator/independent_mask` (`top_arr_only.sv`) | `flexnn_top` | 5×5 array (overridden), masked array only, unmasked 32-bit requantizer |

## Result

**All four designs meet 100 MHz at all three corners, setup and hold, with parasitics extracted from the
detailed routes. Routing has 0 DRC violations in all four.** The unmasked and shared-mask designs have more
than 2.3 ns of setup margin at the slow corner. The independent-mask designs close there with almost none
(+0.027 ns and +0.013 ns).

### Post-route timing (standalone OpenSTA, OpenRCX SPEF)

| Design | Slow setup WNS | Slow hold WNS | Typ setup WNS | Typ hold WNS | Fast setup WNS | Fast hold WNS |
|---|---:|---:|---:|---:|---:|---:|
| `acc_unmasked` | +2.722 | +0.253 | +7.611 | +0.084 | +7.765 | +0.049 |
| `acc_both_masked_nrq1` | +2.347 | +0.234 | +7.518 | +0.083 | +7.714 | +0.049 |
| `indep_mask_arr_psum` | **+0.027** | +0.173 | +6.306 | +0.071 | +7.085 | +0.048 |
| `indep_mask_arr` | **+0.013** | +0.258 | +6.589 | +0.087 | +7.181 | +0.054 |

All values are in ns. TNS is 0 everywhere.

### Critical paths, slow corner

| Design | Setup: start → end | Hold: start → end |
|---|---|---|
| `acc_unmasked` | `g_post[2].u_requant.kr[2]` → `sum_s3[45]` (requantizer multiply) | `u_array.act[13][7]` → `pe_inst.u_mul.x_q[7]` |
| `acc_both_masked_nrq1` | `u_rqs.g_core[0].u_core.ct[7][1]` → `K0[35]` (masked requantizer core) | `u_rqs.g_core[0].rnd[185]` → `u_core.b0[19]` |
| `indep_mask_arr_psum` | `g_post[2].u_requant.biased_s1[1]` → `ph_s2[47]` (32×16 partial product) | `out_wr_addr_flat[9]` → `compute_done` |
| `indep_mask_arr` | `u_array.act[3][1]` → `g_row[0].g_col[3].pe_inst.psum1_out[30]` (8×32 share multiply + 32-bit psum add) | `g_post[0].u_requant.scaled[4]` → `u_act.x_in[4]` |

In the independent-mask designs both of these setup paths have almost no slack: the requantizer partial
product and the PE share accumulator. More margin would need another pipeline stage in the requantizer
multiply and a narrower share width or a registered product in the PE.

### Design rules

The slow corner reports max-capacitance and max-slew warnings in every design (unmasked 91 / 81,
shared 103 / 89, independent 292 / 255 and 271 / 225), and the other corners report a few. Timing is met
with these nets as they are. They were left alone.

## Estimated vs. extracted parasitics

Before this run, wire RC came from `estimate_parasitics -global_routing` (per-layer RPERSQ / CPERSQDIST from
`rtk-tech.lef` over the global-route guides). Extraction from the detailed routes shows the estimates were
optimistic by about 0.1–0.5 ns at the slow corner:

| Design (before Kogge-Stone) | Estimated | Extracted (RCX) |
|---|---:|---:|
| `acc_unmasked` | +2.02 | +1.88 |
| `acc_both_masked_nrq1` | +2.14 | +1.61 |
| independent mask, registered `mask_rng` (4×4) | +0.12 / +0.06 | −0.48 / −0.42 |

So timing now uses the extracted SPEF only.

## Changes made to reach timing closure

**RTL (independent mask only):**

| File | Change | Check |
|---|---|---|
| `requantization_block.sv` | 3 → 5 pipeline stages: bias add; two 32×16 partial products; combine + rounding term; arithmetic shift; clamp. Same ports and arithmetic, latency +2 cycles | Random testbench against the original, 200k cycles, all shift values, 71k saturating results: 0 mismatches at the 2-cycle offset (4,519 at the wrong offset). `make func_all` passes |
| `mask_rng.sv` | The 64-bit output multiply is split over two pipeline stages, with the state run two steps ahead so the output sequence is unchanged: s·C mod 2⁶⁴ = s·C_lo + ((s_lo·C_hi) mod 2³²) ≪ 32. Output is registered | Against the original: 100k cycles, 67,918 advances, resets mid-run, W = 32/64/8: 0 mismatches. `make func_all` passes |

**Flow:**

| File | Change |
|---|---|
| `scripts/rcx.tcl` (new), `pdk_extras/freepdk45_rcx_patterns.rules` | OpenRCX extraction after detailed routing. The rules file is the ORFS nangate45 one (same metal stack: all 10 layers match `rtk-tech.lef` in width and resistance per µm), Apache-2.0, licence copied next to it |
| `scripts/sta_postroute.tcl` | Uses `postroute_rcx.spef` when present, otherwise falls back to the estimated SPEFs |
| `scripts/synth.tcl` | Kogge-Stone adders (`SYN_ADDER=kogge-stone`, the FreePDK45 default): on a 32×16 multiply, +1.6 ns at the slow corner for about 2 % more area. `flatten -scopename` plus a dump of flop scopes, for per-block area |
| `scripts/pnr.tcl` | Setup repair margin 0.2 → 0.6 ns, to cover the optimism of the estimated wires P&R repairs against |
| `scripts/run_design.sh` | Runs `rcx.tcl` when `RCX_RULES` is set. `STA_ONLY=1` reruns extraction and STA on an existing routed design |
| `scripts/designs.sh` | Adds `acc_unmasked`. The independent-mask builds are set to 5×5 |

All four designs were rerun with the same final settings, so the timing and the area in
`area_overhead_analysis/` are directly comparable.

## Area

See `area_overhead_analysis/REPORT.md`. Post-route standard-cell area: unmasked 61,921 µm²,
shared mask 109,157 µm² (1.76×), independent mask 212,843 µm² (3.44×), array only 211,641 µm² (3.42×).

## Flow

| Step | What it does |
|---|---|
| Yosys (`scripts/synth.tcl`) | Flattened synthesis (the `keep_hierarchy` share domains stay separate), Kogge-Stone adders, ABC maps for delay against the slow library (target 8 ns) |
| OpenROAD (`scripts/pnr.tcl`) | Floorplan at 50 % utilisation, well taps (`WELLTAP_X1`, 120 µm), PDN (metal1 rails, metal4 straps), placement, fast-corner design-rule repair, CTS; then fast + slow scenes: setup and hold repaired together (setup margin 0.6 ns, hold margin 0.05 ns) after CTS and after global routing; detailed routing |
| OpenRCX (`scripts/rcx.tcl`) | Extraction from the detailed routes, one SPEF for all corners |
| OpenSTA (`scripts/sta_postroute.tcl`) | Routed netlist + SPEF, once per corner (fast, slow, typ) |

PDK settings are in `scripts/pdk_freepdk45.sh`.

Reproduce:

```
timing/scripts/run_design.sh acc_unmasked            # PDK=freepdk45 is the default
timing/scripts/run_design.sh acc_both_masked_nrq1
timing/scripts/run_design.sh indep_mask_arr_psum
timing/scripts/run_design.sh indep_mask_arr
STA_ONLY=1 timing/scripts/run_design.sh <design>     # only extraction + STA on an existing run
```

Run time with THREADS=15: about 3 min for the unmasked design, 5 min for the shared-mask design, and
about 40 min for each independent-mask design (roughly 25 min of it in Yosys, which is single-threaded). `PDK=gpdk045` selects the original GPDK045 setup, but its kit
(`45_nm_PDK/`) is no longer in the repository.
