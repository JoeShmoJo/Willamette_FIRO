"""Plot selectable calendar-year storage and outflow from WAT CSV exports."""

import argparse
from html import escape
import json
from pathlib import Path

import numpy as np
import pandas as pd
from plotly.offline import get_plotlyjs

from run_csv_por_plots import captured_firo_target, conservation_storage_ratings

from rank_wat_storage import rank_flow
from compare_wat_may31 import (
    FAMILIES, COMPONENTS, METHODS, NOFIRO, PERIOD, REPO, SYSTEM, min_con_thresholds,
    read_min_con, shared_min_con_ratings,
)

PASS_THROUGH = ("Dexter", "Big Cliff")
INTERNAL_RELEASES = {"Hills Creek", "Green Peter"}


def load_run(csv_path, case, reservoirs, elevations, fallback):
    header = set(pd.read_csv(csv_path, nrows=0).columns)
    names = [*reservoirs, *(name for name in PASS_THROUGH
                            if {f"{name}__Stor", f"{name}__Flow-OUT"} <= header)]
    storage = {f"{name}__Stor": name for name in names}
    outflow = {f"{name}__Flow-OUT": name for name in names}
    daily = pd.read_csv(csv_path, usecols=["Timestamp", *storage, *outflow])
    stamps = pd.DatetimeIndex(pd.to_datetime(daily.pop("Timestamp"), errors="raise"))
    if stamps.hasnans or stamps.has_duplicates or not stamps.equals(stamps.normalize()):
        raise ValueError(f"{csv_path}: expected unique daily midnight interval-end timestamps")
    daily.index = stamps - pd.Timedelta(days=1)
    daily = daily.sort_index().apply(pd.to_numeric, errors="coerce")
    daily = daily.where(np.isfinite(daily) & daily.ge(0))
    thresholds, provenance, model = min_con_thresholds(csv_path, case, elevations, fallback)
    above = (daily[[f"{name}__Stor" for name in reservoirs]].rename(columns=storage) - thresholds).clip(lower=0)
    releases = [column for column, name in outflow.items()
                if name in reservoirs and name not in INTERNAL_RELEASES]
    daily["System__Stor"] = above.sum(axis=1, min_count=len(reservoirs)) / 1000
    daily["System__Flow-OUT"] = daily[releases].sum(axis=1, min_count=len(releases))
    daily[list(storage)] = daily[list(storage)] / 1000
    result = {}
    for year in sorted(set(daily.index.year) & set(range(1935, 2020))):
        dates = pd.date_range(f"{year}-01-01", f"{year}-12-31")
        year_data = daily.reindex(dates).round(2)
        values = json.loads(year_data.T.to_json(orient="values", double_precision=2))
        result[year] = dict(zip(year_data.columns, values))
    return result, provenance, names, model


def target_curve(watershed, case, model, reservoirs, calendar):
    if case == NOFIRO:
        return None, "NOFIRO baseline has no FIRO target overlay."
    compute = model.get("compute", {})
    config = compute.get("effective_alternative_configuration") or {}
    if config.get("firoActive") is False:
        return {}, "FIRO inactive in the compute report."
    relative = config.get("firoSpaceConfigCSV")
    method, code = case.split("_")
    family = FAMILIES[method]
    relative = relative or f"scripts/externalRules/FIRO_SPACEConfig_{family}_{code}.csv"
    resolved = (compute.get("baseline_configuration") or {}).get("resolved") or {}
    embedded_path = (resolved.get("table_paths") or {}).get("firoSpaceConfigCSV")
    table = None
    if embedded_path and embedded_path.replace("\\", "/") == relative.replace("\\", "/"):
        _, table = captured_firo_target(compute)
    if table is not None:
        source = f"FIRO target captured in the compute report ({relative})."
    else:
        path = watershed / relative
        if not path.is_file():
            return None, f"FIRO target unavailable: {relative}."
        table = pd.read_csv(path, encoding="utf-8-sig", comment="#").set_index(["Month", "Day"])
        source = f"FIRO target from the current watershed file ({relative})."
    return calendar_curves(table, reservoirs, calendar), source


def calendar_curves(table, reservoirs, calendar):
    names = {str(column).strip().casefold(): column for column in table}
    curves = {}
    for name in reservoirs:
        column = names.get(name.casefold())
        if column is None:
            continue
        series = pd.to_numeric(table[column], errors="raise").reindex(calendar)
        if pd.isna(series.loc[(2, 29)]):
            series.loc[(2, 29)] = (series.loc[(2, 28)] + series.loc[(3, 1)]) / 2
        curves[name] = json.loads(series.where(np.isfinite(series)).to_json(orient="values"))
    return curves


