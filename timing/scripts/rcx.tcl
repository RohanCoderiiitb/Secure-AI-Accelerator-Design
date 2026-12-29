# Parasitic extraction from the DETAILED routes (OpenRCX) of a routed design.
#   OUT_DIR (with postroute.odb), RCX_RULES (OpenRCX rules file of the PDK)
# Writes postroute_rcx.spef; sta_postroute.tcl uses it in preference to the
# global-route estimate (postroute_<corner>.spef) that pnr.tcl writes.
# One RC corner: the rules file has one model (typical interconnect); the cell
# corner (fast / typ / slow) comes from the liberty file in OpenSTA.
set out $::env(OUT_DIR)
read_db $out/postroute.odb
define_process_corner -ext_model_index 0 X
extract_parasitics -ext_model_file $::env(RCX_RULES)
write_spef $out/postroute_rcx.spef
exit
