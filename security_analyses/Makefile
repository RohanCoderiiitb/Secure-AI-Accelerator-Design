# Everything that has to be repeated after the mask-seed and ADLA fixes, in one command:
#   make rerun JOBS=32        (run again after an interruption: finished steps are skipped)
# Optional first: 'make smoke' runs the same chain with a few traces in a separate folder.

SHELL := /bin/bash -o pipefail
JOBS      ?= 32
RTL_JOBS  ?= $(shell echo $$(( $(JOBS) > 3 ? $(JOBS) / 2 : 1 )))
GL_N      ?= 40000
RTL_N     ?= 10000
BLOCK_N   ?= 2000
SEED      ?= 1
NULL      ?= 0
INDEP     ?= 1
INDEP_NULL ?= 0
UNMASKED  ?= 1
UNMASKED_ACTS ?= random
RTL_BUILDS  ?= unprotected both
SWEEP_SIZES ?= 2 3 4 5 6 7 8
SENS_TRIALS ?= 200
GLS_ARGS  ?=
PY        ?= python3

HERE := $(patsubst %/,%,$(abspath $(dir $(lastword $(MAKEFILE_LIST)))))
ST   := $(HERE)/rerun_logs
OLD  := $(HERE)/old_results
MU   := $(MAKE) --no-print-directory -C $(HERE)/unprotected SEED=$(SEED)
MP   := $(MAKE) --no-print-directory -C $(HERE)/protected SEED=$(SEED) SENS_TRIALS=$(SENS_TRIALS)
MG   := $(MAKE) --no-print-directory -C $(HERE)/gls_sdf BUILD=both JOBS=$(JOBS) SEED=$(SEED) NTRACES=$(GL_N) \
        SENS_TRIALS=$(SENS_TRIALS) SENS_AD_TRIALS=$(SENS_TRIALS) $(GLS_ARGS)

MI   := $(subst BUILD=both,BUILD=indep,$(MG))
# only one activation case for the unmasked design: its name is left out of files and titles
MX   := $(subst BUILD=both,BUILD=unprotected,$(MG)) ACTS_IN_NAME=$(if $(word 2,$(UNMASKED_ACTS)),1,0)

.PHONY: gate_unmasked gate_indep help rerun preflight backup rtl gate summary smoke
.DELETE_ON_ERROR:
help:
	@sed -n '1,3p' $(HERE)/Makefile | cut -c3-

# order: setup, gate level, then RTL; masked_act_array (about 6 s per trace, one core) runs beside them
# a failed part is reported and the other part still runs
rerun: preflight
	@$(MAKE) --no-print-directory $(ST)/gate_setup.done
	@$(if $(filter 1,$(INDEP)),$(MAKE) --no-print-directory $(ST)/indep_setup.done || echo "  [WARN] independent-mask setup failed - see above")
	@$(MAKE) --no-print-directory backup
	@$(MAKE) --no-print-directory $(ST)/rtl_act_masked_array.done & \
	 $(MAKE) --no-print-directory gate || echo "  [WARN] a gate-level step failed, see above; going on with the RTL part"; \
	 $(MAKE) --no-print-directory -k -j$(RTL_JOBS) rtl || echo "  [WARN] an RTL step failed, see above"; \
	 wait
	@$(if $(filter 1,$(UNMASKED)),$(MAKE) --no-print-directory gate_unmasked || echo "  [WARN] the unmasked gate-level part failed - see above")
	@$(MAKE) --no-print-directory summary

