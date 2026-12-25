import unittest
from datetime import UTC, datetime, timedelta

import numpy as np

from replay import by_slot, get_inputs, parse_noaa, read_kp


class TimingTests(unittest.TestCase):
    def test_fixed_width_kp_preserves_storm_threshold(self):
        row = "2510112620262037433020232737237  7 22 32 15  7  9 12 22 160.94"
        record = read_kp([row])
        self.assertEqual(record[datetime(2025, 10, 11, 0, tzinfo=UTC)], 2.0)
        self.assertEqual(len(record), 8)

    def test_fixed_width_dates_allow_space_padding(self):
        row = "25 1 126101340535060678063404"
        parsed = read_kp([row])
        self.assertEqual(len(parsed), 8)
        self.assertEqual(parsed[datetime(2025, 1, 1, tzinfo=UTC)], 4.0)

    def test_soonest_completed_kp_is_still_unavailable(self):
        valid = datetime(2025, 3, 12, 12, tzinfo=UTC)
        later = valid - timedelta(hours=3)
        earlier = valid - timedelta(hours=6)
        features = get_inputs(valid, {later: 8, earlier: 2}, {})
        self.assertEqual(features[0], 2)

    def test_future_solar_measurement_does_not_enter_features(self):
        valid = datetime(2025, 3, 12, 12, tzinfo=UTC)
        nowcast = {valid - timedelta(hours=6): 2}
        solar = {valid - timedelta(hours=3): np.array([9, -7, 410, 7, 2])}
        first = get_inputs(valid, nowcast, solar)
        solar[valid - timedelta(hours=2)] = np.full(5, 5000)
        np.testing.assert_array_equal(first, get_inputs(valid, nowcast, solar))

    def test_noaa_year_rollover_and_issue_filter(self):
        report = """:Issued: 2024 Dec 31 2210 UTC
NOAA Kp index forecast 01 Jan - 02 Jan
         Jan 01      Jan 02
00-03UT  4.67        5.67
"""
        values = parse_noaa(report)
        target = datetime(2025, 1, 1, 0, tzinfo=UTC)
        issued, value = values[target]
        self.assertEqual(value, 4.67)
        self.assertEqual(by_slot({target: [(issued, value), (target, 7)]}, target,
                                 target - timedelta(minutes=30)), value)


if __name__ == "__main__":
    unittest.main()
