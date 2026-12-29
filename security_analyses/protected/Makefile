# Side-channel assessment of the protected designs; run from this directory.
# Targets, DUTs and knobs are described in README.md.

IVERILOG ?= iverilog
VVP      ?= vvp
PY       ?= python3

# Paths outside this folder are absolute, derived from the location of this Makefile.
# Outputs (build/ traces/ out/) stay relative to HERE.
HERE     := $(patsubst %/,%,$(abspath $(dir $(lastword $(MAKEFILE_LIST)))))
ROOT     := $(abspath $(HERE)/../..)
ifneq ($(patsubst %/,%,$(abspath $(CURDIR))),$(HERE))
  $(error run make from $(HERE)  (or: make -C $(HERE) <target>))
endif

SRC      := $(ROOT)/source
RTL_P    := $(ROOT)/protected_designs/source
SIM_P    := $(ROOT)/protected_designs/sim
UNP      := $(ROOT)/security_analyses/unprotected
USCRIPTS := $(UNP)/scripts
SCRIPTS  := scripts
TB       := tb
BUILD    := build
TR       := traces
OUT      := out
OUT_T1   := $(OUT)/tvla_outputs
OUT_T2   := $(OUT)/second_order_tvla_outputs
OUT_AD   := $(OUT)/adla_outputs

IVFLAGS  ?= -g2012 -I $(UNP) -I $(TB)

# --- knobs -----------------------------------------------------------
SEED    ?= 1
FIXED_W ?= -77
FIXED_A ?= 93
REPEATS ?= 20
TTD     ?= 1
KEEP_VCD ?= 1
ROWS    ?= 5
COLS    ?= 5

# --- DUT -------------------------------------------------------------
DUT  ?= masked_mult
ifeq ($(DUT),masked_mult)
  SRCS   := $(RTL_P)/masked_wt_multiplier.sv
  TBF    := $(TB)/tb_tvla_masked_wt_mult.sv
  TARGET := wt
  N_DEF  := 131072
else ifeq ($(DUT),masked_mult_aw)
  SRCS   := $(RTL_P)/masked_wt_multiplier.sv $(RTL_P)/masked_act_wt_multiplier.sv
  TBF    := $(TB)/tb_tvla_masked_act_wt_mult.sv
  TARGET ?= act
  N_DEF  := 131072
else ifeq ($(DUT),masked_act_mult)
  SRCS   := $(RTL_P)/masked_wt_multiplier.sv $(RTL_P)/masked_act_multiplier.sv
  TBF    := $(TB)/tvla_tb_masked_act_multiplier.sv
  TARGET := act
  N_DEF  := 131072
else ifeq ($(DUT),masked_act_pe)
  SRCS   := $(RTL_P)/masked_wt_multiplier.sv $(RTL_P)/processing_element_masked_act.sv
  TBF    := $(TB)/tb_tvla_masked_act_pe.sv
  TARGET := act
  N_DEF  := 131072
else ifeq ($(DUT),masked_act_array)
  SRCS   := $(RTL_P)/masked_wt_multiplier.sv $(RTL_P)/processing_element_masked_act.sv \
            $(RTL_P)/systolic_array_masked_act.sv $(RTL_P)/act_masker.sv
  TBF    := $(TB)/tb_tvla_masked_act_array.sv
  TARGET ?= act
  N_DEF  := 2000
  PARAMS := -Ptb_tvla_masked_act_array.ROWS=$(ROWS) -Ptb_tvla_masked_act_array.COLS=$(COLS)
else ifeq ($(DUT),actlink_masked_array)
  SRCS   := $(SRC)/multiplier.sv $(SRC)/processing_element.sv \
            $(RTL_P)/systolic_array_actlink_masked.sv $(RTL_P)/act_masker.sv
  TBF    := $(TB)/tb_tvla_actlink_masked_array.sv
  TARGET ?= act
  N_DEF  := 2000
  PARAMS := -Ptb_tvla_actlink_masked_array.ROWS=$(ROWS) -Ptb_tvla_actlink_masked_array.COLS=$(COLS)
else ifeq ($(DUT),wmask_shared_array)
  SRCS   := $(SRC)/multiplier.sv $(RTL_P)/systolic_array_wmask_shared.sv
  TBF    := $(TB)/tb_tvla_wmask_shared_array.sv
  TARGET ?= wt
  N_DEF  := 2000
  PARAMS := -Ptb_tvla_wmask_shared_array.ROWS=$(ROWS) -Ptb_tvla_wmask_shared_array.COLS=$(COLS)
else
  $(error unknown DUT=$(DUT): use masked_mult, masked_act_mult, masked_mult_aw, masked_act_pe, masked_act_array, actlink_masked_array or wmask_shared_array)
endif
N ?= $(N_DEF)

# human-readable multiplier name + per-run output directories / plot prefixes
#   out/<order>_outputs/<mult>_multiplier/tvla_<target>/<mult>__target-<target>[__masking-off]__<1st|2nd>-order__<plot>.png
ifeq ($(DUT),masked_act_pe)
  MULT_NAME := act_masked_pe
  DESIGN_DIR := act_masked_pe
else ifeq ($(DUT),masked_act_array)
  MULT_NAME := act_masked_array$(ROWS)x$(COLS)
  DESIGN_DIR := act_masked_array$(ROWS)x$(COLS)
else ifeq ($(DUT),actlink_masked_array)
  MULT_NAME := act_linkmasked_plainmul_array$(ROWS)x$(COLS)
  DESIGN_DIR := act_linkmasked_plainmul_array$(ROWS)x$(COLS)
else ifeq ($(DUT),wmask_shared_array)
  MULT_NAME := wt_masked_shared_array$(ROWS)x$(COLS)
  DESIGN_DIR := wt_masked_shared_array$(ROWS)x$(COLS)
else
  MULT_NAME := $(strip $(if $(filter masked_mult,$(DUT)),wt_masked,$(if $(filter masked_act_mult,$(DUT)),act_masked,act_wt_masked)))
  DESIGN_DIR := $(MULT_NAME)_multiplier
endif
RUN_SUB   := $(DESIGN_DIR)/tvla_$(TARGET)
RUN_BASE  := $(MULT_NAME)__target-$(TARGET)
P1        := $(OUT_T1)/$(RUN_SUB)/$(RUN_BASE)__1st-order
P1_OFF    := $(OUT_T1)/$(RUN_SUB)/$(RUN_BASE)__masking-off__1st-order
P2        := $(OUT_T2)/$(RUN_SUB)/$(RUN_BASE)__2nd-order
PA        := $(OUT_AD)/$(RUN_SUB)/$(RUN_BASE)

# '#' starts a make comment even inside a macro body, so it must be escaped
HASH := \#

# scripts emit <prefix>_{t,mean,var,ttd}.png; give them descriptive names
# usage: $(call NAME,<prefix>,<order>)
NAME = for pair in t:t-statistic mean:mean-power-trace var:variance-trace ttd:time-to-detection; do \
  for sep in _ __; do f=$(1)$$sep$${pair%%:*}.png; [ -f $$f ] && mv $$f $(1)__$${pair$(HASH)*:}.png; done; done; true

# run_adla.py emits <prefix>_adla.png, _adla_vs_tvla.png, _adla_ttd.png
NAME_AD = for pair in adla:statistic adla_vs_tvla:vs-tvla-comparison adla_ttd:time-to-detection; do \
  f=$(1)_$${pair%%:*}.png; [ -f $$f ] && mv $$f $(1)__adla__$${pair$(HASH)*:}.png; done; true

FIXARGS := +FIXED_W=$(FIXED_W) +FIXED_A=$(FIXED_A)
SUF   := $(DUT)$(if $(filter masked_act_array actlink_masked_array wmask_shared_array,$(DUT)),$(ROWS)x$(COLS))
VVPF  := $(BUILD)/tb_$(SUF).vvp
ABS   := $(CURDIR)
TTDF  := $(if $(filter 1,$(TTD)),--ttd --repeats $(REPEATS),)

