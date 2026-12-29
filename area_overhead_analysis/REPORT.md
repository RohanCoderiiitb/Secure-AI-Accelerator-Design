# Area overhead of masking, FreePDK45, post-route

This report compares the post-route standard-cell area of four accelerators, all with a 5×5 PE array:

| Id | Design | RTL | Timing run |
|---|---|---|---|
| `unmasked` | Unmasked accelerator (baseline) | `protected_designs/complete_accelerator/shared_mask/top.sv` | `acc_unmasked` |
| `shared` | Shared mask: masked array and masked requantizers | `shared_mask/top_protected.sv`, `NRQ=1` | `acc_both_masked_nrq1` |
| `indep_arr_psum` | Independent mask: masked array and masked partial-sum accumulator | `independent_mask/top_arr_psum.sv`, 5×5 | `indep_mask_arr_psum` |
| `indep_arr` | Independent mask: masked array only | `independent_mask/top_arr_only.sv`, 5×5 | `indep_mask_arr` |

The independent-mask RTL defaults to a 4×4 array. Here it is overridden to 5×5 (`ARRAY_ROWS=5 ARRAY_COLS=5` in `timing/scripts/designs.sh`) so all four designs have the same array size.

## Result

| Design | Total area (µm²) | × unmasked | Registers (µm²) | Flip-flops | Combinational (µm²) | Die (mm²) |
|---|---:|---:|---:|---:|---:|---:|
| Unmasked | 61,921 | 1.00× | 23,424 | 5,180 | 37,103 | 0.123 |
| Shared mask | 109,157 | **1.76×** | 48,150 | 10,648 | 58,177 | 0.213 |
| Independent mask | 212,843 | **3.44×** | 33,625 | 7,433 | 176,089 | 0.415 |
| Independent mask, array only | 211,641 | **3.42×** | 32,904 | 7,273 | 175,553 | 0.413 |

Total = all placed standard cells after detailed routing, including P&R buffers, clock tree, well taps and tie cells. Filler cells are excluded. Every design has a core utilisation of about 52 %, so die area scales with cell area.

- **Shared mask is the cheaper scheme: 1.76× the unmasked area.** It also protects more: both the array and the requantizer are masked.
- **Independent mask costs 3.4×,** although only the array (and optionally the partial-sum accumulator) is masked. Its overhead is mostly combinational logic: wide share multipliers in every PE, and one 64-bit PRNG per column.
- **Masking the partial-sum accumulator in the independent-mask design costs only +1,202 µm² (+0.6 %)** over masking the array alone.

![Post-route area](results/area_postroute.png)

## Where the overhead goes

![Area by block](results/block_area.png)

![Overhead by block](results/overhead_by_block.png)

