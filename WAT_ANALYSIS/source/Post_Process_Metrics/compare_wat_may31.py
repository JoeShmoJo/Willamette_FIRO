"""Compare conservation storage and model settings in paired WAT exports."""

import argparse
import os
from datetime import date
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
FIXED_SCALED = os.environ.get("WAT_ALLOCATION_SET") == "fixed-scaled"
FAMILIES = ({"FXFIRO": "Fixed", "SCFIRO": "Scaled"} if FIXED_SCALED else
            {"PGFIRO": "Progressive", "OSFIRO": "OptimizedShares"})
METHODS = tuple(FAMILIES)
NOFIRO = "NOFIRO"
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


def load_case(csv_path, case, elevations, reference_ratings, month_day):
    reservoirs = list(elevations.index)
    columns = {f"{name}__Stor": name for name in reservoirs}
    daily = pd.read_csv(csv_path, usecols=["Timestamp", *columns]).rename(columns=columns)
    stamps = pd.DatetimeIndex(pd.to_datetime(daily.pop("Timestamp"), errors="raise"))
    if stamps.hasnans or stamps.has_duplicates or not stamps.equals(stamps.normalize()):
        raise ValueError(f"{csv_path}: expected unique daily midnight interval-end timestamps")
    dates = stamps - pd.Timedelta(days=1)
    month, day = month_day
    selected = (dates.month == month) & (dates.day == day) & (dates.year >= 1936) & (dates.year <= 2019)
    values = daily.loc[selected, reservoirs].apply(pd.to_numeric, errors="coerce")
    values.index = dates.year[selected]
    values = values.where(np.isfinite(values) & values.ge(0))

    thresholds, source, model = min_con_thresholds(csv_path, case, elevations, reference_ratings)
    above = (values - thresholds).clip(lower=0) / 1000
    above[SYSTEM] = above.sum(axis=1, min_count=len(reservoirs))
    return above, source, model


def min_con_thresholds(csv_path, case, elevations, reference_ratings):
    reservoirs = list(elevations.index)
    report, model = matching_report(csv_path, case)
    levels = pd.DataFrame([elevations.to_numpy()], columns=elevations.index.str.casefold())
    ratings = conservation_storage_ratings(model, levels)
    captured = {name.casefold(): rating[2] for name, rating in ratings.items()}
    fallback = [name for name in reservoirs if name.casefold() not in captured]
    thresholds = pd.Series({name: captured.get(name.casefold(), reference_ratings[name]) for name in reservoirs})
    source = f"Run rating: {report.relative_to(csv_path.parent)}." if report else "No matching per-compute rating report."
    if fallback:
        source += " Shared rating used for " + ", ".join(fallback) + "."
    legacy = csv_path.parent / "modelReport_ALL_D.json"
    if legacy.is_file():
        source += " Legacy modelReport_ALL_D.json is present."
    return thresholds, source, model


