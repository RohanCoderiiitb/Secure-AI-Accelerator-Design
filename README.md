# Secure-AI-Accelerator-Design

| Folder | Contents |
|---|---|
| `source/`, `sim/` | unprotected baseline RTL and its functional testbenches |
| `protected_designs/source/`, `sim/` | masked multipliers, PEs and arrays, and their testbenches |
| `protected_designs/complete_accelerator/` | full accelerator: `shared_mask/` and `independent_mask/` |
| `protected_designs/shuffled_requantizer/` | shuffled requantizer with its equivalence checks |
| `security_analyses/unprotected/` | TVLA, ADLA and QIF of the baseline; shared analysis scripts |
| `security_analyses/protected/` | the same analyses for the protected designs (RTL traces) |
| `security_analyses/gls_sdf/` | gate-level traces with glitches |
| `security_analyses/docs/` | method notes of the analysis scripts |
| `area_overhead_analysis/`, `timing/` | area and timing flows with results |
| `45_nm_PDK/` | PDK files |
| `archive/` | old snapshots |
