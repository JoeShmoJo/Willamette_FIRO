"""Plot selectable water-year elevation and outflow from WAT CSV exports."""

import argparse
from html import escape
import json
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.offline import get_plotlyjs

from compare_wat_may31 import (
    COMPONENTS, METHODS, PERIOD, REPO, SYSTEM, min_con_thresholds,
    read_min_con, shared_min_con_ratings,
)

PASS_THROUGH = ("Dexter", "Big Cliff")
INTERNAL_RELEASES = {"Hills Creek", "Green Peter"}


def load_run(csv_path, case, reservoirs, elevations, fallback):
    header = set(pd.read_csv(csv_path, nrows=0).columns)
    names = [*reservoirs, *(name for name in PASS_THROUGH
                            if {f"{name}__Elev", f"{name}__Flow-OUT"} <= header)]
    storage = {f"{name}__Stor": name for name in reservoirs}
    outflow = {f"{name}__Flow-OUT": name for name in names}
    pool = {f"{name}__Elev": name for name in names}
    daily = pd.read_csv(csv_path, usecols=["Timestamp", *storage, *outflow, *pool])
    stamps = pd.DatetimeIndex(pd.to_datetime(daily.pop("Timestamp"), errors="raise"))
    if stamps.hasnans or stamps.has_duplicates or not stamps.equals(stamps.normalize()):
        raise ValueError(f"{csv_path}: expected unique daily midnight interval-end timestamps")
    daily.index = stamps - pd.Timedelta(days=1)
    daily = daily.sort_index().apply(pd.to_numeric, errors="coerce")
    daily = daily.where(np.isfinite(daily) & daily.ge(0))
    thresholds, provenance, _ = min_con_thresholds(csv_path, case, elevations, fallback)
    above = (daily[list(storage)].rename(columns=storage) - thresholds).clip(lower=0)
    releases = [column for column, name in outflow.items()
                if name in reservoirs and name not in INTERNAL_RELEASES]
    daily["System__Stor"] = above.sum(axis=1, min_count=len(reservoirs)) / 1000
    daily["System__Flow-OUT"] = daily[releases].sum(axis=1, min_count=len(releases))
    daily = daily.drop(columns=list(storage))
    result = {}
    for year in range(1936, 2020):
        dates = pd.date_range(f"{year-1}-10-01", f"{year}-09-30")
        if not dates.isin(daily.index).all():
            continue
        year_data = daily.loc[dates].round(2)
        values = json.loads(year_data.T.to_json(orient="values", double_precision=2))
        result[year] = dict(zip(year_data.columns, values))
    return result, provenance, names


PAGE_SCRIPT = """
const data = JSON.parse(document.getElementById('data').textContent);
const components = document.getElementById('components');
const years = document.getElementById('years');
const status = document.getElementById('status');
const colors = ['#17638a','#cc552d','#50733a','#8553a0','#008578','#8c5d35','#384794','#b73568'];
const dashes = ['solid','dash','dot','dashdot','longdash','longdashdot'];
const codes = 'ACEHIJKM';
const calendars = new Map();
function calendar(year) {
    if (!calendars.has(year)) {
        const x = [], dates = [];
        for (let t = Date.UTC(year-1,9,1); t <= Date.UTC(year,8,30); t += 86400000) {
            const d = new Date(t);
            const ref = d.getUTCMonth() >= 9 ? '1999' : '2000';
            const actual = d.toISOString().slice(0,10);
            dates.push(actual);
            x.push(ref + actual.slice(4));
        }
        calendars.set(year, {x, dates});
    }
    return calendars.get(year);
}
function draw(section) {
    if (!section.open) return;
    const reservoir = section.dataset.reservoir;
    for (const chart of section.querySelectorAll('.chart')) {
        const traces = [];
        const series = reservoir + '__' + chart.dataset.parameter;
        Array.from(components.selectedOptions).forEach(option => {
            const code = option.value;
            Array.from(years.selectedOptions).forEach((selection, index) => {
                const year = Number(selection.value);
                const values = data[code][year]?.[series];
                if (!values || !values.some(value => value !== null)) return;
                const {x, dates} = calendar(year);
                traces.push({x, y: values, customdata: dates, type:'scatter', mode:'lines',
                    name: code + ' · WY ' + year,
                    line:{color:colors[codes.indexOf(code)],dash:dashes[index%dashes.length],width:1.6},
                    hovertemplate:'%{customdata}<br>%{y:,.2f} ' + chart.dataset.units
                        + '<extra>%{fullData.name}</extra>'});
            });
        });
        Plotly.react(chart, traces, {
            height:320, margin:{l:68,r:18,t:32,b:35}, template:'plotly_white',
            title:{text:chart.dataset.title,font:{size:15}},
            xaxis:{type:'date',range:['1999-10-01','2000-09-30'],dtick:'M1',tickformat:'%b'},
            yaxis:{title:{text:chart.dataset.units}},
            legend:{orientation:'h',y:-.15}, showlegend:traces.length>0,
            annotations:traces.length ? [] : [{text:'No data for this selection',showarrow:false,
                xref:'paper',yref:'paper',x:.5,y:.5}]
        }, {responsive:true, displaylogo:false});
    }
}
const sections = Array.from(document.querySelectorAll('.reservoir'));
function redraw() {
    const missing = [];
    for (const component of components.selectedOptions) {
        for (const year of years.selectedOptions) {
            if (!data[component.value][year.value]) missing.push(component.value + ' / ' + year.value);
        }
    }
    status.textContent = !components.selectedOptions.length || !years.selectedOptions.length
        ? 'Select at least one component and water year.'
        : missing.length ? 'Unavailable: ' + missing.join(', ') : '';
    sections.forEach(draw);
}
components.addEventListener('change', redraw);
years.addEventListener('change', redraw);
sections.forEach(section => section.addEventListener('toggle', () => draw(section)));
redraw();
"""