def write_page(output, method, cases, sources, locations, years, ranges, elevation_source, label, end_label):
    cases = {code: values.reindex(years) for code, values in cases.items()}
    codes = (NOFIRO, *COMPONENTS)
    labels = [code if code == NOFIRO else f"{method}_{code}" for code in codes]
    table = pd.DataFrame({label: (cases[code].median() if code in cases else np.nan)
                          for code, label in zip(codes, labels)}, index=locations)
    table.index.name = "Reservoir"
    figure = make_subplots(rows=len(locations), cols=len(codes),
                           column_titles=labels,
                           row_titles=locations, horizontal_spacing=.025, vertical_spacing=.018)
    for row, location in enumerate(locations, 1):
        for column, (code, case_label) in enumerate(zip(codes, labels), 1):
            if code in cases:
                data = cases[code][location]
                figure.add_trace(go.Box(
                    y=data, customdata=data.index, name=case_label,
                    marker_color="#555555" if code == NOFIRO else "#256585", boxpoints="all", jitter=.25, pointpos=0,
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
    links = '<a href="../index.html">WAT analysis</a> · ' + " · ".join(f'<a href="{name}.html">{name}</a>' for name in METHODS)
    links += ' · <a href="settings.html">Model settings audit</a>'
    provenance = "".join(
        f"<li>{case_label}: {escape(sources[code])}</li>" for code, case_label in zip(codes, labels)
    )
    output.write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{method} {label} storage</title>'
        '<style>body{margin:24px auto;padding:0 20px;max-width:1520px;font:15px system-ui;color:#233849}'
        'table{border-collapse:collapse}th,td{padding:5px 12px;border-bottom:1px solid #dbe3ea}'
        'thead{background:#edf3f8}.scroll{overflow:auto}.chart{min-width:1100px}</style>'
        f'<nav>{links}</nav><h1>{method} · {label} storage above MinCon</h1>'
        f'<p>{len(years)} common years ({min(years)}–{max(years)}). Storage is in thousand acre-feet (KAF). '
        'The system box uses annual sums across the 11 FIRO reservoirs. Each reservoir uses the same '
        'axis range across both pages.</p><h2>Median storage (KAF)</h2><div class="scroll">'
        + table.to_html(float_format=lambda value: f"{value:,.2f}", na_rep="—")
        + '</div><div class="scroll"><div class="chart">'
        + figure.to_html(full_html=False, include_plotlyjs="directory")
        + f'</div></div><details><summary>Run inputs and MinCon references</summary>'
        f'<p>MinCon elevations: {escape(str(elevation_source))}. {label} uses the interval ending {end_label} at 00:00.</p>'
        f'<ul>{provenance}</ul></details></html>',
        encoding="utf-8",
    )


def operation_settings(model):
    return {
        operation["reservoir"]: {
            "Operation set": operation["operation_set"],
            "Rules by zone": {zone["zone_name"]: zone["rules"] for zone in operation["zones"]},
        }
        for operation in model.get("operations", [])
    }


def write_settings(output, models, baseline):
    missing = "Missing or unmatched compute report"
    expected = {
        "firoActive": True, "firoPreRelease": True, "forecastTimeDays": 7,
        "minFlowConfigCSV": "scripts/externalRules/MinFlowConfig.csv",
        "withdrawalConfigCSV": "scripts/externalRules/WithdrawalConfig.csv",
    }
    settings = {}
    operations = {}
    checks = []
    for method in METHODS:
        for code in COMPONENTS:
            case = f"{method}_{code}"
            model = models.get(case, {})
            config = model.get("compute", {}).get("effective_alternative_configuration")
            if config is None:
                checks.append([case, missing, missing])
                continue
            settings[case] = config
            operation = operation_settings(model)
            if operation:
                operations[case] = operation
            family = FAMILIES[method]
            curve = f"scripts/externalRules/FIRO_SPACEConfig_{family}_{code}.csv"
            differing = [key for key, value in expected.items() if config.get(key) != value]
            if config.get("firoSpaceConfigCSV") != curve:
                differing.append("firoSpaceConfigCSV")
            checks.append([case, config.get("firoSpaceConfigCSV", "Unrecorded"),
                           ", ".join(differing) if differing else "Matches expected"])

    config = models.get(NOFIRO, {}).get("compute", {}).get("effective_alternative_configuration")
    if config is None:
        checks.append([NOFIRO, missing, missing])
    else:
        settings[NOFIRO] = config
        operation = operation_settings(models[NOFIRO])
        if operation:
            operations[NOFIRO] = operation
        expected_baseline = {**expected, "firoActive": False, "firoPreRelease": False}
        expected_baseline.pop("forecastTimeDays")
        differing = [key for key, value in expected_baseline.items() if config.get(key) != value]
        checks.append([NOFIRO, "FIRO space disabled" if config.get("firoActive") is False else "Check FIRO activation",
                       ", ".join(differing) if differing else "Matches expected"])

    if baseline:
        model = json.loads(baseline.read_text(encoding="utf-8-sig"))
        baseline_config = model.get("compute", {}).get("effective_alternative_configuration")
        if baseline_config is None:
            baseline_config = {key: value for entry in model.get("modelVariables", [])
                               for key, value in entry.items()}
        settings["Reference report"] = baseline_config
        reference_operations = operation_settings(model)
        if reference_operations:
            operations["Reference report"] = reference_operations

    def rows_by_setting():
        for key in sorted({key for config in settings.values() for key in config}):
            groups = {}
            for case, config in settings.items():
                value = json.dumps(config[key], sort_keys=True) if key in config else "Unrecorded"
                groups.setdefault(value, []).append(case)
            yield key, groups

    def group_table(rows):
        return pd.DataFrame(rows, columns=["Setting or operation", "Recorded value", "Runs"]).to_html(
            index=False, escape=True,
        )

    common, varying = [], []
    for key, groups in rows_by_setting():
        rows = common if len(groups) == 1 else varying
        rows.extend([key, value, ", ".join(cases)] for value, cases in groups.items())
    operation_groups = {}
    for case, operation in operations.items():
        operation_groups.setdefault(json.dumps(operation, sort_keys=True), []).append(case)
    heading = '<p>Compared only saved report fields. Identical recorded settings do not establish that external file contents or run-time rule decisions were identical.</p>'
    if baseline:
        heading += f'<p>Reference report: {escape(str(baseline))}.</p>'
    else:
        heading += '<p>No pre-change reference report supplied. The comparison establishes consistency within this batch.</p>'
    checks_html = pd.DataFrame(checks, columns=["Case", "FIRO curve", "Expected settings check"]).to_html(index=False)
    groups_html = "".join(
        f'<details><summary>{escape(", ".join(cases))}</summary>'
        f'<pre>{escape(json.dumps(json.loads(operation), indent=2))}</pre></details>'
        for operation, cases in operation_groups.items()
    )
    output.write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>WAT model settings audit</title>'
        '<style>body{font:15px system-ui;margin:24px;color:#233849}table{border-collapse:collapse}'
        'td,th{padding:6px;border-bottom:1px solid #dbe3ea;overflow-wrap:anywhere;max-width:620px}'
        'th{text-align:left}pre{white-space:pre-wrap}</style>'
        f'<nav><a href="../index.html">WAT analysis</a> · <a href="{METHODS[0]}.html">{METHODS[0]}</a> · <a href="{METHODS[1]}.html">{METHODS[1]}</a></nav>'
        '<h1>WAT model settings audit</h1>' + heading
        + '<h2>Expected FIRO, PFO, BiOp and withdrawal settings</h2>' + checks_html
        + '<h2>Common recorded settings</h2>' + group_table(common)
        + '<h2>Differences in recorded settings</h2>' + group_table(varying)
        + '<h2>Operation sets and ordered rules by zone</h2>' + (groups_html or "<p>No captured operations.</p>")
        + '</html>', encoding="utf-8",
    )


