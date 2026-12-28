# Complete accelerator, two masking versions

Each folder is self-contained: common files (buffers, load controller, address generator, ...) are in both.
Run `make help` inside a folder.

| | `shared_mask/` | `independent_mask/` |
|---|---|---|
| Weight mask | one mask per row, shared by all PEs of the row | an independent mask per PE |
| Second share | one shadow column | a second multiplier in every PE |
| Share width | 19 bits | 32 bits |
| Requantizer | masked | not masked |
| Builds | `top.sv` (unprotected), `top_protected_arr_only.sv`, `top_protected_rq_only.sv`, `top_protected.sv` (both) | `top_arr_only.sv`, `top_arr_psum.sv` (array + accumulator) |
| Used by | `security_analyses/protected`, `security_analyses/gls_sdf`, `timing` | its own Makefile |

`independent_mask/` comes from the branch `countermeasures_utkarsh` (commit `61172e6`, folders `protect_only_array` and
`protect_array_acc`); only the tops and testbenches were renamed. The common files of the two folders are
**not identical**: the shared-mask versions were changed later (registered I/O, 100 MHz timing closure), so area, latency
and leakage of the two versions are not like for like.
