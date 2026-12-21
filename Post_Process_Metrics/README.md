# Post-processing metrics

## Fixed and scaled WAT analysis

From the repository root run
`python Post_Process_Metrics/scripts/process_fixed_scaled.py WATERSHED`.
Use the watershed directory containing runs and scripts. Leave its exported
CSV files and corresponding model report timestamps intact. The processor
requires all 16 FXFIRO and SCFIRO exports and NOFIRO, with a matching
alternative and a compute report within 120 seconds of each export.

* `scripts/` contains the analysis code, tests and report templates.
* `data/wat/<timestamp>/` captures exports, matched settings, curve inputs,
  the watershed minimum flow and withdrawal schedules, and a copy of
  `shared/common_data/Daily_Unreg.csv`. The schedules reflect the files
  present at processing time. Check that they have not changed since compute.
* `outputs/wat/<timestamp>/index.html` opens the offline report. Keep the
  report subfolders together when sharing it. Each run gets a fresh directory.

In each storage and outflow plot, select **Driest to wettest** to order
years by the same February–August Salem volume as the tables. Switching
order keeps the checked years. **Driest year** and **5 driest** replace
the selection. Incomplete flow seasons remain selectable at the end.
The plots use the archived Daily_Unreg.csv when available.

Reference tables live in `shared/common_data` at the repository root.
Project definitions come from `FIRO_COMPONENTS/data/01_projects_physical.csv`.
Keep run inputs, model metadata and local configuration with this analysis.

The Salem tables rank complete years by February 1 through August 31
unregulated volume at Salem, driest first. The reservoir and system tables
compare May 15, May 31 and September 1 storage against NOFIRO and include February–April
and May–August volumes. These tables retain deficits below MinCon before summing.
KAF change is FIRO minus NOFIRO. Percent change divides that difference by
the magnitude of NOFIRO and multiplies by 100. Zero baselines show a dash.
The tributary table counts target misses through
December 1, so its complete years can differ. Review the settings audit
before interpreting the changes.

The earlier [WAT report](../WAT_ANALYSIS/index.html) retains its original
inputs and source snapshot for historical comparisons.

## POR post-processing metrics

This provides a data audit, daily duration plots, and a first-pass comparison
across six purposes for the paired ResSim period-of-record snapshots. Ensemble
processing is deferred.
The folder currently tracked in Git is `Post_Process_Metrics` (mixed case).

## Run

On Windows, use the existing Conda `hydro13Nov2026` environment (Python 3.11).
From the repository root:

```powershell
cd 'C:\Projects\A_Recent_Projects\Willamette_FIRO_GIT'
conda activate hydro13Nov2026
python Post_Process_Metrics/scripts/inspect_por.py
```

To plot both cases from a local `simulation.dss`, pass its path:

```powershell
$dss = 'C:\Projects\A_Recent_Projects\JYTHON\NWP_Willamette_Master_2026_11_17_ReloadFix\rss\DAY_POR_Baseline_Proxy\simulation.dss'
python Post_Process_Metrics/scripts/inspect_por.py --simulation-dss $dss
if ($LASTEXITCODE -eq 0) {
    Invoke-Item Post_Process_Metrics/outputs/por_inventory/elevation_duration_plots.html
}
```

This selects the unique daily pool elevation F-parts ending in `-0` (Baseline)
and `-1` (Alternative). If there are multiple matches, use two explicit `--case`
arguments with the full F-parts and the same DSS path. Both cases share one
temporary copy, so the Windows temporary directory needs room for one copy of
the DSS file.

Add `--annual-overlays` to produce `annual_reservoir_overlays.html`. It stacks
an elevation pane over a flow pane at every reservoir, with daily traces from
all available water years aligned by month and day. Click a legend item to
toggle a case's pool elevations, inflows, outflows or rule curves, or to toggle
individual reference lines. Inflow starts hidden. Rule curves come from the
DSS, spillway crests from `BasicProjectData.csv`, and ramp elevations from
`boat_ramp_elevations.csv`. Big Cliff and Dexter have no crest elevation in the
bundled project data. `--project-data` accepts the same format from another run.

The water-year selector highlights one Baseline/Alternative pair with thicker
lines. Use the arrow buttons, or Up/Down with the selector focused, to step
through available years. **Selected year** and **All years** are independent
toggles and apply to all reservoirs on the page.

Supply `--firo-marker Baseline <marker.json>` and
`--firo-marker Alternative <marker.json>` with the matching active configuration
markers to plot case-specific target schedules. A configuration or receipt that
explicitly disables FIRO suppresses that case's line. Blank target days stay
blank. The schedule can still be gated by the daily operating zone. Without
markers the report labels the bundled schedule as a reference. Use
`--firo-targets <FIRO_SPACEConfig.csv>` to set a different reference.

