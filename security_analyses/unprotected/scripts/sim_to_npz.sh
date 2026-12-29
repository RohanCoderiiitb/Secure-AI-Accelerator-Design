#!/bin/bash
# Simulate and build the power traces at the same time through a pipe, so no large VCD is stored.
# Usage: sim_to_npz.sh <prefix> <python> <vvp command...>   (the bench writes <prefix>.vcd and .meta.csv)
set -u
p=$1; py=$2; shift 2
here=$(cd "$(dirname "$0")" && pwd)
rm -f "$p.vcd" "$p.npz"; mkfifo "$p.vcd" || exit 1
"$py" "$here/vcd_power.py" --vcd "$p.vcd" --meta "$p.meta.csv" --out "$p.npz" & pid=$!
trap 'kill $pid 2>/dev/null; rm -f "$p.vcd"' EXIT
"$@" > "$p.sim.log" 2>&1 || { echo "  [FAIL] simulation, see $p.sim.log"; exit 1; }
if grep -q FATAL "$p.sim.log"; then grep FATAL "$p.sim.log"; exit 1; fi
wait $pid || { echo "  [FAIL] power traces of $p"; exit 1; }
trap - EXIT
rm -f "$p.vcd"
