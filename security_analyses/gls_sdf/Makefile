# Glitch-aware power traces from gate-level SDF simulation; run from this directory.
# Start with: make pdk; make selftest; make glitch_all BUILD=both JOBS=8 (see README.md).

# Knobs, override on the command line; every knob is described in README.md.
BUILD     ?= both
ACTS      ?= random
MODE      ?= tvla
NTRACES   ?= 2000
JOBS      ?= 4
SEED      ?= 1
CLK_NS    ?= 10
PNR       ?= 1
SCOPE     ?= rtl
BIN_PS    ?= 500
VDD       ?= 1.1
KEEP_VCD  ?= 0
CHECK_N   ?= 2
GLITCH_NTRACES ?= 40000
CORE_UTIL ?= 50
WIRELOAD  ?= 5K_hvratio_1_1
PROGRESS_S ?= 120
ADLA_SWEEP ?= 0
SEED_TRACES ?= 4
SEED_PAR ?= $(JOBS)
BIV_PERM  ?= 100
BIV_MAXLAG ?=
SENS_PROXY     ?= P_tot,P_reg,P_comb
SENS_TRIALS    ?= 200
SENS_AD_TRIALS ?= 200
SENS_CYCLES    ?=

# accelerator parameters: identical to ../protected/Makefile
ACC_N     := 8
ACC_ROWS  := 5
ACC_COLS  := 5
ACC_WAVES := 4
ACC_ACCW  := 19
ACC_MW    := 16
ACC_SW    := 6
ACC_BW    := 32
ACC_POOL  := 1
ACC_DOM_REG ?= 1
ACC_NRQ   ?= 1

# tools
YOSYS    ?= yosys
OPENROAD ?= openroad
STA      ?= sta
IVERILOG ?= iverilog
VVP      ?= vvp
PY       ?= python3
# line-buffered simulator output, so the per-job .sim.log files update live
LINEBUF  := $(shell command -v stdbuf >/dev/null 2>&1 && echo stdbuf -oL)

# ---------------------------------------------------------------- paths
HERE     := $(patsubst %/,%,$(abspath $(dir $(lastword $(MAKEFILE_LIST)))))
ROOT     := $(abspath $(HERE)/../..)
ACC_DIR  := $(ROOT)/protected_designs/complete_accelerator/shared_mask
UNP      := $(ROOT)/security_analyses/unprotected
USCRIPTS := $(UNP)/scripts
PSCRIPTS := $(ROOT)/security_analyses/protected/scripts
# FreePDK45: the repo-root kit, shared with timing/
PDK_DIR  ?= $(ROOT)/pdk/freepdk-45nm
# OpenRCX rules for FreePDK45 (from ORFS nangate45, same metal stack), used to
# extract the wire parasitics from the detailed routes; empty = estimate instead
RCX_RULES ?= $(ROOT)/timing/pdk_extras/freepdk45_rcx_patterns.rules
PNR_THREADS ?= 8
LIB      := $(PDK_DIR)/stdcells.lib
CELL_V   := $(PDK_DIR)/stdcells.v
TECH_LEF := $(PDK_DIR)/rtk-tech.lef
CELL_LEF := $(PDK_DIR)/stdcells.lef
SCR      := $(HERE)/scripts
TB       := $(HERE)/tb/tb_tvla_accelerator_gls.sv
TSCALE   := $(HERE)/tb/timescale.v
BD       := $(HERE)/build/$(BUILD)
TR       := $(HERE)/glitch_traces
OUT      := $(HERE)/glitch_outputs
CLK_NS_R := $(strip $(CLK_NS)).0

ifneq ($(patsubst %/,%,$(abspath $(CURDIR))),$(HERE))
  $(error run make from $(HERE)  (or: make -C $(HERE) <target>))
endif

# ---------------------------------------------------------------- builds
A := $(ACC_DIR)
ACC_COMMON := $(A)/multiplier.sv $(A)/activation_unit.sv $(A)/maxpool_unit.sv \
              $(A)/address_generator.sv $(A)/load_controller.sv $(A)/sram_2p.sv \
              $(A)/scratchpad.sv $(A)/global_buffer.sv $(A)/bias_scale.sv
# unmasked accelerator: the original design in source/
SRC_unprotected := $(addprefix $(ROOT)/source/,multiplier.sv activation_unit.sv maxpool_unit.sv address_generator.sv \
                     load_controller.sv sram_2p.sv scratchpad.sv global_buffer.sv processing_element.sv \
                     systolic_array.sv partial_sum_accumulators.sv requantization_block.sv top.sv)
SRC_arr  := $(A)/systolic_array_wmask_shared.sv $(A)/partial_sum_accumulators.sv \
            $(A)/requantization_block.sv $(A)/masking_gadgets.sv $(A)/top_protected_arr_only.sv
SRC_rq   := $(A)/processing_element.sv $(A)/systolic_array.sv \
            $(A)/partial_sum_accumulators.sv $(A)/masking_gadgets.sv \
            $(A)/requantize_masked.sv $(A)/rq_share_server.sv $(A)/top_protected_rq_only.sv
