"""Tests for data boundaries, fault replay, and the benchmark output."""
from pathlib import Path
import os
import unittest

import numpy as np

from benchmark import (
    COVERAGE, SOURCE_SHA256, TARGET, conformal_radius, feature_row,
    fit_examples, interval, load_dataset, perturb, run, trajectories,
)


class BenchmarkTests(unittest.TestCase):
    def test_fault_scope_and_causal_hold(self):
        raw = np.arange(30 * 14, dtype=float).reshape(30, 14)
        offset = perturb(raw, "offset", 2)
        held = perturb(raw, "dropout", 2)
        np.testing.assert_array_equal(offset[:-15], raw[:-15])
        np.testing.assert_array_equal(np.delete(offset, TARGET, 1), np.delete(raw, TARGET, 1))
        np.testing.assert_array_equal(offset[-15:, TARGET] - raw[-15:, TARGET], 8)
        np.testing.assert_array_equal(held[:-10], raw[:-10])
        np.testing.assert_array_equal(held[-10:, TARGET], raw[-11, TARGET])
        np.testing.assert_array_equal(np.delete(held, TARGET, 1), np.delete(raw, TARGET, 1))

    def test_fit_windows_stop_at_prediction_cycle(self):
        path = np.arange(40 * 14, dtype=float).reshape(40, 14)
        x, y, w = fit_examples({1: path}, [1])
        np.testing.assert_array_equal(y, [10, 5, 0])
        np.testing.assert_array_equal(x[0], feature_row(path[:30], 30))
        self.assertAlmostEqual(w.sum(), 1)

    def test_interval_rank_and_clipping(self):
        self.assertEqual(conformal_radius(np.arange(1, 26), COVERAGE), 24)
        self.assertEqual(conformal_radius([1, 2], COVERAGE), np.inf)
        self.assertEqual(interval(2, 3), {"point": 2, "low": 0, "high": 5})

    def test_nonconsecutive_cycle_is_rejected(self):
        rows = np.ones((30, 26))
        rows[:, 1] = np.arange(1, 31)
        rows[-1, 1] += 1
        with self.assertRaisesRegex(ValueError, "consecutive"):
            trajectories(rows)

    def test_official_fd001_regression(self):
        archive = Path(os.environ.get("CMAPSS_ARCHIVE", "CMAPSSData.zip"))
        train, test, labels = load_dataset(archive)
        report = run(archive)
        fit = set(report["fitEngines"])
        cal = set(report["calibrationEngines"])
        self.assertEqual((len(fit), len(cal)), (75, 25))
        self.assertFalse(fit & cal)
        self.assertEqual(fit | cal, set(train))
        self.assertEqual(report["sourceSha256"], SOURCE_SHA256)
        self.assertEqual(len(report["engines"]), 100)
        for row in report["engines"]:
            self.assertEqual(row["actual"], labels[row["engine"]])
            self.assertEqual(row["age"], len(test[row["engine"]]))
        for mode, expected_coverage, expected_mae in [
            ("clean", 96, 18.2), ("offset", 71, 39.0), ("dropout", 96, 20.0),
        ]:
            count, errors = 0, []
            for row in report["engines"]:
                forecast = row["forecasts"][mode]
                count += forecast["low"] <= row["actual"] <= forecast["high"]
                errors.append(abs(row["actual"] - forecast["point"]))
            self.assertEqual(count, expected_coverage)
            self.assertAlmostEqual(float(np.mean(errors)), expected_mae, places=1)


if __name__ == "__main__":
    unittest.main()