# ---------------------------------------------------------------- checks before anything long starts
preflight:
	@mkdir -p $(ST)
	@for t in iverilog vvp $(PY); do command -v $$t > /dev/null || { echo "  [FAIL] $$t not found"; exit 1; }; done
	@$(PY) -c "import numpy, matplotlib" || { echo "  [FAIL] numpy and matplotlib are needed"; exit 1; }
	@test -f $(ST)/selftest.done || { echo "=== self-tests of the analysis code (log: rerun_logs/selftest.log)"; \
	  { $(PY) $(HERE)/unprotected/scripts/adla.py && $(PY) $(HERE)/gls_sdf/scripts/glitch_sensitivity.py --self-test; } \
	  > $(ST)/selftest.log 2>&1 && touch $(ST)/selftest.done || { tail $(ST)/selftest.log; exit 1; }; }
	@free=$$(df -Pk $(HERE) | awk 'NR==2 {print int($$4/1048576)}'); echo "  free disk space: $$free GB"; \
	 test $$free -ge 15 || { echo "  [FAIL] at least 15 GB are needed"; exit 1; }
	@$(MG) check_build

# old results are moved away, not deleted; nothing is moved before the checks above have passed
backup:
	@test -f $(ST)/backup.done || { echo "=== moving the old results to $(OLD)"; \
	  cd $(HERE); for d in unprotected/out/adla_outputs protected/out/adla_outputs protected/out/array_size_sweep_plots \
	      gls_sdf/glitch_outputs gls_sdf/glitch_traces; do \
	    if [ -e $$d ]; then mkdir -p $(OLD)/$$(dirname $$d) && mv $$d $(OLD)/$$(dirname $$d)/ || exit 1; fi; done; \
	  touch $(ST)/backup.done; }

# one step = one log + one .done file; $(1) name, $(2) steps needed first, $(3) command
define step
$(ST)/$(1).done: $(foreach d,$(2),$(ST)/$(d).done)
	@echo "[$$$$(date '+%d %b %H:%M')] start    $(1)"
	@{ $(3); } > $(ST)/$(1).log 2>&1 && touch $$@ && echo "[$$$$(date '+%d %b %H:%M')] finished $(1)" \
	  || { echo "[$$$$(date '+%d %b %H:%M')] FAILED   $(1), end of rerun_logs/$(1).log:"; tail -8 $(ST)/$(1).log; exit 1; }
endef

# ---------------------------------------------------------------- RTL (pre-silicon): ADLA everywhere
# complete accelerator, both activation cases
$(foreach b,$(RTL_BUILDS),$(foreach a,random fixed,\
  $(eval $(call step,rtl_$(b)_$(a),,$(MP) acc_adla ABUILD=$(b) ACTS=$(a) ACC_TRACES=$(RTL_N)))\
  $(eval RTL += rtl_$(b)_$(a))))
# mask-generator experiment: normal, zero, frozen, replayed masks
$(foreach n,0 1 2 3,\
  $(eval $(call step,rtl_arm$(n),,$(MP) acc_adla ABUILD=both ACTS=random ARM=$(n) SALT=0 ACC_TRACES=$(RTL_N)))\
  $(eval RTL += rtl_arm$(n)))
# ADLA sensitivity on the RTL traces
$(foreach a,random fixed,\
  $(eval $(call step,rtl_sens_$(a),rtl_both_$(a),$(MP) acc_sensitivity_adla ABUILD=both ACTS=$(a)))\
  $(eval RTL += rtl_sens_$(a)))
# stand-alone protected blocks
$(eval $(call step,rtl_act_masked_pe,,$(MP) adla_rerun DUT=masked_act_pe TARGET=act N=$(BLOCK_N) TTD=0))
# (its traces are not affected by the fixes: they are reused when this machine still has SLOW_N of them)
SLOW_N ?= $(RTL_N)
SLOW   := protected/traces/masked_act_array5x5_act.npz
$(eval $(call step,rtl_act_masked_array,,if $(PY) -c "import numpy; assert len(numpy.load('$(HERE)/$(SLOW)')['labels']) == $(SLOW_N)" 2> /dev/null; \
  then echo "reusing $(SLOW)"; $(MP) adla DUT=masked_act_array TARGET=act; \
  else $(MP) adla_rerun DUT=masked_act_array TARGET=act N=$(SLOW_N); fi))
