"""Archive WAT CSV inputs and build the portable report from that archive."""

import argparse
import json
from pathlib import Path, PureWindowsPath
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from compare_wat_may31 import FAMILIES, FIXED_SCALED, COMPONENTS, METHODS, NOFIRO, PERIOD, matching_report
from run_csv_por_plots import conservation_rule_curve


def copy_input(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def archive_inputs(watershed, archive):
    source = Path("scripts/externalSVs/BasicProjectData.csv")
    copy_input(watershed / source, archive / source)
    rule_path, _ = conservation_rule_curve(watershed / "scripts/externalSVs")
    if rule_path:
        copy_input(rule_path, archive / rule_path.relative_to(watershed))
    for method in METHODS:
        for code in COMPONENTS:
            case = f"{method}_{code}"
            archive_run(watershed, archive, case)
    baseline = Path("runs") / NOFIRO / PERIOD / f"{NOFIRO}-{PERIOD}.csv.gz"
    if FIXED_SCALED or (watershed / baseline).is_file():
        archive_run(watershed, archive, NOFIRO)


def archive_run(watershed, archive, case):
    folder = Path("runs") / case / PERIOD
    relative = folder / f"{case}-{PERIOD}.csv.gz"
    export = watershed / relative
    if not export.is_file():
        raise FileNotFoundError(f"Expected completed WAT export: {export}")
    copy_input(export, archive / relative)
    report, model = matching_report(export, case)
    compute = model.get("compute", {})
    if FIXED_SCALED and not report:
        raise ValueError(f"{case}: no matching compute report within 120 seconds of {export}")
    if report:
        destination = archive / folder / "modelReports" / report.name
        destination.parent.mkdir(parents=True, exist_ok=True)
        captured = {"compute": compute, "operations": model.get("operations", [])}
        destination.write_text(json.dumps(captured, indent=2), encoding="utf-8")
        shutil.copystat(report, destination)

    if case == NOFIRO:
        return
    method, code = case.split("_", 1)
    config = compute.get("effective_alternative_configuration") or {}
    family = FAMILIES[method]
    path = PureWindowsPath(config.get("firoSpaceConfigCSV")
                           or f"scripts/externalRules/FIRO_SPACEConfig_{family}_{code}.csv")
    if path.is_absolute() or path.drive or ".." in path.parts:
        raise ValueError(f"{case}: cannot archive FIRO curve outside the watershed: {path}")
    relative_curve = Path(*path.parts)
    if FIXED_SCALED or (watershed / relative_curve).is_file():
        copy_input(watershed / relative_curve, archive / relative_curve)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watershed", type=Path)
    parser.add_argument("--add-baseline", action="store_true", help="Add NOFIRO to an existing input archive and rebuild")
    args = parser.parse_args()
    report_folder = Path(__file__).resolve().parents[2]
    archive = report_folder / "inputs"
    if args.add_baseline:
        if not archive.is_dir():
            raise FileNotFoundError(archive)
        baseline = archive / "runs" / NOFIRO
        if baseline.exists():
            raise FileExistsError(f"Baseline already archived at {baseline}. Use the report builder to regenerate.")
        with TemporaryDirectory(prefix="wat-baseline-", dir=report_folder) as directory:
            staged = Path(directory)
            archive_run(args.watershed.resolve(), staged, NOFIRO)
            (staged / "runs" / NOFIRO).replace(baseline)
            try:
                build_reports(archive, report_folder)
            except BaseException:
                shutil.rmtree(baseline)
                raise
        return
    if archive.exists():
        raise FileExistsError(f"Archive already exists: {archive}. Use the report builder to regenerate from it.")
    with TemporaryDirectory(prefix="wat-archive-", dir=report_folder) as directory:
        staged = Path(directory)
        archive_inputs(args.watershed.resolve(), staged / "inputs")
        # Build from the staged archive to ensure it contains the inputs the plots use.
        build_reports(staged / "inputs", staged / "reports")
        (staged / "inputs").replace(archive)
        shutil.copytree(staged / "reports", report_folder, dirs_exist_ok=True)
    print(f"Open: {report_folder / 'index.html'}")


def build_reports(inputs, output):
    subprocess.run([sys.executable, str(Path(__file__).with_name("build_wat_analysis.py")),
                    str(inputs), "--output", str(output)], check=True)


if __name__ == "__main__":
    main()
