import unittest
from unittest.mock import patch

import pandas as pd

from compare_wat_may31 import SYSTEM, load_case


class SalemStorageTests(unittest.TestCase):
    def test_signed_storage_before_system_sum(self):
        thresholds = pd.Series({"A": 100000, "B": 100000})
        daily = pd.DataFrame({"Timestamp": ["2001-05-16", "2001-09-02"],
                              "A__Stor": [80000, 95000], "B__Stor": [110000, 110000]})
        with patch("compare_wat_may31.pd.read_csv", return_value=daily), patch(
            "compare_wat_may31.min_con_thresholds", return_value=(thresholds, "", {})
        ):
            for date, expected in [((5, 15), -10), ((9, 1), 5)]:
                args = ("sample", "NOFIRO", thresholds, {}, date)
                signed = load_case(*args, retain_deficits=True)[0]
                self.assertEqual(signed.loc[2001, SYSTEM], expected)
                self.assertEqual(load_case(*args)[0].loc[2001, SYSTEM], 10)
