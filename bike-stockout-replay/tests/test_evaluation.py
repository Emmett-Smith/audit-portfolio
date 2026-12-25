import unittest

import numpy as np

from evaluate import metrics, paired_day_intervals, top_budget
from prepare import asof, peer_mean


class PointInTimeTest(unittest.TestCase):
    def test_cutoff_and_stale_matches(self):
        times = np.array([10, 20, 40])
        at, valid = asof(times, np.array([8, 20, 30, 38, 39]), 12)
        np.testing.assert_array_equal(at, [0, 1, 1, 1, 1])
        np.testing.assert_array_equal(valid, [False, True, True, False, False])

    def test_peers_exclude_missing_samples_and_keep_unavailable_missing(self):
        values = np.array([[4, 7], [np.nan, 9], [np.nan, 3]], dtype=float)
        neighbors = np.array([[1, 2], [0, 2], [0, 1]])
        np.testing.assert_array_equal(peer_mean(values, neighbors), [
            [np.nan, 6], [4, 5], [4, 8],
        ])


class ReplayTest(unittest.TestCase):
    def test_budget_is_per_hour_and_ties_are_deterministic(self):
        p = np.array([0.6, 0.6, 0.2, 0.7, 0.9])
        issue = np.array([1, 1, 2, 2, 1])
        station = np.array([5, 3, 2, 9, 8])
        np.testing.assert_array_equal(top_budget(p, issue, station, 2), [4, 1, 3, 2])

    def test_precision_and_recall_for_short_hour(self):
        scores = metrics(np.array([0.8, 0.5, 0.2]), np.array([True, False, False]),
                         np.array([1, 1, 2]), np.array([1, 2, 3]), np.array([0, 0, 1]), 2)
        self.assertAlmostEqual(scores["precision"], 1 / 3)
        self.assertEqual(scores["recall"], 1.0)
        self.assertEqual(scores["daily_hits"], [1, 0])

    def test_paired_intervals_vanish_for_identical_policies(self):
        scores = {"daily_loss": [0.5, 0.1], "daily_hits": [1, 2], "daily_nominated": [3, 3]}
        intervals = paired_day_intervals(
            {"full": scores, "trend": scores}, "trend", np.array([10, 12])
        )
        self.assertEqual(intervals, {"brier": [0.0, 0.0], "precision": [0.0, 0.0]})


if __name__ == "__main__":
    unittest.main()
