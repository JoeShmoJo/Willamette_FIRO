"""Compare May 31 conservation storage in PGFIRO and OSFIRO WAT exports."""

import argparse
from html import escape
import json
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs
from plotly.subplots import make_subplots

from run_csv_por_plots import conservation_storage_ratings

REPO = Path(__file__).resolve().parents[1]
METHODS = ("PGFIRO", "OSFIRO")
COMPONENTS = "ACEHIJKM"
PERIOD = "POR_1935-2019"
SYSTEM = "System"


def read_min_con(watershed, reservoirs):
    """Use the watershed's explicit MinCon elevations for the paired comparison."""
    path = watershed / "scripts/externalSVs/BasicProjectData.csv"
    with path.open(encoding="utf-8-sig") as stream:
        header = next((i for i, line in enumerate(stream) if line.startswith("Variable,")), None)
    if header is None:
        raise ValueError(f"No Variable header in {path}")
    table = pd.read_csv(path, skiprows=header, encoding="utf-8-sig").set_index("Variable")
    elevations = pd.to_numeric(table.loc["MinConElev", reservoirs], errors="raise")
    if not np.isfinite(elevations).all():
        raise ValueError(f"Missing MinCon elevations in {path}")
    return path, elevations


def matching_report(csv_path, case):
    """Find the closest saved compute report for this WAT alternative."""
    candidates = []
    for path in (csv_path.parent / "modelReports").glob(f"*{case}*.json"):
        model = json.loads(path.read_text(encoding="utf-8-sig"))
        prefix = model.get("compute", {}).get("output_fpart", "").split("|")[-1].split(":")[0]
        distance = abs(path.stat().st_mtime - csv_path.stat().st_mtime)
        if prefix == case and distance <= 120:
            candidates.append((distance, path, model))
    if not candidates:
        return None, {}
    _, path, model = min(candidates, key=lambda match: (match[0], match[1]))
    return path, model


def load_case(csv_path, case, elevations, reference_ratings):
    reservoirs = list(elevations.index)
    columns = {f"{name}__Stor": name for name in reservoirs}
    daily = pd.read_csv(csv_path, usecols=["Timestamp", *columns]).rename(columns=columns)
    stamps = pd.DatetimeIndex(pd.to_datetime(daily.pop("Timestamp"), errors="raise"))
    if stamps.hasnans or stamps.has_duplicates or not stamps.equals(stamps.normalize()):
        raise ValueError(f"{csv_path}: expected unique daily midnight interval-end timestamps")
    dates = stamps - pd.Timedelta(days=1)
    selected = (dates.month == 5) & (dates.day == 31) & (dates.year >= 1936) & (dates.year <= 2019)
    values = daily.loc[selected, reservoirs].apply(pd.to_numeric, errors="coerce")
    values.index = dates.year[selected]
    values = values.where(np.isfinite(values) & values.ge(0))

    report, model = matching_report(csv_path, case)
    levels = pd.DataFrame([elevations.to_numpy()], columns=elevations.index.str.casefold())
    ratings = conservation_storage_ratings(model, levels)
    captured = {name.casefold(): rating[2] for name, rating in ratings.items()}
    fallback = [name for name in reservoirs if name.casefold() not in captured]
    thresholds = pd.Series({name: captured.get(name.casefold(), reference_ratings[name]) for name in reservoirs})
    above = (values - thresholds).clip(lower=0) / 1000
    above[SYSTEM] = above.sum(axis=1, min_count=len(reservoirs))
    source = f"Run rating: {report.relative_to(csv_path.parent)}." if report else "No matching per-compute rating report."
    if fallback:
        source += " Shared rating used for " + ", ".join(fallback) + "."
    legacy = csv_path.parent / "modelReport_ALL_D.json"
    if legacy.is_file():
        source += " Legacy modelReport_ALL_D.json is present."
    return above, source