Without arguments the script compares `data/Baseline.dss` and `data/Alternative.dss`, selecting the
`ALL_D-----0` F part explicitly in both files. File labels distinguish the cases;
the shared F part does not identify which operating alternative each represents.
Additional or different cases can be selected without editing the script:

```powershell
python Post_Process_Metrics/scripts/inspect_por.py --case Baseline Post_Process_Metrics/data/Baseline.dss ALL_D-----0 --case Alternative Post_Process_Metrics/data/Alternative.dss ALL_D-----0
```

Outputs are ignored under `outputs/por_inventory/`:

- Per-case catalogs of all DSS records, grouped across date blocks.
- `coverage.csv`: available dates, valid/missing day counts and descriptive
  statistics for daily pool elevation, inflow and outflow.
- `paired_daily_comparison.csv`: mean alternative-minus-baseline differences on
  dates valid in both cases, and paired day counts.
- `elevation_duration_plots.html`: one offline plot per reservoir, with
  Baseline and Alternative daily pool elevations in feet versus percent of
  time equaled or exceeded. Dashed horizontal lines show supplied boat-ramp
  elevations. Big Cliff has no ramp elevations in the supplied table.
- `duration_plots.html`: self-contained, offline daily elevation and outflow
  exceedance curves for each reservoir. Dashed lines on the elevation plots mark
  boat ramps from `shared/common_data/boat_ramp_elevations.csv`. Hover over a line for each
  case's percentage of valid days strictly above that elevation. Ramps at the
  same elevation share a line and are listed together. Each curve uses its own
  available days. Check coverage before comparing different periods. The ramp
  percentages use actual pool elevations for all available dates. The seasonal
  recreation metrics apply additional operating-rule criteria.
- `inputs.json`: labels, input paths and selected F parts.

The input files are copied to temporary storage before opening: HEC-DSS can
modify bookkeeping even when its reader requests read-only access. Daily ResSim
interval-end midnight stamps are shifted back one day. Confirm that convention
against the simulation before defining study windows. Read failures, overlapping
blocks and inconsistent units stop the audit rather than silently dropping data.
Both files' pool results currently span 1990-09-29 through 2000-09-30 inclusive:
3,655 valid daily values for each of three parameters at 13 reservoirs per case.
These files do not yet supply the intended 84-year coverage. Initial days may be
model lookback; the audit retains them and makes no claim that they are study days.

## Six-purpose comparison

For the local 1935–2019 simulation, select the shared DSS and requested years:

```powershell
python Post_Process_Metrics/scripts/compare_purposes.py --simulation-dss $dss --first-year 1935 --last-year 2019
if ($LASTEXITCODE -eq 0) {
    Invoke-Item Post_Process_Metrics/outputs/purpose_comparison_local/index.html
}
```

This uses the same `-0` Baseline and `-1` Alternative convention as the
elevation report. Each metric's plots show how many periods have complete paired
coverage. Water years run October 1 of the previous calendar year through
September 30. Recreation windows run February 1 through December 1 of the
labeled calendar year. If the DSS begins in January 1935, water year 1935 is
incomplete. The 2019 ramp season requires data through December 1, 2019.

If Windows denies access during the temporary DSS copy, the report generator
retries briefly. If access remains denied, wait for any ResSim compute to
finish and close any DSS viewer using the file before rerunning. Check source
read access and temporary-directory write access if the error persists.

Local DSS mode provides an elevation-only ramp screen, counting a ramp-day when
pool elevation is strictly above the ramp. Verified recreation ramp-days and
special-release counts require run-specific evidence. For those metrics, use
`--config` with matching model reports and FIRO evidence. Set both case
`dss` paths to the local file, enter each full `f_part`, and set
`first_year` and `last_year` to the intended window in that configuration.

To reproduce the bundled example with matching run evidence:

```powershell
python Post_Process_Metrics/scripts/compare_purposes.py
Invoke-Item Post_Process_Metrics/outputs/purpose_comparison/index.html
```

The command uses the paired cases and years in `data/recreation_config.json`.
Non-recreation metrics use complete paired water years 1991–2000 (October 1,
1990 through September 30, 2000), excluding the two leading audit days.
Recreation uses the configured season within each calendar year. All changes
are Alternative minus Baseline. Annual values are blank if an expected paired
date is missing. Recreation completeness is reported in the recreation tables.

