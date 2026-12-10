# WAT analysis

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

To create the archive and reports from a completed Windows watershed, run
`python source/Post_Process_Metrics/archive_wat_analysis.py WATERSHED` from
this folder. To regenerate the pages from the archived data, run
`python source/Post_Process_Metrics/build_wat_analysis.py inputs --output .`.
To add the NOFIRO results to an existing archive and refresh all pages, run
`python source/Post_Process_Metrics/archive_wat_analysis.py WATERSHED --add-baseline`.
The scripts use NumPy, pandas, and Plotly.