$(eval $(call step,rtl_wt_masked_array,,$(MP) adla_rerun DUT=wmask_shared_array TARGET=wt N=$(RTL_N)))
RTL += rtl_act_masked_pe rtl_wt_masked_array
# unprotected blocks
$(foreach d,mult pe psum maxpool requantize array,\
  $(eval $(call step,rtl_block_$(d),,$(MU) adla_rerun DUT=$(d) TARGET=act N=$(BLOCK_N)))\
  $(eval RTL += rtl_block_$(d)))
$(foreach m,1 2 3,\
  $(eval $(call step,rtl_block_act$(m),,$(MU) adla_rerun DUT=act ACT_MODE=$(m) TARGET=act N=$(BLOCK_N)))\
  $(eval RTL += rtl_block_act$(m)))
# array-size sweep
SWP := $(foreach z,$(SWEEP_SIZES),$(foreach a,unprotected protected,rtl_sweep_$(a)_$(z)))
$(foreach z,$(SWEEP_SIZES),$(foreach a,unprotected protected,\
  $(eval $(call step,rtl_sweep_$(a)_$(z),,$(MP) sweep_one SW_ACC=$(a) SZ=$(z) SWEEP_N=$(RTL_N)))))
$(eval $(call step,rtl_sweep_plot,$(SWP),$(MP) sweep_plot SWEEP_SIZES="$(SWEEP_SIZES)" SWEEP_N=$(RTL_N)))
RTL += $(SWP) rtl_sweep_plot
# benches not in the repository: ADLA is only possible if their traces are still on this machine
PT := $(HERE)/protected/traces
OLDBENCH :=
ifneq ($(wildcard $(PT)/requantize_masked_act.npz),)
  $(eval $(call step,rtl_requantize_masked,,$(MP) requant_adla))
  OLDBENCH += rtl_requantize_masked
endif
ifneq ($(wildcard $(PT)/requantize_shuffled_ooo_act.npz),)
  $(eval $(call step,rtl_requantize_shuffled,,$(MP) shuffle_adla))
  OLDBENCH += rtl_requantize_shuffled
endif
ifneq ($(wildcard $(PT)/requantize_shuffled_ooo_act_shufoff.npz),)
  $(eval $(call step,rtl_requantize_shuffled_off,,$(MP) shuffle_adla SH_OFF=1))
  OLDBENCH += rtl_requantize_shuffled_off
endif
RTL += $(OLDBENCH)
rtl: $(RTL:%=$(ST)/%.done)

# ---------------------------------------------------------------- gate level (glitches), BUILD=both
# netlist, delays, comparison with RTL, then all JOBS simulations checked for different masks
$(ST)/gate_setup.done:
	@{ $(MG) all && $(MG) check_seeds; } 2>&1 | tee $(ST)/gate_setup.log && touch $@
$(ST)/gate_traces_%.done: $(ST)/gate_setup.done
	@$(MG) traces MODE=tvla ACTS=$* 2>&1 | tee $(ST)/gate_traces_$*.log && touch $@
$(ST)/gate_analyses_%.done: $(ST)/gate_traces_%.done
	@$(MG) analyses MODE=tvla ACTS=$* 2>&1 | tee $(ST)/gate_analyses_$*.log && touch $@
$(ST)/gate_sens_%.done: $(ST)/gate_traces_%.done
	@$(MG) glitch_sensitivity MODE=tvla ACTS=$* 2>&1 | tee $(ST)/gate_sens_$*.log && touch $@
$(ST)/gate_null.done: $(ST)/gate_setup.done
	@{ $(MG) traces MODE=null ACTS=random && $(MG) analyses MODE=null ACTS=random; } 2>&1 | tee $(ST)/gate_null.log && touch $@
# independent-mask design (one mask per PE): the same steps with its own netlist
$(ST)/indep_setup.done:
	@mkdir -p $(ST)
	@{ $(MI) all && $(MI) check_seeds; } 2>&1 | tee $(ST)/indep_setup.log && touch $@
