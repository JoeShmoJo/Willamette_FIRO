"""Archive WAT CSV inputs and build the portable report from that archive."""

from datetime import datetime
import json
from pathlib import Path, PureWindowsPath
import shutil
from build_wat_analysis import build
from tempfile import TemporaryDirectory

from compare_wat_may31 import FAMILIES, COMPONENTS, METHODS, NOFIRO, PERIOD, matching_report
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
    if not report:
        raise ValueError(f"{case}: no matching compute report within 120 seconds of {export}")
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
    copy_input(watershed / relative_curve, archive / relative_curve)


def process(watershed):
    root = Path(__file__).resolve().parents[1]
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    inputs = root / "data/wat" / stamp
    output = root / "outputs/wat" / stamp
    for path in (inputs, output):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raise FileExistsError(path)
    with TemporaryDirectory(dir=root) as directory:
        stage = Path(directory)
        archive_inputs(watershed.resolve(), stage / "inputs")
        for name in ("MinFlowConfig.csv", "WithdrawalConfig.csv"):
            source = Path("scripts/externalRules") / name
            copy_input(watershed / source, stage / "inputs" / source)
        copy_input(root.parent / "shared/common_data/Daily_Unreg.csv", stage / "inputs/Daily_Unreg.csv")
        build(stage / "inputs", stage / "reports")
        (stage / "inputs").rename(inputs)
        (stage / "reports").rename(output)
    print(f"Open: {output / 'index.html'}")