.PHONY: arr_biv acc_biv arr_biv_all acc_biv_all biv_all biv_full acc_cycles acc_throughput acc_sensitivity acc_sensitivity_all dirs check build null tvla tvla2_selftest tvla2_null tvla2 \
        adla_null adla maskoff all main clean func \
        latency func_acc acc_all acc_random acc_fixed acc_build acc_list requant_tvla requant_2nd_adla \
        shuffle_func shuffle_tvla shuffle_2nd_adla shuffle_cpa shuffle_cpa_only

dirs:
	@mkdir -p $(BUILD) $(TR) $(OUT_T1)/$(RUN_SUB) $(OUT_T2)/$(RUN_SUB) $(OUT_AD)/$(RUN_SUB)

check:
	@echo "ROOT=$(ROOT)"
	@echo "DUT=$(DUT) TARGET=$(TARGET) N=$(N) traces ($$(( $(N) / 2 )) fixed + $$(( $(N) / 2 )) random)"
	@for f in $(SRCS) $(TBF); do \
	  test -f $$f && echo "  [ok] $$f" \
	  || { echo "  [FAIL] $$f missing"; exit 1; }; done
	@test -f $(UNP)/sca_capture.vh \
	  && echo "  [ok] $(UNP)/sca_capture.vh" \
	  || { echo "  [FAIL] $(UNP)/sca_capture.vh missing"; exit 1; }
	@for f in vcd_power.py run_tvla.py tvla.py; do \
	  test -f $(USCRIPTS)/$$f && echo "  [ok] $(USCRIPTS)/$$f" \
	  || { echo "  [FAIL] $(USCRIPTS)/$$f missing"; exit 1; }; done
	@test -f $(SCRIPTS)/run_tvla_second_order.py \
	  && echo "  [ok] $(SCRIPTS)/run_tvla_second_order.py" \
	  || { echo "  [FAIL] $(SCRIPTS)/run_tvla_second_order.py missing"; exit 1; }
	@$(PY) -c "import numpy" 2>/dev/null && echo "  [ok] numpy" || echo "  [WARN] numpy missing"
	@$(PY) -c "import matplotlib" 2>/dev/null && echo "  [ok] matplotlib" \
	  || echo "  [WARN] matplotlib missing -- plots will be skipped"

build: dirs
	$(IVERILOG) $(IVFLAGS) $(PARAMS) -o $(VVPF) $(SRCS) $(TBF)

# First-order TVLA. Null test first, always.
null: build
	$(VVP) $(VVPF) +NTRACES=$(N) +SEED=$(SEED) +MODE=null +TVLA_TARGET=$(TARGET) \
	       $(FIXARGS) +TAG=$(SUF)_$(TARGET)_null +OUTDIR=$(TR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(TR)/$(SUF)_$(TARGET)_null.vcd \
	       --meta $(TR)/$(SUF)_$(TARGET)_null.meta.csv --out $(TR)/$(SUF)_$(TARGET)_null.npz
	$(if $(filter 1,$(KEEP_VCD)),,rm -f $(TR)/$(SUF)_$(TARGET)_null.vcd)
	cd $(USCRIPTS) && $(PY) run_tvla.py --npz $(ABS)/$(TR)/$(SUF)_$(TARGET)_null.npz --null

tvla: build
	$(VVP) $(VVPF) +NTRACES=$(N) +SEED=$(SEED) +MODE=tvla +TVLA_TARGET=$(TARGET) \
	       $(FIXARGS) +TAG=$(SUF)_$(TARGET) +OUTDIR=$(TR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(TR)/$(SUF)_$(TARGET).vcd \
	       --meta $(TR)/$(SUF)_$(TARGET).meta.csv --out $(TR)/$(SUF)_$(TARGET).npz
	$(if $(filter 1,$(KEEP_VCD)),,rm -f $(TR)/$(SUF)_$(TARGET).vcd)
	cd $(USCRIPTS) && $(PY) run_tvla.py --npz $(ABS)/$(TR)/$(SUF)_$(TARGET).npz \
	       $(TTDF) --profile \
	       --plot $(ABS)/$(P1)_ \
	       --csv  $(ABS)/$(OUT_T1)/summary.csv
	@$(call NAME,$(ABS)/$(P1))

# Second-order TVLA (univariate) on the first-order datasets: run null / tvla first.
tvla2_selftest:
	$(PY) $(SCRIPTS)/run_tvla_second_order.py --self-test

tvla2_null: dirs
	$(PY) $(SCRIPTS)/run_tvla_second_order.py \
	       --npz $(TR)/$(SUF)_$(TARGET)_null.npz --null

tvla2: dirs
	$(PY) $(SCRIPTS)/run_tvla_second_order.py \
	       --npz $(TR)/$(SUF)_$(TARGET).npz --compare --profile $(TTDF) \
	       --plot $(P2) \
	       --csv  $(OUT_T2)/tvla2_summary.csv
	@$(call NAME,$(P2))

# ADLA (Anderson-Darling). Reuses the first-order datasets (run null /
# tvla first); no re-simulation.
adla_null: dirs
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(ABS)/$(TR)/$(SUF)_$(TARGET)_null.npz \
	       --null

adla: dirs
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(ABS)/$(TR)/$(SUF)_$(TARGET).npz \
	       --compare --profile $(TTDF) \
	       --plot $(ABS)/$(PA) \
	       --csv  $(ABS)/$(OUT_AD)/adla_summary.csv
	@$(call NAME_AD,$(ABS)/$(PA))

# Traces only (no TVLA plots), then ADLA: used by ../Makefile
adla_rerun: build
	bash $(USCRIPTS)/sim_to_npz.sh $(TR)/$(SUF)_$(TARGET) $(PY) $(VVP) $(VVPF) +NTRACES=$(N) +SEED=$(SEED) \
	       +MODE=tvla +TVLA_TARGET=$(TARGET) $(FIXARGS) +TAG=$(SUF)_$(TARGET) +OUTDIR=$(TR)
	$(MAKE) --no-print-directory adla TTD=$(TTD) DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)

# Control: with masking off, first-order TVLA MUST detect a leak.
maskoff: build
	$(VVP) $(VVPF) +NTRACES=$(N) +SEED=$(SEED) +MODE=tvla +TVLA_TARGET=$(TARGET) \
	       $(FIXARGS) +MASK_OFF=1 +TAG=$(SUF)_$(TARGET)_maskoff +OUTDIR=$(TR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(TR)/$(SUF)_$(TARGET)_maskoff.vcd \
	       --meta $(TR)/$(SUF)_$(TARGET)_maskoff.meta.csv \
	       --out $(TR)/$(SUF)_$(TARGET)_maskoff.npz
	$(if $(filter 1,$(KEEP_VCD)),,rm -f $(TR)/$(SUF)_$(TARGET)_maskoff.vcd)
	cd $(USCRIPTS) && $(PY) run_tvla.py \
	       --npz $(ABS)/$(TR)/$(SUF)_$(TARGET)_maskoff.npz --profile \
	       --plot $(ABS)/$(P1_OFF)_ \
	       --csv  $(ABS)/$(OUT_T1)/summary.csv
	@$(call NAME,$(ABS)/$(P1_OFF))

# Functional check (DUT=wmask_shared_array): baseline vs masked array, compared every cycle.
FUNC_TB  := $(SIM_P)/tb_func_wmask_shared.sv
FUNC_SRCS := $(SRC)/multiplier.sv $(SRC)/processing_element.sv $(SRC)/systolic_array.sv \
             $(RTL_P)/systolic_array_wmask_shared.sv
FUNC_VVP := $(BUILD)/func_wmask_shared$(ROWS)x$(COLS).vvp
NTILES   ?= 200
func: dirs
	@for f in $(FUNC_SRCS) $(FUNC_TB); do test -f $$f || { echo "  [FAIL] $$f missing"; exit 1; }; done
	$(IVERILOG) -g2012 -Ptb_func_wmask_shared.N=$(ACC_N) -Ptb_func_wmask_shared.ACCW=$(ACC_ACCW) \
	       -Ptb_func_wmask_shared.ROWS=$(ACC_ROWS) -Ptb_func_wmask_shared.COLS=$(ACC_COLS) \
	       -o $(FUNC_VVP) $(FUNC_SRCS) $(FUNC_TB)
	$(VVP) $(FUNC_VVP) +NTILES=$(NTILES) +SEED=$(SEED)

all:
	$(MAKE) --no-print-directory tvla2_selftest
	$(MAKE) --no-print-directory null    N=$(N) SEED=$(SEED) FIXED_W=$(FIXED_W) FIXED_A=$(FIXED_A) DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)
	$(MAKE) --no-print-directory tvla    N=$(N) SEED=$(SEED) FIXED_W=$(FIXED_W) FIXED_A=$(FIXED_A) DUT=$(DUT) TARGET=$(TARGET) TTD=$(TTD) ROWS=$(ROWS) COLS=$(COLS)
	$(MAKE) --no-print-directory tvla2_null DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)
	$(MAKE) --no-print-directory tvla2   TTD=$(TTD) REPEATS=$(REPEATS) DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)
	$(MAKE) --no-print-directory adla_null DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)
	$(MAKE) --no-print-directory adla    TTD=$(TTD) DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)
	$(MAKE) --no-print-directory maskoff N=$(N) SEED=$(SEED) FIXED_W=$(FIXED_W) FIXED_A=$(FIXED_A) DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)

