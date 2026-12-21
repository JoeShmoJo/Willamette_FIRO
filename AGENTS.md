# Working with this repository

Start with [POR workflow handoff](POR_WORKFLOW_HANDOFF.md) for the current
entry points, validation, and remaining limits.

- Give complete, paste-ready PowerShell blocks. Include `Set-Location -LiteralPath`
  for the verified Windows checkout and initialize every variable inside the block.
  Use the stated Conda interpreter by absolute path. Check native exit codes before
  continuing. Supply the command with each change that needs Windows sync or execution.
- Scope sync to the exact requested or changed files. Use a Git ref with a verified
  path list or the existing targeted installer. Preserve local edits and unrelated
  simulation data. Avoid broad pulls, downloaded patches, opaque inline payloads,
  and interactive file selection when the actual target is already known.
- Use `git --no-pager diff --stat` or a similarly bounded summary for review.
  Log and output inspection blocks must print and copy their concise result with
  `Set-Clipboard` so it is ready to paste back.
- Check the repository, ref, and file paths before publishing. Publish reviewed
  source, documentation, and intended analysis outputs. Output directories can
  be tracked. Check file sizes before staging: GitHub warns over 50 MiB and blocks
  regular Git files over 100 MiB. Keep incidental run state, local configuration
  libraries, backups, and machine-specific environment files out of commits.
  Use a clean staging area when the checkout contains other edits.
- Keep ResSim runtime scripts compatible with Jython and the external editor and
  plotting scripts in CPython. Test the ordinary entry point and state which
  checks still require the user's Windows ResSim installation.
- Use the existing CSV-based plot layout and metrics for POR comparisons. Keep
  POR plotting independent of DSS unless the user explicitly requests DSS work.
  Match the saved output to its own compute report before interpreting differences.

- Default to merging completed, validated work into `main` in small increments.
  Check the current remote tip and preserve existing work. If a merge risks
  data loss or breakage, resolve the risk and verify the result before publishing.

- Keep common reference data in `shared/common_data`. Use existing shared sources
  first and keep run-specific inputs with the analysis. Use Git history for
  superseded WAT reports and maintain current metrics in `Post_Process_Metrics`.