def write_page(path, method, data, locations, provenance, missing):
    def options(values, selected):
        return "".join(f'<option value="{value}"{" selected" if value == selected else ""}>{value}</option>'
                       for value in values)

    years = sorted({year for runs in data.values() for year in runs}, reverse=True)
    latest_common = max(set.intersection(*(set(runs) for runs in data.values())), default=years[0])
    sections = []
    for location in [SYSTEM, *locations]:
        is_system = location == SYSTEM
        sections.append(
            f'<details class="reservoir" data-reservoir="{escape(location)}"{" open" if is_system else ""}>'
            f'<summary>{escape(location)}</summary><div class="charts">'
            f'<div class="chart" data-parameter="{"Stor" if is_system else "Elev"}" '
            f'data-title="{"Storage above MinCon" if is_system else "Pool elevation"}" '
            f'data-units="{"KAF" if is_system else "ft"}"></div>'
            '<div class="chart" data-parameter="Flow-OUT" data-title="Outflow" data-units="cfs"></div>'
            '</div></details>'
        )
    details = "".join(f"<li>{escape(case)}: {escape(note)}</li>" for case, note in provenance.items())
    warning = f'<p>Unavailable cases: {escape(", ".join(missing))}.</p>' if missing else ""
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    links = " · ".join(f'<a href="{name}_hydrographs.html">{name}</a>' for name in METHODS)
    path.write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{method} elevation and outflow</title>'
        '<script src="plotly.min.js"></script><style>'
        'body{max-width:1500px;margin:24px auto;padding:0 20px;font:15px system-ui;color:#233849}'
        '.selectors{display:flex;gap:16px;flex-wrap:wrap}.selectors label{display:grid;gap:4px}'
        'select{min-width:130px;font:inherit}.charts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}'
        '@media(max-width:850px){.charts{grid-template-columns:1fr}}'
        'details{margin-top:14px;border-top:1px solid #dbe3ea;padding-top:9px}summary{cursor:pointer;font-weight:600}'
        '</style>'
        f'<nav>{links}</nav><h1>{method} · Elevation and outflow</h1>'
        '<p>Water years run October through September and are named for the ending year. '
        'Hold Ctrl (Windows) or Command (Mac) to select several years or components.</p>'
        '<div class="selectors"><label>FIRO components<select id="components" multiple size="8">'
        + options(data, next(iter(data))) + '</select></label>'
        '<label>Water years<select id="years" multiple size="8">' + options(years, latest_common)
        + '</select></label></div><p id="status" aria-live="polite"></p>' + warning
        + '<p>System storage sums storage above MinCon across the 11 FIRO reservoirs. '
        'System outflow sums those reservoir releases except Hills Creek and Green Peter, whose releases '
        'pass through Lookout Point and Foster. The system outflow is an aggregate of modeled releases.</p>'
        + "".join(sections) + f'<details><summary>Run sources and storage ratings</summary><ul>{details}</ul></details>'
        + f'<script id="data" type="application/json">{payload}</script><script>{PAGE_SCRIPT}</script></html>',
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watershed", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    projects = pd.read_csv(REPO / "FIRO_COMPONENTS/data/01_projects_physical.csv")
    reservoirs = list(projects.project_name)
    _, elevations = read_min_con(args.watershed, reservoirs)
    fallback = shared_min_con_ratings(elevations)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "plotly.min.js").write_text(get_plotlyjs(), encoding="utf-8")
    for method in METHODS:
        data, provenance, missing = {}, {}, []
        locations = list(reservoirs)
        for code in COMPONENTS:
            case = f"{method}_{code}"
            csv_path = args.watershed / "runs" / case / PERIOD / f"{case}-{PERIOD}.csv.gz"
            if csv_path.is_file():
                years, rating, names = load_run(csv_path, case, reservoirs, elevations, fallback)
                if years:
                    data[code] = years
                    locations.extend(name for name in names if name not in locations)
                    provenance[case] = f"{csv_path.relative_to(args.watershed)}. {rating}"
                    continue
            missing.append(case)
        if not data:
            raise ValueError(f"No {method} exports with a complete water-year calendar")
        path = args.output / f"{method}_hydrographs.html"
        write_page(path, method, data, locations, provenance, missing)
        print(path)


if __name__ == "__main__":
    main()
