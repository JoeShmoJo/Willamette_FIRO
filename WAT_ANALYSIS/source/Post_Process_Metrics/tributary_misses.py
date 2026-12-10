"""Compare seasonal tributary target misses in the archived WAT runs."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from compare_wat_may31 import COMPONENTS, METHODS, NOFIRO, PERIOD, matching_report
from rank_wat_storage import rank_flow

MIN_FLOW = "scripts/externalRules/MinFlowConfig.csv"
WITHDRAWALS = "scripts/externalRules/WithdrawalConfig.csv"
SEASON_START = "02-01"
SEASON_END = "12-01"


def read_schedule(path):
    schedule = pd.read_csv(path, comment="#", encoding="utf-8-sig").set_index(["Month", "Day"])
    schedule = schedule.drop(columns=["Notes"], errors="ignore")
    dates = pd.date_range("2001-01-01", "2001-12-31")
    calendar = pd.MultiIndex.from_arrays([dates.month, dates.day])
    if schedule.index.has_duplicates or len(schedule) != 365 or not calendar.isin(schedule.index).all():
        raise ValueError(f"{path}: expected exactly one entry for each non-leap calendar date")
    schedule = schedule.apply(pd.to_numeric, errors="raise")
    if (schedule.lt(0) | np.isinf(schedule)).any().any():
        raise ValueError(f"{path}: expected nonnegative cfs or blank schedule values")
    return schedule


def below_target(flow, target):
    return target.gt(0) & flow.lt(target - target.mul(.02).clip(lower=5))


def evaluate(inputs, targets, minimum, salem):
    mapping = {name: f"{'Foster' if name == 'Green Peter' else name}__Flow-OUT" for name in targets}
    locations = ["System", *mapping]
    cases = [NOFIRO, *(f"{method}_{code}" for method in METHODS for code in COMPONENTS)]
    seasons = {
        year: pd.date_range(f"{year}-{SEASON_START}", f"{year}-{SEASON_END}")
        for year in salem.index if 1936 <= year <= 2019
    }
    yearly = {}
    for case in cases:
        export = inputs / "runs" / case / PERIOD / f"{case}-{PERIOD}.csv.gz"
        report, model = matching_report(export, case)
        settings = model.get("compute", {}).get("effective_alternative_configuration", {})
        expected = {"minFlowConfigCSV": MIN_FLOW, "withdrawalConfigCSV": WITHDRAWALS, "cutMinFlowsActive": False}
        if report is None or any(settings.get(key) != value for key, value in expected.items()):
            raise ValueError(f"{case}: matched report did not establish expected tributary settings")
        daily = pd.read_csv(export, usecols=["Timestamp", *set(mapping.values())])
        timestamps = pd.DatetimeIndex(pd.to_datetime(daily.pop("Timestamp"), errors="raise"))
        if timestamps.hasnans or timestamps.has_duplicates or not timestamps.equals(timestamps.normalize()):
            raise ValueError(f"{case}: expected unique interval-end midnights")
        daily.index = timestamps - pd.Timedelta(days=1)
        totals = {}
        for year, days in seasons.items():
            keys = pd.MultiIndex.from_arrays([days.month, np.where((days.month == 2) & (days.day == 29), 28, days.day)])
            target = targets.reindex(keys).set_axis(days)
            flow = daily.reindex(days)[list(mapping.values())].set_axis(list(mapping), axis=1)
            active = target.gt(0)
            if ((flow.lt(0) | ~np.isfinite(flow)) & active).any().any():
                continue
            biop = minimum.reindex(keys).set_axis(days)
            combined_misses = below_target(flow, target)
            biop_misses = below_target(flow, biop)
            categories = (combined_misses, combined_misses & ~biop_misses, biop_misses)
            totals[year] = [
                [int(misses.any(axis=1).sum()), *map(int, misses.sum())]
                for misses in categories
            ]
        yearly[case] = totals
    complete = set.intersection(*(set(totals) for totals in yearly.values()))
    ranked = salem.loc[list(complete)].sort_index().sort_values("Feb–Aug", kind="stable")
    if ranked.empty:
        raise ValueError("No complete paired conservation seasons")
    return {
        "locations": locations, "cases": cases,
        "years": ranked.reset_index()[["Year", "Feb–Aug"]].to_numpy().tolist(),
        "misses": {case: [totals[year] for year in ranked.index] for case, totals in yearly.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    analysis = Path(__file__).resolve().parents[2]
    repo = analysis.parent
    parser.add_argument("--inputs", type=Path, default=analysis / "inputs")
    parser.add_argument("--metadata", type=Path, default=repo / "Post_Process_Metrics/model_metadata")
    parser.add_argument("--salem", type=Path, default=repo / "shared/common_data/Daily_Unreg.csv")
    parser.add_argument("--output", type=Path, default=analysis / "SalemFlow/tributary.html")
    args = parser.parse_args()
    minimum = read_schedule(args.metadata / MIN_FLOW)
    withdrawals = read_schedule(args.metadata / WITHDRAWALS)
    targets = minimum.add(withdrawals, fill_value=0).fillna(0)
    targets = targets.loc[:, targets.gt(0).any()]
    if targets.empty:
        raise ValueError("No positive tributary targets")
    salem = rank_flow(args.salem, "Date", "SLM_Unreg", "cfs")
    data = evaluate(args.inputs, targets, minimum.reindex(columns=targets.columns).fillna(0), salem)
    payload = json.dumps(data, allow_nan=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("tributary_misses.html").read_text(encoding="utf-8")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(template.replace("__TRIBUTARY_DATA__", payload), encoding="utf-8")
    print(f"{len(data['years'])} paired seasons, {len(data['locations']) - 1} tributary targets")
    print(args.output)


if __name__ == "__main__":
    main()
