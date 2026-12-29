# Designs for the timing check (timing/).
# Format: name | top module | RTL files (repo-relative) | parameter overrides
#
# The complete accelerator with the masked array and the masked requantizer, from
# protected_designs/complete_accelerator/shared_mask, with its RTL defaults: 5x5 array, WAVES=4,
# ACCW=19, MW=16, BW=32, DOM_REG=1, registered I/O; NRQ=1 (one shared masked
# requantizer core).

X=protected_designs/complete_accelerator/shared_mask

ACC_COMMON="$X/global_buffer.sv $X/sram_2p.sv $X/load_controller.sv $X/scratchpad.sv $X/address_generator.sv $X/multiplier.sv $X/activation_unit.sv $X/maxpool_unit.sv $X/bias_scale.sv"
ACC_BOTH="$ACC_COMMON $X/systolic_array_wmask_shared.sv $X/systolic_array_wmask_shares.sv $X/psum_accum_masked.sv $X/masking_gadgets.sv $X/requantize_masked.sv $X/rq_share_server.sv $X/top_protected.sv"

# Independent-mask accelerator, protected_designs/complete_accelerator/independent_mask, with
# a 5x5 array like the unprotected and shared-mask builds (RTL default 4x4, overridden),
# WAVES=4, ACCW=SHARE_W=32, MW=32 (RTL defaults); an independent mask per PE weight
# (mask_rng xorshift64* per column), two share multipliers per PE.
#   indep_mask_arr_psum : masked array + masked partial-sum accumulator (top_arr_psum.sv)
#   indep_mask_arr      : masked array only (top_arr_only.sv)
I=protected_designs/complete_accelerator/independent_mask
IND_COMMON="$I/multiplier_wt_masked.sv $I/mask_rng.sv $I/weight_splitter.sv $I/weight_masker.sv $I/processing_element_masked.sv $I/systolic_array_masked.sv $I/activation_unit.sv $I/maxpool_unit.sv $I/address_generator.sv $I/load_controller.sv $I/sram_2p.sv $I/scratchpad.sv $I/global_buffer.sv $I/requantization_block.sv"

# Unprotected accelerator (baseline): shared_mask/top.sv, same common files and
# RTL defaults as the shared-mask build (5x5, WAVES=4, ACCW=19, MW=16, BW=32).
ACC_UNPROT="$ACC_COMMON $X/processing_element.sv $X/systolic_array.sv $X/partial_sum_accumulators.sv $X/requantization_block.sv $X/top.sv"

DESIGNS=(
"acc_unmasked|flexnn_top|$ACC_UNPROT|"
"acc_both_masked_nrq1|flexnn_top_protected|$ACC_BOTH|NRQ=1"
"indep_mask_arr_psum|flexnn_top|$IND_COMMON $I/psum_accum_masked.sv $I/top_arr_psum.sv|ARRAY_ROWS=5 ARRAY_COLS=5"
"indep_mask_arr|flexnn_top|$IND_COMMON $I/partial_sum_accumulators.sv $I/top_arr_only.sv|ARRAY_ROWS=5 ARRAY_COLS=5"
)