SRC_both := $(A)/systolic_array_wmask_shared.sv $(A)/systolic_array_wmask_shares.sv \
            $(A)/psum_accum_masked.sv $(A)/masking_gadgets.sv $(A)/requantize_masked.sv \
            $(A)/rq_share_server.sv $(A)/top_protected.sv
# independent-mask design: array + accumulator masked, one mask per PE; its own files and widths
I := $(ROOT)/protected_designs/complete_accelerator/independent_mask
SRC_indep := $(addprefix $(I)/,multiplier_wt_masked.sv mask_rng.sv weight_splitter.sv weight_masker.sv \
               processing_element_masked.sv systolic_array_masked.sv activation_unit.sv maxpool_unit.sv \
               address_generator.sv load_controller.sv sram_2p.sv scratchpad.sv global_buffer.sv \
               requantization_block.sv psum_accum_masked.sv top_arr_psum.sv)
ifneq ($(filter indep unprotected,$(BUILD)),)
  ACC_ACCW := 32
  ACC_MW   := 32
endif
TOP_indep := flexnn_top
DEF_indep := -DINDEP
TOP_unprotected := flexnn_top
TOP_arr  := flexnn_top_arr_masked
TOP_rq   := flexnn_top_rq_masked
TOP_both := flexnn_top_protected
DEF_unprotected := -DUNMASKED
DEF_arr  := -DARR_ONLY
DEF_rq   := -DRQ_ONLY
DEF_both := -DPROT

TOP   := $(TOP_$(BUILD))
SRCS  := $(if $(filter indep unprotected,$(BUILD)),,$(ACC_COMMON)) $(SRC_$(BUILD))
DEF   := $(DEF_$(BUILD))
PARAMS_COMMON := N=$(ACC_N) ACCW=$(ACC_ACCW) ARRAY_ROWS=$(ACC_ROWS) ARRAY_COLS=$(ACC_COLS) \
                 WAVES=$(ACC_WAVES) MW=$(ACC_MW) SW=$(ACC_SW) BW=$(ACC_BW) POOL_LEN=$(ACC_POOL)
PARAMS_unprotected := N=$(ACC_N) ACCW=$(ACC_ACCW) ARRAY_ROWS=$(ACC_ROWS) ARRAY_COLS=$(ACC_COLS) \
                      WAVES=$(ACC_WAVES) MW=$(ACC_MW) SW=$(ACC_SW) POOL_LEN=$(ACC_POOL)
PARAMS_arr  := $(PARAMS_COMMON)
PARAMS_rq   := $(PARAMS_COMMON) DOM_REG=$(ACC_DOM_REG) NRQ=$(ACC_NRQ)
PARAMS_both := $(PARAMS_COMMON) DOM_REG=$(ACC_DOM_REG) NRQ=$(ACC_NRQ)
PARAMS_indep := N=$(ACC_N) ACCW=$(ACC_ACCW) SHARE_W=$(ACC_ACCW) ARRAY_ROWS=$(ACC_ROWS) ARRAY_COLS=$(ACC_COLS) \
                WAVES=$(ACC_WAVES) MW=$(ACC_MW) SW=$(ACC_SW) POOL_LEN=$(ACC_POOL)
TBP := tb_tvla_accelerator_gls
TB_PARAMS := -P$(TBP).N=$(ACC_N) -P$(TBP).ROWS=$(ACC_ROWS) -P$(TBP).COLS=$(ACC_COLS) \
             -P$(TBP).WAVES=$(ACC_WAVES) -P$(TBP).ACCW=$(ACC_ACCW) -P$(TBP).MW=$(ACC_MW) \
             -P$(TBP).SW=$(ACC_SW) -P$(TBP).BW=$(ACC_BW) -P$(TBP).POOL_LEN=$(ACC_POOL) \
             -P$(TBP).DOM_REG=$(ACC_DOM_REG) -P$(TBP).NRQ=$(ACC_NRQ) -P$(TBP).CLK_NS=$(CLK_NS_R)

# blocks kept as separate modules in synthesis: every net can be traced to its block
KEEP := global_buffer load_controller bias_scale scratchpad address_generator \
        systolic_array systolic_array_wmask_shared systolic_array_wmask_shares \
        psum_accum psum_accum_masked requantize rq_share_server \
        activation_unit maxpool_unit maxpool_unit_masked rng_bank
ifeq ($(BUILD),indep)
  KEEP += weight_masker mask_rng systolic_array_masked processing_element_masked share_multiplier
endif

