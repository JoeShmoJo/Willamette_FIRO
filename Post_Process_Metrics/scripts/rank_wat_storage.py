"""Compare WAT storage against NOFIRO in Salem unregulated flow order."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from compare_wat_may31 import (
    COMPONENTS, METHODS, NOFIRO, PERIOD, REPO, SYSTEM, load_case, read_min_con,
    shared_min_con_ratings,
)

DATES = {"May 15": (5, 15), "May 31": (5, 31), "September 1": (9, 1)}
CFS_DAY_TO_KAF = 86400 / 43560 / 1000


def rank_flow(path, date_column, flow_column, units):
    daily = pd.read_csv(path, usecols=[date_column, flow_column], encoding="utf-8-sig")
    dates = pd.DatetimeIndex(pd.to_datetime(daily[date_column], errors="raise"))
    if dates.hasnans or dates.has_duplicates or not dates.equals(dates.normalize()):
        raise ValueError("Expected unique daily calendar dates at midnight")
    flows = pd.Series(pd.to_numeric(daily[flow_column], errors="coerce").to_numpy(), index=dates)
    conversion = CFS_DAY_TO_KAF if units == "cfs" else 1 / 1000
    volumes = []
    for year in range(dates.year.min(), dates.year.max() + 1):
        season = flows.reindex(pd.date_range(f"{year}-02-01", f"{year}-08-31"))
        if not np.isfinite(season).all() or season.lt(0).any():
            continue
        split = season.index.month < 5
        volumes.append((year, season.sum() * conversion,
                        season[split].sum() * conversion, season[~split].sum() * conversion))
    return pd.DataFrame(volumes, columns=["Year", "Feb–Aug", "Feb–Apr", "May–Aug"]).set_index("Year")


def comparison(inputs, flows):
    reservoirs = pd.read_csv(REPO / "FIRO_COMPONENTS/data/01_projects_physical.csv").project_name.tolist()
    _, elevations = read_min_con(inputs, reservoirs)
    ratings = shared_min_con_ratings(elevations)
    alternatives = [f"{method}_{code}" for method in METHODS for code in COMPONENTS]
    locations = [SYSTEM, *reservoirs]
    results = {}
    for label, month_day in DATES.items():
        samples = {}
        for case in [NOFIRO, *alternatives]:
            export = inputs / "runs" / case / PERIOD / f"{case}-{PERIOD}.csv.gz"
            sample, _, _ = load_case(export, case, elevations, ratings, month_day, retain_deficits=True)
            samples[case] = sample[locations]
        years = flows.index
        for sample in samples.values():
            years = years.intersection(sample.dropna().index)
        if years.empty:
            raise ValueError(f"No complete Salem seasons with matched {label} storage across all runs")
        ranked = flows.loc[years].sort_values("Feb–Aug", kind="stable")
        baseline = samples.pop(NOFIRO).loc[ranked.index]
        results[label] = {
            "years": ranked.reset_index().to_numpy().tolist(),
            "baseline": baseline.to_numpy().tolist(),
            "changes": {case: (sample.loc[ranked.index] - baseline).to_numpy().tolist()
                        for case, sample in samples.items()},
        }
    return {"locations": locations, "alternatives": alternatives, "dates": results}


def write_page(path, data):
    payload = json.dumps(data, allow_nan=False).replace("<", "\\u003c")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Storage change by Salem flow rank</title>
<style>
body{margin:24px auto;padding:0 16px;max-width:1600px;font:15px system-ui;color:#233849}
label{display:inline-block;margin:0 20px 12px 0}select{font:inherit}
.scroll{overflow:auto;max-height:72vh;border:1px solid #ccd9df}
table{border-collapse:separate;border-spacing:0;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:6px 9px;text-align:right;border-bottom:1px solid #dbe3ea}
thead th{position:sticky;top:0;background:#eef4f7;vertical-align:bottom}
tbody tr:nth-child(even){background:#f5f8fa}
td.metric{white-space:nowrap;padding-left:12px;padding-right:12px}
td.metric .percent{display:inline-block;min-width:4.5em;color:#425b70}
td.system,thead .system{border-left:2px solid #ccd9df;border-right:2px solid #ccd9df}
</style>
<nav><a href="../index.html">WAT analysis</a> · <a href="system.html">Sortable system comparison</a> · <a href="tributary.html">Tributary target misses</a></nav>
<h1>Storage change by Salem flow rank</h1>
<p>Years are ordered from lowest to highest cumulative Salem unregulated flow from February 1 through
August 31. Flow volumes are in KAF. The two shorter periods show how much of that volume arrived before May.</p>
<p>Each value compares storage relative to MinCon (negative below MinCon) with NOFIRO in the same year. Percent change is
100 × (FIRO storage − NOFIRO storage) / |NOFIRO storage|. Percent change is undefined when NOFIRO
storage is zero. Each cell shows the signed change in KAF alongside the percent change. The System column uses the
sum of reservoir storage before calculating the change.</p>
<label>Storage date <select id="date"></select></label>
<label>Alternative <select id="case"></select></label>
<p id="count"></p>
<div class="scroll"><table><thead></thead><tbody></tbody></table></div>
<script id="data" type="application/json">""" + payload + """</script>
<script>
const data = JSON.parse(document.getElementById('data').textContent);
const date = document.getElementById('date');
const alternative = document.getElementById('case');
const head = document.querySelector('thead');
const body = document.querySelector('tbody');
for (const day of Object.keys(data.dates)) date.add(new Option(day));
for (const name of data.alternatives) alternative.add(new Option(name));
const flow = new Intl.NumberFormat('en-US', {maximumFractionDigits:1});
const change = new Intl.NumberFormat('en-US', {minimumFractionDigits:2, maximumFractionDigits:2, signDisplay:'exceptZero'});
const columns = ['Rank', 'Year', 'Feb–Aug (KAF)', 'Feb–Apr (KAF)', 'May–Aug (KAF)', ...data.locations];
head.innerHTML = '<tr>' + columns.map((name,i) => '<th scope="col"' + (i === 5 ? ' class="system"' : '') + '>' + name + '</th>').join('') + '</tr>';
function render() {
  const {years, baseline, changes} = data.dates[date.value];
  document.getElementById('count').textContent = years.length + ' years with complete flow and storage across all runs.';
  body.innerHTML = years.map(([year, total, early, late], i) => {
    const metrics = changes[alternative.value][i].map((delta, j) => {
      const base = baseline[i][j];
      const percent = base === 0 ? '—' : change.format(100 * delta / Math.abs(base)) + '%';
      return '<td class="metric' + (j === 0 ? ' system' : '') + '" title="NOFIRO ' +
        base.toFixed(2) + ' KAF, FIRO ' + (base + delta).toFixed(2) + ' KAF">' +
        change.format(delta) + ' KAF <span class="percent">' + percent + '</span></td>';
    });
    return '<tr><td>' + (i + 1) + '</td><th scope="row">' + year + '</th>' +
      [total,early,late].map(value => '<td>' + flow.format(value) + '</td>').join('') + metrics.join('') + '</tr>';
  }).join('');
}
for (const control of [date, alternative]) control.addEventListener('change', render);
render();
</script></html>
""", encoding="utf-8")