| Purpose | First-pass comparison | Inputs still needed |
| --- | --- | --- |
| Flood Control | Peak daily routed flow and days above the three supplied flow thresholds at each listed control point. Special-release days use the study's strict outflow test at the applicable projects. | Impact information for flood damages. |
| Hydropower | Annual discharge volume through each of eight modeled powerplants, in acre-feet, is a throughput proxy. | Net head, efficiency, operating limits and generation or pricing data. |
| Recreation | Verified FIRO activation and reconstructed daily zone membership feed February 1–December 1 boat-ramp days by reservoir and system. | Confirm workbook/DSS vertical datum. |
| Water Quality | The 10th percentile of daily routed flow at Albany and Salem gives low-flow context. | Water temperature, dissolved oxygen, or a calibrated constituent model and applicable criteria. |
| Water Supply | Daily duration plots, water-year minimum and maximum, and Memorial Day and Labor Day storage in the main report's metric selector. | Approved usable-storage bounds, accounting, demand, and delivery. |
| ESA flow compliance | Reservoir outflow against a tributary BiOp schedule and against the saved Combined Min Trib request. Albany and Salem have a separate mainstem reference screen. | Verified run-specific ESA targets and compliance criteria. |

The flood test compares daily total pool outflow strictly above the named
`Flow-MAX` rule value when that rule is in the reconstructed operating-zone
stack. Hills Creek uses its corresponding `Max Evacuation Rate` rule. Big
Cliff, Dexter and Foster have no matching rule in the supplied stacks. A known
zone without the rule contributes zero special-release days. An unknown zone
or missing required outflow or limit leaves the day unknown. The rule output
and the corresponding model report must come from the same run.

The ESA reference screen counts days strictly below the Alternative's saved
model target at Albany and Salem. Zero target days are outside the comparison,
and missing target days make the year incomplete. Using one common reference
keeps the paired comparison on the same dates. The saved model target has no
verified ESA status for this analysis.

For tributaries, `--esa-minimums` selects a recurring `Month,Day` plus
reservoir-column BiOp minimum schedule in cfs. The bundled schedule covers
10 projects. Green Peter's schedule is checked against Foster outflow, following
the model checker. The separate combined-minimum metric uses each case's
`<reservoir>-Combined Min Trib/Flow-SPEC` request and that reservoir's
`Pool/Flow-OUT`. Days below target use the model-checker tolerance of 5 cfs
or 2% of target, whichever is larger. Missing targets and releases remain
unscored. Each reservoir metric has its own System panel. It counts a day once
when any assessed project has a shortfall and requires data for every assessed
project. Projects with no target data in either case are outside the system
count. The member list for each metric is in `provenance.json`. These are
modeled adherence screens.

Outputs under `outputs/purpose_comparison/` include an offline HTML report,
`annual_comparison.csv` with coverage and paired changes,
`daily_threshold_checks.csv` with rule or target inputs and event flags,
`provenance.json` with source hashes and DSS paths, and the existing recreation
reports in `recreation/`. Source DSS files are opened through temporary copies.

In the HTML report, choose a metric to see Baseline and Alternative box plots
first, followed by duration plots in the same location order. Each location
has its own y-axis. The system panel appears last where a system result is
available. Expand **Year-by-year change** to see paired differences.
The distributions use complete paired water years or recreation
seasons. For daily pool elevation duration curves, use the separate elevation
report described above.

`shared/common_data/flood_flow_thresholds.csv` holds editable action/bankfull, flood, and major
flood thresholds in cfs for the 11 control points, along with the corresponding
DSS routed-flow location names. Use `--flood-thresholds` to supply a separate
CSV with the same columns. **Flood Control / All threshold levels** shows
three grouped box-plot panels. Annual counts use daily flow strictly above each
threshold. The levels are cumulative, so a major-flood day can count in all
three. Each system count marks a calendar day once per threshold if any control
point exceeded that threshold. Days with missing data at a control point make
the system period incomplete. The report includes a copy of the thresholds used.

`SYSTEM` includes special-release reservoir-days across applicable projects,
total throughput across modeled powerplants, daily combined pool storage,
system threshold days and total seasonal ramp-days. The sum of plant throughput
can include the same water at successive plants. The annual system storage peak
is the highest daily sum for the water year. Memorial Day and Labor Day each
use one daily snapshot per year, summed across reservoirs for the system. Missing
member data make the system result incomplete.

The **Water Supply / Daily storage duration** view also plots daily combined storage relative
to a common zero. Zero is the lowest observed Baseline daily system total in
the complete paired conservation seasons. The default reference window is
February 1–December 1, inclusive. Override it with `--storage-season MM-DD MM-DD`
if the conservation season differs from the configured recreation season.
Both cases subtract the same value, including on days when the result is negative.
The daily duration curve uses paired days across the requested water years. The
dropdown option **Maximum combined storage relative to seasonal minimum** uses
one peak daily system total per complete water year. The reference is an
observed storage level. Approved usable-storage bounds are a separate input.

## Optional model metadata

Run `scripts/copy_model_metadata.ps1` in PowerShell. It copies configuration TXT/CSV
files and rule-stack JSON reports from the supplied local watershed into
`data/model_metadata/`, preserving paths and recording SHA256 hashes. It does not copy
DSS files or overwrite differing metadata. Review the copied alternative configs
for references to files outside the standard folders; those may need another copy.

