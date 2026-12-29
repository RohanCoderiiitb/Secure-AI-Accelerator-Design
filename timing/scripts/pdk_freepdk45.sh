# PDK configuration: FreePDK45 + NanGate Open Cell Library (mflowgen ADK),
# from pdk/freepdk-45nm in this repository.
# Sourced by run_design.sh when PDK=freepdk45; every tool script reads these variables.
#
#   stdcells-bc.lib  (1.25 V,   0 C) : "fast" corner -- placement-time design-rule
#                                       repair, CTS, hold repair and STA
#   stdcells-wc.lib  (0.95 V, 125 C) : "slow" corner -- ABC mapping target, setup
#                                       repair and STA
#   stdcells.lib     (1.10 V,  25 C) : "typ" corner  -- STA only
#   rtk-tech.lef, stdcells.lef       : technology + cell abstracts
#
# Cell names and areas are identical in the three libraries. Capacitance unit is
# fF (gsclib045: pF), so the output load in constraints.sdc comes from OUT_LOAD.
# Wire RC during P&R (placement / global-route estimates for timing repair) comes
# from the per-layer RPERSQ / CPERSQDIST values in rtk-tech.lef (set_wire_rc).
# Sign-off parasitics are extracted from the detailed routes by OpenRCX
# (scripts/rcx.tcl) with timing/pdk_extras/freepdk45_rcx_patterns.rules: the
# nangate45 rules of OpenROAD-flow-scripts (Apache-2.0, same FreePDK45 10-metal
# stack; widths and sheet resistances identical to rtk-tech.lef).

PDK_DIR=${PDK_DIR:-$REPO/pdk/freepdk-45nm}
export PDK_NAME="FreePDK45 (NanGate Open Cell Library)"
export TECH_LEF=$PDK_DIR/rtk-tech.lef
export CELL_LEF=$PDK_DIR/stdcells.lef
export LIB_FAST=$PDK_DIR/stdcells-bc.lib
export LIB_SLOW=$PDK_DIR/stdcells-wc.lib
export LIB_TYP=$PDK_DIR/stdcells.lib
export LIB=$LIB_FAST        # cell port directions in Yosys, P&R design rules
# The tech LEF loads in TritonRoute as is, and the slow library's slew limit
# (0.5 ns default) needs no relaxing: no derived PDK files.
export ROUTER_TECH_LEF=$TECH_LEF
export LIB_SLOW_DRV=$LIB_SLOW
export RCX_RULES=${RCX_RULES:-$TIMING/pdk_extras/freepdk45_rcx_patterns.rules}
# Yosys adder architecture (+/choices/<name>.v): Kogge-Stone carry logic
export SYN_ADDER=${SYN_ADDER:-kogge-stone}

export SITE=FreePDK45_38x28_10R_NP_162NW_34O
# Scan flops, latches, tri-states, clock gates and physical-only cells are not
# wanted in a plain synthesised datapath. AOI211_X1 / OAI211_X1: hard-to-route
# pin access (excluded in OpenROAD-flow-scripts' nangate45 platform too).
export DONT_USE="SDFF* TBUF* TINV* TLAT* DLH* DLL* CLKGATE* ANTENNA* FILLCELL* WELLTAP* AOI211_X1 OAI211_X1"
export FILLERS="FILLCELL_X32 FILLCELL_X16 FILLCELL_X8 FILLCELL_X4 FILLCELL_X2 FILLCELL_X1"
export TIEHI_CELL="LOGIC1_X1 Z"
export TIELO_CELL="LOGIC0_X1 Z"
export BUF_CELL="BUF_X1 A Z"
export DRIVE_CELL=BUF_X2
export DRIVE_PIN=Z
export OUT_LOAD=5.0          # fF (same 5 fF as the GPDK045 flow's 0.005 pF)
export CTS_ROOT_BUF=CLKBUF_X3
export CTS_BUFS="CLKBUF_X1 CLKBUF_X2 CLKBUF_X3"
# Well taps (ADK: WELLTAP_X1 every 120 um)
export TAP_CELL=WELLTAP_X1
export TAP_DISTANCE=120

# Routing: odd metals horizontal, even metals vertical (tech LEF).
export PIN_HOR_LAYER=metal5
export PIN_VER_LAYER=metal6
export SIGNAL_LAYERS=metal2-metal10
export CLOCK_LAYERS=metal4-metal10
export GRT_ADJ_LOW="metal2-metal3"
export GRT_ADJ_HIGH="metal4-metal10"
export WIRE_RC_SIGNAL_LAYER=metal3
export WIRE_RC_CLOCK_LAYER=metal5
export RAIL_LAYER=metal1
export RAIL_WIDTH=0.17          # VDD/VSS follow-pin rail width in the cell LEF
export STRAP_LAYER=metal4
export STRAP_WIDTH=0.48