def write_system_page(path, data):
    system = data["locations"].index(SYSTEM)
    system_data = {
        "alternatives": data["alternatives"],
        "dates": {
            label: {
                "years": values["years"],
                "baseline": [row[system] for row in values["baseline"]],
                "changes": {name: [row[system] for row in rows]
                            for name, rows in values["changes"].items()},
            }
            for label, values in data["dates"].items()
        },
    }
    payload = json.dumps(system_data, allow_nan=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("salem_system.html").read_text(encoding="utf-8")
    template = template.replace("__METHOD_OPTIONS__", "".join(f"<option>{m}</option>" for m in METHODS))
    path.write_text(template.replace("__SYSTEM_DATA__", payload), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("flow_csv", type=Path, help="Daily Salem unregulated flow by calendar date")
    parser.add_argument("--date-column", required=True)
    parser.add_argument("--salem-column", required=True)
    parser.add_argument("--flow-units", required=True, choices=("cfs", "acre-feet/day"))
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    flows = rank_flow(args.flow_csv, args.date_column, args.salem_column, args.flow_units)
    data = comparison(args.inputs, flows)
    write_page(args.output, data)
    system_page = args.output.with_name("system.html")
    write_system_page(system_page, data)
    print(args.output)
    print(system_page)


if __name__ == "__main__":
    main()
