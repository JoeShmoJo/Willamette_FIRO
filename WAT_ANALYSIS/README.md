# WAT analysis

Open `index.html` after the run results have been added. Copy the whole folder
to use its relative links and interactive plots offline.

- `Hydrographs/` contains the combined and individual scheme plots.
- `May31/` and `Sep01/` contain storage box plots and median tables.
- `source/` contains the plotting scripts and shared reference data.
- `inputs/` contains the 16 gzip CSV exports, matched compute settings and
  operation records where available, and the watershed curve inputs used by
  the plots. DSS files are not included.

To create the archive and reports from a completed Windows watershed, run
`python source/Post_Process_Metrics/archive_wat_analysis.py WATERSHED` from
this folder. To regenerate the pages from the archived data, run
`python source/Post_Process_Metrics/build_wat_analysis.py inputs --output .`.
The scripts use NumPy, pandas, and Plotly.