# power scope (regex on the driving cell's instance path). "rtl" = the blocks the
# RTL bench dumps (tb_tvla_accelerator.sv), incl. its DUMP_TAIL when ACTS=fixed
GP := g_post\[[0-9]+\]\.
SCOPE_unprotected := u_array/ u_psum_accum/ u_fl_gb/ u_load_ctrl/ $(GP)u_requant/
SCOPE_arr  := u_array/g_row u_array/g_shadow u_psum_accum/ u_fl_gb/ u_fl_gbm/ u_load_ctrl/ $(GP)u_requant/
SCOPE_rq   := u_array/ u_psum_accum/ u_fl_gb/ u_load_ctrl/ u_rqs/
SCOPE_both := u_array/g_row u_array/g_shadow u_psum_accum/ u_fl_gb/ u_fl_gbm/ u_load_ctrl/ u_rqs/
# independent-mask design: only its masked blocks (weight memory, loader and requantizer are unmasked there)
SCOPE_indep := u_array/ u_psum_accum/
TAIL_indep  :=
TAIL_unprotected := $(GP)u_act/ $(GP)u_pool/ g_of_spad
TAIL_arr  := $(GP)u_act/ $(GP)u_pool/ g_of_spad
TAIL_rq   := g_of_spad
TAIL_both := g_of_spad
ifeq ($(strip $(SCOPE)),all)
  SCOPE_ARGS :=
else
  SCOPE_ARGS := --scope $(foreach s,$(SCOPE_$(BUILD)) $(if $(filter fixed,$(strip $(ACTS))),$(TAIL_$(BUILD))),'$(s)')
endif

# netlist / parasitics used for the SDF
ifeq ($(strip $(PNR)),1)
  NETLIST := $(BD)/netlist_pnr.v
  SPEF    := $(BD)/pnr.spef
else
  NETLIST := $(BD)/netlist_synth.v
  SPEF    := none
endif

# ACTS_IN_NAME=0: leave the activation case out of file names and plot titles
ACTS_IN_NAME ?= 1
RUN   := glitch_complete_accelerator_$(BUILD)$(if $(filter 1,$(strip $(ACTS_IN_NAME))),_$(strip $(ACTS)))$(if $(filter null,$(strip $(MODE))),_null)
PM_SDF := gate-level FreePDK45, SDF delays: glitches included; switching + cell internal energy
PM_ZD  := gate-level FreePDK45, zero delay: no glitches (check reference only); switching + cell internal energy
NPER  := $(shell echo $$(( ( $(NTRACES) / $(JOBS) + 1 ) / 2 * 2 )))
JOBIDS := $(shell seq 0 $$(( $(JOBS) - 1 )))
JOB_NPZ := $(foreach j,$(JOBIDS),$(TR)/$(RUN)_j$(j).npz)

.PHONY: check_seeds seeds_passed help pdk selftest all synth pnr sta sdf calib check traces analyses glitch_traces glitch_analyses glitch_all glitch_sensitivity glitch_sensitivity_tvla glitch_sensitivity_adla glitch_sensitivity_all clean_build clean_traces check_build check_passed
.SECONDARY:
.DELETE_ON_ERROR:

help:
	@sed -n '1,/^## What each step does/p' $(HERE)/README.md | sed '$$d'

check_build:
	@test -n "$(TOP)" || { echo "  [FAIL] BUILD=$(BUILD): use unprotected, arr, rq, both or indep"; exit 1; }
	@test -f $(LIB) || { echo "  [FAIL] $(LIB) missing: run 'make pdk' (or set PDK_DIR=...)"; exit 1; }

# ---------------------------------------------------------------- 0. PDK + self-test
pdk:
	@if [ -f $(LIB) ]; then echo "PDK already in $(PDK_DIR)"; else \
	  mkdir -p $(dir $(PDK_DIR)) && git clone --depth 1 https://github.com/mflowgen/freepdk-45nm.git $(PDK_DIR); fi

selftest:
	@test -f $(CELL_V) || { echo "  [FAIL] $(CELL_V) missing: run 'make pdk'"; exit 1; }
	bash $(HERE)/selftest/run.sh $(CELL_V)

all: synth $(if $(filter 1,$(strip $(PNR))),pnr) sta sdf calib check

# ---------------------------------------------------------------- 1. synthesis
synth: check_build $(BD)/netlist_synth.v
$(BD)/netlist_synth.v: $(SRCS) $(HERE)/synth/synth.tcl
	@mkdir -p $(BD)
	@echo "=== [$(BUILD)] yosys: RTL -> FreePDK45 gates"
	LIB=$(LIB) TOP=$(TOP) FILES="$(SRCS)" INCDIR=$(ACC_DIR) PARAMS="$(PARAMS_$(BUILD))" \
	KEEP="$(KEEP)" OUT=$@.tmp YOSYS_MAX_THREADS=1 \
	  $(YOSYS) -q -l $(BD)/yosys.log -c $(HERE)/synth/synth.tcl
	@if grep -q "removing const-x" $(BD)/yosys.log; then \
	  echo "  [FAIL] yosys removed memory lanes as constant-x (known Yosys issue): re-run"; exit 2; fi
	@sed -i -E 's/\b(input|output|inout|wire|reg) signed /\1 /' $@.tmp
	@mv $@.tmp $@
	@grep -A1 "Chip area for top module" $(BD)/yosys.log | head -1

