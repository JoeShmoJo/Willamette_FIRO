"""Register FXFIRO, SCFIRO, NOFIRO and historical cases in a closed WAT study."""

import argparse
import csv
from datetime import date, timedelta
from pathlib import Path
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET

from export_wat_components import H_PROJECTS
from run import ROOT

TEMPLATE = "FIRO_Test_FIROSpace"
PERIOD = "POR_1935-2019"
COMPONENTS = "ACEHIJK"
CURRENT = {"FXFIRO": "Fixed", "SCFIRO": "Scaled"}
STORAGE_SHARE_PREFIX = "SSFIRO"
OPTIMIZED_SHARE_PREFIX = "OSFIRO"
WITHDRAWAL = "scripts/externalRules/WithdrawalConfig.csv"
BASELINE = "NOFIRO"
BASELINE_CONFIG = (
    'firoActive: false\n'
    'firoPreRelease: false\n'
    'minFlowConfigCSV: "scripts/externalRules/MinFlowConfig.csv"\n'
    'withdrawalConfigCSV: "scripts/externalRules/WithdrawalConfig.csv"\n'
).encode()
MANAGER = re.compile(rb"(?ms)^ManagerBegin\r?\n.*?^ManagerEnd(?=\r?$)")
FILES = (
    f"wat/alts/{TEMPLATE}.walt",
    f"wat/sims/{TEMPLATE}-{PERIOD}.container",
    f"wat/sims/{TEMPLATE}-{PERIOD}.simulation",
    f"wat/modelLinking/{TEMPLATE}-{PERIOD}.linkages",
)


def field(block, key):
    match = re.search(rb"(?m)^" + key.encode() + rb"=([^\r\n]*)", block)
    return match[1] if match else b""


def read_curve(source, expected, names, allow_empty=False):
    with source.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
    if reader.fieldnames != ["Month", "Day", *names]:
        raise ValueError(f"Unexpected reservoir columns in {source}")
    dates = [date(2001, 1, 1) + timedelta(days=offset) for offset in range(365)]
    if [(int(row["Month"]), int(row["Day"])) for row in rows] != [(day.month, day.day) for day in dates]:
        raise ValueError(f"Expected the complete non-leap calendar in {source}")
    active = {name for name in names if any(row[name] for row in rows)}
    valid = active == expected or (allow_empty and not active)
    if not valid:
        raise ValueError(f"Unexpected active reservoirs in {source}: {sorted(active)}")
    return source.read_bytes()


