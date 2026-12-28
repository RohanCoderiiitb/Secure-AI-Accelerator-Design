# Shared-mask accelerator: functional checks here, TVLA flow in security_analyses/protected.
# Usage: make help

IVERILOG ?= iverilog
VVP      ?= vvp

HERE  := $(patsubst %/,%,$(abspath $(dir $(lastword $(MAKEFILE_LIST)))))
ROOT  := $(abspath $(HERE)/../../..)
SCA   := $(ROOT)/security_analyses/protected
BUILD := $(HERE)/build

SEED        ?= 1
NTEST       ?= 100
NBURST      ?= 300
NTILES      ?= 100
NRQ         ?= 1
ACC_TRACES  ?= 10000
ABUILD      ?= both
ACTS        ?= random

COMMON := $(addprefix $(HERE)/,multiplier.sv activation_unit.sv maxpool_unit.sv address_generator.sv \
            load_controller.sv sram_2p.sv scratchpad.sv global_buffer.sv bias_scale.sv)
UNPROT := $(addprefix $(HERE)/,processing_element.sv systolic_array.sv partial_sum_accumulators.sv \
            requantization_block.sv top.sv)
MASKED := $(addprefix $(HERE)/,systolic_array_wmask_shared.sv systolic_array_wmask_shares.sv \
            psum_accum_masked.sv masking_gadgets.sv requantize_masked.sv rq_share_server.sv \
            top_protected.sv top_protected_rq_only.sv top_protected_arr_only.sv)
ALL_RTL := $(COMMON) $(UNPROT) $(MASKED)
IV      := $(IVERILOG) -g2012 -I $(HERE)

.PHONY: help all lint func latency throughput tvla clean

help:
	@echo "make lint        elaborate the four builds (unprotected, arr, rq, both)"
	@echo "make func        masked builds against the unprotected one (NTEST, NRQ, SEED)"
	@echo "make latency     masked requantizer against the original (NBURST, SEED)"
	@echo "make throughput  back-to-back tiles, masked against unprotected (NTILES, NRQ, SEED)"
	@echo "make all         lint, func, latency, throughput"
	@echo "make tvla        one TVLA/ADLA run (ABUILD, ACTS, ACC_TRACES, NRQ, SEED), overwrites its results"

all: lint func latency throughput

$(BUILD):
	@mkdir -p $@

lint: | $(BUILD)
	@for t in flexnn_top flexnn_top_arr_masked flexnn_top_rq_masked flexnn_top_protected; do \
	  $(IV) -s $$t -o $(BUILD)/lint.vvp $(ALL_RTL) || exit 1; echo "  [ok] $$t"; done

func: | $(BUILD)
	@for v in PROT RQ_ONLY ARR_ONLY; do \
	  echo "=== tb_accel_func $$v"; \
	  $(IV) -D$$v -Ptb_accel_func.NRQ=$(NRQ) -o $(BUILD)/func_$$v.vvp $(ALL_RTL) $(HERE)/tb_accel_func.sv || exit 1; \
	  $(VVP) -n $(BUILD)/func_$$v.vvp +NTEST=$(NTEST) +SEED=$(SEED) || exit 1; done

latency: | $(BUILD)
	$(IV) -o $(BUILD)/latency.vvp $(addprefix $(HERE)/,requantization_block.sv masking_gadgets.sv \
	  requantize_masked.sv tb_requant_latency.sv)
	$(VVP) -n $(BUILD)/latency.vvp +NBURST=$(NBURST) +SEED=$(SEED)

throughput: | $(BUILD)
	$(IV) -Ptb_accel_throughput.NRQ=$(NRQ) -o $(BUILD)/throughput.vvp $(ALL_RTL) $(HERE)/tb_accel_throughput.sv
	$(VVP) -n $(BUILD)/throughput.vvp +NTILES=$(NTILES) +NBURST=$(NTILES) +SEED=$(SEED)

tvla:
	$(MAKE) -C $(SCA) acc_build ABUILD=$(ABUILD) ACTS=$(ACTS) ACC_TRACES=$(ACC_TRACES) ACC_NRQ=$(NRQ) SEED=$(SEED)

clean:
	rm -rf $(BUILD)