# No null tests, no mask-off control: just first-order TVLA, second-order TVLA and ADLA.
main:
	$(MAKE) --no-print-directory tvla    N=$(N) SEED=$(SEED) FIXED_W=$(FIXED_W) FIXED_A=$(FIXED_A) DUT=$(DUT) TARGET=$(TARGET) TTD=$(TTD) ROWS=$(ROWS) COLS=$(COLS)
	$(MAKE) --no-print-directory tvla2   TTD=$(TTD) REPEATS=$(REPEATS) DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)
	$(MAKE) --no-print-directory adla    TTD=$(TTD) DUT=$(DUT) TARGET=$(TARGET) ROWS=$(ROWS) COLS=$(COLS)

clean:
	rm -rf $(BUILD) $(TR) $(OUT_T1) $(OUT_T2) $(OUT_AD)

# Complete accelerator, weights as the secret: builds unprotected | arr | rq | both,
# ACTS=random | fixed. RTL: protected_designs/complete_accelerator/shared_mask.
ACC_DIR      := $(ROOT)/protected_designs/complete_accelerator/shared_mask
ACC_TRACES   ?= 10000
ACC_NRQ      ?= 1
ACC_DOM_REG  ?= 1
ARM          ?=
SALT         ?= 0
FUNC_NTEST   ?= 100
LAT_NBURST   ?= 300
ABUILD       ?= both
ACTS         ?= random
DUMP_TAIL    ?= $(if $(filter fixed,$(ACTS)),1,0)

ACC_COMMON := $(ACC_DIR)/multiplier.sv $(ACC_DIR)/activation_unit.sv $(ACC_DIR)/maxpool_unit.sv \
              $(ACC_DIR)/address_generator.sv $(ACC_DIR)/load_controller.sv $(ACC_DIR)/sram_2p.sv \
              $(ACC_DIR)/scratchpad.sv $(ACC_DIR)/global_buffer.sv $(ACC_DIR)/bias_scale.sv
ACC_UNP    := $(ACC_DIR)/processing_element.sv $(ACC_DIR)/systolic_array.sv \
              $(ACC_DIR)/partial_sum_accumulators.sv $(ACC_DIR)/requantization_block.sv $(ACC_DIR)/top.sv
ACC_PROT   := $(ACC_DIR)/systolic_array_wmask_shared.sv $(ACC_DIR)/systolic_array_wmask_shares.sv \
              $(ACC_DIR)/psum_accum_masked.sv $(ACC_DIR)/masking_gadgets.sv $(ACC_DIR)/requantize_masked.sv \
              $(ACC_DIR)/rq_share_server.sv $(ACC_DIR)/top_protected.sv \
              $(ACC_DIR)/top_protected_rq_only.sv $(ACC_DIR)/top_protected_arr_only.sv
ACC_TB_LAT  := $(ACC_DIR)/tb_requant_latency.sv
ACC_TB_FUNC := $(ACC_DIR)/tb_accel_func.sv
ACC_TB_TVLA := $(ACC_DIR)/tb_tvla_accelerator.sv

# per-build sources / defines / parameters
BSRC_unprotected := $(ACC_UNP)
BSRC_arr  := $(ACC_DIR)/systolic_array_wmask_shared.sv $(ACC_DIR)/partial_sum_accumulators.sv \
             $(ACC_DIR)/requantization_block.sv $(ACC_DIR)/masking_gadgets.sv \
             $(ACC_DIR)/top_protected_arr_only.sv
BSRC_rq   := $(ACC_DIR)/processing_element.sv $(ACC_DIR)/systolic_array.sv \
             $(ACC_DIR)/partial_sum_accumulators.sv $(ACC_DIR)/masking_gadgets.sv \
             $(ACC_DIR)/requantize_masked.sv $(ACC_DIR)/rq_share_server.sv $(ACC_DIR)/top_protected_rq_only.sv
BSRC_both := $(ACC_DIR)/systolic_array_wmask_shared.sv $(ACC_DIR)/systolic_array_wmask_shares.sv \
             $(ACC_DIR)/psum_accum_masked.sv $(ACC_DIR)/masking_gadgets.sv $(ACC_DIR)/requantize_masked.sv \
             $(ACC_DIR)/rq_share_server.sv $(ACC_DIR)/top_protected.sv
# One explicit parameter set for every build and bench, so defaults cannot diverge.
# ACCW = 2N + clog2(ROWS) = 19.
ACC_N    := 8
ACC_ROWS := 5
ACC_COLS := 5
ACC_WAVES:= 4
ACC_ACCW := 19
ACC_MW   := 16
ACC_SW   := 6
ACC_BW   := 32
ACC_POOL := 1
accp = -P$(1).N=$(ACC_N) -P$(1).ROWS=$(ACC_ROWS) -P$(1).COLS=$(ACC_COLS) -P$(1).WAVES=$(ACC_WAVES) \
       -P$(1).ACCW=$(ACC_ACCW) -P$(1).MW=$(ACC_MW) -P$(1).SW=$(ACC_SW) -P$(1).BW=$(ACC_BW) \
       -P$(1).POOL_LEN=$(ACC_POOL) -P$(1).DOM_REG=$(ACC_DOM_REG) -P$(1).NRQ=$(ACC_NRQ)
BDEF_unprotected := $(call accp,tb_tvla_accelerator)
BDEF_arr  := -DARR_ONLY $(call accp,tb_tvla_accelerator)
BDEF_rq   := -DRQ_ONLY  $(call accp,tb_tvla_accelerator)
BDEF_both := -DPROT     $(call accp,tb_tvla_accelerator)