# ---------------------------------------------------------------- 2. place + buffer + clock tree
pnr: check_build $(BD)/netlist_pnr.v
$(BD)/netlist_pnr.v: $(BD)/netlist_synth.v $(HERE)/pnr/pnr.tcl $(HERE)/pnr/gls.sdc
	@echo "=== [$(BUILD)] openroad: place, buffer, clock tree, timing repair, routing, RCX"
	TECH_LEF=$(TECH_LEF) CELL_LEF=$(CELL_LEF) LIB=$(LIB) NETLIST_IN=$< TOP=$(TOP) \
	SDC=$(HERE)/pnr/gls.sdc CLK_NS=$(CLK_NS_R) OUT_DIR=$(BD) CORE_UTIL=$(CORE_UTIL) \
	RCX_RULES=$(RCX_RULES) THREADS=$(PNR_THREADS) \
	  $(OPENROAD) -no_splash -exit -log $(BD)/openroad.log $(HERE)/pnr/pnr.tcl > /dev/null \
	  || { echo "  [FAIL] openroad -- last lines of $(BD)/openroad.log:"; tail -25 $(BD)/openroad.log; exit 1; }
	@grep -E "^\[pnr\]" $(BD)/openroad.log || true
	@grep -E "^(wns|tns)" $(BD)/pnr_timing.rpt || true

# ---------------------------------------------------------------- 3. delays + capacitances
sta: check_build $(BD)/delays.sdf
$(BD)/delays.sdf: $(NETLIST) $(HERE)/sta/sta.tcl $(SCR)/export_caps.tcl
	@echo "=== [$(BUILD)] opensta: timing check, SDF, net capacitances ($(if $(filter 1,$(strip $(PNR))),OpenROAD netlist + SPEF,RAW YOSYS NETLIST - not valid for results))"
	LIB=$(LIB) NETLIST=$(NETLIST) TOP=$(TOP) SPEF=$(SPEF) WIRELOAD=$(WIRELOAD) CLK_NS=$(CLK_NS_R) \
	SDF=$@ CAPS=$(BD)/caps.txt REPORT=$(BD)/sta_timing.rpt \
	  $(STA) -no_init -exit $(HERE)/sta/sta.tcl | tee $(BD)/sta.log | grep "^\[sta\]"

# 4. SDF for Icarus + dump list: delays_icarus.sdf, and netlist_sim.v
# with plain instance names (Icarus cannot annotate names containing '.')
sdf: check_build $(BD)/delays_icarus.sdf $(BD)/dump_scopes.vh $(BD)/mask_seeds.vh
$(BD)/delays_icarus.sdf: $(BD)/delays.sdf $(NETLIST) $(SCR)/sdf_for_icarus.py
	$(PY) $(SCR)/sdf_for_icarus.py $< $@ --netlist $(NETLIST) $(BD)/netlist_sim.v
$(BD)/netlist_sim.v: $(BD)/delays_icarus.sdf
$(BD)/dump_scopes.vh: $(NETLIST) $(SCR)/gen_dump.py
	$(PY) $(SCR)/gen_dump.py $(NETLIST) $(TOP) $(TBP).u_top $@
# state bits of every on-chip mask generator, so each parallel job can start them elsewhere
$(BD)/mask_seeds.vh: $(BD)/netlist_synth.v $(BD)/netlist_sim.v $(SCR)/gen_seed.py
	$(PY) $(SCR)/gen_seed.py $< $(BD)/netlist_sim.v $(TOP) $(TBP).u_top $@.tmp
	@mv $@.tmp $@

# ---------------------------------------------------------------- simulators
# RTL mode (calibration, reference outputs)
$(BD)/tb_rtl.vvp: $(SRCS) $(TB)
	@mkdir -p $(BD)
	$(IVERILOG) -g2012 -I $(UNP) -I $(ACC_DIR) $(DEF) $(TB_PARAMS) -o $@ $(SRCS) $(TB)
# hide the harmless Icarus note about "force" (its value is constant here), show everything else
SHOWLOG = grep -v "procedural continuous assignments are not yet fully supported" $@.log || true
# gate level with SDF delays
$(BD)/tb_gls.vvp: $(BD)/netlist_sim.v $(BD)/delays_icarus.sdf $(BD)/dump_scopes.vh $(BD)/mask_seeds.vh $(TB)
	@echo "=== [$(BUILD)] compiling the gate-level simulation (SDF)"
	$(IVERILOG) -g2012 -gspecify -I $(UNP) -I $(ACC_DIR) -I $(BD) $(DEF) -DGLS -DGLS_TOP=$(TOP) \
	  -DSDF_FILE=\"$(BD)/delays_icarus.sdf\" $(TB_PARAMS) -o $@ \
	  $(TSCALE) $(CELL_V) $(BD)/netlist_sim.v $(TB) 2> $@.log || { cat $@.log; exit 1; }
	@$(SHOWLOG)