def write_page(output, method, cases, sources, locations, years, ranges, elevation_source):
    cases = {code: values.reindex(years) for code, values in cases.items()}
    table = pd.DataFrame({code: (cases[code].median() if code in cases else np.nan)
                          for code in COMPONENTS}, index=locations)
    table.index.name = "Reservoir"
    table.columns = [f"{method}_{code}" for code in COMPONENTS]
    figure = make_subplots(rows=len(locations), cols=len(COMPONENTS),
                           column_titles=[f"{method}_{code}" for code in COMPONENTS],
                           row_titles=locations, horizontal_spacing=.025, vertical_spacing=.018)
    for row, location in enumerate(locations, 1):
        for column, code in enumerate(COMPONENTS, 1):
            if code in cases:
                data = cases[code][location]
                figure.add_trace(go.Box(
                    y=data, customdata=data.index, name=f"{method}_{code}",
                    marker_color="#256585", boxpoints="all", jitter=.25, pointpos=0,
                    hovertemplate="%{customdata}: %{y:,.2f} KAF<extra></extra>",
                    showlegend=False,
                ), row=row, col=column)
            else:
                figure.add_annotation(text="Missing export", showarrow=False,
                                      x=.5, y=.5, xref="x domain", yref="y domain",
                                      row=row, col=column)
            figure.update_xaxes(visible=False, row=row, col=column)
            figure.update_yaxes(range=ranges[row - 1], showticklabels=column == 1, row=row, col=column)
    figure.update_layout(height=180 * len(locations) + 85, template="plotly_white",
                         margin=dict(l=65, r=125, t=45, b=20))
    links = " · ".join(f'<a href="{name}.html">{name}</a>' for name in METHODS)
    provenance = "".join(
        f"<li>{method}_{code}: {escape(sources[code])}</li>" for code in COMPONENTS
    )
    output.write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{method} May 31 storage</title>'
        '<style>body{margin:24px auto;padding:0 20px;max-width:1520px;font:15px system-ui;color:#233849}'
        'table{border-collapse:collapse}th,td{padding:5px 12px;border-bottom:1px solid #dbe3ea}'
        'thead{background:#edf3f8}.scroll{overflow:auto}.chart{min-width:1100px}</style>'
        f'<nav>{links}</nav><h1>{method} · May 31 storage above MinCon</h1>'
        f'<p>{len(years)} common years ({min(years)}–{max(years)}). Storage is in thousand acre-feet (KAF). '
        'The system box uses annual sums across the 11 FIRO reservoirs. Each reservoir uses the same '
        'axis range across both pages.</p><h2>Median storage (KAF)</h2><div class="scroll">'
        + table.to_html(float_format=lambda value: f"{value:,.2f}", na_rep="—")
        + '</div><div class="scroll"><div class="chart">'
        + figure.to_html(full_html=False, include_plotlyjs="directory")
        + f'</div></div><details><summary>Run inputs and MinCon references</summary>'
        f'<p>MinCon elevations: {escape(str(elevation_source))}. May 31 uses the interval ending June 1 at 00:00.</p>'
        f'<ul>{provenance}</ul></details></html>',
        encoding="utf-8",
    )


def build(watershed, output):
    projects = pd.read_csv(REPO / "FIRO_COMPONENTS/data/01_projects_physical.csv")
    reservoirs = list(projects.project_name)
    elevation_source, elevations = read_min_con(watershed, reservoirs)
    path = REPO / "shared/common_data/ElevStor.csv"
    reference = pd.read_csv(path)
    fallback = {}
    for name, elevation in elevations.items():
        rows = reference.loc[reference.Reservoir.eq(name)].sort_values("Elev")
        if rows.empty or not rows.Elev.iloc[0] <= elevation <= rows.Elev.iloc[-1]:
            raise ValueError(f"{path}: MinCon is outside the storage rating for {name}")
        fallback[name] = np.interp(elevation, rows.Elev, rows.Stor)

    all_cases, all_sources = {}, {}
    for method in METHODS:
        cases, sources = all_cases[method], all_sources[method] = {}, {}
        for code in COMPONENTS:
            case = f"{method}_{code}"
            csv_path = watershed / "runs" / case / PERIOD / f"{case}-{PERIOD}.csv.gz"
            if csv_path.is_file():
                cases[code], note = load_case(csv_path, case, elevations, fallback)
                sources[code] = f"{csv_path.relative_to(watershed)}. {note}"
            else:
                sources[code] = f"Missing {csv_path.relative_to(watershed)}."
    frames = [frame for cases in all_cases.values() for frame in cases.values()]
    if not frames:
        raise ValueError(f"No WAT CSV exports found under {watershed / 'runs'}")
    years = sorted(set.intersection(*(set(frame[SYSTEM].dropna().index) for frame in frames)))
    if not years:
        raise ValueError("Available WAT runs have no common complete May 31 records")
    if len(frames) < len(METHODS) * len(COMPONENTS):
        print(f"Found {len(frames)} of 16 exports. Missing runs are shown on the pages.")
    locations = [*reservoirs, SYSTEM]
    combined = pd.concat([frame.loc[years] for frame in frames])
    ranges = [[0, max(1, combined[name].max() * 1.07)] for name in locations]
    output.mkdir(parents=True, exist_ok=True)
    (output / "plotly.min.js").write_text(get_plotlyjs(), encoding="utf-8")
    for method in METHODS:
        page = output / f"{method}.html"
        write_page(page, method, all_cases[method], all_sources[method], locations, years, ranges, elevation_source)
        print(page)
    print(f"Common complete May 31 years: {len(years)} ({years[0]}–{years[-1]})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watershed", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.watershed.resolve(), args.output.resolve())


if __name__ == "__main__":
    main()
