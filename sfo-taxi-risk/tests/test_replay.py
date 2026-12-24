import unittest
from datetime import UTC, datetime, timedelta

import numpy as np

from features import asof, buoy_features, schedule_time, station_features, timed_rows
from replay import average_precision, fit_logistic, interval, predict


class TimeJoins(unittest.TestCase):
    def test_delay_boundary_and_future_report(self):
        issue = datetime(2024, 2, 1, 12, tzinfo=UTC)
        items = timed_rows([(issue - timedelta(minutes=m), m) for m in (1, 14, 15, 20)])
        self.assertEqual(asof(items, issue, timedelta(minutes=15), 120), (15, 15.0))

    def test_stale_missing_and_no_backward_wrap(self):
        issue = datetime(2024, 2, 1, 12, tzinfo=UTC)
        for minute in (-5, 121):
            items = timed_rows([(issue - timedelta(minutes=minute), "row")])
            self.assertEqual(asof(items, issue, timedelta(minutes=15), 120), (None, None))

    def test_local_midnight_and_dst(self):
        self.assertEqual(schedule_time("2024-01-01", "2400").astimezone(UTC).isoformat(),
                         "2024-01-02T08:00:00+00:00")
        self.assertIsNone(schedule_time("2024-03-10", "230"))
        self.assertIsNone(schedule_time("2023-11-05", "130"))
        self.assertIsNone(schedule_time("2024-01-01", "190.5"))

    def test_buoy_missing_codes_have_no_fake_signal(self):
        row = dict(WDIR="999", WSPD="99", WVHT="99", PRES="9999", ATMP="999", WTMP="999")
        self.assertEqual(buoy_features(row, 90), [0, .5, 1, 1, 0, 0, 0, 1, 0, 1, 0, 1, 0])

    def test_absent_weather_uses_explicit_flag(self):
        self.assertEqual(station_features(None, None)[0], 1)


class Evaluation(unittest.TestCase):
    def test_average_precision_respects_ties(self):
        labels = np.array([1., 0., 1., 0.])
        probabilities = np.array([.9, .9, .3, .3])
        self.assertAlmostEqual(average_precision(labels, probabilities), .5)
        self.assertAlmostEqual(average_precision(labels[::-1], probabilities[::-1]), .5)

    def test_model_orders_distinct_risks(self):
        x = np.array([[-2, 1], [-1, 1], [1, 1], [2, 1]])
        y = np.array([0., 0., 1., 1.])
        p = predict(fit_logistic(x, y, .01), x)
        self.assertTrue(np.all(np.diff(p) > 0))

    def test_paired_null_has_zero_interval(self):
        y = np.array([1., 0., 1., 0.])
        p = np.array([.9, .9, .3, .3])
        self.assertEqual(interval(y, p, p, [1, 1, 2, 2]), [0., 0.])


if __name__ == "__main__":
    unittest.main()