The standard input table families read by `model_check` are FIRO space, minimum
flow, withdrawals, diversions, and Salem/Albany BiOp targets. Copying all CSVs in
the two standard configuration directories also captures alternative-specific
names without assuming the defaults are correct. Model reports can be overwritten
by later computes: identify which simulation and DSS snapshot each report belongs
to before using its zone/rule order. Shared rss reports alone cannot prove this.

The imported checker can identify rules returning values equal to release, but
multiple rules may tie. This is diagnostic evidence, not unique causal attribution.
Do not substitute the lowest water-year target for the applicable ESA target.
Prefer the saved model target where available or reconstruct the actual target
using its documented year-type selection.

## Boat ramp inputs

`python Post_Process_Metrics/scripts/convert_boat_ramps.py` converts the supplied
`shared/common_data/Boat_Ramp_Elevations.xlsx` to `shared/common_data/boat_ramp_elevations.csv`: one row per
ramp, with basin, normalized reservoir name, ramp name, elevation in feet, and
source sheet/row. It preserves all 36 ramps at 12 reservoirs, including separate
ramps sharing an elevation. `Fall Ck` is normalized to `Fall Creek`; trailing
whitespace is trimmed. Vertical datum is not specified in the workbook and must
match the simulated pool elevations before use.

The 24 conservation-pool reference rows are exported separately to
`boat_ramp_pool_references.csv` and are not counted as ramps or automatically
adopted as water-supply bounds. `boat_ramp_conversion_issues.json` flags Dexter's
two maximum-pool labels (695 and 690 ft) and absent minimum-pool label; no label
is corrected by inference. The original workbook is unchanged.

FRM special-curve days are defined by the study as outflow strictly greater than
the applicable Max Evacuation Release. Use the matching rule value, not the
combined Flow-MAXLIM, which can reflect other constraints.

## Recreation calculations

`recreation.py` implements a ramp-day as both actual pool elevation and
`max(rule curve, enabled FIRO target)` being strictly above the ramp. Disabled
FIRO uses the rule curve alone. Unknown activation produces unknown availability,
not zero; incomplete seasons are excluded from percentile and box-plot results.
System totals sum all ramps within each season before calculating percentiles.

The supplied target spreadsheet does not establish FIRO activation. The default
`data/recreation_config.json` links each case to its run marker, resolved configuration,
initialization receipts and model report. Receipts must match the selected POR F
part, configuration ID and resolved hash. The actual target table is resolved from
that configuration and its recorded checksum is verified. Git's normalization of
Windows text is handled by reconstructing CRLF bytes and requiring an exact match
to the unchanged original checksum; arbitrary content changes fail verification.
An optional explicitly supplied `firo_activation_csv` supports alternative data
sources with `date,reservoir,enabled` columns (`true`, `false`, or `unknown`).
Missing activation is unknown, never inferred from the target spreadsheet.
Flow-SPEC equal to zero is not assumed to mean off, and equality to actual release
means a rule may be controlling, not that all other enabled rules are off.

The supplied FIRO source and runtime adapter identify run-specific active JSON
markers, immutable configuration sets containing `resolved.json` and table
hashes/paths, and `initialization-receipts` with FIRO `active`, `reservoir`,
`output_fpart` and resolved-configuration hash. The runtime can override both
`firoActive` and the target CSV, and can dispatch through an RTS runtime.
Use these configuration records to establish the actual settings; the shared
alt_config and target CSV alone are insufficient. `copy_run_configuration.ps1`
collects markers and their referenced JSON/CSV artifacts for the two POR runs,
preserving model-relative paths and refusing to overwrite differing copies.
Confirm artifacts correspond to the supplied DSS snapshots before adoption.

Run `python Post_Process_Metrics/scripts/recreation.py` from the repository root.
The default season is February 1 through December 1 inclusive for 1991–2000.
Set `season` in the configuration to change the dates. Outputs include daily availability, ramp and
reservoir/system seasonal totals, paired changes, seasonal percentiles and box
plots. The bundled DSS files end September 30, 2000, so 1991–1999 have complete
seasons and 2000 appears as incomplete in the coverage tables. FIRO receipts record enabled
at 11 reservoirs in both runs. Zone membership is reconstructed using previous-day
pool elevation and saved zone tops, following the prior checker. Dexter has no
FIRO rule in its stacks and uses its rule curve alone. The receipt/report linkage
uses the supplied corresponding run folders; receipts do not contain a DSS-content
hash, so they are not independent proof against a later replacement of simulation
results. Earlier provisional results are marked `UNVERIFIED_FIRO` and must not be
used as study results.

Run the study-rule tests with
`python -m unittest discover -s Post_Process_Metrics/scripts -p test_recreation.py -v`.