def system_curves(rules, targets, elevations, shared_ratings, model):
    """Sum curve storage using the same MinCon basis as the simulated system series."""
    names = list(elevations.index)
    if any(name not in rules for name in names):
        return None, None
    levels = pd.DataFrame([elevations.to_numpy()], columns=elevations.index.str.casefold())
    captured = {name.casefold(): rating for name, rating in conservation_storage_ratings(model, levels).items()}
    ordinary, firo = [], []
    for name in names:
        elevation, storage, minimum = captured.get(name.casefold(), shared_ratings[name])
        rule = np.asarray(rules[name], dtype=float)
        ordinary.append(np.maximum(np.interp(rule, elevation, storage) - minimum, 0))
        if targets is not None:
            target = np.asarray(targets.get(name, rule), dtype=float)
            target = np.fmax(rule, target)
            target[~np.isfinite(rule)] = np.nan
            firo.append(np.maximum(np.interp(target, elevation, storage) - minimum, 0))

    def summed(curves):
        values = pd.Series(np.sum(curves, axis=0) / 1000)
        return json.loads(values.to_json(orient="values", double_precision=3))

    return summed(ordinary), summed(firo) if firo else None


def storage_curves(curves, ratings):
    """Convert elevation targets onto the displayed reservoir storage scale."""
    result = {}
    for name, values in curves.items():
        elevation, storage = ratings[name]
        volume = np.interp(np.asarray(values, dtype=float), elevation, storage, left=np.nan, right=np.nan)
        result[name] = json.loads(pd.Series(volume / 1000).to_json(orient="values", double_precision=3))
    return result