# gate level, zero delay (no glitches) -- reference for 'make check'
$(BD)/tb_gls_zd.vvp: $(BD)/netlist_sim.v $(BD)/dump_scopes.vh $(BD)/mask_seeds.vh $(TB)
	$(IVERILOG) -g2012 -I $(UNP) -I $(ACC_DIR) -I $(BD) $(DEF) -DGLS -DNO_SDF -DGLS_TOP=$(TOP) \
	  $(TB_PARAMS) -o $@ $(TSCALE) $(CELL_V) $(BD)/netlist_sim.v $(TB) 2> $@.log || { cat $@.log; exit 1; }
	@$(SHOWLOG)

# ---------------------------------------------------------------- 5. capture window (RTL)
calib: check_build $(BD)/capture.txt
$(BD)/capture.txt: $(BD)/tb_rtl.vvp
	@echo "=== [$(BUILD)] window calibration (RTL, as the RTL TVLA bench)"
	@mkdir -p $(BD)/calib
	$(VVP) -n $< +NTRACES=0 +SEED=$(SEED) +MODE=tvla +TVLA_TARGET=wt +TAG=calib +OUTDIR=$(BD)/calib \
	  | tee $(BD)/calib.log | grep "CAPTURE="
	@grep -o "CAPTURE=[0-9]*" $(BD)/calib.log | head -1 | cut -d= -f2 > $@
	@test -s $@ || { echo "  [FAIL] no CAPTURE in $(BD)/calib.log"; exit 1; }
	@echo "  capture window: $$(cat $@) cycles"