# ---- every functional bench ----
FNRQS ?= 1 2 5
# throughput of the whole accelerator, unprotected vs fully masked (many tiles, new data every tile)
ACC_TB_THRU := $(ACC_DIR)/tb_accel_throughput.sv
THRU_NTILES ?= 100
FMHZ_UNP    ?= 100      # clock (MHz) of the unprotected design, from timing analysis
FMHZ_MSK    ?= 100      # clock (MHz) of the masked design
acc_throughput:
	@mkdir -p $(BUILD)
	@test -f $(ACC_TB_THRU) || { echo "  [FAIL] $(ACC_TB_THRU) missing"; exit 1; }
	@for n in $(FNRQS); do \
	  echo "=== throughput: full masked accelerator NRQ=$$n"; \
	  $(IVERILOG) -g2012 -I $(ACC_DIR) $(call accp,tb_accel_throughput) -Ptb_accel_throughput.NRQ=$$n \
	    -Ptb_accel_throughput.FMHZ_R=$(strip $(FMHZ_UNP)).0 -Ptb_accel_throughput.FMHZ_D=$(strip $(FMHZ_MSK)).0 \
	    -o $(BUILD)/tb_thru_$$n.vvp $(ACC_COMMON) $(ACC_UNP) $(ACC_PROT) $(ACC_TB_THRU) || exit 1; \
	  $(VVP) -n $(BUILD)/tb_thru_$$n.vvp +NTILES=$(THRU_NTILES) +NBURST=$(THRU_NTILES) +SEED=$(SEED) | sed -n '/=====/,$$p'; \
	done

# total cycles of the full masked accelerator (one tile start->done, and back-to-back tiles)
acc_cycles:
	@mkdir -p $(BUILD)
	@for n in $(FNRQS); do \
	  echo "=== cycles: full masked accelerator NRQ=$$n"; \
	  $(IVERILOG) -g2012 -I $(ACC_DIR) $(call accp,tb_accel_func) -Ptb_accel_func.NRQ=$$n \
	    -o $(BUILD)/tb_cycles_$$n.vvp $(ACC_COMMON) $(ACC_UNP) $(ACC_PROT) $(ACC_TB_FUNC) || exit 1; \
	  $(VVP) -n $(BUILD)/tb_cycles_$$n.vvp +NTEST=10 +SEED=$(SEED) | grep -E "start -> done|back-to-back|FAIL"; \
	done

func_acc:
	@mkdir -p $(BUILD)
	@for f in $(ACC_COMMON) $(ACC_UNP) $(ACC_PROT) $(ACC_DIR)/msk_counts.vh $(ACC_TB_LAT) $(ACC_TB_FUNC) $(FUNC_TB); do \
	  test -f $$f || { echo "  [FAIL] $$f missing"; exit 1; }; done
	@for v in PROT RQ_ONLY ARR_ONLY; do \
	  nl="$(FNRQS)"; [ $$v = ARR_ONLY ] && nl=5; \
	  for n in $$nl; do \
	    echo "=== tb_accel_func $$v NRQ=$$n"; \
	    $(IVERILOG) -g2012 -I $(ACC_DIR) $$( [ $$v = PROT ] || echo -D$$v ) $(call accp,tb_accel_func) \
	      -Ptb_accel_func.NRQ=$$n -o $(BUILD)/tb_accel_func_$$v$$n.vvp \
	      $(ACC_COMMON) $(ACC_UNP) $(ACC_PROT) $(ACC_TB_FUNC) || exit 1; \
	    $(VVP) -n $(BUILD)/tb_accel_func_$$v$$n.vvp +NTEST=$(FUNC_NTEST) +SEED=$(SEED) | sed -n '/=====/,$$p'; \
	  done; done
	@echo "=== tb_requant_latency"
	$(IVERILOG) -g2012 -I $(ACC_DIR) -o $(BUILD)/tb_requant_latency.vvp \
	       $(ACC_DIR)/requantization_block.sv $(ACC_DIR)/masking_gadgets.sv \
	       $(ACC_DIR)/requantize_masked.sv $(ACC_TB_LAT)
	$(VVP) -n $(BUILD)/tb_requant_latency.vvp +NBURST=$(LAT_NBURST) +SEED=$(SEED)
	@echo "=== tb_func_wmask_shared (accelerator copies of the arrays)"
	$(IVERILOG) -g2012 -DWMASK_PREMASK -Ptb_func_wmask_shared.N=$(ACC_N) -Ptb_func_wmask_shared.ACCW=$(ACC_ACCW) \
	       -Ptb_func_wmask_shared.ROWS=$(ACC_ROWS) -Ptb_func_wmask_shared.COLS=$(ACC_COLS) \
	       -o $(BUILD)/func_wmask_shared_acc.vvp $(ACC_DIR)/multiplier.sv $(ACC_DIR)/processing_element.sv \
	       $(ACC_DIR)/systolic_array.sv $(ACC_DIR)/systolic_array_wmask_shared.sv $(FUNC_TB)
	$(VVP) -n $(BUILD)/func_wmask_shared_acc.vvp +NTILES=$(NTILES) +SEED=$(SEED)
latency: func_acc

# ---- everything in one command: functional benches, then both attacker models ----
acc_all:
	$(MAKE) --no-print-directory func_acc SEED=$(SEED)
	$(MAKE) --no-print-directory acc_random ACC_TRACES=$(ACC_TRACES) ACC_NRQ=$(ACC_NRQ) SEED=$(SEED)
	$(MAKE) --no-print-directory acc_fixed  ACC_TRACES=$(ACC_TRACES) ACC_NRQ=$(ACC_NRQ) SEED=$(SEED)

# ---- one command per attacker model: all four builds ----
acc_random:
	@for b in unprotected arr rq both; do \
	  $(MAKE) --no-print-directory acc_build ABUILD=$$b ACTS=random ACC_TRACES=$(ACC_TRACES) \
	          ACC_NRQ=$(ACC_NRQ) SEED=$(SEED) || exit 1; done
	@$(MAKE) --no-print-directory acc_list ACTS=random

acc_fixed:
	@for b in unprotected arr rq both; do \
	  $(MAKE) --no-print-directory acc_build ABUILD=$$b ACTS=fixed ACC_TRACES=$(ACC_TRACES) \
	          ACC_NRQ=$(ACC_NRQ) SEED=$(SEED) || exit 1; done
	@$(MAKE) --no-print-directory acc_list ACTS=fixed