def shared_min_con_ratings(elevations):
    path = REPO / "shared/common_data/ElevStor.csv"
    reference = pd.read_csv(path)
    fallback = {}
    for name, elevation in elevations.items():
        rows = reference.loc[reference.Reservoir.eq(name)].sort_values("Elev")
        if rows.empty or not rows.Elev.iloc[0] <= elevation <= rows.Elev.iloc[-1]:
            raise ValueError(f"{path}: MinCon is outside the storage rating for {name}")
        fallback[name] = np.interp(elevation, rows.Elev, rows.Stor)

    return fallback


def build(watershed, output, month_day=(5, 31), baseline=None):
    month, day = month_day
    selected_day = date(2000, month, day)
    label = selected_day.strftime("%B %d").replace(" 0", " ")
    end_label = date.fromordinal(selected_day.toordinal() + 1).strftime("%B %d").replace(" 0", " ")
    projects = pd.read_csv(REPO / "FIRO_COMPONENTS/data/01_projects_physical.csv")
    reservoirs = list(projects.project_name)
    elevation_source, elevations = read_min_con(watershed, reservoirs)
    fallback = shared_min_con_ratings(elevations)

    all_cases, all_sources, models = {}, {}, {}
    for method in METHODS:
        cases, sources = all_cases[method], all_sources[method] = {}, {}
        for code in COMPONENTS:
            case = f"{method}_{code}"
            csv_path = watershed / "runs" / case / PERIOD / f"{case}-{PERIOD}.csv.gz"
            if csv_path.is_file():
                cases[code], note, models[case] = load_case(csv_path, case, elevations, fallback, month_day)
                sources[code] = f"{csv_path.relative_to(watershed)}. {note}"
            else:
                sources[code] = f"Missing {csv_path.relative_to(watershed)}."
    baseline_csv = watershed / "runs" / NOFIRO / PERIOD / f"{NOFIRO}-{PERIOD}.csv.gz"
    baseline_values = None
    baseline_source = f"Missing {baseline_csv.relative_to(watershed)}."
    if baseline_csv.is_file():
        baseline_values, note, models[NOFIRO] = load_case(baseline_csv, NOFIRO, elevations, fallback, month_day)
        baseline_source = f"{baseline_csv.relative_to(watershed)}. {note}"
    frames = [frame for cases in all_cases.values() for frame in cases.values()]
    if baseline_values is not None:
        frames.append(baseline_values)
    if not frames:
        raise ValueError(f"No WAT CSV exports found under {watershed / 'runs'}")
    years = sorted(set.intersection(*(set(frame[SYSTEM].dropna().index) for frame in frames)))
    if not years:
        raise ValueError(f"Available WAT runs have no common complete {label} records")
    if len(frames) < 1 + len(METHODS) * len(COMPONENTS):
        print(f"Found {len(frames)} of 17 exports. Missing runs are shown on the pages.")
    locations = [*reservoirs, SYSTEM]
    combined = pd.concat([frame.loc[years] for frame in frames])
    ranges = [[0, max(1, combined[name].max() * 1.07)] for name in locations]
    output.mkdir(parents=True, exist_ok=True)
    (output / "plotly.min.js").write_text(get_plotlyjs(), encoding="utf-8")
    for method in METHODS:
        page = output / f"{method}.html"
        cases = dict(all_cases[method])
        if baseline_values is not None:
            cases[NOFIRO] = baseline_values
        sources = {**all_sources[method], NOFIRO: baseline_source}
        write_page(page, method, cases, sources, locations, years, ranges, elevation_source, label, end_label)
        print(page)
    write_settings(output / "settings.html", models, baseline)
    print(f"Common complete {label} years: {len(years)} ({years[0]}–{years[-1]})")
    samples = {f"{method}_{code}": frame.loc[years] for method, cases in all_cases.items()
               for code, frame in cases.items()}
    if baseline_values is not None:
        samples = {NOFIRO: baseline_values.loc[years], **samples}
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watershed", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--date", choices=("05-31", "09-01"), default="05-31", help="Calendar date (MM-DD)")
    parser.add_argument("--baseline-report", type=Path, help="Optional pre-change model report")
    args = parser.parse_args()
    month_day = tuple(map(int, args.date.split("-")))
    build(args.watershed.resolve(), args.output.resolve(), month_day, args.baseline_report)


if __name__ == "__main__":
    main()
