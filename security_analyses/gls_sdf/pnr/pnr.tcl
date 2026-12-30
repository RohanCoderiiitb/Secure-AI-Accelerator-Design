# pnr.tcl -- OpenROAD: make the Yosys netlist physically realistic for GLS.
#
# A raw Yosys netlist has no buffering: single gates drive thousands of
# inputs, and its delays are meaningless (paths of 40-140 ns on a 10 ns
# clock). This script places the cells, buffers/resizes high-fanout nets,
# builds the clock tree, repairs setup/hold, then routes the design (global +
# detailed) and extracts the wire parasitics from the detailed routes with
# OpenRCX. Wire capacitance sets the energy of every toggle and wire delay
# sets which glitches appear, so both come from the real routes, not from a
# placement estimate (which is ~0.1-0.5 ns optimistic on this PDK).
#
# Inputs (environment, set by the Makefile):
#   TECH_LEF CELL_LEF LIB NETLIST_IN TOP SDC OUT_DIR CORE_UTIL
#   RCX_RULES (OpenRCX rules; empty = wire RC estimated from the global routes)
#   THREADS   (detailed router threads, default 8)
# Outputs: $OUT_DIR/netlist_pnr.v   $OUT_DIR/pnr.spef   $OUT_DIR/pnr_timing.rpt
#          $OUT_DIR/route_drc.rpt   $OUT_DIR/pnr.odb

set out $::env(OUT_DIR)
set threads [expr {[info exists ::env(THREADS)] && $::env(THREADS) ne "" ? $::env(THREADS) : 8}]
set_thread_count $threads

read_lef     $::env(TECH_LEF)
read_lef     $::env(CELL_LEF)
read_liberty $::env(LIB)
read_verilog $::env(NETLIST_IN)
link_design  $::env(TOP)
read_sdc     $::env(SDC)

# cells the tools must not insert
foreach p {SDFF* TBUF* TINV* DLH* DLL* CLKGATE* ANTENNA* FILLCELL* WELLTAP*} {
    set c [get_lib_cells -quiet $p]
    if {[llength $c]} { set_dont_use $c }
}

# wire RC per unit length from the tech LEF (RPERSQ / CPERSQDIST)
set_wire_rc -signal -layer metal3
set_wire_rc -clock  -layer metal5

# floorplan: same utilisation idea as timing/scripts/pnr.tcl
initialize_floorplan -utilization $::env(CORE_UTIL) -aspect_ratio 1.0 -core_space 2.0 \
                     -site FreePDK45_38x28_10R_NP_162NW_34O
make_tracks
place_pins -hor_layers metal3 -ver_layers metal4

# PDN (metal1 follow-pin rails + metal4 straps, as timing/scripts/pnr.tcl), so
# the router sees the tracks the power grid takes. No power ports are written
# to the netlist.
add_global_connection -net VDD -inst_pattern {.*} -pin_pattern {^VDD$} -power
add_global_connection -net VSS -inst_pattern {.*} -pin_pattern {^VSS$} -ground
global_connect
set_voltage_domain -name CORE -power VDD -ground VSS
define_pdn_grid -name grid -voltage_domains CORE
add_pdn_stripe -grid grid -layer metal1 -width 0.17 -followpins
set core_w [ord::dbu_to_microns [[[ord::get_db_block] getCoreArea] dx]]
set strap_pitch [expr {double(round(min(56.0, max(10.0, $core_w / 4.0))))}]
add_pdn_stripe -grid grid -layer metal4 -width 0.48 -pitch $strap_pitch -offset 2
add_pdn_connect -grid grid -layers {metal1 metal4}
pdngen

# placement + design-rule repair (buffers on high-fanout nets, resizing)
global_placement -density 0.60
estimate_parasitics -placement
repair_design
detailed_placement

# clock tree
clock_tree_synthesis -root_buf CLKBUF_X3 -buf_list {CLKBUF_X1 CLKBUF_X2 CLKBUF_X3}
set_propagated_clock [all_clocks]
estimate_parasitics -placement
repair_design
repair_timing -setup -setup_margin 0.2
repair_timing -hold  -hold_margin  0.05 -setup_margin 0.2
detailed_placement
check_placement

# routing (as timing/scripts/pnr.tcl): global route, repair against the
# global-route parasitics, then detailed route. No fillers or well taps: they
# carry no signal and would only add empty instances to the GLS netlist.
set_global_routing_layer_adjustment metal2-metal3  0.5
set_global_routing_layer_adjustment metal4-metal10 0.25
set_routing_layers -clock  metal4-metal10
set_routing_layers -signal metal2-metal10
global_route -congestion_iterations 50
estimate_parasitics -global_routing
repair_design
repair_timing -setup -setup_margin 0.2
repair_timing -hold  -hold_margin  0.05 -setup_margin 0.2
detailed_placement
check_placement
global_route -congestion_iterations 50
detailed_route -output_drc $out/route_drc.rpt -verbose 0
set drc 0
if {[file exists $out/route_drc.rpt]} {
    set fh [open $out/route_drc.rpt]
    set drc [regexp -all {violation type} [read $fh]]
    close $fh
}
puts "\[pnr\] detailed routing: $drc DRC violations"

# wire parasitics from the detailed routes (OpenRCX); without rules, from the
# global routes with the tech-LEF layer RC
if {[info exists ::env(RCX_RULES)] && $::env(RCX_RULES) ne "" && [file exists $::env(RCX_RULES)]} {
    define_process_corner -ext_model_index 0 X
    extract_parasitics -ext_model_file $::env(RCX_RULES)
    write_spef $out/pnr.spef
    puts "\[pnr\] wire RC extracted from the detailed routes (OpenRCX)"
} else {
    estimate_parasitics -global_routing -spef_file $out/pnr.spef
    puts "\[pnr\] no RCX rules: wire RC estimated from the global routes"
}
write_db $out/pnr.odb
write_verilog $out/netlist_pnr.v
report_checks -path_delay max -digits 3  > $out/pnr_timing.rpt
report_checks -path_delay min -digits 3 >> $out/pnr_timing.rpt
report_wns >> $out/pnr_timing.rpt
report_tns >> $out/pnr_timing.rpt
exit
