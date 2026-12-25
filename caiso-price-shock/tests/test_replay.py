import unittest
from datetime import UTC, datetime, timedelta

import numpy as np

from replay import full_hours, latest_weather, make_row
from sources import HUBS

T = datetime(2025, 5, 2, 20, tzinfo=UTC)
HUB = HUBS[0]


class InputClockTests(unittest.TestCase):
    def test_hour_requires_all_twelve_intervals(self):
        rows = {(HUB, T + timedelta(minutes=5 * index), "LMP"): index
                for index in range(11)}
        self.assertEqual(full_hours(rows), {})
        rows[HUB, T + timedelta(minutes=55), "LMP"] = 11
        self.assertEqual(full_hours(rows)[HUB, T, "LMP"], 5.5)

    def test_price_after_assumed_release_cutoff_cannot_enter(self):
        older = T - timedelta(hours=3)
        too_new = older + timedelta(hours=1)
        day_ahead = {(HUB, T, "LMP"): 80, (HUB, older, "LMP"): 50}
        old_only = {(HUB, older, "LMP"): 90}
        known = [], {}
        before = make_row(HUB, T, day_ahead, old_only, {}, known)
        revised = make_row(HUB, T, day_ahead, {**old_only, (HUB, too_new, "LMP"): 1000}, {}, known)
        np.testing.assert_array_equal(before, revised)
        self.assertEqual(before[9], 40)

    def test_weather_retains_last_released_report(self):
        old = T - timedelta(minutes=34)
        recent = T - timedelta(minutes=11)
        info = ([old, recent], {old: np.array([22, 10]), recent: np.array([31, 20])})
        np.testing.assert_array_equal(latest_weather(info, T), [22, 10])
