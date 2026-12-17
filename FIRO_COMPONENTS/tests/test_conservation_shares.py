"""Check the two published design sets without running a WAT simulation."""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from conservation_shares import CURRENT, COMPONENTS, H_PROJECTS, daily_offsets, load_module, load_plot_inputs, shared_limits
from install_progressive_wat import read_curve


class ConservationShares(unittest.TestCase):
    def test_exported_curves(self):
        allocator = load_module("01_allocate_static_firo_space.py")
        rows, units, points, _, network = allocator.load_inputs()
        projects = rows.set_index("project_id")
        _, links = allocator.build_control_point_relationships(network, points, [])
        groups = shared_limits(projects, units, links)
        self.assertEqual(len(groups), 11)
        _, rules, ratings, _ = load_plot_inputs()
        dates = next(iter(rules.values())).index
        calendar = pd.MultiIndex.from_arrays([dates.month, dates.day])
        outputs = ROOT / "outputs"
        summary = pd.read_csv(outputs / "comparison.csv").set_index(["family", "code"])
        budgets = pd.read_csv(outputs / "allowances.csv").set_index(["case", "project"])
        pair = projects.allocation_unit_id.eq("LOP_HCR")
        joint = units.set_index("decision_unit_id").loc["LOP_HCR", "physical_cap_kaf"]
        salem = next(limit for key, _, limit, _ in groups if key == "SALEM")
        storage = projects.conservation_storage_kaf
        fixed = (salem - joint) / storage[~pair].sum()
        names = projects.project_name.tolist()
        for prefix, family in CURRENT.items():
            for code in COMPONENTS:
                with self.subTest(family=family, code=code):
                    row = summary.loc[(family, code)]
                    rate = row.rate_pct / 100
                    if family == "Fixed":
                        self.assertAlmostEqual(rate, fixed)
                    else:
                        self.assertGreaterEqual(rate, fixed - 1e-8)
                    path = outputs / family.lower() / f"FIRO_SPACEConfig_{family}_{code}.csv"
                    active = projects.index.isin(H_PROJECTS) if code == "H" else np.ones(len(names), bool)
                    read_curve(path, set(projects.project_name[active]), names)
                    data = pd.read_csv(path).set_index(["Month", "Day"]).reindex(calendar)
                    matrix = np.array([daily_offsets(data[name], rules[k], ratings[k])
                                       for k, name in projects.project_name.items()])
                    allowed = storage * np.where(pair, joint / storage[pair].sum(), rate)
                    allowed = np.where(active, np.minimum(allowed, projects.physical_cap_kaf), 0)
                    reported = budgets.loc[f"{prefix}_{code}"].loc[names]
                    np.testing.assert_allclose(reported.allowance_kaf, allowed)
                    np.testing.assert_allclose(reported.peak_kaf, matrix.max(axis=1))
                    np.testing.assert_array_equal(matrix.max(axis=1) > 0, active)
                    self.assertTrue((matrix.max(axis=1) <= allowed + 1e-6).all())
                    for key, _, limit, members in groups:
                        peak = matrix[members].sum(axis=0).max()
                        self.assertLessEqual(peak, limit + 1e-6, key)
                        if key == "SALEM":
                            self.assertAlmostEqual(peak, row.peak_kaf)
                            if family == "Scaled" and code != "H":
                                self.assertGreater(peak / limit, .99)
