"""Generate a portable WAT_ANALYSIS folder from local WAT results."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from compare_wat_may31 import build as build_storage

from storage_duration import write_duration_page

REPORTS = {
    "Hydrographs": (
        ("Compare PGFIRO and OSFIRO", "Hydrographs/Comparison_hydrographs.html"),
        ("PGFIRO", "Hydrographs/PGFIRO_hydrographs.html"),
        ("OSFIRO", "Hydrographs/OSFIRO_hydrographs.html"),
    ),
    "May 31 storage above MinCon": (
        ("PGFIRO", "May31/PGFIRO.html"),
        ("OSFIRO", "May31/OSFIRO.html"),
    ),
    "September 1 storage above MinCon": (
        ("PGFIRO", "Sep01/PGFIRO.html"),
        ("OSFIRO", "Sep01/OSFIRO.html"),
    ),
    "Storage duration curves": (("May 31 and September 1", "Duration/index.html"),),
    "Model settings": (("Run settings audit", "Sep01/settings.html"),),
}


def write_index(folder, existing_output=None):
    content = []
    reports = dict(REPORTS)
    salem_root = existing_output if existing_output is not None else folder
    salem_page = "SalemFlow/index.html"
    if (salem_root / salem_page).is_file():
        reports["Storage change by Salem flow rank"] = (("Compare with NOFIRO", salem_page),)
    for heading, links in reports.items():
        for _, relative in links:
            root = salem_root if relative == salem_page else folder
            if not (root / relative).is_file():
                raise FileNotFoundError(root / relative)
        items = "".join(f'<li><a href="{relative}">{label}</a></li>' for label, relative in links)
        content.append(f"<section><h2>{heading}</h2><ul>{items}</ul></section>")
    (folder / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>WAT analysis</title>'
        '<style>body{max-width:720px;margin:32px auto;padding:0 20px;font:16px system-ui;color:#233849}'
        'section{border-top:1px solid #dbe3ea}li{margin:.35em 0}a{color:#17638a}'
        'table{border-collapse:collapse;width:100%}th,td{padding:.65rem;border:1px solid #dbe3ea;'
        'text-align:left;vertical-align:top}thead{background:#eef4f7}</style>'
        '<h1>WAT analysis</h1>'
        '<p><strong>PGFIRO (Progressive)</strong> starts with each reservoir’s local FIRO capability '
        'and optimizes under shared downstream limits.</p>'
        '<p><strong>OSFIRO (Optimized Shares)</strong> starts with downstream capacity shares based on '
        'upstream conservation storage, then optimizes under the same limits.</p>'
        '<p><strong>NOFIRO</strong> is the baseline with FIRO space and perfect-forecast prerelease disabled.</p>'
        '<h2>How the FIRO curves are constructed</h2>'
        '<table><thead><tr><th scope="col">Step</th>'
        '<th scope="col">Start with reservoir FIRO limits (PGFIRO)</th>'
        '<th scope="col">Start with proportional storage shares (OSFIRO)</th></tr></thead>'
        '<tbody><tr><th scope="row">Starting point</th>'
        '<td>Find the largest feasible curve area for each reservoir using its at-site FIRO cap.</td>'
        '<td>At each control point, divide the available space among upstream reservoirs in proportion '
        'to their conservation storage between MinCon and MaxCon. Each reservoir starts with the '
        'best curve that fits its tightest downstream share, joint limit share, and at-site cap.</td></tr>'
        '<tr><th scope="row">Fit the shared limits</th>'
        '<td>Choose feasible curves that retain as much of each reservoir’s locally achievable '
        'curve area as possible, measured by the smallest retained fraction across reservoirs. '
        'Then maximize total storage-days at that retained fraction.</td>'
        '<td>Use the same two optimization steps, with an added requirement that each reservoir '
        'keeps at least the storage-days of its starting curve. Final curves can exceed the '
        'initial shares where the shared limits allow it.</td></tr></tbody></table>'
        '<p>Both methods check the at-site caps, downstream control-point limits, and the joint '
        'Lookout Point–Hills Creek limit on each day. Curve area is measured in thousand acre-foot-days. '
        'For the constant-offset case (M), PGFIRO raises offsets from zero, while OSFIRO starts '
        'from the proportional shares. Both stop increasing an offset when a relevant limit binds.</p>'
        + "".join(content) + '</html>',
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watershed", type=Path)
    parser.add_argument("--output", type=Path, default=Path("WAT_ANALYSIS"))
    parser.add_argument("--baseline-report", type=Path, help="Optional pre-change model report")
    args = parser.parse_args()
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    watershed = args.watershed.resolve()
    with TemporaryDirectory(prefix="wat-analysis-", dir=output.parent) as staging:
        folder = Path(staging)
        hydrographs = Path(__file__).with_name("plot_wat_hydrographs.py")
        subprocess.run(
            [sys.executable, str(hydrographs), str(watershed), "--output", str(folder / "Hydrographs")],
            check=True,
        )
        may = build_storage(watershed, folder / "May31", (5, 31), args.baseline_report)
        sep = build_storage(watershed, folder / "Sep01", (9, 1), args.baseline_report)
        write_duration_page(folder / "Duration", {"May 31": may, "September 1": sep})
        write_index(folder, existing_output=output)
        shutil.copytree(folder, output, dirs_exist_ok=True)
    print(f"Open: {output / 'index.html'}")


if __name__ == "__main__":
    main()
