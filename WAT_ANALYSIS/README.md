# WAT analysis

For new FXFIRO and SCFIRO runs use [Post_Process_Metrics](../Post_Process_Metrics/README.md). The instructions below describe the historical standalone snapshot.

Open `index.html` after the run results have been added. Copy the whole folder
to use its relative links and interactive plots offline.

- `Hydrographs/` contains the combined and individual scheme plots.
- `May31/` and `Sep01/` contain storage box plots and median tables.
- `Duration/` compares empirical storage exceedance on May 31 and September 1
  for each reservoir and the System total, with alternative toggles.
- `source/` contains the plotting scripts and shared reference data.
- `inputs/` contains the gzip CSV exports for 16 FIRO runs and NOFIRO when available, matched compute settings and
  operation records where available, and the watershed curve inputs used by
  the plots. DSS files are not included.

## Fixed and scaled runs

Copy the source folder into a fresh report directory, then run
`python source/Post_Process_Metrics/process_fixed_scaled.py WATERSHED` there.
This requires all eight components per family (FXFIRO and SCFIRO), NOFIRO,
and matching compute reports within 120 seconds of each export. Open
`index.html` beside the source folder and review the settings audit.
For subsequent rebuilds or additional metrics on this archive, set
`$env:WAT_ALLOCATION_SET = 'fixed-scaled'` in that PowerShell session first.

## Historical PGFIRO and OSFIRO runs

With WAT_ALLOCATION_SET unset, to create the archive and reports, run
`python source/Post_Process_Metrics/archive_wat_analysis.py WATERSHED` from
this folder. To regenerate the pages from the archived data, run
`python source/Post_Process_Metrics/build_wat_analysis.py inputs --output .`.
To add the NOFIRO results to an existing archive and refresh all pages, run
`python source/Post_Process_Metrics/archive_wat_analysis.py WATERSHED --add-baseline`.
The scripts use NumPy, pandas, and Plotly.

## Storage change in Salem flow order

From this folder, run the following with the archived daily, calendar-dated
Salem unregulated flow.
The generated table compares each FIRO run with NOFIRO on May 31 and
September 1, using the same storage-above-MinCon calculation as the box plots. Each cell displays
both KAF and percent change.

```
python source/Post_Process_Metrics/rank_wat_storage.py ../shared/common_data/Daily_Unreg.csv --date-column Date --salem-column SLM_Unreg --flow-units cfs
```

Open `SalemFlow/index.html` after generating the table.

Open `SalemFlow/system.html` to sort annual System changes across all alternatives.

## Conservation-season tributary target misses

Open `SalemFlow/tributary.html` to compare February 1–December 1 target
misses with NOFIRO, by tributary or across the system. System totals add
missed days across tributaries, including overlapping dates. The report uses the
archived daily outflows and reconstructs target flows from the repository's
minimum-flow and withdrawal schedules.

From this folder, regenerate it with
`python source/Post_Process_Metrics/tributary_misses.py`.
