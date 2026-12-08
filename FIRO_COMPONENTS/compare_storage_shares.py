"""Build fixed conservation-storage-share counterparts to the progressive WAT cases."""

import argparse
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

from compare_k_scaling import export_max_offset_curve, fill_constant_offsets, load_module, shared_limits
from export_wat_components import H_PROJECTS
from install_progressive_wat import OPTIMIZED_SHARE_PREFIX, STORAGE_SHARE_PREFIX
from output_layout import PROGRESSIVE_OUTPUT
from plot_lookout_point import (
    COMPONENTS, build_figure, load_plot_inputs, read_targets, write_alternative_review,
)
from shape_preserving_firo import TOLERANCE, choose_curves, local_candidates


def daily_offsets(target, rule, rating):
    storage = np.interp(target, rating.elevation_ft, rating.storage_kaf)
    baseline = np.interp(rule, rating.elevation_ft, rating.storage_kaf)
    return np.maximum(np.nan_to_num(storage - baseline), 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--redistribute", action="store_true")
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

    prefix = OPTIMIZED_SHARE_PREFIX if args.redistribute else STORAGE_SHARE_PREFIX
    family = "OptimizedShares" if args.redistribute else "StorageShares"
    directory = "optimized_shares" if args.redistribute else "storage_shares"
    output = args.output or PROGRESSIVE_OUTPUT / directory
    output.mkdir(parents=True, exist_ok=True)
    budget_table.to_csv(output / "fixed_share_budgets.csv", index=False)
    dates = builder.DATES
    calendar = pd.MultiIndex.from_arrays([dates.month, dates.day], names=["Month", "Day"])
    targets, details, accounting, shared_accounting = {}, {}, [], []
    for code in COMPONENTS:
        filename = f"FIRO_SPACEConfig_{family}_{code}.csv"
        starting_areas = {}
        original, _ = read_targets(PROGRESSIVE_OUTPUT / f"FIRO_SPACEConfig_Progressive_{code}.csv", names)
        if code == "M":
            rooms = []
            for key, project in projects.iterrows():
                rating = ratings[key]
                baseline = np.interp(rules[key], rating.elevation_ft, rating.storage_kaf)
                maximum = builder.elevation_to_storage_kaf(project.max_con_elev_ft, rating)
                rooms.append(np.maximum(maximum - baseline, 0))
            # The shared exporter samples midnight values from its hourly grid.
            daily_headroom = np.column_stack(rooms)
            seed = np.minimum(daily_headroom, budgets.to_numpy())
            starting_areas = dict(zip(names, np.trapz(seed, axis=0)))
            headroom = np.column_stack([
                np.interp(np.arange(len(dates) * 24), np.arange(len(dates)) * 24, room)
                for room in rooms
            ])
            hourly_offsets = np.minimum(headroom, budgets.to_numpy())
            if args.redistribute:
                members = np.stack([member for _, _, _, member in groups])
                capacity = np.array([limit for _, _, limit, _ in groups])
                _, additions = fill_constant_offsets(
                    np.maximum(headroom - budgets.to_numpy(), 0),
                    projects.physical_cap_kaf.to_numpy() - budgets.to_numpy(), members,
                    capacity - hourly_offsets @ members.T,
                )
                hourly_offsets += additions
            export_max_offset_curve(output, projects, dates, hourly_offsets, builder, rules, ratings, filename)
        else:
            selected = {}
            choices = []
            eligible = projects.loc[projects.index.isin(H_PROJECTS)] if code == "H" else projects
            for key, project in eligible.iterrows():
                local = project.copy()
                if code == "A":
                    local.physical_cap_kaf = budgets[key]
                candidates = local_candidates(
                    builder, local, rules[key], ratings[key], code, args.samples, allow_inactive=True,
                )
                chosen = max((c for c in candidates if c.offset.max() <= budgets[key] + TOLERANCE),
                             key=lambda c: c.area)
                selected[project.project_name] = chosen.elevation
                starting_areas[project.project_name] = chosen.area
                if args.redistribute:
                    pool = candidates if code != "A" else local_candidates(
                        builder, project, rules[key], ratings[key], code, args.samples,
                    ) + [chosen]
                    choices.append(pool)
            if args.redistribute:
                masks = projects.index.isin(eligible.index)
                eligible_groups = [(key, name, limit, members[masks])
                                   for key, name, limit, members in groups]
                chosen, _, _ = choose_curves(choices, eligible_groups, list(starting_areas.values()))
                selected = {name: curve.elevation for name, curve in zip(eligible.project_name, chosen)}
            pd.DataFrame(selected, index=calendar).reindex(columns=names).sort_index().to_csv(output / filename)
        target, checksum = read_targets(output / filename, names)
        targets[code] = target
        offsets, original_offsets = [], []
        for key, project in projects.iterrows():
            name = project.project_name
            current = daily_offsets(target[name].reindex(calendar), rules[key], ratings[key])
            progressive = daily_offsets(original[name].reindex(calendar), rules[key], ratings[key])
            ceiling = project.physical_cap_kaf if args.redistribute else budgets[key]
            if current.max() > ceiling + TOLERANCE:
                raise ValueError(f"{code}: {name} exceeds its applicable limit")
            offsets.append(current)
            original_offsets.append(progressive)
            accounting.append({
                "component": code, "reservoir": name, "fixed_share_cap_kaf": budgets[key],
                "fixed_peak_kaf": current.max(), "progressive_peak_kaf": progressive.max(),
                "starting_kaf_days": starting_areas.get(name, 0.0),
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
            f'<p>{"Optimized from conservation-storage shares" if args.redistribute else "Fixed conservation-storage shares"}. <a href="{filename}">WAT curve CSV</a> '
            f'(SHA-256 {checksum[:12]}).</p>'
            + (f'<p>No positive curve fits the fixed share at {escape(", ".join(inactive))}.</p>' if inactive else "")
        )

    accounting = pd.DataFrame(accounting)
    if args.redistribute:
        if (accounting.fixed_kaf_days < accounting.starting_kaf_days - TOLERANCE).any():
            raise ValueError("Redistribution reduced a starting reservoir allocation")
        accounting = accounting.rename(columns={"fixed_peak_kaf": "optimized_peak_kaf",
                                                "fixed_kaf_days": "optimized_kaf_days"})
        for row in shared_accounting:
            row["optimized_peak_kaf"] = row.pop("fixed_peak_kaf")
            row["optimized_utilization"] = row.pop("fixed_utilization")
    result_column = "optimized_kaf_days" if args.redistribute else "fixed_kaf_days"
    accounting["change_kaf_days"] = accounting[result_column] - accounting.progressive_kaf_days
    accounting.to_csv(output / "reservoir_accounting.csv", index=False)
    pd.DataFrame(shared_accounting).to_csv(output / "shared_constraint_accounting.csv", index=False)
    totals = accounting.groupby("component")[["progressive_kaf_days", "starting_kaf_days", result_column, "change_kaf_days"]].sum()
    totals.to_csv(output / "system_accounting.csv")
    summary = (
        '<p>Each control-point and joint-project limit is divided among its upstream reservoirs '
        'by conservation storage. Shares use the full reservoir roster, including for H. '
        + ('The optimizer preserves each starting allocation in KAF-days, then lets projects use '
           'remaining capacity under the original constraints.</p>' if args.redistribute else
           'The tightest share or local cap sets each daily ceiling. Unused shares stay unused.</p>')
        +
        '<p><a href="fixed_share_budgets.csv">Fixed share budgets</a> · '
        '<a href="reservoir_accounting.csv">Reservoir accounting</a> · '
        '<a href="shared_constraint_accounting.csv">Shared constraint accounting</a> · '
        '<a href="system_accounting.csv">System accounting</a></p>'
        + totals.rename(columns={"progressive_kaf_days": "PGFIRO KAF-days",
                                 "starting_kaf_days": "Starting KAF-days",
                                 result_column: f"{prefix} KAF-days",
                                 "change_kaf_days": "Change KAF-days"}).to_html(float_format=lambda v: f"{v:,.1f}")
    )
    key = "LOOKOUT_POINT"
    demo = output / "lookout_point_firo_components.html"
    build_figure(projects.loc[key], rules[key], ratings[key], colors, targets, storage_only=True).write_html(
        demo, include_plotlyjs="directory", config={"responsive": True, "displaylogo": False},
    )
    write_alternative_review(output / "index.html", projects, rules, ratings, colors, targets, details,
                             prefix=prefix, demonstration=demo, summary=summary)
    print(totals.round(1).to_string())
    print(f"Review: {output / 'index.html'}")


if __name__ == "__main__":
    main()
