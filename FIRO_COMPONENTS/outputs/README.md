# FIRO design alternatives

Open [index.html](index.html) locally. Each allocation percentage links to
reservoir plots, a downstream constraint table and the WAT elevation CSV.
Keep the fixed and scaled subfolders with the index for offline use.

## How the allowances work

Both sets reserve the joint seven-day evacuation limit of 57.72 KAF for
Lookout Point and Hills Creek, split by conservation storage (11.12% each).
The remaining nine reservoirs share the balance of Salem's 229.01 KAF
in proportion to their conservation storage (15.95% each). This redistributes
the approximately 16.90 KAF that the pair cannot use. Calculations use
unrounded values from the current MAX_FIRO_SPACE inputs.

- **FXFIRO** keeps these allowances for all eight components.
- **SCFIRO** starts with the same allowances. For C, E, I, J and K, increase
  the common percentage on a 0.01 percentage point grid, holding the pair
  fixed and capping individual reservoirs at their physical limits. For each
  reservoir select the largest storage-days curve within its allowance.
  Stop before the first daily violation at any control point or the pair.
  Whole-day shifts can prevent an exact match to Salem's limit.
  A and M fill Salem at the initial rate. H only uses Lookout Point, Green
  Peter and Detroit. Even their combined caps fall below Salem. The scaled
  H rate shown is the last participating reservoir's cap (Green Peter).
  H curves are fitted directly to their assigned allowances in both sets.

[Allowances](allowances.csv) reports actual caps and achieved peaks by project.
[Constraints](constraints.csv) reports maximum same-day sums of additional
storage above the rule curve. [Comparison](comparison.csv) summarizes Salem
utilization. These are unrouted design checks on a non-leap calendar. They
do not establish simulated storage or operational evacuation performance.

## Rebuild and install

From the repository root with the FIRO Python dependencies installed, run

```sh
python FIRO_COMPONENTS/conservation_shares.py
python -m unittest discover -s FIRO_COMPONENTS/tests -p test_conservation_shares.py
```

Close WAT and substitute the actual watershed directory for WATERSHED.
The existing installer registers alternatives on ALL_D / POR_1935-2019.
It preserves conflicting files and backs up the study before changing registrations.

```sh
python FIRO_COMPONENTS/install_progressive_wat.py WATERSHED FIRO_COMPONENTS/outputs/fixed --fixed
python FIRO_COMPONENTS/install_progressive_wat.py WATERSHED FIRO_COMPONENTS/outputs/scaled --scaled
```

Keep NOFIRO for baseline comparisons. These commands add new registrations
and leave old study runs intact. Verify the selected curve paths in each
compute report before comparison. Existing WAT_ANALYSIS reports describe
historical runs only. Earlier design files are under legacy/. The archived
SSFIRO H export was empty and should not be used as a corrected H design.

## Switch a closed study to both current sets

To retire earlier registrations while installing both sets, use this command
instead of the two additive commands above. Substitute the study directory
containing the matching .sty file. Omit `--preview` to apply the plan.

```sh
python FIRO_COMPONENTS/install_progressive_wat.py WATERSHED --replace-generated --preview
```

Only PGFIRO, SSFIRO and OSFIRO cases A, C, E, H, I, J, K and M with the
expected POR_1935-2019 registration trio and standard curve override qualify.
A partial registration, conflicting file, extra registered simulation for the
same alternative or changed override stops the switch. The installer backs up
the .sty beside the study before replacing it. To revert the registrations,
close WAT and restore that backup to the original .sty path. Companion files
and historical results stay on disk. Other registrations, including any
existing NOFIRO baseline and template cases, are retained.
