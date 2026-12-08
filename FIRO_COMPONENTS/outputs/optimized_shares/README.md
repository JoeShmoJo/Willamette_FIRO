# Optimized storage-share FIRO alternatives

Use OSFIRO A, C, E, H, I, J, K and M for the paired comparison with PGFIRO.
The earlier SSFIRO cases retain the fixed-share curves for reference.

OSFIRO starts with the same conservation-storage shares as SSFIRO. For each
shape-preserving component, the best feasible curve inside each reservoir's
starting share establishes a reservoir-specific KAF-days floor. The shared
PGFIRO solver then maximizes the minimum retained fraction of locally feasible
curve area, followed by total KAF-days. It enforces the starting floors,
individual reservoir caps, downstream limits and the joint Lookout Point–Hills
Creek limit. The floors protect annual area and can allow a change to the
allocation on individual days. For M, the shared constant-offset progressive
filling routine starts from the storage shares and raises offsets where
capacity remains.

Open `index.html` for the plots and accounting. From the repository root,
regenerate with `python FIRO_COMPONENTS/compare_storage_shares.py --redistribute`.

With WAT closed, install with
`python FIRO_COMPONENTS/install_progressive_wat.py WATERSHED FIRO_COMPONENTS/outputs/optimized_shares --optimized-shares`.
The new cases use ALL_D and POR_1935-2019. Run both sets with refreshed extracts
and the same effective PFO settings.
