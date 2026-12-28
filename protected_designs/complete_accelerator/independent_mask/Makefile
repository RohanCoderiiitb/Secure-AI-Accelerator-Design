# Independent-mask (naive) accelerator: one fresh mask per PE weight, two multipliers per PE.
# Usage: make help

IVERILOG ?= iverilog
VVP      ?= vvp
PY       ?= python3

HERE     := $(patsubst %/,%,$(abspath $(dir $(lastword $(MAKEFILE_LIST)))))
ROOT     := $(abspath $(HERE)/../../..)
UNP      := $(ROOT)/security_analyses/unprotected
USCRIPTS := $(UNP)/scripts
PSCRIPTS := $(ROOT)/security_analyses/protected/scripts
BUILD    := $(HERE)/build
TR       := $(HERE)/traces
OUT      := $(HERE)/out

SEED    ?= 1
NTRACES ?= 2000
NCHECK  ?= 20
PERM    ?= 500
MASK_EN ?= 1
MODE    ?= tvla

# VARIANT: arr = masked array only, arr_psum = masked array + masked accumulator
VARIANT ?= arr_psum
COMMON  := $(addprefix $(HERE)/,multiplier_wt_masked.sv mask_rng.sv weight_splitter.sv weight_masker.sv \
             processing_element_masked.sv systolic_array_masked.sv activation_unit.sv maxpool_unit.sv \
             address_generator.sv load_controller.sv sram_2p.sv scratchpad.sv global_buffer.sv \
             requantization_block.sv)
SRC_arr      := $(addprefix $(HERE)/,partial_sum_accumulators.sv top_arr_only.sv)
SRC_arr_psum := $(addprefix $(HERE)/,psum_accum_masked.sv top_arr_psum.sv)
TB_arr       := $(HERE)/tb_tvla_arr_only.sv
TB_arr_psum  := $(HERE)/tb_tvla_arr_psum.sv
ifeq ($(TB_$(VARIANT)),)
  $(error VARIANT=$(VARIANT): use arr or arr_psum)
endif

VVPF := $(BUILD)/tb_$(VARIANT).vvp
TAG  := indep_$(VARIANT)_wt$(if $(filter null,$(MODE)),_null)$(if $(filter 0,$(MASK_EN)),_maskoff)
IV   := $(IVERILOG) -g2012 -I $(UNP)

.PHONY: help lint build func func_all tvla clean

help:
	@echo "make lint       elaborate both variants (arr, arr_psum)"
	@echo "make func       self-check of the masked array output (VARIANT, NCHECK, SEED)"
	@echo "make func_all   the same for both variants"
	@echo "make tvla       TVLA 1st/2nd order + ADLA (VARIANT, NTRACES, MODE=tvla|null, MASK_EN, PERM)"

lint:
	@mkdir -p $(BUILD)
	$(IV) -s flexnn_top -o $(BUILD)/lint.vvp $(COMMON) $(SRC_arr)
	$(IV) -s flexnn_top -o $(BUILD)/lint.vvp $(COMMON) $(SRC_arr_psum)

build:
	@mkdir -p $(BUILD) $(TR)
	$(IV) -o $(VVPF) $(COMMON) $(SRC_$(VARIANT)) $(TB_$(VARIANT))

func: build
	$(VVP) -n $(VVPF) +NTRACES=$(NCHECK) +SEED=$(SEED) +MODE=tvla +TVLA_TARGET=wt \
	  +TAG=check_$(VARIANT) +OUTDIR=$(BUILD) | tee $(BUILD)/check_$(VARIANT).log
	@rm -f $(BUILD)/check_$(VARIANT).vcd
	@grep -q "self-check: [1-9][0-9]* array outputs checked, 0 mismatches" $(BUILD)/check_$(VARIANT).log \
	  && echo "PASS $(VARIANT)" || { echo "FAIL $(VARIANT)"; exit 1; }

func_all:
	$(MAKE) --no-print-directory func VARIANT=arr
	$(MAKE) --no-print-directory func VARIANT=arr_psum

tvla: build
	@mkdir -p $(OUT)
	$(VVP) -n $(VVPF) +NTRACES=$(NTRACES) +SEED=$(SEED) +MODE=$(MODE) +TVLA_TARGET=wt \
	  +MASK_EN=$(MASK_EN) +TAG=$(TAG) +OUTDIR=$(TR)
	$(PY) $(USCRIPTS)/vcd_power.py --vcd $(TR)/$(TAG).vcd --meta $(TR)/$(TAG).meta.csv --out $(TR)/$(TAG).npz
	@rm -f $(TR)/$(TAG).vcd
	$(PY) $(USCRIPTS)/run_tvla.py --npz $(TR)/$(TAG).npz $(if $(filter null,$(MODE)),--null) \
	  --plot $(OUT)/$(TAG) --csv $(OUT)/tvla1_summary.csv
	@if [ -f $(OUT)/$(TAG)_t.png ]; then mv -f $(OUT)/$(TAG)_t.png $(OUT)/$(TAG)_tvla1.png; fi
	$(PY) $(PSCRIPTS)/run_tvla_second_order.py --npz $(TR)/$(TAG).npz $(if $(filter null,$(MODE)),--null,--compare) \
	  --plot $(OUT)/$(TAG) --csv $(OUT)/tvla2_summary.csv
	@if [ -f $(OUT)/$(TAG)_t.png ]; then mv -f $(OUT)/$(TAG)_t.png $(OUT)/$(TAG)_tvla2.png; fi
	$(PY) $(USCRIPTS)/run_adla.py --npz $(TR)/$(TAG).npz $(if $(filter null,$(MODE)),--null,--compare) \
	  --perm $(PERM) --plot $(OUT)/$(TAG) --csv $(OUT)/adla_summary.csv

clean:
	rm -rf $(BUILD) $(TR)
