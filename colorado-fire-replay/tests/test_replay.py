import unittest
from datetime import date

import numpy as np

from replay import days_ahead, fire_date, predictors, rank


class ProgressionTests(unittest.TestCase):
    def test_incident_local_date_overrides_timezone_encoding(self):
        self.assertEqual(fire_date("south", {"PROG_DATE": "20250713"}), date(2025, 7, 13))

    def test_next_day_observation_never_enters_its_input(self):
        first = np.array([[True, False], [False, False]])
        next_day = np.array([[False, False], [True, False]])
        third = np.array([[False, False], [False, True]])
        snapshots = {date(2025, 7, 10): first, date(2025, 7, 11): next_day,
                     date(2025, 7, 13): third}
        (issue, _, initial, growth, _) = next(days_ahead(snapshots))
        np.testing.assert_array_equal(initial, first)
        np.testing.assert_array_equal(growth, next_day)
        self.assertEqual(issue, date(2025, 7, 10))
        self.assertEqual(len(list(days_ahead(snapshots))), 1)

    def test_ground_wind_projection_follows_downwind_direction(self):
        burn = np.zeros((5, 5), dtype=bool)
        burn[2, 2] = True
        candidates, values = predictors(burn, np.zeros(burn.shape), np.full((5, 5), 101), 200, [5, 0], 1)
        self.assertFalse(candidates[2, 2])
        rows, cols = np.nonzero(candidates)
        np.testing.assert_allclose(values[(rows == 2) & (cols == 3), 8], 5)
        np.testing.assert_allclose(values[(rows == 2) & (cols == 1), 8], -5)

    def test_fixed_budget_and_repeatable_ties(self):
        np.testing.assert_array_equal(rank(np.array([0.1, 0.2, 0.2, 0.7]), 2), [3, 1])


if __name__ == "__main__":
    unittest.main()
