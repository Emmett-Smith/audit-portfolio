from datetime import date
import unittest

from archive import as_of_forecast, workbook_period
from replay import Observation, annualized_growth, monthly_bridge, predict, prior_rows


def example(period, features, target=0, available_targets=()):
    return Observation(
        period, date(2020, 3, 31), target, features, features, [],
        frozenset(available_targets), None,
    )


class TimingTests(unittest.TestCase):
    def test_archive_cutoff_includes_issue_date_and_excludes_later(self):
        forecasts = {date(2020, 3, 30): 1.0, date(2020, 3, 31): 2.0, date(2020, 4, 1): 3.0}
        self.assertEqual(as_of_forecast(forecasts, date(2020, 3, 31)), (date(2020, 3, 31), 2.0))
        self.assertIsNone(as_of_forecast(forecasts, date(2020, 3, 29)))

    def test_training_labels_must_have_been_visible(self):
        rows = [example(i, [0]) for i in range(1, 7)]
        target = example(5, [0], available_targets=(1, 3, 4, 5))
        self.assertEqual([row.period for row in prior_rows(rows, target)], [1, 3])

    def test_period_parser_distinguishes_months_and_quarters(self):
        self.assertEqual(workbook_period("2022:09"), 2022 * 12 + 8)
        self.assertEqual(workbook_period("2022:Q3"), 2022 * 4 + 2)
        self.assertIsNone(workbook_period("DATE"))


class ForecastTests(unittest.TestCase):
    def test_revision_comparison_preserves_original_month_coverage(self):
        original = {1: 100, 2: 100, 3: 100, 4: 103, 5: 105}
        revised = {1: 100, 2: 100, 3: 100, 4: 104, 5: 106, 6: 500}
        got = monthly_bridge(original, revised, 4)
        self.assertEqual(got[2], 2)
        self.assertAlmostEqual(got[0], annualized_growth(104, 100))
        self.assertAlmostEqual(got[1], annualized_growth(105, 100))

    def test_unavailable_first_month_excludes_series(self):
        self.assertIsNone(monthly_bridge({1: 100, 2: 100, 5: 105}, {4: 103}, 4))

    def test_autoregression_recovers_known_line(self):
        rows = [example(i, [float(i)], 2 * i + 1) for i in range(8)]
        self.assertAlmostEqual(predict(rows, example(8, [8.0]), 1), 17.0)

    def test_constant_predictor_keeps_training_mean(self):
        rows = [example(1, [1.0], 2.0), example(2, [1.0], 4.0)]
        self.assertAlmostEqual(predict(rows, example(3, [1.0]), 1, 0.02), 3.0)


if __name__ == "__main__":
    unittest.main()