PAGE_SCRIPT = """
const {targets, rules, systemRules, methods, elevationScales, salem} = JSON.parse(document.getElementById('data').textContent);
const data = window.watSeries;
const components = document.getElementById('components');
const schemes = document.getElementById('schemes');
const baseline = document.getElementById('baseline');
const years = document.getElementById('years');
const status = document.getElementById('status');
const selected = control => Array.from(control.querySelectorAll('input:checked'), box => box.value);
function selectedCases() {
    const chosen = (schemes ? selected(schemes) : methods).flatMap(method =>
        selected(components).map(code => ({method, code, key:method+'_'+code})));
    if (baseline?.checked) chosen.unshift({method:'NOFIRO',code:'',key:'NOFIRO'});
    return chosen;
}
const colors = ['#17638a','#ad1760','#14763f','#a85b15','#553c97','#008578','#805444','#393f56'];
const dashes = ['solid','dash','dashdot','dot','longdash','longdashdot','12px,3px,2px,3px','3px,3px,9px,3px'];
const codes = 'ACEHIJKM';
const calendars = new Map();
function calendar(year) {
    if (!calendars.has(year)) {
        const x = [], dates = [];
        for (let t = Date.UTC(year,0,1); t < Date.UTC(year+1,0,1); t += 86400000) {
            const actual = new Date(t).toISOString().slice(0,10);
            dates.push(actual);
            x.push('2000' + actual.slice(4));
        }
        calendars.set(year, {x, dates});
    }
    return calendars.get(year);
}
function interpolate(value, from, to) {
    let low = 0, high = from.length - 1;
    if (value <= from[0]) return to[0];
    if (value >= from[high]) return to[high];
    while (high - low > 1) {
        const mid = (low + high) >> 1;
        if (value < from[mid]) high = mid;
        else low = mid;
    }
    return to[low] + (value - from[low]) * (to[high] - to[low]) / (from[high] - from[low]);
}
function fittedRange(traces, axis) {
    let low = Infinity, high = -Infinity;
    for (const trace of traces) {
        if ((trace.yaxis || 'y') !== axis) continue;
        for (const value of trace.y) {
            if (!Number.isFinite(value)) continue;
            low = Math.min(low, value);
            high = Math.max(high, value);
        }
    }
    if (!Number.isFinite(low)) return [0, 1];
    const padding = Math.max((high - low) * .06, Math.abs(high) * .002, .01);
    return [Math.max(0, low - padding), high + padding];
}
function elevationAxis(scale, range, traces) {
    if (!scale) return null;
    const [feet, kaf] = scale;
    const [low, high] = range;
    if (high < kaf[0] || low > kaf.at(-1)) return null;
    const bottom = interpolate(low, kaf, feet);
    const top = interpolate(high, kaf, feet);
    const rough = Math.max((top - bottom) / 5, .1);
    const power = 10 ** Math.floor(Math.log10(rough));
    const step = [1, 2, 5, 10].map(n => n * power).find(n => n >= rough);
    const labels = [];
    for (let i = Math.ceil(bottom / step); i <= Math.floor(top / step); i++) labels.push(i * step);
    if (!labels.length) labels.push((bottom + top) / 2);
    // A transparent point activates the overlay axis. The actual traces all use storage.
    traces.push({x:['2000-01-01'],y:[low],yaxis:'y3',type:'scatter',mode:'markers',
        opacity:0,showlegend:false,hoverinfo:'skip'});
    return {overlaying:'y',matches:'y',anchor:'x',side:'right',showgrid:false,range,autorange:false,
        title:{text:'Elevation (ft)'},tickmode:'array',
        tickvals:labels.map(v => interpolate(v, feet, kaf)),
        ticktext:labels.map(v => Number(v.toFixed(2)).toString())};
}
function draw(section) {
    if (!section.open) return;
    const reservoir = section.dataset.reservoir;
    const system = reservoir === 'System';
    const units = 'KAF';
    const traces = [];
    const activeYears = selected(years);
    const cases = selectedCases();
    if (!system && rules[reservoir]?.some(value => value !== null)) {
        traces.push({x:calendar(2000).x,y:rules[reservoir],type:'scatter',mode:'lines',
            name:'FIRO design rule curve',line:{color:'#171717',dash:'dash',width:2.5}});
    }
    const shownRules = new Set();
    cases.forEach(({method,code,key}) => {
        const style = key === 'NOFIRO' ? 'dot' : dashes[codes.indexOf(code)];
        const width = key === 'NOFIRO' ? 2.5 : methods.length === 1 ? 1.7 : method === methods[0] ? 3 : 1.3;
        const systemRule = systemRules[key];
        const signature = JSON.stringify(systemRule);
        if (system && systemRule?.some(value => value !== null) && !shownRules.has(signature)) {
            shownRules.add(signature);
            traces.push({x:calendar(2000).x,y:systemRule,type:'scatter',mode:'lines',
                name:'System design rule curve · '+key,line:{color:'#171717',dash:'dash',width:2.5},
                hovertemplate:'%{x|%b %d}: %{y:,.2f} KAF<extra>%{fullData.name}</extra>'});
        }
        const target = targets[key]?.[reservoir];
        if (target?.some(value => value !== null)) {
            traces.push({x:calendar(2000).x,y:target,type:'scatter',mode:'lines',
                name:key+' FIRO target',line:{color:method===methods[0]?'#444b55':'#7c8490',dash:style,width:width+0.5},
                hovertemplate:'%{x|%b %d}: %{y:,.2f} '+units+'<extra>%{fullData.name}</extra>'});
        }
        activeYears.forEach((year,index) => {
            const {x,dates} = calendar(Number(year));
            ['Flow-OUT','Stor'].forEach(parameter => {
                const y = data[key]?.[year]?.[reservoir+'__'+parameter];
                if (!y?.some(value => value !== null)) return;
                const flow = parameter === 'Flow-OUT';
                traces.push({x,y,customdata:dates,type:'scatter',mode:'lines',
                    xaxis:flow ? 'x2' : 'x',yaxis:flow ? 'y2' : 'y',
                    name:key+' · '+year,legendgroup:key+'-'+year,showlegend:!flow,
                    line:{color:colors[index%colors.length],dash:style,width},
                    hovertemplate:'%{customdata}: %{y:,.2f} '+(flow?'cfs':units)+'<extra>%{fullData.name}</extra>'});
            });
        });
    });
    const axis = {type:'date',range:['2000-01-01','2000-12-31'],dtick:'M1',tickformat:'%b'};
    const storageRange = fittedRange(traces, 'y');
    const flowRange = fittedRange(traces, 'y2');
    const rightAxis = elevationAxis(elevationScales[reservoir], storageRange, traces);
    Plotly.react(section.querySelector('.chart'), traces, {
        height:570, margin:{l:65,r:rightAxis ? 85 : 16,t:16,b:80}, template:'plotly_white',
        xaxis:{...axis,showticklabels:false,anchor:'y'}, xaxis2:{...axis,matches:'x',anchor:'y2'},
        yaxis:{domain:[.53,1],range:storageRange,autorange:false,title:{text:system?'Storage above MinCon (KAF)':'Pool storage (KAF)'}},
        ...(rightAxis ? {yaxis3:rightAxis} : {}),
        yaxis2:{domain:[0,.44],range:flowRange,autorange:false,title:{text:'Outflow (cfs)'}},
        legend:{orientation:'h',y:-.08},hovermode:'closest',
    }, {responsive:true,displaylogo:false});
}
const sections = Array.from(document.querySelectorAll('.reservoir'));
function redraw() {
    const activeYears = selected(years);
    const cases = selectedCases();
    document.getElementById('year-summary').textContent = 'Years: ' + (activeYears.join(', ') || 'none');
    const missing = cases.flatMap(({key}) => activeYears.filter(year => !data[key]?.[year])
        .map(year => key+' / '+year));
    status.textContent = !cases.length || !activeYears.length
        ? 'Select at least one allocation scheme, component, and year.'
        : missing.length ? 'Unavailable: ' + missing.join(', ') : '';
    sections.forEach(draw);
}
schemes?.addEventListener('change',redraw);
baseline?.addEventListener('change',redraw);
components.addEventListener('change',redraw);
years.addEventListener('change',redraw);
const order = document.getElementById('year-order');
const boxes = Array.from(years.querySelectorAll('input'));
const ranked = boxes.filter(box => Number.isFinite(salem[box.value]))
    .sort((a,b) => salem[a.value] - salem[b.value] || a.value - b.value);
const unranked = boxes.filter(box => !Number.isFinite(salem[box.value]));
function orderYears() {
    const dry = order.value === 'dry';
    (dry ? ranked.concat(unranked) : boxes).forEach((box,i) => {
        const label = box.parentElement;
        const volume = salem[box.value];
        const text = Number.isFinite(volume)
            ? '#' + (i+1) + '  ' + box.value + ' · ' + volume.toLocaleString('en-US',{maximumFractionDigits:1})
            : box.value + ' · unranked';
        label.lastChild.textContent = ' ' + (dry ? text : box.value);
        years.appendChild(label);
    });
    years.scrollTop = 0;
    redraw();
}
order.addEventListener('change', orderYears);
function selectDriest(count) {
    if (count) order.value = 'dry';
    const chosen = new Set(ranked.slice(0,count));
    boxes.forEach(box => box.checked = chosen.has(box));
    orderYears();
}
document.getElementById('dry-one').onclick = () => selectDriest(1);
document.getElementById('dry-five').onclick = () => selectDriest(5);
document.getElementById('clear-years').onclick = () => selectDriest(0);
sections.forEach(section => section.addEventListener('toggle', () => {
    if (section.open) requestAnimationFrame(() => draw(section));
}));
redraw();
"""