$(ST)/indep_traces_%.done: $(ST)/indep_setup.done
	@$(MI) traces MODE=tvla ACTS=$* 2>&1 | tee $(ST)/indep_traces_$*.log && touch $@
$(ST)/indep_analyses_%.done: $(ST)/indep_traces_%.done
	@$(MI) analyses MODE=tvla ACTS=$* 2>&1 | tee $(ST)/indep_analyses_$*.log && touch $@
$(ST)/indep_sens_%.done: $(ST)/indep_traces_%.done
	@$(MI) glitch_sensitivity MODE=tvla ACTS=$* 2>&1 | tee $(ST)/indep_sens_$*.log && touch $@
$(ST)/indep_null.done: $(ST)/indep_setup.done
	@{ $(MI) traces MODE=null ACTS=random && $(MI) analyses MODE=null ACTS=random; } 2>&1 | tee $(ST)/indep_null.log && touch $@
gate_indep:
	@for s in indep_setup indep_traces_random indep_analyses_random indep_traces_fixed indep_analyses_fixed \
	          indep_sens_random indep_sens_fixed $(if $(filter 1,$(INDEP_NULL)),indep_null); do \
	  $(MAKE) --no-print-directory $(ST)/$$s.done || exit 1; done

# unmasked accelerator, last: no mask generators, so there is no mask check
$(ST)/unmasked_setup.done:
	@mkdir -p $(ST)
	@$(MX) all 2>&1 | tee $(ST)/unmasked_setup.log && touch $@
$(ST)/unmasked_traces_%.done: $(ST)/unmasked_setup.done
	@$(MX) traces MODE=tvla ACTS=$* 2>&1 | tee $(ST)/unmasked_traces_$*.log && touch $@
$(ST)/unmasked_analyses_%.done: $(ST)/unmasked_traces_%.done
	@$(MX) analyses MODE=tvla ACTS=$* 2>&1 | tee $(ST)/unmasked_analyses_$*.log && touch $@
gate_unmasked:
	@for a in $(UNMASKED_ACTS); do for s in traces analyses; do \
	  $(MAKE) --no-print-directory $(ST)/unmasked_$${s}_$$a.done || exit 1; done; done

.PRECIOUS: $(ST)/%.done
gate:
	@for s in gate_traces_random gate_analyses_random gate_traces_fixed gate_analyses_fixed \
	          gate_sens_random gate_sens_fixed; do \
	  $(MAKE) --no-print-directory $(ST)/$$s.done || exit 1; done
	@$(if $(filter 1,$(INDEP)),$(MAKE) --no-print-directory gate_indep || echo "  [WARN] the independent-mask part failed - see above")
	@$(if $(filter 1,$(NULL)),$(MAKE) --no-print-directory $(ST)/gate_null.done)

summary:
	@$(PY) $(HERE)/rerun_summary.py $(HERE) | tee $(ST)/SUMMARY.txt

# ---------------------------------------------------------------- short trial of the whole chain in a copy
SMOKE ?= $(HERE)/../../smoke_rerun
smoke:
	@rm -rf $(SMOKE) && mkdir -p $(SMOKE)
	@cd $(HERE)/.. && tar cf - --exclude='*.zip' --exclude='*.npz' --exclude='*.vcd' --exclude='*.vvp' --exclude=old_results \
	  --exclude=rerun_logs --exclude=traces --exclude=pdk source protected_designs security_analyses | tar xf - -C $(SMOKE)
	@$(MAKE) --no-print-directory -C $(SMOKE)/security_analyses rerun JOBS=2 RTL_JOBS=$(RTL_JOBS) GL_N=8 RTL_N=200 SLOW_N=10 \
	  BLOCK_N=200 SWEEP_SIZES="2 3" SENS_TRIALS=5 GLS_ARGS="CHECK_N=2 PDK_DIR=$(abspath $(HERE)/../pdk/freepdk-45nm) $(GLS_ARGS)"
	@echo "smoke run finished; $(SMOKE) can be deleted"
