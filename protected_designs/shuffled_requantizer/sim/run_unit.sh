#!/bin/bash
# usage: sim/run_unit.sh [plusargs...]   (uses ../source and the baseline RTL in <repo>/source)
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
REPO=$(cd "$ROOT/../.." && pwd)
B=$ROOT/build; mkdir -p $B
# the ORIGINAL requantizer, renamed so it can live next to the new `requantize`
sed 's/^module requantize #(/module requantize_orig #(/' ${ORIG_RQ:-$REPO/source/requantization_block.sv} > $B/requantize_orig.sv
iverilog -g2012 -o $B/unit.vvp $ROOT/sim/tb_requantize_equiv.sv $B/requantize_orig.sv \
    $ROOT/source/requantization_block.sv $ROOT/source/requantize_shuffled.sv $ROOT/source/requantize.sv
vvp $B/unit.vvp "$@"