def write_page(path, title, methods, data, locations, provenance, missing, targets, rules, system_rules, elevation_scales, salem):
    def checks(values, selected):
        return "".join(f'<label><input type="checkbox" value="{value}"'
                       f'{" checked" if value in selected else ""}> {value}</label>' for value in values)

    years = sorted({year for runs in data.values() for year in runs})
    shared_years = set.intersection(*(set(runs) for runs in data.values()))
    start_year = 2018 if 2018 in shared_years else max(shared_years, default=years[-1])
    codes = list(dict.fromkeys(key.split("_")[1] for key in data if key != NOFIRO))
    sections = "".join(
        f'<details class="reservoir" data-reservoir="{escape(location)}"'
        f'{" open" if location in (SYSTEM, locations[0]) else ""}>'
        f'<summary>{escape(location)}</summary><div class="chart"></div></details>'
        for location in [*locations, SYSTEM]
    )
    details = "".join(f"<li>{escape(case)}: {escape(note)}</li>" for case, note in provenance.items())
    warning = f'<p>Unavailable cases: {escape(", ".join(missing))}.</p>' if missing else ""
    payload = json.dumps(dict(targets=targets, rules=rules, systemRules=system_rules, methods=methods,
                              elevationScales=elevation_scales, salem=salem),
                         separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    data_scripts = '<script>window.watSeries = {};</script>' + "".join(
        f'<script src="data/{case}.js"></script>' for case in data
    )
    links = '<a href="../index.html">WAT analysis</a> · ' + " · ".join(f'<a href="{name}_hydrographs.html">{name}</a>' for name in METHODS)
    links += ' · <a href="Comparison_hydrographs.html">Compare allocation schemes</a>'
    scheme_controls = ''
    scheme_note = ''
    if len(methods) > 1:
        scheme_controls = (
            '<fieldset><legend>Allocation schemes</legend><div id="schemes">'
            + checks(methods, methods) + '</div></fieldset>'
        )
        scheme_note = f'{METHODS[0]} lines are thicker. {METHODS[1]} lines are thinner. '
    baseline_control = (
        '<label><input id="baseline" type="checkbox" checked> NOFIRO baseline</label>'
        if NOFIRO in data else '<p>NOFIRO baseline export unavailable.</p>'
    )
    path.write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{title} storage and outflow</title>'
        '<script src="plotly.min.js"></script><style>'
        'body{max-width:1320px;margin:20px auto;padding:0 18px;font:15px system-ui;color:#233849}'
        '.selection-ribbon{position:sticky;top:0;z-index:100;background:#fff;'
        'padding:.4rem 0;border-bottom:1px solid #dbe3ea;max-height:45vh;overflow:auto}'
        '#schemes,#components,#years{display:flex;gap:5px 14px;flex-wrap:wrap}'
        '.year-tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:.5rem 0}'
        '.year-tools select,.year-tools button{font:inherit;padding:3px 7px;cursor:pointer}'
        '#years{max-height:24vh;overflow:auto;padding:.25rem 0}'
        '#status:empty{display:none}'
        'fieldset{border:0;padding:0;margin:.6rem 0}legend,summary{font-weight:600}'
        'label{white-space:nowrap}details{margin:.5rem 0}summary{cursor:pointer}'
        '.reservoir{border-top:1px solid #dbe3ea;padding-top:.7rem}</style>'
        f'<nav>{links}</nav><h1>{title} · Storage and outflow</h1>'
        '<div class="selection-ribbon" role="region" aria-label="Hydrograph selections">'
        + scheme_controls + baseline_control + '<fieldset><legend>FIRO components</legend><div id="components">'
        + checks(codes, codes[:1]) + '</div></fieldset>'
        '<details open><summary id="year-summary">Years</summary>'
        '<div class="year-tools"><label>Year order <select id="year-order">'
        '<option value="calendar">Calendar year</option><option value="dry">Driest to wettest</option>'
        '</select></label><button id="dry-one">Driest year</button><button id="dry-five">5 driest</button>'
        '<button id="clear-years">Clear years</button> Salem unregulated volume · Feb–Aug (KAF)</div>'
        '<div id="years">'
        + checks(years, [start_year]) + '</div></details>'
        '<p id="status" aria-live="polite"></p></div>'
        '<p>Calendar years set the color. Components set the line style. ' + scheme_note +
        'The right-hand elevation scale uses the shared elevation–storage rating. '
        'Gray lines are configured FIRO targets. The black dashed line is the 2001 rule curve used for FIRO design. '
        'Dates outside a run and days with blank FIRO targets appear as gaps.</p>'
        + warning + sections
        + '<details><summary>System definition and run sources</summary>'
        '<p>System storage sums storage above MinCon across the 11 FIRO reservoirs. '
        'The system rule and FIRO curves sum reservoir storage targets on the same basis. '
        'A blank FIRO target contributes the ordinary rule curve. '
        'System outflow excludes Hills Creek and Green Peter to avoid counting their releases twice.</p>'
        f'<ul>{details}</ul></details>'
        + data_scripts + f'<script id="data" type="application/json">{payload}</script>'
        + f'<script>{PAGE_SCRIPT}</script></html>',
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watershed", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    flow = args.watershed / "Daily_Unreg.csv"
    if not flow.is_file():
        flow = REPO / "shared/common_data/Daily_Unreg.csv"
    salem = rank_flow(flow, "Date", "SLM_Unreg", "cfs")["Feb–Aug"].to_dict()
    projects = pd.read_csv(REPO / "FIRO_COMPONENTS/data/01_projects_physical.csv")
    reservoirs = list(projects.project_name)
    _, elevations = read_min_con(args.watershed, reservoirs)
    fallback = shared_min_con_ratings(elevations)
    shared = pd.read_csv(REPO / "shared/common_data/ElevStor.csv")
    shared_ratings = {}
    for name, group in shared[shared.Reservoir.isin(reservoirs)].groupby("Reservoir"):
        ordered = group.sort_values("Elev")
        shared_ratings[name] = (ordered.Elev.to_numpy(), ordered.Stor.to_numpy(), fallback[name])
    ratings = {}
    for name, group in shared[shared.Reservoir.isin([*reservoirs, *PASS_THROUGH])].groupby("Reservoir"):
        ordered = group.sort_values("Elev")
        ratings[name] = (ordered.Elev.to_numpy(), ordered.Stor.to_numpy())
    elevation_scales = {
        name: [feet.tolist(), (storage / 1000).tolist()]
        for name, (feet, storage) in ratings.items()
    }
    days = pd.date_range("2000-01-01", "2000-12-31")
    calendar = pd.MultiIndex.from_arrays([days.month, days.day])
    rule_path = Path("shared/common_data/FIRO_Design_Rule_Curves_2001.csv")
    rule_table = pd.read_csv(REPO / rule_path, parse_dates=["Date"])
    dates = rule_table.pop("Date")
    if not dates.equals(pd.Series(pd.date_range("2001-01-01", "2001-12-31"), name="Date")):
        raise ValueError(f"Expected the complete 2001 FIRO design calendar in {rule_path}")
    rule_table.index = pd.MultiIndex.from_arrays([dates.dt.month, dates.dt.day])
    rules = calendar_curves(rule_table, reservoirs, calendar)
    display_rules = storage_curves(rules, ratings)
    data_dir = args.output / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (args.output / "plotly.min.js").write_text(get_plotlyjs(), encoding="utf-8")
    all_data, all_provenance, all_missing, all_targets, all_system_rules = {}, {}, [], {}, {}
    all_locations = list(reservoirs)
    for method in (NOFIRO, *METHODS):
        data, provenance, missing, targets, system_rules = {}, {}, [], {}, {}
        locations = list(reservoirs)
        for code in (("",) if method == NOFIRO else COMPONENTS):
            case = NOFIRO if method == NOFIRO else f"{method}_{code}"
            csv_path = args.watershed / "runs" / case / PERIOD / f"{case}-{PERIOD}.csv.gz"
            if csv_path.is_file():
                years, rating, names, model = load_run(csv_path, case, reservoirs, elevations, fallback)
                if years:
                    data[case] = years
                    encoded = json.dumps(years, separators=(",", ":"), allow_nan=False)
                    (data_dir / f"{case}.js").write_text(
                        f"window.watSeries[{json.dumps(case)}] = {encoded};\n", encoding="utf-8",
                    )
                    locations.extend(name for name in names if name not in locations)
                    curve, curve_note = target_curve(args.watershed, case, model, reservoirs, calendar)
                    system_rule, system_firo = system_curves(rules, curve, elevations, shared_ratings, model)
                    targets[case] = storage_curves(curve or {}, ratings)
                    if system_rule is not None:
                        system_rules[case] = system_rule
                    else:
                        curve_note += " System curves unavailable: incomplete ordinary rule-curve inputs."
                    if system_firo is not None:
                        targets[case][SYSTEM] = system_firo
                    provenance[case] = f"{csv_path.relative_to(args.watershed)}. {rating} {curve_note}"
                    continue
            missing.append(case)
        if method == NOFIRO:
            all_data.update(data)
            all_provenance.update(provenance)
            all_system_rules.update(system_rules)
            all_missing.extend(missing)
            continue
        if not data:
            raise ValueError(f"No {method} exports with calendar-year data")
        path = args.output / f"{method}_hydrographs.html"
        provenance["FIRO design rule curve"] = str(rule_path)
        baseline_data = {NOFIRO: all_data[NOFIRO]} if NOFIRO in all_data else {}
        baseline_notes = {NOFIRO: all_provenance[NOFIRO]} if NOFIRO in all_provenance else {}
        baseline_rules = {NOFIRO: all_system_rules[NOFIRO]} if NOFIRO in all_system_rules else {}
        write_page(path, method, [method], {**baseline_data, **data}, locations,
                   {**baseline_notes, **provenance}, missing, targets, display_rules,
                   {**baseline_rules, **system_rules}, elevation_scales, salem)
        print(path)
        all_data.update(data)
        all_provenance.update(provenance)
        all_missing.extend(missing)
        all_targets.update(targets)
        all_system_rules.update(system_rules)
        all_locations.extend(name for name in locations if name not in all_locations)
    path = args.output / "Comparison_hydrographs.html"
    write_page(path, " and ".join(METHODS), METHODS, all_data, all_locations, all_provenance,
               all_missing, all_targets, display_rules, all_system_rules, elevation_scales, salem)
    print(path)


if __name__ == "__main__":
    main()
