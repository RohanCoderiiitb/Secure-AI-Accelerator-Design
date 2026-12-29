#!/usr/bin/env bash
# Post-route area of the complete accelerators on FreePDK45, all with a 5x5 array:
# unmasked, shared mask, independent mask (array + psum accumulator, and array only;
# their RTL default is 4x4, overridden in timing/scripts/designs.sh).
#
# The accelerators are implemented by the timing-closure flow in timing/ (Yosys ->
# OpenROAD -> OpenRCX -> OpenSTA, 100 MHz at the fast, typ and slow corners), so the area here
# is the area of the timing-closed, routed design. This script
#   1. runs timing/scripts/run_design.sh for every design (skip with SKIP_PNR=1 to
#      reuse timing/results/freepdk45/<run>),
#   2. copies the small result files to results/<design>/,
#   3. attributes the routed area to RTL blocks (block_area.py),
#   4. tabulates (collect_metrics.py) and plots (plot_area.py).
# The block-level scripts of the earlier GPDK045 analysis (run_design.sh, synth.tcl,
# pnr.tcl, designs.sh, ...) are not used by this flow.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
REPO=$(dirname "$ROOT")
TRES=$REPO/timing/results/freepdk45
LEF=$REPO/pdk/freepdk-45nm/stdcells.lef

# design id | timing/ run | top RTL file
DESIGNS=(
"unmasked|acc_unmasked|top.sv"
"shared|acc_both_masked_nrq1|top_protected.sv"
"indep_arr_psum|indep_mask_arr_psum|top_arr_psum.sv"
"indep_arr|indep_mask_arr|top_arr_only.sv"
)

if [[ ${SKIP_PNR:-0} != 1 ]]; then
    for d in "${DESIGNS[@]}"; do
        IFS='|' read -r _ run _ <<< "$d"
        THREADS=${THREADS:-6} PDK=freepdk45 "$REPO/timing/scripts/run_design.sh" "$run" &
    done
    wait
fi

for d in "${DESIGNS[@]}"; do
    IFS='|' read -r id run top <<< "$d"
    src=$TRES/$run
    dst=$ROOT/results/$id
    mkdir -p "$dst"
    python3 "$HERE/block_area.py" "$src" "$LEF" "$top"
    cp "$src"/{postroute_metrics.txt,sta_metrics_fast.txt,sta_metrics_typ.txt,sta_metrics_slow.txt,sta_postroute_slow.rpt,synth_stat.rpt,report_cell_usage.rpt,scope_area.tsv} "$dst/"
    echo "timing/results/freepdk45/$run" > "$dst/SOURCE.txt"
done

python3 "$HERE/collect_metrics.py"
python3 "$HERE/plot_area.py"
