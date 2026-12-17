# Storage-share FIRO alternatives

The eight SSFIRO cases pair with PGFIRO A, C, E, H, I, J, K and M. The
comparison uses the progressive study's conservation storage, project caps,
control-point capacities and membership, joint Lookout Point–Hills Creek limit,
and generic-year rule curves. Each shared limit is divided in proportion to
conservation storage across the full upstream roster. The smallest share or
local project cap sets each reservoir's daily ceiling. Unused shares stay
unused, including shares at reservoirs ineligible for H.

The selected curves preserve the existing component shapes. No eligible H
curve fits its fixed share, so SSFIRO_H supplies no static FIRO target
elevations. SSFIRO_M applies the fixed storage allowances wherever there is
headroom below MaxCon. An active Perfect Forecast Operations rule can still
affect any case, including H.

Open `index.html` for the component plots and accounting. The CSV tables
include the fixed share budgets, reservoir and control-point utilization,
and system KAF-days alongside the existing progressive alternatives.
From the repository root, regenerate with
`python FIRO_COMPONENTS/compare_storage_shares.py`.

Close WAT, then install from the repository root with
`python FIRO_COMPONENTS/install_progressive_wat.py WATERSHED FIRO_COMPONENTS/outputs/storage_shares --storage-shares`.
The installer uses FIRO_Test_FIROSpace as its template and registers distinct
names and DSS F-parts on ALL_D / POR_1935-2019. It reads the actual study in the
target watershed and backs up the study before registering the new cases.

Use the same effective PFO settings and refreshed model extracts for paired
PGFIRO and SSFIRO runs. Compare fresh outputs from both sets if the existing
PGFIRO runs predate the PFO integration or use different effective settings.