acc_list:
	@echo ""
	@echo "plots (ACTS=$(ACTS)):"
	@for b in unprotected arr rq both; do \
	  ls -1 $(HERE)/out/tvla_outputs/complete_accelerator_$${b}_$(ACTS)/*.png \
	        $(HERE)/out/second_order_tvla_outputs/complete_accelerator_$${b}_$(ACTS)/*.png \
	        $(HERE)/out/adla_outputs/complete_accelerator_$${b}_$(ACTS)/*.png 2>/dev/null; done

# ---- one build, one attacker model ----
# ARM=0..3 (RNG experiment) adds _arm<n>_salt<m> to every file name; empty = the normal design
ARMSFX := $(if $(strip $(ARM)),_arm$(strip $(ARM))_salt$(strip $(SALT)))
BNAME := complete_accelerator_$(ABUILD)_$(ACTS)$(ARMSFX)
BSHORT := $(ABUILD)_$(ACTS)$(ARMSFX)
BTR   := $(HERE)/traces
BTAG  := $(BNAME)
BOUT1 := $(HERE)/out/tvla_outputs/$(BNAME)
BOUT2 := $(HERE)/out/second_order_tvla_outputs/$(BNAME)
BOUTA := $(HERE)/out/adla_outputs/$(BNAME)
BPFX1 := $(BOUT1)/$(BSHORT)
BPFX2 := $(BOUT2)/$(BSHORT)
BPFXA := $(BOUTA)/$(BSHORT)
# <prefix>_t.png -> <prefix>_<name>.png (skipped if matplotlib is missing)
SHORT_T = if [ -f $(1)_t.png ]; then mv -f $(1)_t.png $(1)_$(2).png; fi
acc_build:
	@test -n "$(filter unprotected arr rq both,$(ABUILD))" || { echo "  [FAIL] ABUILD=$(ABUILD): use unprotected, arr, rq or both"; exit 1; }
	@test -n "$(filter random fixed,$(ACTS))" || { echo "  [FAIL] ACTS=$(ACTS): use random or fixed"; exit 1; }
	@mkdir -p $(BUILD) $(BTR) $(BOUT1) $(BOUT2) $(BOUTA)
	@for f in $(ACC_COMMON) $(BSRC_$(ABUILD)) $(ACC_TB_TVLA) $(ACC_DIR)/msk_counts.vh $(UNP)/sca_capture.vh; do \
	  test -f $$f || { echo "  [FAIL] $$f missing"; exit 1; }; done
	@echo "=== $(BNAME): $(ACC_TRACES) traces, $(ACC_ROWS)x$(ACC_COLS) WAVES=$(ACC_WAVES) ACCW=$(ACC_ACCW) MW=$(ACC_MW) NRQ=$(ACC_NRQ) DOM_REG=$(ACC_DOM_REG), DUMP_TAIL=$(DUMP_TAIL)"
	$(IVERILOG) -g2012 -I $(UNP) -I $(ACC_DIR) -DRNG_ARM=$(or $(strip $(ARM)),0) -DRNG_SALT=$(SALT) \
	       $(BDEF_$(ABUILD)) -o $(BUILD)/tb_tvla_$(BNAME).vvp \
	       $(ACC_COMMON) $(BSRC_$(ABUILD)) $(ACC_TB_TVLA)
	$(VVP) -n $(BUILD)/tb_tvla_$(BNAME).vvp +NTRACES=$(ACC_TRACES) +SEED=$(SEED) +MODE=tvla \
	       +TVLA_TARGET=wt +ACTS=$(ACTS) +DUMP_TAIL=$(DUMP_TAIL) +TAG=$(BTAG) +OUTDIR=$(BTR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(BTR)/$(BTAG).vcd \
	       --meta $(BTR)/$(BTAG).meta.csv --out $(BTR)/$(BTAG).npz
	rm -f $(BTR)/$(BTAG).vcd
	@# ---- capture-window check: last 3 captured cycles must be idle ----
	$(PY) $(HERE)/$(SCRIPTS)/check_capture_idle.py --npz $(BTR)/$(BTAG).npz --idle 3
	@# ---- 1st-order TVLA ----
	cd $(USCRIPTS) && $(PY) run_tvla.py --npz $(BTR)/$(BTAG).npz \
	       --plot $(BPFX1) --csv $(BTR)/$(BTAG)_summary.csv
	@$(call SHORT_T,$(BPFX1),tvla1)
	@find $(BOUT1) -type f -name '*.png' ! -name '*_tvla1.png' -delete
	@# ---- 2nd-order TVLA (same dataset) ----
	$(PY) $(HERE)/$(SCRIPTS)/run_tvla_second_order.py --npz $(BTR)/$(BTAG).npz --compare \
	       --plot $(BPFX2) --csv $(BTR)/$(BTAG)_tvla2.csv
	@$(call SHORT_T,$(BPFX2),tvla2)
	@find $(BOUT2) -type f -name '*.png' ! -name '*_tvla2.png' -delete
	@# ---- ADLA (same dataset) ----
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(BTR)/$(BTAG).npz --compare \
	       --plot $(BPFXA) --csv $(BTR)/$(BTAG)_adla.csv
	@find $(BOUTA) -type f -name '*.png' ! -name '*_adla.png' -delete
	@rm -f $(BTR)/$(BTAG)_summary.csv $(BTR)/$(BTAG)_tvla2.csv $(BTR)/$(BTAG)_adla.csv

# ---- same traces as acc_build, ADLA only: used by ../Makefile ----
ADLA_SWEEP ?= 0
acc_adla:
	@mkdir -p $(BUILD) $(BTR) $(BOUTA)
	@echo "=== $(BNAME): $(ACC_TRACES) traces, ADLA only"
	$(IVERILOG) -g2012 -I $(UNP) -I $(ACC_DIR) -DRNG_ARM=$(or $(strip $(ARM)),0) -DRNG_SALT=$(SALT) \
	       $(BDEF_$(ABUILD)) -o $(BUILD)/tb_tvla_$(BNAME).vvp \
	       $(ACC_COMMON) $(BSRC_$(ABUILD)) $(ACC_TB_TVLA)
	bash $(USCRIPTS)/sim_to_npz.sh $(BTR)/$(BTAG) $(PY) $(VVP) -n $(BUILD)/tb_tvla_$(BNAME).vvp +NTRACES=$(ACC_TRACES) \
	       +SEED=$(SEED) +MODE=tvla +TVLA_TARGET=wt +ACTS=$(ACTS) +DUMP_TAIL=$(DUMP_TAIL) +TAG=$(BTAG) +OUTDIR=$(BTR)
	$(PY) $(HERE)/$(SCRIPTS)/check_capture_idle.py --npz $(BTR)/$(BTAG).npz --idle 3
	@rm -f $(BPFXA)_adla*.csv
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(BTR)/$(BTAG).npz --compare --sweep $(ADLA_SWEEP) \
	       --plot $(BPFXA) --csv $(BPFXA)_adla.csv
	@find $(BOUTA) -type f -name '*.png' ! -name '*_adla.png' ! -name '*_adla_sweep.png' -delete

# ADLA sensitivity on existing accelerator traces -> <build>_<acts>_sens_{tot,reg,comb}_adla.png
acc_sensitivity_adla:
	@test -f $(BTR)/$(BTAG).npz || { echo "  [FAIL] $(BTR)/$(BTAG).npz missing"; exit 1; }
	@mkdir -p $(SENS_OUT)
	$(PY) $(HERE)/$(SCRIPTS)/calibrate_sensitivity.py --part adla --npz $(BTR)/$(BTAG).npz --out $(SENS_OUT) \
	       --proxies $(SENS_PROXY) --trials $(SENS_TRIALS) --seed $(SEED) $(if $(SENS_CYCLES),--cycles $(SENS_CYCLES)) \
	       > $(SENS_OUT)/$(BSHORT)_sens_adla_log.txt
	@cat $(SENS_OUT)/$(BSHORT)_sens_adla_log.txt

# ---- detection-sensitivity calibration (synthetic leak planted in existing traces) ----
# needs traces/complete_accelerator_<ABUILD>_<ACTS>.npz (from acc_build); no new simulation
SENS_OUT    := $(HERE)/out/sensitivity_outputs/$(BNAME)
SENS_REF    := $(BTR)/complete_accelerator_unprotected_$(ACTS).npz
SENS_PROXY  ?= P_tot,P_reg,P_comb
SENS_TRIALS ?= 200
# traces per group (5000 = 10000 traces in total)
SENS_N      ?= 5000
SENS_CYCLES ?=
# both attacker models (fixed and random activations) in one go
acc_sensitivity_all:
	@for a in fixed random; do \
	  $(MAKE) --no-print-directory acc_sensitivity ABUILD=$(ABUILD) ACTS=$$a || exit 1; done

acc_sensitivity:
	@test -f $(BTR)/$(BTAG).npz || { echo "  [FAIL] $(BTR)/$(BTAG).npz missing -- run 'make acc_build ABUILD=$(ABUILD) ACTS=$(ACTS)' first"; exit 1; }
	@mkdir -p $(SENS_OUT)
	$(PY) $(HERE)/$(SCRIPTS)/calibrate_sensitivity.py --self-test
	$(PY) $(HERE)/$(SCRIPTS)/calibrate_sensitivity.py --npz $(BTR)/$(BTAG).npz --out $(SENS_OUT) \
	       --proxies $(SENS_PROXY) --trials $(SENS_TRIALS) --n $(SENS_N) --seed $(SEED) \
	       $(if $(SENS_CYCLES),--cycles $(SENS_CYCLES)) $(if $(wildcard $(SENS_REF)),--ref $(SENS_REF)) \
	       | tee $(SENS_OUT)/$(BSHORT)_sens_log.txt

# Bivariate second-order TVLA: arr_biv simulates the array,
# acc_biv reuses the existing complete-accelerator traces.
BIV_N    ?= 10000
BIV_PERM ?= 100
BIV_MAXLAG ?=
BIV_ARGS  = --bivariate --biv-perm $(BIV_PERM) $(if $(BIV_MAXLAG),--max-lag $(BIV_MAXLAG),)
ARR_BTAG  = wmask_shared_array$(ROWS)x$(COLS)_wt_$(ACTS)acts_shadow
ARR_BOUT  = $(OUT_T2)/wt_masked_shared_array$(ROWS)x$(COLS)/tvla_wt_bivariate_$(ACTS)acts
ARR_BPFX  = $(ARR_BOUT)/wt_masked_shared_array$(ROWS)x$(COLS)__target-wt__$(ACTS)-acts__2nd-order
arr_biv: dirs
	@test -n "$(filter random fixed,$(ACTS))" || { echo "  [FAIL] ACTS=$(ACTS): use random or fixed"; exit 1; }
	$(MAKE) --no-print-directory build DUT=wmask_shared_array ROWS=$(ROWS) COLS=$(COLS)
	@mkdir -p $(TR) $(ARR_BOUT)
	$(VVP) -n $(BUILD)/tb_wmask_shared_array$(ROWS)x$(COLS).vvp +NTRACES=$(BIV_N) +SEED=$(SEED) \
	       +MODE=tvla +TVLA_TARGET=wt +ACTS=$(ACTS) +DUMP_SHADOW=1 +TAG=$(ARR_BTAG) +OUTDIR=$(TR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(TR)/$(ARR_BTAG).vcd \
	       --meta $(TR)/$(ARR_BTAG).meta.csv --out $(TR)/$(ARR_BTAG).npz
	$(if $(filter 1,$(KEEP_VCD)),,rm -f $(TR)/$(ARR_BTAG).vcd)
	$(PY) $(SCRIPTS)/run_tvla_second_order.py --npz $(TR)/$(ARR_BTAG).npz --compare $(BIV_ARGS) \
	       --plot $(ARR_BPFX) --biv-plot $(ARR_BPFX) --csv $(OUT_T2)/tvla2_summary.csv
	@$(call NAME,$(ARR_BPFX))

acc_biv:
	@test -f $(BTR)/$(BTAG).npz || { echo "  [FAIL] $(BTR)/$(BTAG).npz missing -- run 'make acc_build ABUILD=$(ABUILD) ACTS=$(ACTS)' first"; exit 1; }
	@mkdir -p $(BOUT2)
	$(PY) $(HERE)/$(SCRIPTS)/run_tvla_second_order.py --npz $(BTR)/$(BTAG).npz --no-univariate $(BIV_ARGS) \
	       --biv-plot $(BPFX2) --csv $(BOUT2)/$(BSHORT)_biv.csv

arr_biv_all:
	@for a in random fixed; do $(MAKE) --no-print-directory arr_biv ACTS=$$a || exit 1; done

acc_biv_all:
	@for a in random fixed; do $(MAKE) --no-print-directory acc_biv ABUILD=$(ABUILD) ACTS=$$a || exit 1; done

biv_all:
	$(PY) $(SCRIPTS)/run_tvla_second_order.py --self-test
	$(MAKE) --no-print-directory arr_biv_all
	$(MAKE) --no-print-directory acc_biv_all ABUILD=$(ABUILD)

# one command, BIV_N traces for BOTH designs: array (simulated) and complete accelerator
# (re-simulated with ACC_TRACES=BIV_N, overwrites traces/complete_accelerator_*), fixed + random
biv_full:
	$(PY) $(SCRIPTS)/run_tvla_second_order.py --self-test
	$(MAKE) --no-print-directory arr_biv_all BIV_N=$(BIV_N)
	@for a in fixed random; do \
	  $(MAKE) --no-print-directory acc_build ABUILD=$(ABUILD) ACTS=$$a ACC_TRACES=$(BIV_N) || exit 1; \
	  $(MAKE) --no-print-directory acc_biv ABUILD=$(ABUILD) ACTS=$$a || exit 1; done

# Stand-alone masked requantizer: TVLA (fixed vs random acc_in), 2nd order and ADLA.
RQ_N        ?= 2000
RQ_MASK_OFF ?= 0
RQ_TB    := $(TB)/tb_tvla_requantize_masked.sv
RQ_TAG   := requantize_masked_act$(if $(filter 1,$(RQ_MASK_OFF)),_maskoff,)
RQ_TR    := $(HERE)/traces
RQ_OUT   := $(HERE)/out/tvla_outputs/requantize_masked/tvla_act
RQ_BASE  := requantize_masked__target-act$(if $(filter 1,$(RQ_MASK_OFF)),__masking-off,)
RQ_PFX   := $(RQ_OUT)/$(RQ_BASE)__1st-order
RQ_OUT2  := $(HERE)/out/second_order_tvla_outputs/requantize_masked/tvla_act
RQ_PFX2  := $(RQ_OUT2)/$(RQ_BASE)__2nd-order
RQ_OUTA  := $(HERE)/out/adla_outputs/requantize_masked/tvla_act
RQ_PFXA  := $(RQ_OUTA)/$(RQ_BASE)
requant_tvla:
	@mkdir -p $(BUILD) $(RQ_TR) $(RQ_OUT) $(RQ_OUT2) $(RQ_OUTA)
	@for f in $(ACC_DIR)/masking_gadgets.sv $(ACC_DIR)/requantize_masked.sv $(ACC_DIR)/msk_counts.vh \
	          $(RQ_TB) $(UNP)/sca_capture.vh; do \
	  test -f $$f || { echo "  [FAIL] $$f missing"; exit 1; }; done
	$(IVERILOG) -g2012 -I $(UNP) -I $(ACC_DIR) -Ptb_tvla_requantize_masked.DOM_REG=$(ACC_DOM_REG) \
	       -o $(BUILD)/tb_tvla_requantize_masked.vvp \
	       $(ACC_DIR)/masking_gadgets.sv $(ACC_DIR)/requantize_masked.sv $(RQ_TB)
	$(VVP) $(BUILD)/tb_tvla_requantize_masked.vvp +NTRACES=$(RQ_N) +SEED=$(SEED) +MODE=tvla \
	       +TVLA_TARGET=act +MASK_OFF=$(RQ_MASK_OFF) +TAG=$(RQ_TAG) +OUTDIR=$(RQ_TR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(RQ_TR)/$(RQ_TAG).vcd \
	       --meta $(RQ_TR)/$(RQ_TAG).meta.csv --out $(RQ_TR)/$(RQ_TAG).npz
	$(if $(filter 1,$(ACC_KEEP_VCD)),,rm -f $(RQ_TR)/$(RQ_TAG).vcd)
	cd $(USCRIPTS) && $(PY) run_tvla.py --npz $(RQ_TR)/$(RQ_TAG).npz \
	       --plot $(RQ_PFX)_ --csv $(RQ_TR)/$(RQ_TAG)_summary.csv
	@$(call NAME,$(RQ_PFX))
	@find $(RQ_OUT) -type f -name '*.png' ! -name '*t-statistic.png' -delete
	@# ---- second-order TVLA (same dataset) ----
	$(PY) $(HERE)/$(SCRIPTS)/run_tvla_second_order.py --npz $(RQ_TR)/$(RQ_TAG).npz --compare \
	       --plot $(RQ_PFX2) --csv $(RQ_TR)/$(RQ_TAG)_tvla2.csv
	@$(call NAME,$(RQ_PFX2))
	@find $(RQ_OUT2) -type f -name '*.png' ! -name '*t-statistic.png' -delete
	@# ---- ADLA (same dataset) ----
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(RQ_TR)/$(RQ_TAG).npz --compare \
	       --plot $(RQ_PFXA) --csv $(RQ_TR)/$(RQ_TAG)_adla.csv
	@$(call NAME_AD,$(RQ_PFXA))
	@find $(RQ_OUTA) -type f -name '*.png' ! -name '*adla__statistic.png' -delete
	@rm -f $(RQ_TR)/$(RQ_TAG)_summary.csv $(RQ_TR)/$(RQ_TAG)_tvla2.csv $(RQ_TR)/$(RQ_TAG)_adla.csv
	@echo "plots:" && ls -1 $(RQ_PFX)__t-statistic.png $(RQ_PFX2)__t-statistic.png $(RQ_PFXA)__adla__statistic.png

# 2nd-order TVLA + ADLA on the EXISTING requantizer dataset (no re-simulation)
requant_2nd_adla:
	@test -f $(RQ_TR)/$(RQ_TAG).npz || { echo "  [FAIL] $(RQ_TR)/$(RQ_TAG).npz missing -- run 'make requant_tvla' first"; exit 1; }
	@mkdir -p $(RQ_OUT2) $(RQ_OUTA)
	$(PY) $(HERE)/$(SCRIPTS)/run_tvla_second_order.py --npz $(RQ_TR)/$(RQ_TAG).npz --compare \
	       --plot $(RQ_PFX2) --csv $(RQ_TR)/$(RQ_TAG)_tvla2.csv
	@$(call NAME,$(RQ_PFX2))
	@find $(RQ_OUT2) -type f -name '*.png' ! -name '*t-statistic.png' -delete
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(RQ_TR)/$(RQ_TAG).npz --compare \
	       --plot $(RQ_PFXA) --csv $(RQ_TR)/$(RQ_TAG)_adla.csv
	@$(call NAME_AD,$(RQ_PFXA))
	@find $(RQ_OUTA) -type f -name '*.png' ! -name '*adla__statistic.png' -delete
	@rm -f $(RQ_TR)/$(RQ_TAG)_tvla2.csv $(RQ_TR)/$(RQ_TAG)_adla.csv
	@echo "plots:" && ls -1 $(RQ_PFX2)__t-statistic.png $(RQ_PFXA)__adla__statistic.png

# ADLA only, on the EXISTING requantizer datasets
requant_adla:
	@mkdir -p $(RQ_OUTA)
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(RQ_TR)/$(RQ_TAG).npz --compare --plot $(RQ_PFXA)
	@$(call NAME_AD,$(RQ_PFXA))
	@find $(RQ_OUTA) -type f -name '*.png' ! -name '*adla__statistic.png' -delete
shuffle_adla:
	@mkdir -p $(SH_OUTA)
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(SH_TR)/$(SH_TAG).npz --compare --plot $(SH_PFXA)
	@$(call NAME_AD,$(SH_PFXA))
	@find $(SH_OUTA) -type f -name '*.png' ! -name '*adla__statistic.png' -delete

# Shuffled (unmasked) requantizer: shuffle_func, shuffle_tvla, shuffle_2nd_adla, shuffle_cpa.
SH_N       ?= 10000
SH_OFF     ?= 0
SH_INORDER ?= 0
SH_NTEST   ?= 300
SH_RTL   := $(SRC)/requantization_block.sv $(RTL_P)/requantize_shuffled.sv
SH_TB    := $(TB)/tb_tvla_requantize_shuffled.sv
SH_FTB   := $(SIM_P)/tb_func_requantize_shuffled.sv
SH_NAME  := requantize_shuffled$(if $(filter 0,$(SH_INORDER)),_ooo,)
SH_TAG   := $(SH_NAME)_act$(if $(filter 1,$(SH_OFF)),_shufoff,)
SH_TR    := $(HERE)/traces
SH_BASE  := $(SH_NAME)__target-act$(if $(filter 1,$(SH_OFF)),__shuffling-off,)
SH_OUT1  := $(HERE)/out/tvla_outputs/$(SH_NAME)/tvla_act
SH_OUT2  := $(HERE)/out/second_order_tvla_outputs/$(SH_NAME)/tvla_act
SH_OUTA  := $(HERE)/out/adla_outputs/$(SH_NAME)/tvla_act
SH_PFX1  := $(SH_OUT1)/$(SH_BASE)__1st-order
SH_PFX2  := $(SH_OUT2)/$(SH_BASE)__2nd-order
SH_PFXA  := $(SH_OUTA)/$(SH_BASE)

shuffle_func:
	@mkdir -p $(BUILD)
	@for f in $(SH_RTL) $(SH_FTB); do test -f $$f || { echo "  [FAIL] $$f missing"; exit 1; }; done
	$(IVERILOG) -g2012 -o $(BUILD)/tb_func_requantize_shuffled.vvp $(SH_RTL) $(SH_FTB)
	$(VVP) $(BUILD)/tb_func_requantize_shuffled.vvp +NTEST=$(SH_NTEST) +SEED=$(SEED)

shuffle_tvla:
	@mkdir -p $(BUILD) $(SH_TR) $(SH_OUT1) $(SH_OUT2) $(SH_OUTA)
	@for f in $(SH_RTL) $(SH_TB) $(UNP)/sca_capture.vh; do \
	  test -f $$f || { echo "  [FAIL] $$f missing"; exit 1; }; done
	$(IVERILOG) -g2012 -I $(UNP) -Ptb_tvla_requantize_shuffled.INORDER=$(SH_INORDER) \
	       -o $(BUILD)/tb_tvla_$(SH_NAME).vvp $(SH_RTL) $(SH_TB)
	$(VVP) $(BUILD)/tb_tvla_$(SH_NAME).vvp +NTRACES=$(SH_N) +SEED=$(SEED) +MODE=tvla \
	       +TVLA_TARGET=act +SHUF_OFF=$(SH_OFF) +VALLOG=1 +TAG=$(SH_TAG) +OUTDIR=$(SH_TR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(SH_TR)/$(SH_TAG).vcd \
	       --meta $(SH_TR)/$(SH_TAG).meta.csv --out $(SH_TR)/$(SH_TAG).npz
	$(if $(filter 1,$(ACC_KEEP_VCD)),,rm -f $(SH_TR)/$(SH_TAG).vcd)
	@# ---- 1st-order TVLA ----
	cd $(USCRIPTS) && $(PY) run_tvla.py --npz $(SH_TR)/$(SH_TAG).npz \
	       --plot $(SH_PFX1)_ --csv $(SH_TR)/$(SH_TAG)_summary.csv
	@$(call NAME,$(SH_PFX1))
	@find $(SH_OUT1) -type f -name '*.png' ! -name '*t-statistic.png' -delete
	@$(MAKE) --no-print-directory shuffle_2nd_adla SH_OFF=$(SH_OFF) SH_INORDER=$(SH_INORDER)
	@rm -f $(SH_TR)/$(SH_TAG)_summary.csv
	@echo "plots:" && ls -1 $(SH_PFX1)__t-statistic.png $(SH_PFX2)__t-statistic.png $(SH_PFXA)__adla__statistic.png

shuffle_2nd_adla:
	@test -f $(SH_TR)/$(SH_TAG).npz || { echo "  [FAIL] $(SH_TR)/$(SH_TAG).npz missing -- run 'make shuffle_tvla' first"; exit 1; }
	@mkdir -p $(SH_OUT2) $(SH_OUTA)
	@# ---- 2nd-order TVLA (same dataset) ----
	$(PY) $(HERE)/$(SCRIPTS)/run_tvla_second_order.py --npz $(SH_TR)/$(SH_TAG).npz --compare \
	       --plot $(SH_PFX2) --csv $(SH_TR)/$(SH_TAG)_tvla2.csv
	@$(call NAME,$(SH_PFX2))
	@find $(SH_OUT2) -type f -name '*.png' ! -name '*t-statistic.png' -delete
	@# ---- ADLA (same dataset) ----
	cd $(USCRIPTS) && $(PY) run_adla.py --npz $(SH_TR)/$(SH_TAG).npz --compare \
	       --plot $(SH_PFXA) --csv $(SH_TR)/$(SH_TAG)_adla.csv
	@$(call NAME_AD,$(SH_PFXA))
	@find $(SH_OUTA) -type f -name '*.png' ! -name '*adla__statistic.png' -delete
	@rm -f $(SH_TR)/$(SH_TAG)_tvla2.csv $(SH_TR)/$(SH_TAG)_adla.csv

# ---- correlation (CPA) view of the shuffled requantizer ----
SH_OUTC  := $(HERE)/out/cpa_outputs/$(SH_NAME)/tvla_act
SH_PFXC  := $(SH_OUTC)/$(SH_BASE)

shuffle_cpa:
	@mkdir -p $(BUILD) $(SH_TR) $(SH_OUTC)
	@for f in $(SH_RTL) $(SH_TB) $(UNP)/sca_capture.vh $(HERE)/$(SCRIPTS)/run_cpa_shuffle.py; do \
	  test -f $$f || { echo "  [FAIL] $$f missing"; exit 1; }; done
	$(IVERILOG) -g2012 -I $(UNP) -Ptb_tvla_requantize_shuffled.INORDER=$(SH_INORDER) \
	       -o $(BUILD)/tb_tvla_$(SH_NAME).vvp $(SH_RTL) $(SH_TB)
	$(VVP) $(BUILD)/tb_tvla_$(SH_NAME).vvp +NTRACES=$(SH_N) +SEED=$(SEED) +MODE=tvla \
	       +TVLA_TARGET=act +SHUF_OFF=$(SH_OFF) +VALLOG=1 +TAG=$(SH_TAG) +OUTDIR=$(SH_TR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(SH_TR)/$(SH_TAG).vcd \
	       --meta $(SH_TR)/$(SH_TAG).meta.csv --out $(SH_TR)/$(SH_TAG).npz
	$(if $(filter 1,$(ACC_KEEP_VCD)),,rm -f $(SH_TR)/$(SH_TAG).vcd)
	@$(MAKE) --no-print-directory shuffle_cpa_only SH_OFF=$(SH_OFF) SH_INORDER=$(SH_INORDER)

# correlation analysis only, on the dataset of the last shuffle_cpa / shuffle_tvla run
SH_MODELS ?= acc prod hd_acc hd_prod
shuffle_cpa_only:
	@test -f $(SH_TR)/$(SH_TAG).npz -a -f $(SH_TR)/$(SH_TAG)_values.csv || \
	  { echo "  [FAIL] $(SH_TR)/$(SH_TAG).npz or _values.csv missing -- run 'make shuffle_cpa' first"; exit 1; }
	@mkdir -p $(SH_OUTC)
	@for m in $(SH_MODELS); do \
	  $(PY) $(HERE)/$(SCRIPTS)/run_cpa_shuffle.py --npz $(SH_TR)/$(SH_TAG).npz \
	       --values $(SH_TR)/$(SH_TAG)_values.csv --model $$m \
	       --plot $(SH_PFXC)__model-$$m --csv $(SH_PFXC)__model-$$m__cpa.csv > /dev/null || exit 1; \
	  echo "  model $$m done"; done
	@echo "plots:" && ls -1 $(SH_OUTC)/*.png

# Array-size sweep (weights as the secret): 1st / 2nd-order TVLA and ADLA of the unprotected and the
# weight-masked array at SWEEP_SIZES -> out/array_size_sweep_plots/<design>_<n>x<n>_<test>.png + summary plots
SWEEP_SIZES ?= 2 3 4 5 6 7 8
SWEEP_N     ?= 10000
SW_ACC      ?= protected
SZ          ?= 4
SWEEP_PLOTS := $(HERE)/$(OUT)/array_size_sweep_plots
SW_DIR       = $(HERE)/$(BUILD)/sweep_$(SW_ACC)_$(SZ)x$(SZ)
SW_BASE      = $(SWEEP_PLOTS)/$(SW_ACC)_$(SZ)x$(SZ)
SW_SRC_unprotected := $(SRC)/multiplier.sv $(SRC)/processing_element.sv $(SRC)/systolic_array.sv
SW_TB_unprotected  := $(UNP)/tb/tb_tvla_array.sv
SW_TOP_unprotected := tb_tvla_array
SW_NAME_unprotected := Unprotected
SW_SRC_protected   := $(SRC)/multiplier.sv $(RTL_P)/systolic_array_wmask_shared.sv
SW_TB_protected    := $(HERE)/$(TB)/tb_tvla_wmask_shared_array.sv
SW_TOP_protected   := tb_tvla_wmask_shared_array
SW_NAME_protected  := Protected (weight-masked, wmask_shared)
sweep_one:
	@rm -rf $(SW_DIR); mkdir -p $(SWEEP_PLOTS) $(SW_DIR)
	@set -e; T=$(SW_TOP_$(SW_ACC)); \
	echo "=== $(SW_ACC) $(SZ)x$(SZ), N=$(SWEEP_N)"; \
	$(IVERILOG) -g2012 -I $(UNP) -I $(HERE)/$(TB) -P$$T.ROWS=$(SZ) -P$$T.COLS=$(SZ) \
	    -o $(SW_DIR)/sim.vvp $(SW_SRC_$(SW_ACC)) $(SW_TB_$(SW_ACC)); \
	bash $(USCRIPTS)/sim_to_npz.sh $(SW_DIR)/sweep $(PY) $(VVP) $(SW_DIR)/sim.vvp +NTRACES=$(SWEEP_N) +SEED=$(SEED) \
	    +MODE=tvla +TVLA_TARGET=wt $(FIXARGS) +TAG=sweep +OUTDIR=$(SW_DIR); \
	export PLOT_TITLE_SUFFIX="$(SW_NAME_$(SW_ACC)) design - $(SZ)x$(SZ) systolic array (N=$(SWEEP_N) traces)"; \
	cd $(USCRIPTS); \
	$(PY) run_tvla.py --npz $(SW_DIR)/sweep.npz --plot $(SW_DIR)/p1 --csv $(SW_DIR)/s1.csv; \
	$(PY) $(HERE)/$(SCRIPTS)/run_tvla_second_order.py --npz $(SW_DIR)/sweep.npz --compare \
	    --plot $(SW_DIR)/p2 --csv $(SW_DIR)/s2.csv; \
	$(PY) run_adla.py --npz $(SW_DIR)/sweep.npz --plot $(SW_DIR)/pa --csv $(SW_DIR)/sa.csv; \
	cp $(SW_DIR)/p1_t.png $(SW_BASE)_first_order_tvla_t_statistic.png; \
	cp $(SW_DIR)/p2_t.png $(SW_BASE)_second_order_tvla_t_statistic.png; \
	cp $(SW_DIR)/pa_adla.png $(SW_BASE)_adla_statistic.png

sweep_plot:
	@rm -f $(BUILD)/sweep_metrics.csv
	@for z in $(SWEEP_SIZES); do for a in unprotected protected; do d=$(HERE)/$(BUILD)/sweep_$${a}_$${z}x$$z; \
	  $(PY) $(SCRIPTS)/sweep_summary.py collect --metrics $(BUILD)/sweep_metrics.csv --acc $$a --size $$z \
	    --t1 $$d/s1.csv --t2 $$d/s2.csv --adla $$d/sa.csv || exit 1; done; done
	$(PY) $(SCRIPTS)/sweep_summary.py plot --metrics $(BUILD)/sweep_metrics.csv --outdir $(SWEEP_PLOTS) --n $(SWEEP_N)

array_sweep:
	@for z in $(SWEEP_SIZES); do for a in unprotected protected; do \
	  $(MAKE) --no-print-directory sweep_one SW_ACC=$$a SZ=$$z || exit 1; done; done
	$(MAKE) --no-print-directory sweep_plot

.PHONY: adla_rerun acc_adla acc_sensitivity_adla requant_adla shuffle_adla sweep_one sweep_plot array_sweep
