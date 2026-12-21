"""Generate a portable WAT_ANALYSIS folder from local WAT results."""

from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from compare_wat_may31 import METHODS, build as build_storage

from storage_duration import write_duration_page

REPORTS = (
    ("Daily operations", (
        ("Compare storage and outflow", "Hydrographs/Comparison_hydrographs.html"),
        (f"{METHODS[0]} hydrographs", f"Hydrographs/{METHODS[0]}_hydrographs.html"),
        (f"{METHODS[1]} hydrographs", f"Hydrographs/{METHODS[1]}_hydrographs.html"),
    )),
    ("Seasonal storage", (
        ("Duration curves · May 31 and September 1", "Duration/index.html"),
        (f"May 31 box plots · {METHODS[0]}", f"May31/{METHODS[0]}.html"),
        (f"May 31 box plots · {METHODS[1]}", f"May31/{METHODS[1]}.html"),
        (f"September 1 box plots · {METHODS[0]}", f"Sep01/{METHODS[0]}.html"),
        (f"September 1 box plots · {METHODS[1]}", f"Sep01/{METHODS[1]}.html"),
    )),
    ("Salem unregulated volume · February–August", (
        ("System storage vs. NOFIRO", "SalemFlow/system.html"),
        ("Reservoir storage vs. NOFIRO", "SalemFlow/index.html"),
        ("Tributary target misses · Combined and BiOp", "SalemFlow/tributary.html"),
    )),
    ("Model settings", (("Run settings audit", "Sep01/settings.html"),)),
)


def write_index(folder):
    content = []
    for heading, links in REPORTS:
        items = []
        for label, relative in links:
            if not (folder / relative).is_file():
                raise FileNotFoundError(folder / relative)
            items.append(f'<li><a href="{relative}">{label}</a></li>')
        if items:
            content.append(f"<section><h2>{heading}</h2><ul>{''.join(items)}</ul></section>")
    (folder / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>WAT analysis</title>'
        '<style>body{max-width:960px;margin:32px auto;padding:0 20px;font:16px system-ui;color:#233849}'
        'h1{margin:0 0 24px}h2{font-size:1.16rem;margin:0 0 .5rem}'
        'nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:16px}'
        'section{padding:16px 20px;border:1px solid #dbe3ea;border-radius:8px;background:#f6f9fb}'
        'ul{margin:0;padding-left:1.2em}li{margin:.4em 0}a{color:#17638a}'
        'details{margin:24px 0}summary{cursor:pointer;font-weight:600}'
        'table{border-collapse:collapse;width:100%}th,td{padding:.65rem;border:1px solid #dbe3ea;'
        'text-align:left;vertical-align:top}thead{background:#eef4f7}</style>'
        '<h1>WAT analysis</h1>'
        '<nav aria-label="Analysis reports">' + "".join(content) + '</nav>'
        '<details><summary>How the FIRO allocation schemes work</summary>'
        '<p><strong>FXFIRO</strong> uses the same allocation across components. Hills Creek and '
        'Lookout Point share their joint limit. The remaining Salem capacity is distributed '
        'among the other projects in proportion to conservation storage.</p>'
        '<p><strong>SCFIRO</strong> holds the pair fixed and increases the common percentage '
        'for the other projects by component, subject to local caps and daily downstream limits.</p>'
        '<p><strong>NOFIRO</strong> is the baseline without FIRO or forecast prerelease.</p>'
        '</details></html>',
        encoding="utf-8",
    )


def build(watershed, output, baseline_report=None):
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="wat-analysis-", dir=output.parent) as staging:
        folder = Path(staging)
        hydrographs = Path(__file__).with_name("plot_wat_hydrographs.py")
        subprocess.run(
            [sys.executable, str(hydrographs), str(watershed), "--output", str(folder / "Hydrographs")],
            check=True,
        )
        may = build_storage(watershed, folder / "May31", (5, 31), baseline_report)
        sep = build_storage(watershed, folder / "Sep01", (9, 1), baseline_report)
        write_duration_page(folder / "Duration", {"May 31": may, "September 1": sep})
        salem = folder / "SalemFlow"
        flow = watershed / "Daily_Unreg.csv"
        subprocess.run([sys.executable, str(hydrographs.with_name("rank_wat_storage.py")),
                        str(flow), "--date-column", "Date", "--salem-column", "SLM_Unreg",
                        "--flow-units", "cfs", "--inputs", str(watershed),
                        "--output", str(salem / "index.html")], check=True)
        subprocess.run([sys.executable, str(hydrographs.with_name("tributary_misses.py")),
                        "--salem", str(flow), "--metadata", str(watershed), "--inputs",
                        str(watershed), "--output", str(salem / "tributary.html")], check=True)
        write_index(folder)
        shutil.copytree(folder, output, dirs_exist_ok=True)
