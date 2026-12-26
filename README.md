
## Audit Notes
- **Part D `cost_sum_mismatch` baseline (`:8000` / `rcm_pm`):** `pde--1065188274`, `pde--1491241055`, and `pde--1563826837` come from `sample-data/eob_bundle_bbuser29999.json` (`total: null`). `cms_adapter.py` overwrites costs from Part D adjudications and omits `lics_amt` (low-income subsidy) from the sum check, so these three flags are expected baseline fixtures rather than parser bugs.
