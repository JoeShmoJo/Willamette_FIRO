"""Build fixed conservation-storage-share counterparts to the progressive WAT cases."""

import argparse
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

from compare_k_scaling import export_max_offset_curve, load_module, shared_limits
from export_wat_components import H_PROJECTS
from install_progressive_wat import STORAGE_SHARE_PREFIX
from output_layout import PROGRESSIVE_OUTPUT
from plot_lookout_point import (
    COMPONENTS, build_figure, load_plot_inputs, read_targets, write_alternative_review,
)
from shape_preserving_firo import TOLERANCE, local_candidates


def daily_offsets(target, rule, rating):
    storage = np.interp(target, rating.elevation_ft, rating.storage_kaf)
    baseline = np.interp(rule, rating.elevation_ft, rating.storage_kaf)
    return np.maximum(np.nan_to_num(storage - baseline), 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PROGRESSIVE_OUTPUT / "storage_shares")
    parser.add_argument("--samples", type=int, default=24)
    args = parser.parse_args()
    if args.samples < 1:
        parser.error("--samples must be positive")

    allocator = load_module("01_allocate_static_firo_space.py")
    builder = load_module("02_build_component_curves.py")
    projects, units, points, _, network = allocator.load_inputs()
    projects = projects.set_index("project_id")
    issues = []
    _, relationships = allocator.build_control_point_relationships(network, points, issues)
    if any(issue["severity"] == "ERROR" for issue in issues):
        raise ValueError(f"Invalid routing inputs: {issues}")
    _, rules, ratings, colors = load_plot_inputs()
    groups = shared_limits(projects, units, relationships)
    storage = projects.conservation_storage_kaf.to_numpy()
    shares = np.full((len(groups), len(projects)), np.inf)
    for index, (_, _, limit, members) in enumerate(groups):
        if members.any():
            shares[index, members] = limit * storage[members] / storage[members].sum()
    limits = np.vstack([projects.physical_cap_kaf.to_numpy(), shares])
    names = projects.project_name.tolist()
    budgets = pd.Series(limits.min(axis=0), index=projects.index)
    binding = np.array(["Physical cap", *[group[1] for group in groups]])[limits.argmin(axis=0)]
    budget_table = projects[["project_name", "conservation_storage_kaf", "physical_cap_kaf"]].assign(
        fixed_share_cap_kaf=budgets, controlling_limit=binding,
    )
    for index, (key, _, _, _) in enumerate(groups):
        budget_table[f"{key}_share_kaf"] = np.where(np.isfinite(shares[index]), shares[index], np.nan)

    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    budget_table.to_csv(output / "fixed_share_budgets.csv", index=False)
    dates = builder.DATES
    calendar = pd.MultiIndex.from_arrays([dates.month, dates.day], names=["Month", "Day"])
    targets, details, accounting, shared_accounting = {}, {}, [], []
    for code in COMPONENTS:
        filename = f"FIRO_SPACEConfig_StorageShares_{code}.csv"
        original, _ = read_targets(PROGRESSIVE_OUTPUT / f"FIRO_SPACEConfig_Progressive_{code}.csv", names)
        if code == "M":
            rooms = []
            for key, project in projects.iterrows():
                rating = ratings[key]
                baseline = np.interp(rules[key], rating.elevation_ft, rating.storage_kaf)
                maximum = builder.elevation_to_storage_kaf(project.max_con_elev_ft, rating)
                rooms.append(np.minimum(np.maximum(maximum - baseline, 0), budgets[key]))
            # The shared exporter samples midnight values from its hourly grid.
            hourly_offsets = np.repeat(np.column_stack(rooms), 24, axis=0)
            export_max_offset_curve(output, projects, dates, hourly_offsets, builder, rules, ratings, filename)
        else:
            selected = {}
            for key, project in projects.iterrows():
                if code == "H" and key not in H_PROJECTS:
                    continue
                local = project.copy()
                if code == "A":
                    local.physical_cap_kaf = budgets[key]
                candidates = local_candidates(
                    builder, local, rules[key], ratings[key], code, args.samples, allow_inactive=True,
                )
                chosen = max((c for c in candidates if c.offset.max() <= budgets[key] + TOLERANCE),
                             key=lambda c: c.area)
                selected[project.project_name] = chosen.elevation
            pd.DataFrame(selected, index=calendar).reindex(columns=names).sort_index().to_csv(output / filename)
        target, checksum = read_targets(output / filename, names)
        targets[code] = target
        offsets, original_offsets = [], []
        for key, project in projects.iterrows():
            name = project.project_name
            current = daily_offsets(target[name].reindex(calendar), rules[key], ratings[key])
            progressive = daily_offsets(original[name].reindex(calendar), rules[key], ratings[key])
            if current.max() > budgets[key] + TOLERANCE:
                raise ValueError(f"{code}: {name} exceeds its fixed share")
            offsets.append(current)
            original_offsets.append(progressive)
            accounting.append({
                "component": code, "reservoir": name, "fixed_share_cap_kaf": budgets[key],
                "fixed_peak_kaf": current.max(), "progressive_peak_kaf": progressive.max(),
                "fixed_kaf_days": np.trapz(current), "progressive_kaf_days": np.trapz(progressive),
            })
        offsets = np.column_stack(offsets)
        original_offsets = np.column_stack(original_offsets)
        for _, name, limit, members in groups:
            peak = offsets[:, members].sum(axis=1).max()
            if peak > limit + TOLERANCE:
                raise ValueError(f"{code}: {name} exceeds its shared limit")
            shared_accounting.append({
                "component": code, "constraint": name, "limit_kaf": limit,
                "fixed_peak_kaf": peak, "fixed_utilization": peak / limit,
                "progressive_peak_kaf": original_offsets[:, members].sum(axis=1).max(),
            })
        inactive = [name for name in names if not original[name].isna().all() and target[name].isna().all()]
        details[code] = (
            f'<p>Fixed conservation-storage shares. <a href="{filename}">WAT curve CSV</a> '
            f'(SHA-256 {checksum[:12]}).</p>'
            + (f'<p>No positive curve fits the fixed share at {escape(", ".join(inactive))}.</p>' if inactive else "")
        )

    accounting = pd.DataFrame(accounting)
    accounting["change_kaf_days"] = accounting.fixed_kaf_days - accounting.progressive_kaf_days
    accounting.to_csv(output / "reservoir_accounting.csv", index=False)
    pd.DataFrame(shared_accounting).to_csv(output / "shared_constraint_accounting.csv", index=False)
    totals = accounting.groupby("component")[["progressive_kaf_days", "fixed_kaf_days", "change_kaf_days"]].sum()
    totals.to_csv(output / "system_accounting.csv")
    summary = (
        '<p>Each control-point and joint-project limit is divided among its upstream reservoirs '
        'by conservation storage. The tightest share or local cap sets the daily reservoir ceiling. '
        'Shares use the full reservoir roster, including for H. Unused shares stay unused.</p>'
        '<p><a href="fixed_share_budgets.csv">Fixed share budgets</a> · '
        '<a href="reservoir_accounting.csv">Reservoir accounting</a> · '
        '<a href="shared_constraint_accounting.csv">Shared constraint accounting</a> · '
        '<a href="system_accounting.csv">System accounting</a></p>'
        + totals.rename(columns={"progressive_kaf_days": "PGFIRO KAF-days",
                                 "fixed_kaf_days": "SSFIRO KAF-days",
                                 "change_kaf_days": "Change KAF-days"}).to_html(float_format=lambda v: f"{v:,.1f}")
    )
    key = "LOOKOUT_POINT"
    demo = output / "lookout_point_firo_components.html"
    build_figure(projects.loc[key], rules[key], ratings[key], colors, targets, storage_only=True).write_html(
        demo, include_plotlyjs="directory", config={"responsive": True, "displaylogo": False},
    )
    write_alternative_review(output / "index.html", projects, rules, ratings, colors, targets, details,
                             prefix=STORAGE_SHARE_PREFIX, demonstration=demo, summary=summary)
    print(totals.round(1).to_string())
    print(f"Review: {output / 'index.html'}")


if __name__ == "__main__":
    main()