Per block, in µm² (share of that design's area):

| Block | Unmasked | Shared mask | Independent mask | Independent mask, array only |
|---|---:|---:|---:|---:|
| PE array | 19,924 (32 %) | 33,554 (31 %) | 102,241 (48 %) | 102,256 (48 %) |
| Array masking support | 35 | 6,258 (6 %) | – | – |
| Mask RNGs | – | 8,993 (8 %) | 38,699 (18 %) | 38,750 (18 %) |
| Partial-sum accumulator | 698 (1 %) | 1,440 (1 %) | 2,401 (1 %) | 1,946 (1 %) |
| Requantizer | 29,220 (47 %) | 36,203 (33 %) | 57,422 (27 %) | 56,558 (27 %) |
| Activation + max-pool | 1,691 (3 %) | 1,716 (2 %) | 1,634 (1 %) | 1,625 (1 %) |
| Memories | 4,954 (8 %) | 11,587 (11 %) | 4,492 (2 %) | 4,478 (2 %) |
| Control, I/O, clock tree | 5,398 (9 %) | 9,405 (9 %) | 5,955 (3 %) | 6,029 (3 %) |

Sub-block detail (requantizer cores vs. share buffer vs. bias×m0 precompute, each RNG, etc.) and the register area of each block are in [results/area_tables.md](results/area_tables.md).

### Shared mask (+47.2k µm²)

| Block | Δ (µm²) | Share of overhead | What it is |
|---|---:|---:|---|
| PE array | +13.6k | 29 % | Second share register and accumulation per PE |
| Mask RNGs | +9.0k | 19 % | Requantizer RNGs (5.6k), weight-mask generator (1.3k), share-refresh RNG (1.4k), load-path weight RNG (0.7k) |
| Requantizer | +7.0k | 15 % | Masked cores keep their size (24.1k vs 24.6k) but twice the registers; the 8.1k share buffer is new |
| Memories | +6.6k | 14 % | The weight global buffer stores the mask share too (2.4k → 7.4k) |
| Array masking support | +6.2k | 13 % | Shadow column of shared-mask PEs (5.8k) and edge logic |
| Control, I/O, clock tree | +4.0k | 8 % | Clock tree twice as large (1.3k → 2.6k) for twice the flops |

The overhead is spread across the design. No single block dominates.

### Independent mask (+150.9k µm²)

| Block | Δ (µm²) | Share of overhead | What it is |
|---|---:|---:|---|
| PE array | +82.3k | 55 % | Each PE holds two 32-bit weight shares and two 32-bit psum shares, with two 8×32 share multipliers mod 2³². The unmasked PE has one 8×8 multiplier. Per PE: 797 → 4,090 µm² (5.1×) |
| Mask RNGs | +38.7k | 26 % | One xorshift64* generator per column (5), each with a 64-bit state and a pipelined 64×64 output multiply: about 7.7k µm² each |
| Requantizer | +28.2k | 19 % | **Not masking.** This requantizer is unmasked, but its datapath is 32 bits wide (ACCW = MW = 32) vs. 19/16 bits in the shared-mask source tree |
| Everything else | +1.7k | 1 % | |

- The independent-mask weight splitter has no registers, so the synthesis tool merges it into the PE inputs. Its area is counted in the PE array.
- The weight-mask generator is marked **SIMULATION-ONLY** in its RTL (`mask_rng.sv`). A taped-out design would replace it with whatever randomness source the chip provides. The 38.7k µm² here is the cost of five 64-bit xorshift* PRNGs, an upper bound for a PRNG of that quality, not a fixed cost of the scheme.
- About a fifth of the independent-mask overhead (the 28.2k requantizer Δ) comes from datapath width, not from masking. With the same requantizer as the unmasked design the factor would be about 3.0×.

### Overhead factor per block

![Overhead factor per block](results/block_overhead_factor.png)

The register-area factors show the two schemes' different styles. The shared mask doubles registers almost everywhere (2.06× in total), while the independent mask adds mostly combinational logic (1.44× registers, 4.75× combinational).

## Implementation cost beyond cell area

![Implementation cost](results/implementation_cost.png)

| Metric | Unmasked | Shared mask | Independent mask | Independent mask, array only |
|---|---:|---:|---:|---:|
| P&R-inserted buffers (µm²) | 569 | 1,583 | 3,848 | 3,921 |
| Clock-tree cells (µm²) | 1,262 | 2,567 | 2,519 | 2,576 |
| Post-route ÷ Yosys area | 1.03× | 1.04× | 1.04× | 1.04× |
| Slow-corner setup slack (ns) | +2.72 | +2.35 | **+0.027** | **+0.013** |
| Fast-corner hold slack (ns) | +0.049 | +0.049 | +0.048 | +0.054 |
| Routing DRC violations | 0 | 0 | 0 | 0 |

- **Timing:** all four designs meet 100 MHz at all three corners, setup and hold, with parasitics extracted from the detailed routes. The independent-mask designs have almost no margin at the slow corner (0.95 V, 125 °C). Their critical paths are the requantizer's 32×16 partial product (`ph_s2`) and the PE share accumulator (`psum1_out`). A higher clock, or any change on those paths, would need more pipelining. The other two designs have more than 2.3 ns of margin.
- **Timing repair** (buffers, resizing) is a small part of every design, at most 2 % of the area.
- **Design-rule warnings:** the slow corner reports max-capacitance and max-slew warnings in all designs (81–292 nets). They do not affect the timing result, and were left as they are.

## Method

1. **Implementation:** each design goes through the timing-closure flow in `timing/`:
   - Yosys synthesis with Kogge-Stone adders and ABC delay mapping.
   - OpenROAD floorplan at 52 % utilisation, well taps, placement, multi-corner timing repair, CTS, global and detailed routing.
   - OpenRCX extraction from the detailed routes.
   - OpenSTA at the fast (1.25 V, 0 °C), typical (1.1 V, 25 °C) and slow (0.95 V, 125 °C) corners, 10 ns clock.

   So the area here is that of the timing-closed, routed netlist. All four designs use the same flow, constraints and settings.
2. **Area:** the cell areas come from the FreePDK45 LEF, summed over `netlist_postroute.v`. Fillers are excluded.
3. **Attribution to blocks** (`scripts/block_area.py`):
   - Synthesis flattens the design but keeps each flip-flop's RTL hierarchy (`flatten -scopename`), so every flop is assigned to its RTL instance.
   - Each combinational cell goes to the block whose registers it drives, by a backward search from register inputs. Cells that feed outputs only go to the top level.
   - P&R buffers count with the logic they sit in, clock-tree cells go to "Control, I/O, clock tree", and well taps and tie cells are listed separately.
   - The attributed total matches the routed total exactly for every design.
4. **Grouping:** instances are grouped into the eight blocks by the rules in `scripts/collect_metrics.py`.

## Reproducing

```sh
# full run: synthesis, P&R, extraction, STA for all four designs (~1.5 h with 15 threads)
bash area_overhead_analysis/scripts/run_all.sh
# reuse the routed designs in timing/results/freepdk45/ and only redo tables and plots
SKIP_PNR=1 bash area_overhead_analysis/scripts/run_all.sh
```

Outputs are in `area_overhead_analysis/results/`:
- `area_results.csv` (one row per design).
- `block_area.csv` (one row per design and sub-block).
- `area_tables.md`.
- Five figures.
- Per-design copies of the metrics, STA reports and per-instance area (`scope_area.tsv`).

The `rtl/` and `constraints/` folders and the old block-level scripts (`run_design.sh`, `synth.tcl`, `pnr.tcl`, `designs.sh`) belong to the earlier GPDK045 analysis. This flow doesn't use them.
