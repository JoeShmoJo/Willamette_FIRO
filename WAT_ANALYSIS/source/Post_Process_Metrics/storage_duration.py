"""Plot empirical storage exceedance for the annual diagnostics samples."""

from html import escape
import json

from compare_wat_may31 import METHODS


def write_duration_page(output, samples_by_date):
    first_day = next(iter(samples_by_date.values()))
    locations = list(next(iter(first_day.values())).columns)
    curves = {
        day: {
            case: {location: sorted(frame[location].tolist(), reverse=True) for location in locations}
            for case, frame in samples.items()
        }
        for day, samples in samples_by_date.items()
    }
    cases = list(dict.fromkeys(case for samples in curves.values() for case in samples))
    defaults = {"NOFIRO", *(f"{method}_A" for method in METHODS)}.intersection(cases) or {cases[0]}
    controls = " ".join(
        f'<label><input type="checkbox" value="{escape(case)}"'
        f'{" checked" if case in defaults else ""}> {escape(case)}</label>' for case in cases
    )
    dates = "".join(f'<option>{escape(day)}</option>' for day in curves)
    sections = "".join(
        f'<details{" open" if location == locations[-1] else ""}><summary>{escape(location)}</summary>'
        '<div class="plot"></div></details>' for location in locations
    )
    baseline_note = "" if "NOFIRO" in cases else "<p>The NOFIRO export was unavailable for this build.</p>"
    payload = json.dumps({"locations": locations, "curves": curves, "cases": cases}, allow_nan=False)
    output.mkdir(parents=True, exist_ok=True)
    (output / "index.html").write_text(f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Storage duration curves</title>
<script src="../May31/plotly.min.js"></script>
<style>
body{{margin:24px auto;padding:0 20px;max-width:1260px;font:16px system-ui;color:#233849}}
header{{position:sticky;top:0;background:white;z-index:2;padding:12px 0;border-bottom:1px solid #dbe3ea}}
fieldset{{margin:8px 0 0;border:0;padding:0;display:flex;flex-wrap:wrap;gap:4px 12px}}
details{{padding:12px 0;border-bottom:1px solid #dbe3ea}}
summary{{cursor:pointer;font-size:1.15rem;font-weight:600}}
.plot{{height:390px}}
</style>
<a href="../index.html">WAT analysis</a>
<h1>Storage duration curves</h1>
<p>Storage above minimum conservation pool, in thousand acre-feet (KAF).
Each curve ranks the annual storage values used in the box plots from highest to lowest.
Flat sections show years with the same storage.
System values sum reservoir storage for each year before ranking.</p>
{baseline_note}
<header><label>Storage date <select id="date">{dates}</select></label>
<fieldset id="cases"><legend>Alternatives</legend>{controls}</fieldset></header>
<main>{sections}</main>
<script id="data" type="application/json">{payload}</script>
<script>
const {{locations, curves, cases}} = JSON.parse(document.getElementById('data').textContent);
const date = document.getElementById('date');
const controls = document.getElementById('cases');
const plots = [...document.querySelectorAll('main details')];
const colors = ['#0072b2','#d55e00','#009e73','#993c84','#687600','#b4500e','#006970','#573c9e'];
function draw(section, index) {{
  if (!section.open) return;
  const location = locations[index];
  const selected = [...controls.querySelectorAll('input:checked')].map(input => input.value);
  const traces = selected.filter(caseName => caseName in curves[date.value]).map(caseName => {{
    const values = curves[date.value][caseName][location];
    const baseline = caseName === 'NOFIRO';
    const component = 'ACEHIJKM'.indexOf(caseName.slice(-1));
    const percent = [0, ...values.map((_, rank) => 100 * (rank + 1) / values.length)];
    const storage = [values[0], ...values];
    return {{type:'scatter', mode:'lines', name:caseName, x:percent, y:storage,
      line:{{shape:'linear', color:baseline ? '#292929' : colors[component],
        dash:baseline ? 'dot' : caseName.startsWith('{METHODS[1]}') ? 'dash' : 'solid', width:2}},
      hovertemplate:'Exceedance rank %{{x:.1f}}%<br>%{{y:.2f}} KAF<extra>%{{fullData.name}}</extra>'}};
  }});
  Plotly.react(section.querySelector('.plot'), traces, {{
    title:{{text:location + ' · ' + date.value}},
    xaxis:{{title:{{text:'Years storage met or exceeded (%)'}}, range:[0,100]}},
    yaxis:{{title:{{text:'Storage above MinCon (KAF)'}}}}, margin:{{t:45,b:65,l:82,r:22}},
    legend:{{orientation:'h', y:-0.23}}, showlegend:true,
    annotations:traces.length ? [] : [{{text:'Select an alternative to show its curve.',
      xref:'paper',yref:'paper',x:.5,y:.5,showarrow:false}}]
  }}, {{responsive:true, displaylogo:false}});
}}
plots.forEach((section,index) => section.addEventListener('toggle', () => draw(section,index)));
const refresh = () => plots.forEach(draw);
date.addEventListener('change',refresh);
controls.addEventListener('change',refresh);
refresh();
</script></html>""", encoding="utf-8")