# 6. check: CHECK_N traces in RTL, zero-delay GLS and SDF GLS. Outputs and P_func
# must agree; P_glitch must be 0 without delays and > 0 with them.
check: check_build $(BD)/tb_rtl.vvp $(BD)/tb_gls.vvp $(BD)/tb_gls_zd.vvp $(BD)/capture.txt $(BD)/delays.sdf
	@mkdir -p $(BD)/check
	@rm -f $(BD)/check.pass
	@echo "=== [$(BUILD)] check: $(CHECK_N) traces in RTL, zero-delay GLS and SDF GLS"
	$(VVP) -n $(BD)/tb_rtl.vvp +NTRACES=$(CHECK_N) +SEED=$(SEED) +MODE=tvla +TVLA_TARGET=wt \
	  +TAG=rtl +OUTDIR=$(BD)/check +READOUT=1 > $(BD)/check/rtl.log
	$(VVP) -n $(BD)/tb_gls_zd.vvp +NTRACES=$(CHECK_N) +SEED=$(SEED) +MODE=tvla +TVLA_TARGET=wt \
	  +TAG=zd +OUTDIR=$(BD)/check +READOUT=1 +CAPTURE=$$(cat $(BD)/capture.txt) > $(BD)/check/zd.log
	$(VVP) -n $(BD)/tb_gls.vvp +NTRACES=$(CHECK_N) +SEED=$(SEED) +MODE=tvla +TVLA_TARGET=wt \
	  +TAG=sdf +OUTDIR=$(BD)/check +READOUT=1 +CAPTURE=$$(cat $(BD)/capture.txt) > $(BD)/check/sdf.log
	$(PY) $(SCR)/gls_power.py --vcd $(BD)/check/zd.vcd --meta $(BD)/check/zd.meta.csv \
	  --caps $(BD)/caps.txt --out $(BD)/check/zd.npz --vdd $(VDD) --bin-ps 0 --lib $(LIB) \
	  --clk-ns $(CLK_NS_R) --capture $$(cat $(BD)/capture.txt) --power-model "$(PM_ZD)"
	$(PY) $(SCR)/gls_power.py --vcd $(BD)/check/sdf.vcd --meta $(BD)/check/sdf.meta.csv \
	  --caps $(BD)/caps.txt --out $(BD)/check/sdf.npz --vdd $(VDD) --bin-ps 0 --lib $(LIB) \
	  --clk-ns $(CLK_NS_R) --capture $$(cat $(BD)/capture.txt) --power-model "$(PM_SDF)"
	$(PY) $(SCR)/check_gls.py $(BD)/check
	@rm -f $(BD)/check/*.vcd
	@touch $(BD)/check.pass

# 6b. run ALL jobs for SEED_TRACES traces (no delays, so it is quick): every mask generator must start
# elsewhere in every job, never meet another sequence during the full run, and the outputs must equal RTL.
SD := $(BD)/seeds
SEED_IDS := $(foreach j,$(JOBIDS),$(SD)/gls_j$(j).masks.csv)
check_seeds: check_build $(BD)/tb_rtl.vvp $(BD)/tb_gls_zd.vvp $(BD)/capture.txt
	@mkdir -p $(SD) && rm -f $(SD)/*
	@echo "=== [$(BUILD)] check_seeds: $(JOBS) jobs, $(SEED_TRACES) traces each"
	$(MAKE) --no-print-directory -j$(SEED_PAR) seed_jobs
	$(PY) $(SCR)/check_masks.py --vh $(BD)/mask_seeds.vh --traces $(NPER) --outputs $(SD)/rtl $(SEED_IDS)
	@echo "$(JOBS) $(NPER) $(SEED)" > $(BD)/seeds.pass
.PHONY: seed_jobs
seed_jobs: $(addprefix seed_job_,$(JOBIDS))
seed_job_%:
	@$(VVP) -n $(BD)/tb_rtl.vvp +NTRACES=$(SEED_TRACES) +SEED=$(SEED) +JOB=$* +MODE=tvla +TVLA_TARGET=wt \
	  +TAG=rtl_j$* +OUTDIR=$(SD) +READOUT=1 > $(SD)/rtl_j$*.log
	@$(VVP) -n $(BD)/tb_gls_zd.vvp +NTRACES=$(SEED_TRACES) +SEED=$(SEED) +JOB=$* +MODE=tvla +TVLA_TARGET=wt \
	  +TAG=gls_j$* +OUTDIR=$(SD) +READOUT=1 +NODUMP +CAPTURE=$$(cat $(BD)/capture.txt) > $(SD)/gls_j$*.log

seeds_passed:
	@if grep -q HAS_RNG $(BD)/mask_seeds.vh; then \
	  test "$$(cat $(BD)/seeds.pass 2>/dev/null)" = "$(JOBS) $(NPER) $(SEED)" -a $(BD)/seeds.pass -nt $(BD)/tb_gls_zd.vvp \
	  || $(MAKE) --no-print-directory check_seeds; fi

check_passed:
	@test -f $(BD)/check.pass || { echo "  [FAIL] run 'make check BUILD=$(BUILD)' first (it must PASS before any trace run)"; exit 1; }
	@if [ $(BD)/caps.txt -nt $(BD)/check.pass ] || [ $(SCR)/gls_power.py -nt $(BD)/check.pass ]; then \
	  echo "  [FAIL] capacitances or the energy model changed since the last check: run 'make check BUILD=$(BUILD)' again"; exit 1; fi

# 7. traces of one run (MODE / ACTS). The simulator pipes its VCD into gls_power.py,
# so no VCD is stored unless KEEP_VCD=1.
traces: check_build check_passed seeds_passed $(BD)/tb_gls.vvp $(BD)/capture.txt
	@mkdir -p $(TR)
	@echo "=== [$(BUILD)] $(RUN): $(JOBS) jobs x $(NPER) traces, CAPTURE=$$(cat $(BD)/capture.txt), scope=$(strip $(SCOPE)), GLITCHES INCLUDED"
	@rm -f $(TR)/$(RUN)_j*.progress
	@echo "  per-job logs: $(TR)/$(RUN)_j<N>.sim.log / .power.log ; progress every $(strip $(PROGRESS_S)) s"
	@t0=$$(date +%s); tot=$$(( $(NPER) * $(JOBS) )); \
	( while sleep $(PROGRESS_S); do \
	    n=0; for f in $(TR)/$(RUN)_j*.progress; do v=$$(cat "$$f" 2>/dev/null); \
	      case "$$v" in ''|*[!0-9]*) v=0;; esac; n=$$(( n + v )); done; \
	    fin=$$(ls $(TR)/$(RUN)_j*.npz 2>/dev/null | wc -l); el=$$(( $$(date +%s) - t0 )); \
	    if [ $$n -gt 0 ]; then eta=$$(( el * (tot - n) / n )); else eta=-1; fi; \
	    printf '  [progress %s] %s: %d / %d traces (%d.%d %%) | jobs finished %d / %d | elapsed %dh%02dm | ETA %s\n' \
	      "$$(date +%H:%M)" "$(RUN)" $$n $$tot $$(( 100 * n / tot )) $$(( 1000 * n / tot % 10 )) $$fin $(JOBS) \
	      $$(( el / 3600 )) $$(( el % 3600 / 60 )) \
	      "$$( [ $$eta -ge 0 ] && printf '%dh%02dm' $$(( eta / 3600 )) $$(( eta % 3600 / 60 )) || echo '--')"; \
	  done ) & mon=$$!; \
	$(MAKE) --no-print-directory -j$(JOBS) $(JOB_NPZ); st=$$?; \
	kill $$mon 2>/dev/null; wait $$mon 2>/dev/null; \
	el=$$(( $$(date +%s) - t0 )); \
	if [ $$st -ne 0 ]; then echo "  [FAIL] $(RUN): a job failed (see the [FAIL] line above and its logs)"; exit $$st; fi; \
	printf '  [done] %s: %d traces in %dh%02dm\n' "$(RUN)" $$tot $$(( el / 3600 )) $$(( el % 3600 / 60 ))
	@rm -f $(TR)/$(RUN)_j*.progress
	$(PY) $(SCR)/merge_npz.py $(TR)/$(RUN).npz $(NPER) $(BD)/mask_seeds.vh $(JOB_NPZ)
	@rm -f $(JOB_NPZ)
	@echo "  -> $(TR)/$(RUN).npz"

$(TR)/$(RUN)_j%.npz: $(BD)/tb_gls.vvp $(BD)/capture.txt
	@set -e; v=$(TR)/$(RUN)_j$*.vcd; rm -f $$v; \
	SIM="$(LINEBUF) $(VVP) -n $(BD)/tb_gls.vvp +NTRACES=$(NPER) +SEED=$(SEED) +JOB=$* +MODE=$(strip $(MODE)) \
	     +TVLA_TARGET=wt +ACTS=$(strip $(ACTS)) +TAG=$(RUN)_j$* +OUTDIR=$(TR) +CAPTURE=$$(cat $(BD)/capture.txt)"; \
	POW="$(PY) $(SCR)/gls_power.py --vcd $$v --meta $(TR)/$(RUN)_j$*.meta.csv --caps $(BD)/caps.txt \
	     --out $@ --clk-ns $(CLK_NS_R) --capture $$(cat $(BD)/capture.txt) --vdd $(VDD) \
	     --bin-ps $(BIN_PS) --lib $(LIB) --power-model '$(PM_SDF)' --progress $(TR)/$(RUN)_j$*.progress $(SCOPE_ARGS)"; \
	echo "  job $*: $(NPER) traces"; \
	if [ "$(KEEP_VCD)" = "1" ]; then \
	  $$SIM > $(TR)/$(RUN)_j$*.sim.log; \
	  eval $$POW > $(TR)/$(RUN)_j$*.power.log; \
	else \
	  mkfifo $$v; \
	  eval $$POW > $(TR)/$(RUN)_j$*.power.log 2>&1 & pid=$$!; \
	  if ! $$SIM > $(TR)/$(RUN)_j$*.sim.log; then kill $$pid 2>/dev/null; rm -f $$v; \
	    echo "  [FAIL] job $*: simulation failed, see $(TR)/$(RUN)_j$*.sim.log"; exit 1; fi; \
	  if ! wait $$pid; then rm -f $$v; \
	    echo "  [FAIL] job $*: trace building failed, see $(TR)/$(RUN)_j$*.power.log"; exit 1; fi; \
	  rm -f $$v; \
	fi; \
	echo "  job $* finished: $$(grep -o 'glitch energy [0-9.]* %' $(TR)/$(RUN)_j$*.power.log) of P_tot"

# Both runs: ACTS=random (marginal model), then ACTS=fixed (attacker knows the inputs).
glitch_traces: check_build check_passed
	@echo "=== [$(BUILD)] glitch traces: 2 runs x $(GLITCH_NTRACES) traces, $(JOBS) parallel jobs"
	$(MAKE) --no-print-directory traces MODE=tvla ACTS=random NTRACES=$(GLITCH_NTRACES)
	$(MAKE) --no-print-directory traces MODE=tvla ACTS=fixed  NTRACES=$(GLITCH_NTRACES)
	@echo "=== done: $(TR)/glitch_complete_accelerator_$(BUILD)_random.npz"
	@echo "          $(TR)/glitch_complete_accelerator_$(BUILD)_fixed.npz"

# 8. analyses of one run: TVLA (1st, 2nd, bivariate), ADLA, cycle log -> glitch_outputs/<run>/

# <prefix>_t.png -> <prefix>_<name>.png (skipped if matplotlib is missing)
SHORT_T = if [ -f $(1)_t.png ]; then mv -f $(1)_t.png $(1)_$(2).png; fi

# file prefix: glitch_<build>_<acts>[_null]
SHORT := $(subst complete_accelerator_,,$(RUN))
AO  := $(OUT)/$(RUN)
AC  := $(AO)/cycle_log
A1  := $(AO)/1st_order_tvla
A2  := $(AO)/2nd_order_tvla
AA  := $(AO)/adla
P1  := $(A1)/$(SHORT)
P2  := $(A2)/$(SHORT)
PA  := $(AA)/$(SHORT)
ISNULL := $(filter null,$(strip $(MODE)))
BIV_ARGS = --bivariate --biv-perm $(BIV_PERM) $(if $(strip $(BIV_MAXLAG)),--max-lag $(BIV_MAXLAG),)

analyses:
	@test -f $(TR)/$(RUN).npz || { echo "  [FAIL] $(TR)/$(RUN).npz missing: run the traces first"; exit 1; }
	@mkdir -p $(A1) $(A2) $(AA) $(AC)
	@rm -f $(P1)_tvla1.csv $(P2)_tvla2*.csv $(PA)_adla*.csv
	@echo "=== [$(BUILD)] analyses of $(RUN)  (GLITCHES INCLUDED)"
	@# ---- capture-window check (warning only): last 3 cycles must be idle ----
	-$(PY) $(PSCRIPTS)/check_capture_idle.py --npz $(TR)/$(RUN).npz --idle 3
	@# ---- 1st-order TVLA ----
	cd $(USCRIPTS) && $(PY) run_tvla.py --npz $(TR)/$(RUN).npz $(if $(ISNULL),--null) \
	  --plot $(P1) --csv $(P1)_tvla1.csv
	@$(call SHORT_T,$(P1),tvla1)
	@find $(A1) -type f -name '*.png' ! -name '*_tvla1.png' -delete
	@# ---- 2nd-order TVLA: univariate + bivariate ----
	$(PY) $(PSCRIPTS)/run_tvla_second_order.py --npz $(TR)/$(RUN).npz $(if $(ISNULL),--null,--compare) \
	  $(BIV_ARGS) --plot $(P2) --biv-plot $(P2) --csv $(P2)_tvla2.csv
	@$(call SHORT_T,$(P2),tvla2)
	@find $(A2) -type f -name '*.png' ! -name '*_tvla2.png' ! -name '*_biv_*' -delete
	@# ---- ADLA ----
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(TR)/$(RUN).npz $(if $(ISNULL),--null,--compare) \
	  --sweep $(ADLA_SWEEP) --plot $(PA) --csv $(PA)_adla.csv
	@find $(AA) -type f -name '*.png' ! -name '*_adla.png' ! -name '*_adla_sweep.png' -delete
	@# ---- cycle-by-cycle log: per cycle and per block, to find where/why it leaks ----
	$(PY) $(SCR)/cycle_report.py --npz $(TR)/$(RUN).npz --out $(AC)/$(SHORT) $(if $(ISNULL),--null)
	@echo "  -> $(AO)/"

# the analyses of the two glitch_traces runs
glitch_analyses:
	$(MAKE) --no-print-directory analyses MODE=tvla ACTS=random
	$(MAKE) --no-print-directory analyses MODE=tvla ACTS=fixed

# 8b. detection sensitivity: plants leaks of known size in the existing traces.
# TVLA part first, then the ADLA part; output: glitch_outputs/<run>/sensitivity/
SENS_PART ?= all
SO := $(AO)/sensitivity
SENS_SFX = $(if $(filter all,$(strip $(SENS_PART))),,_$(strip $(SENS_PART)))
glitch_sensitivity:
	@test -f $(TR)/$(RUN).npz || { echo "  [FAIL] $(TR)/$(RUN).npz missing: run the traces first"; exit 1; }
	@test -n "$(filter all tvla adla,$(strip $(SENS_PART)))" || { echo "  [FAIL] SENS_PART=$(SENS_PART): use all, tvla or adla"; exit 1; }
	@mkdir -p $(SO)
	@echo "=== [$(BUILD)] detection sensitivity ($(SENS_PART)) of $(RUN)  (GLITCHES INCLUDED)"
	$(LINEBUF) $(PY) $(SCR)/glitch_sensitivity.py --npz $(TR)/$(RUN).npz --out $(SO) --part $(SENS_PART) \
	  --proxies $(SENS_PROXY) --trials $(SENS_TRIALS) --ad-trials $(SENS_AD_TRIALS) \
	  --seed $(SEED) $(if $(strip $(SENS_CYCLES)),--cycles $(SENS_CYCLES)) \
	  | tee $(SO)/$(SHORT)_sens$(SENS_SFX)_log.txt
	@echo "  -> $(SO)/"

glitch_sensitivity_tvla:
	$(PY) $(SCR)/glitch_sensitivity.py --self-test
	@for a in random fixed; do \
	  $(MAKE) --no-print-directory glitch_sensitivity MODE=tvla ACTS=$$a SENS_PART=tvla || exit 1; done

glitch_sensitivity_adla:
	@for a in random fixed; do \
	  $(MAKE) --no-print-directory glitch_sensitivity MODE=tvla ACTS=$$a SENS_PART=adla || exit 1; done

glitch_sensitivity_all:
	$(MAKE) --no-print-directory glitch_sensitivity_tvla
	@echo "=== TVLA sensitivity done for both cases; now ADLA"
	$(MAKE) --no-print-directory glitch_sensitivity_adla

# 9. everything: setup if 'make check' has not passed yet, then traces
# and analyses for ACTS=random and ACTS=fixed.
glitch_all: check_build
	@test -f $(BD)/check.pass || $(MAKE) --no-print-directory all
	@for run in "tvla random" "tvla fixed"; do \
	  set -- $$run; \
	  echo "=== [$(BUILD)] glitch_all: MODE=$$1 ACTS=$$2, $(GLITCH_NTRACES) traces"; \
	  $(MAKE) --no-print-directory traces   MODE=$$1 ACTS=$$2 NTRACES=$(GLITCH_NTRACES) || exit 1; \
	  $(MAKE) --no-print-directory analyses MODE=$$1 ACTS=$$2 || exit 1; \
	done
	@echo "=== glitch_all done. Traces: $(TR)/   Results: $(OUT)/glitch_complete_accelerator_$(BUILD)_*/"

# ---------------------------------------------------------------- cleaning
clean_build:
	rm -rf $(BD)
clean_traces:
	rm -f $(TR)/$(RUN)*