from datetime import date
import unittest

from pm_lab import weather


class DenverWeatherTest(unittest.TestCase):
    def test_delayed_last_observation_does_not_enter_noon_forecast(self):
        day = date(2026, 12, 17)
        start = weather.day_start(day)
        noon = start + 12 * weather.HOUR
        obs = {start + h * weather.HOUR: 50.0 for h in range(8)}
        obs[noon - 5 * 60] = 99.0
        lamp = {start + h * weather.HOUR: 54.0 for h in range(12, 24)}
        self.assertEqual(weather.signal(day, {"obs": obs, "lamp": lamp}), (54.0, 54.0))
        obs[noon - 15 * 60] = 55.0
        self.assertEqual(weather.signal(day, {"obs": obs, "lamp": lamp}), (55.0, 54.0))

    def test_strict_tail_without_null_strike_and_exhaustive_bins(self):
        contract = {"ticker": "DEN", "rules_primary":
                    "The maximum temperature recorded at Denver (CLIDEN) according to The Weather Company",
                    "strike_type": "greater", "floor_strike": 55}
        self.assertEqual(weather.bounds(contract), (56, None))
        self.assertAlmostEqual(sum(weather.mass(54.3, [-2, 0, 1], a, b)
                                   for a, b in [(None, 53), (54, 55), (56, None)]), 1)

    def test_market_time_rejects_lookahead_stale_and_one_sided_quotes(self):
        h = weather.HOUR
        def candle(t, bid, ask):
            return {"end_period_ts": t, "yes_bid": {"close_dollars": bid}, "yes_ask": {"close_dollars": ask}}
        trace = weather.book_trace([candle(h, 0.1, 0.2), candle(3*h, 0, 0.2),
                                    candle(4*h, 0.3, 0.4)], 0, 0, 6*h)
        self.assertEqual(weather.quote_asof(trace, 2*h), [h, 0.1, 0.2])
        self.assertIsNone(weather.quote_asof(trace, 2*h + 1))
        self.assertEqual(weather.quote_asof(trace, 4*h), [4*h, 0.3, 0.4])


if __name__ == "__main__":
    unittest.main()