def prepare(root, study, curves, components, prefix="PGFIRO", *, baseline=False, original=None):
    if original is None:
        original = study.read_bytes()
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    managers = [match[0] for match in MANAGER.finditer(original)]
    templates = {}
    for relative in FILES[:-1]:
        matches = [
            block for block in managers
            if field(block, "File").replace(b"\\", b"/") == relative.encode()
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected one study registration for {relative}")
        templates[relative] = matches[0]

    period = (root / f"wat/aps/{PERIOD}.wap").read_bytes()
    for required in (b"StartDate=01OCT1935", b"StartTime=00:00", b"EndDate=30SEP2019", b"EndTime=24:00"):
        if required not in period.splitlines():
            raise ValueError(f"The study period differs from {PERIOD}: {required.decode()}")
    if not (root / "rss/ALL_D.ralt").is_file():
        raise FileNotFoundError("The study is missing rss/ALL_D.ralt.")
    pending = {}
    configurations = {}
    if baseline:
        for filename in ("MinFlowConfig.csv", "WithdrawalConfig.csv"):
            path = root / "scripts/externalRules" / filename
            if not path.is_file():
                raise FileNotFoundError(path)
        configurations[BASELINE] = BASELINE_CONFIG
    else:
        with (ROOT.parent / "shared/common_data/01_projects_physical.csv").open(encoding="utf-8-sig") as stream:
            projects = list(csv.DictReader(stream))
        names = [row["project_name"] for row in projects]
        h_names = {row["project_name"] for row in projects if row["project_id"] in H_PROJECTS}
        if prefix in CURRENT and not (root / WITHDRAWAL).is_file():
            raise FileNotFoundError(root / WITHDRAWAL)
        for code in components:
            family = {**CURRENT, STORAGE_SHARE_PREFIX: "StorageShares", OPTIMIZED_SHARE_PREFIX: "OptimizedShares",
                      "PGFIRO": "Progressive"}[prefix]
            curve = f"FIRO_SPACEConfig_{family}_{code}.csv"
            pending[root / "scripts/externalRules" / curve] = read_curve(
                curves / curve, h_names if code == "H" else set(names), names,
                allow_empty=prefix == STORAGE_SHARE_PREFIX and code == "H",
            )
            configurations[f"{prefix}_{code}"] = (
                f'firoActive: true\nfiroSpaceConfigCSV: "scripts/externalRules/{curve}"\n'.encode()
            )
            if prefix in CURRENT:
                configurations[f"{prefix}_{code}"] += f'withdrawalConfigCSV: "{WITHDRAWAL}"\n'.encode()

    template_files = {relative: (root / relative).read_bytes() for relative in FILES}
    new_study = original
    for name, config in configurations.items():
        simulation = f"{name}-{PERIOD}"
        pending[root / "scripts/alt_config/WAT" / f"{name}.txt"] = config

        for relative, data in template_files.items():
            target = relative.replace(TEMPLATE, name)
            content = data.replace(TEMPLATE.encode(), name.encode())
            if relative.endswith(".simulation"):
                content, count = re.subn(rb'FPart="[^":]+:', f'FPart="{name}:'.encode(), content)
                if count != 1:
                    raise ValueError("Template simulation is missing the expected WAT DSS F-part.")
                content = content.replace(b'HasComputed="true"', b'HasComputed="false"')
                content = content.replace(b'ComputeError="true"', b'ComputeError="false"')
                content = re.sub(rb' LastComputed(?:By|Date)="[^"]*"', b"", content)
                content = re.sub(rb'(?m)^[ \t]*<LastComputeTime\b[^>]*/>\r?\n', b"", content)
                node = ET.fromstring(content)
                model = node.findall("./ModelAlternatives/*")
                if (node.get("SimulationName") != simulation or len(model) != 1 or
                    model[0].get("Program") != "ResSim" or model[0].get("File") != "rss/ALL_D.ralt"):
                    raise ValueError("The WAT template must use ALL_D as its sole ResSim alternative.")
            elif relative.endswith(".container"):
                node = ET.fromstring(content)
                if node.get("Alternative") != name or node.get("AnalysisPeriod") != PERIOD:
                    raise ValueError("The WAT template container uses a different alternative or period.")
            elif relative.endswith(".linkages"):
                node = ET.fromstring(content)
                linked = node.find("Name")
                if linked is None or not linked.text or linked.text.strip() != simulation:
                    raise ValueError("The WAT template linkage has an unexpected simulation name.")
            elif field(content, "Name") != name.encode():
                raise ValueError("The WAT template has an unexpected alternative name.")
            pending[root / target] = content

            if relative in templates:
                template = templates[relative]
                new_block = template.replace(TEMPLATE.encode(), name.encode())
                new_block = re.sub(rb"(?m)^File=[^\r\n]*", b"File=" + target.encode(), new_block)
                matching = [
                    block for block in managers
                    if field(block, "Name") == field(new_block, "Name")
                    and field(block, "Class") == field(new_block, "Class")
                ]
                if matching:
                    if len(matching) != 1 or field(matching[0], "File").replace(b"\\", b"/") != target.encode():
                        raise ValueError(f"Conflicting study registration for {target}")
                else:
                    new_study = new_study.replace(template, template + newline * 2 + new_block, 1)
    return original, new_study, pending


def verify_generated_override(config, family, code):
    """Recognize original generated cases and the standard withdrawal override."""
    expected = {
        "firoActive": "true",
        "firoSpaceConfigCSV": f"scripts/externalRules/FIRO_SPACEConfig_{family}_{code}.csv",
    }
    required = set(expected)
    if family in ("Progressive", "OptimizedShares"):
        expected["withdrawalConfigCSV"] = WITHDRAWAL
    seen = set()
    problems = []
    for number, line in enumerate(config.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_]\w*", key):
            problems.append(f"unrecognized line {number}")
        elif key in seen:
            problems.append(f"duplicate {key}")
        elif key not in expected:
            problems.append(f"additional {key}")
        elif value != expected[key] and not (
            key.endswith("CSV") and value == f'"{expected[key]}"'
        ):
            problems.append(f"changed {key}")
        seen.add(key)
    problems.extend(f"missing {key}" for key in sorted(required - seen))
    if problems:
        raise ValueError(f"Preserving {config.name}: {', '.join(problems)}")


def retire_generated(root, data):
    """Unregister only complete, recognizable sets generated by this installer."""
    blocks = list(MANAGER.finditer(data))
    by_path = {}
    for match in blocks:
        path = field(match[0], "File").replace(b"\\", b"/")
        by_path.setdefault(path, []).append(match[0])
    retired = []
    remove = set()
    families = {"PGFIRO": "Progressive", "OSFIRO": "OptimizedShares", "SSFIRO": "StorageShares"}
    for prefix, family in families.items():
        for code in "ACEHIJKM":
            name = f"{prefix}_{code}"
            paths = [path.replace(TEMPLATE, name).encode() for path in FILES[:-1]]
            if not any(path in by_path for path in paths):
                continue
            for path, template in zip(paths, FILES):
                registrations = by_path.get(path, [])
                sources = by_path.get(template.encode(), [])
                expected = name if path.endswith(b".walt") else f"{name}-{PERIOD}"
                if (len(registrations) != 1 or len(sources) != 1
                        or field(registrations[0], "Name") != expected.encode()
                        or not field(sources[0], "Class")
                        or field(registrations[0], "Class") != field(sources[0], "Class")):
                    raise ValueError(f"Ambiguous or incomplete registration for {name}")
            if any(path.startswith(f"wat/sims/{name}-".encode()) and path not in paths
                   for path in by_path):
                raise ValueError(f"Another registered simulation depends on {name}")
            config = root / "scripts/alt_config/WAT" / f"{name}.txt"
            verify_generated_override(config, family, code)
            remove.update(by_path[path][0] for path in paths)
            retired.append(name)
    return MANAGER.sub(lambda match: b"" if match[0] in remove else match[0], data), retired


def replace_generated(root, preview=False):
    study = root / f"{root.name}.sty"
    original = study.read_bytes()
    registration, retired = retire_generated(root, original)
    pending = {}
    for prefix, family in CURRENT.items():
        curves = ROOT / "outputs" / family.lower()
        _, registration, files = prepare(root, study, curves, COMPONENTS + "M", prefix,
                                          original=registration)
        pending.update(files)
    print("Retire registrations only:", ", ".join(retired) or "none")
    apply_changes(study, original, registration, pending, preview)
    if preview:
        print("Preview complete")
        return
    actual = study.read_bytes()
    if actual != registration:
        raise RuntimeError("Study differs from planned registrations after installation")
    paths = [field(m[0], "File").replace(b"\\", b"/") for m in MANAGER.finditer(actual)]
    verified = []
    for prefix in CURRENT:
        for code in COMPONENTS + "M":
            name = f"{prefix}_{code}"
            if any(paths.count(path.replace(TEMPLATE, name).encode()) != 1 for path in FILES[:-1]):
                raise RuntimeError(f"Missing or duplicate registration for {name}")
            verified.append(name)
    for path, content in pending.items():
        if path.read_bytes() != content:
            raise RuntimeError(f"Installed file differs from plan: {path}")
    print(f"Verified {len(verified)} alternatives and {len(pending)} companion files")
    print("NOFIRO registered:", b"wat/alts/NOFIRO.walt" in paths)


def install(root, curves, components=COMPONENTS, prefix="PGFIRO", *, baseline=False):
    study = root / f"{root.name}.sty"
    original, registration, pending = prepare(root, study, curves, components, prefix, baseline=baseline)
    apply_changes(study, original, registration, pending)
    cases = [BASELINE] if baseline else [f"{prefix}_{code}" for code in components]
    for name in cases:
        print(f"WAT simulation: {name}-{PERIOD} (ALL_D)")


def apply_changes(study, original, registration, pending, preview=False):
    additions = {}
    for path, content in pending.items():
        if not path.parent.is_dir():
            raise FileNotFoundError(path.parent)
        if path.exists():
            if path.read_bytes() != content:
                raise FileExistsError(f"Preserving existing file with different contents: {path}")
        else:
            additions[path] = content
    if study.read_bytes() != original:
        raise RuntimeError("The study changed during preparation. Close WAT before installing.")

    if preview:
        print(f"Companion files to add: {len(additions)}")
        return
    backup = None
    if registration != original:
        with tempfile.NamedTemporaryFile(dir=study.parent, prefix=f"{study.stem}-", suffix=".sty.bak", delete=False) as stream:
            stream.write(original)
            backup = Path(stream.name)
    created = []
    temporary = None
    try:
        for path, content in additions.items():
            with path.open("xb") as stream:
                created.append(path)
                stream.write(content)
        if backup:
            if study.read_bytes() != original:
                raise RuntimeError("Study changed during installation")
            with tempfile.NamedTemporaryFile(dir=study.parent, suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(registration)
            shutil.copymode(study, temporary)
            temporary.replace(study)
    except (OSError, RuntimeError):
        for path in created:
            path.unlink()
        raise
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    print(f"Study: {study}")
    if backup:
        print(f"Study backup: {backup}")
    print(f"Companion files created: {len(created)}")


def refresh_curves(root, curves, components=COMPONENTS):
    """Replace only the selected installed CSVs and keep a recoverable backup."""
    with (ROOT.parent / "shared/common_data/01_projects_physical.csv").open(encoding="utf-8-sig") as stream:
        projects = list(csv.DictReader(stream))
    names = [row["project_name"] for row in projects]
    h_names = {row["project_name"] for row in projects if row["project_id"] in H_PROJECTS}
    pending = {}
    for code in components:
        alternative = f"PGFIRO_{code}"
        if not (root / "wat/alts" / f"{alternative}.walt").is_file():
            raise FileNotFoundError(f"{alternative} is not installed; install the WAT cases first")
        filename = f"FIRO_SPACEConfig_Progressive_{code}.csv"
        target = root / "scripts/externalRules" / filename
        override = root / "scripts/alt_config/WAT" / f"{alternative}.txt"
        expected_path = f"scripts/externalRules/{filename}"
        references = re.findall(r'(?m)^\s*firoSpaceConfigCSV\s*:\s*"([^"]+)"',
                                override.read_text(encoding="utf-8-sig"))
        if references != [expected_path] or not target.is_file():
            raise ValueError(f"Unexpected installed curve reference in {override}")
        expected = h_names if code == "H" else set(names)
        content = read_curve(curves / filename, expected, names)
        if content != target.read_bytes():
            pending[target] = content
    if not pending:
        print("The installed WAT curves already match.")
        return
    backup = Path(tempfile.mkdtemp(prefix="firo-wat-curves-"))
    for target in pending:
        shutil.copy2(target, backup / target.name)
    replaced = []
    try:
        for target, content in pending.items():
            with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(content)
            try:
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
            replaced.append(target)
    except OSError:
        for target in replaced:
            shutil.copy2(backup / target.name, target)
        raise
    print(f"Previous WAT curves backed up to: {backup}")
    for target in replaced:
        print(f"Updated: {target}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watershed", type=Path)
    parser.add_argument("curves", type=Path, nargs="?")
    single_case = parser.add_mutually_exclusive_group()
    single_case.add_argument("--replace-generated", action="store_true",
                             help="Replace generated POR registrations with both current sets")
    parser.add_argument("--preview", action="store_true", help="Check --replace-generated without writing")
    single_case.add_argument("--fixed", action="store_true", help="Install eight FXFIRO alternatives")
    single_case.add_argument("--scaled", action="store_true", help="Install eight SCFIRO alternatives")
    single_case.add_argument("--baseline", action="store_true", help="Install NOFIRO with BiOp and withdrawals")
    single_case.add_argument("--max-offset", dest="components", action="store_const", const="M",
                             help="Install only the PGFIRO_M benchmark")
    single_case.add_argument("--only-h", dest="components", action="store_const", const="H",
                             help="Install only PGFIRO_H")
    single_case.add_argument("--refresh-curves", action="store_true",
                             help="Back up and replace only the installed A–K component CSVs")
    single_case.add_argument("--refresh-all-curves", action="store_true",
                             help="Back up and replace the installed A–K and M component CSVs")
    single_case.add_argument("--refresh-i", action="store_true",
                             help="Back up and replace only the installed I curve")
    single_case.add_argument("--optimized-shares", action="store_true",
                             help="Install all eight OSFIRO optimized storage-share cases")
    single_case.add_argument("--storage-shares", action="store_true",
                             help="Install all eight SSFIRO storage-share cases")
    parser.set_defaults(components=COMPONENTS)
    args = parser.parse_args()
    if args.replace_generated:
        if args.curves:
            parser.error("--replace-generated uses the packaged curves")
        replace_generated(args.watershed.resolve(), args.preview)
        return
    if args.preview:
        parser.error("--preview requires --replace-generated")
    if args.baseline:
        if args.curves:
            parser.error("--baseline does not take a curves directory")
        install(args.watershed.resolve(), None, baseline=True)
        return
    if args.curves is None:
        parser.error("a curves directory is required unless using --baseline")
    if args.fixed or args.scaled:
        prefix = "FXFIRO" if args.fixed else "SCFIRO"
        install(args.watershed.resolve(), args.curves.resolve(), COMPONENTS + "M", prefix)
    elif args.optimized_shares:
        install(args.watershed.resolve(), args.curves.resolve(), COMPONENTS + "M", OPTIMIZED_SHARE_PREFIX)
    elif args.storage_shares:
        install(args.watershed.resolve(), args.curves.resolve(), COMPONENTS + "M", STORAGE_SHARE_PREFIX)
    elif args.refresh_all_curves:
        refresh_curves(args.watershed.resolve(), args.curves.resolve(), COMPONENTS + "M")

        refresh_curves(args.watershed.resolve(), args.curves.resolve(), COMPONENTS + "M")
    elif args.refresh_curves or args.refresh_i:
        refresh_curves(args.watershed.resolve(), args.curves.resolve(), "I" if args.refresh_i else COMPONENTS)
    else:
        install(args.watershed.resolve(), args.curves.resolve(), args.components)


if __name__ == "__main__":
    main()
