"""Generate fixed and component-scaled WAT targets from conservation storage."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from compare_k_scaling import export_max_offset_curve, load_module, shared_limits
from compare_storage_shares import daily_offsets
from export_wat_components import H_PROJECTS
from install_progressive_wat import CURRENT
from plot_lookout_point import COMPONENTS, load_plot_inputs, read_targets, write_alternative_review
from shape_preserving_firo import TOLERANCE, local_candidates


def check_groups(matrix, groups):
    for key, _, limit, members in groups:
        if matrix[members].sum(axis=0).max() > limit + TOLERANCE:
            return key
    return None


def scaled_rate(pools, storage, caps, groups, start):
    """Scan common percentages, stopping before the first infeasible daily curve."""
    previous = start
    for step in range(int(start * 10000) + 1, int(np.ceil(max(caps / storage) * 10000)) + 1):
        rate = step / 10000
        allowances = np.minimum(rate * storage, caps)
        matrix = np.stack([select(pool, limit).offset for pool, limit in zip(pools, allowances)])
        if check_groups(matrix, groups):
            return previous
        previous = rate
    return previous


def select(pool, limit):
    return max((x for x in pool if x.offset.max() <= limit + TOLERANCE), key=lambda x: x.area)


def generate(root):
    allocator = load_module("01_allocate_static_firo_space.py")
    builder = load_module("02_build_component_curves.py")
    projects, units, points, _, network = allocator.load_inputs()
    projects = projects.set_index("project_id")
    issues = []
    _, links = allocator.build_control_point_relationships(network, points, issues)
    if any(i["severity"] == "ERROR" for i in issues):
        raise ValueError(issues)
    groups = shared_limits(projects, units, links)
    limits = {key: (limit, mask) for key, _, limit, mask in groups}
    salem, upstream = limits["SALEM"]
    joint, pair = limits["LOP_HCR"]
    if not upstream.all() or set(projects.index[pair]) != {"LOOKOUT_POINT", "HILLS_CREEK"}:
        raise ValueError("Unexpected Salem or tandem membership")
    storage = projects.conservation_storage_kaf.to_numpy()
    caps = projects.physical_cap_kaf.to_numpy().copy()
    caps[pair] = np.minimum(caps[pair], joint * storage[pair] / storage[pair].sum())
    # Keep the joint cap fixed and divide all remaining Salem space by storage.
    fixed = (salem - caps[pair].sum()) / storage[~pair].sum()
    initial = np.minimum(fixed * storage, caps)
    if abs(initial.sum() - salem) > TOLERANCE or check_groups(initial, groups):
        raise ValueError("The two-tier allocation is infeasible with these inputs")
    _, rules, ratings, colors = load_plot_inputs()
    dates = builder.DATES
    calendar = pd.MultiIndex.from_arrays([dates.month, dates.day], names=["Month", "Day"])
    names = projects.project_name.tolist()
    records, checks, results = [], [], []
    for prefix, family in CURRENT.items():
        output = root / family.lower()
        output.mkdir(parents=True, exist_ok=True)
        targets, details = {}, {}
        for code in COMPONENTS:
            active = projects.index.isin(H_PROJECTS) if code == "H" else np.ones(len(projects), bool)
            pools = []
            if code not in "AHM":
                pools = [local_candidates(builder, row, rules[k], ratings[k], code, 24, allow_inactive=True)
                         for k, row in projects.iterrows()]
            rate = fixed
            if family == "Scaled":
                if pools:
                    rate = scaled_rate(pools, storage, caps, groups, fixed)
                elif code == "H":
                    # Even the sum of the three available caps is below Salem.
                    rate = max(caps[active] / storage[active])

            budgets = np.where(active, np.minimum(rate * storage, caps), 0)
            filename = f"FIRO_SPACEConfig_{family}_{code}.csv"
            selected, planned = {}, []
            for i, (key, row) in enumerate(projects.iterrows()):
                rule, rating = rules[key], ratings[key]
                if not active[i]:
                    planned.append(np.zeros(len(dates)))
                elif code == "M":
                    base = np.interp(rule, rating.elevation_ft, rating.storage_kaf)
                    maximum = builder.elevation_to_storage_kaf(row.max_con_elev_ft, rating)
                    planned.append(np.clip(maximum - base, 0, budgets[i]))
                else:
                    # H must be constructed at the assigned cap before testing feasibility.
                    local = row.copy()
                    local.physical_cap_kaf = budgets[i]
                    pool = pools[i] if pools else local_candidates(builder, local, rule, rating, code, 24)
                    curve = select(pool, budgets[i])
                    selected[row.project_name] = curve.elevation
                    planned.append(curve.offset)
            if code == "M":
                export_max_offset_curve(output, projects, dates, np.repeat(np.array(planned).T, 24, axis=0),
                                        builder, rules, ratings, filename)
            else:
                pd.DataFrame(selected, index=calendar).reindex(columns=names).sort_index().to_csv(output / filename)
            table, _ = read_targets(output / filename, names)
            targets[code] = table
            matrix = np.stack([daily_offsets(table[name].reindex(calendar), rules[k], ratings[k])
                               for k, name in projects.project_name.items()])
            case = f"{prefix}_{code}"
            peaks = matrix.max(axis=1)
            if (not np.allclose(matrix, planned, atol=TOLERANCE, rtol=0)
                    or not np.array_equal(peaks > 0, active)
                    or (peaks > budgets + TOLERANCE).any() or check_groups(matrix, groups)):
                raise ValueError(f"Invalid exported targets for {case}")
            for name, con, budget, peak in zip(names, storage, budgets, peaks):
                records.append((case, name, con, 100 * budget / con, budget, peak))
            for _, name, limit, members in groups:
                daily = matrix[members].sum(axis=0)
                checks.append((case, name, limit, daily.max(), 100 * daily.max() / limit,
                               dates[daily.argmax()].strftime("%m-%d") if daily.max() else ""))
            peak = matrix.sum(axis=0).max()
            results.append((code, family, rate * 100, peak, 100 * peak / salem))
            details[code] = (f'<p><a href="../index.html">Compare both sets</a> · '
                             f'<a href="{filename}">WAT targets</a> · Salem peak {peak:.2f} KAF</p>')
        write_alternative_review(output / "index.html", projects, rules, ratings, colors, targets, details,
                                 prefix=prefix, summary='<a href="../index.html">Compare both sets</a>')
    pd.DataFrame(records, columns=["case", "project", "conservation_kaf", "allowance_pct", "allowance_kaf",
                                  "peak_kaf"]).to_csv(root / "allowances.csv", index=False)
    pd.DataFrame(checks, columns=["case", "constraint", "limit_kaf", "peak_kaf", "use_pct", "peak_mmdd"]
                 ).to_csv(root / "constraints.csv", index=False)
    summary = pd.DataFrame(results, columns=["code", "family", "rate_pct", "peak_kaf", "salem_pct"])
    summary.to_csv(root / "comparison.csv", index=False)
    write_index(root, summary.set_index(["code", "family"]), salem, joint / storage[pair].sum())
    print(summary.round(3).to_string(index=False))


def write_index(root, table, salem, pair_rate):
    rows = []
    for code, label in COMPONENTS.items():
        cells = []
        for prefix, family in CURRENT.items():
            row = table.loc[code, family]
            cells.append(f'<td><a href="{family.lower()}/{prefix}_{code}.html">{row.rate_pct:.2f}%</a></td>'
                         f'<td>{row.peak_kaf:.1f}</td><td>{row.salem_pct:.1f}%</td>')
        rows.append(f'<tr><th>{code} · {label}</th>{"".join(cells)}</tr>')
    (root / "index.html").write_text(f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Willamette FIRO allocations</title>
<style>body{{font:17px/1.55 system-ui;color:#183042;max-width:1000px;margin:5vh auto;padding:16px}}
a{{color:#00685f}}table{{border-collapse:collapse;width:100%}}td,th{{padding:10px;text-align:right}}
th:first-child{{text-align:left}}thead{{background:#143e52;color:white}}thead th{{text-align:center}}
tr:nth-child(even){{background:#edf4f4}}thead tr:nth-child(even){{background:#27556b}}
div{{overflow:auto}}</style><h1>Willamette FIRO space allocations</h1>
<p>Choose a percentage to review the reservoir curves and download the WAT targets.
Salem use measures peak simultaneous additional storage against {salem:.2f} KAF.</p>
<div><table><thead><tr><th>Component</th><th colspan="3">Fixed · FXFIRO</th>
<th colspan="3">Scaled · SCFIRO</th></tr><tr><th></th>
{'<th>Allocation</th><th>Peak KAF</th><th>Salem use</th>' * 2}</tr></thead>
<tbody>{''.join(rows)}</tbody></table></div>
<p>Allocation is the common ceiling as a percentage of conservation storage before local caps.
Hills Creek and Lookout Point stay at {pair_rate:.2%} each. Both sets divide the rest of Salem’s capacity among the other nine reservoirs by conservation storage.
Scaled raises the common ceiling separately for each component. Project caps still apply.</p>
<p>Only Lookout Point, Green Peter and Detroit participate in H. All three reach their allowance limits
before Salem controls. Whole-day curve shifts can leave additional space unused.</p>
<a href="comparison.csv">Comparison</a> · <a href="allowances.csv">Reservoir allowances</a> ·
<a href="constraints.csv">Constraint checks</a></html>""", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "outputs")
    generate(parser.parse_args().output)
