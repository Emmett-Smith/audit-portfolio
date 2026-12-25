from copy import deepcopy
import unittest

from pm_lab import option_surface as surface


class OptionSurfaceTests(unittest.TestCase):
    def setUp(self):
        self.at = 1800000000
        self.terms = {"benchmark": "Test", "expiry": self.at + 24 * 3600, "window": 60}
        self.frame = {
            "at": self.at,
            "discount": 1,
            "calls": [self.quote(90, 13), self.quote(100, 7), self.quote(110, 3)],
            "binary": [self.quote(100, .55)],
        }

    def quote(self, strike, price):
        return {"strike": strike, "bid": price, "ask": price,
                "ts": self.at - 12, "available": self.at - 6}

    def event(self, **fields):
        return {"event": "test", "label": "Test", "synthetic": False, "option_terms": self.terms,
                "binary_terms": self.terms, "frames": [self.frame],
                "settlement": {"value": 100, "available": self.at + 25 * 3600}, **fields}

    def test_uses_asymmetric_strike_spacing_and_discount(self):
        low, middle, high = (surface.Quote(*row, self.at, self.at)
                             for row in [(90, 13, 13), (100, 7, 7), (120, 1, 1)])
        result = surface.spread_probability(low, middle, high, .99)
        self.assertAlmostEqual(result["estimate"], 12 / (30 * .99))
        self.assertAlmostEqual(result["lower"], 6 / (20 * .99))
        self.assertAlmostEqual(result["upper"], 6 / (10 * .99))

    def test_later_arrival_stale_quotes_and_different_clocks_are_excluded(self):
        for field, value, flag in [
            ("available", self.at + 1, "Call quote unavailable or stale"),
            ("ts", self.at - 121, "Call quote unavailable or stale"),
            ("ts", self.at - 43, "Quote clocks exceed 30 seconds"),
        ]:
            with self.subTest(field=field, value=value):
                frame = deepcopy(self.frame)
                frame["calls"][1][field] = value
                point = surface.slice_frame(frame, self.terms, self.terms)["points"][0]
                self.assertIsNone(point["difference"])
                self.assertEqual(point["flag"], flag)

    def test_settlement_differences_leave_context_but_remove_the_gap(self):
        terms = {"benchmark": "Other", "expiry": self.terms["expiry"] + 1800, "window": 1800}
        event = surface.prepare(self.event(binary_terms=terms))
        point = event["frames"][0]["points"][0]
        self.assertEqual(len(event["differences"]), 3)
        self.assertAlmostEqual(point["option"]["estimate"], .5)
        self.assertIsNone(point["difference"])

    def test_score_requires_observed_events_visible_outcomes_and_holdout_times(self):
        observed = surface.prepare(self.event())
        demo = surface.prepare(self.event(synthetic=True))
        cutoff = self.at + 26 * 3600
        result = surface.score([observed, demo], self.at, cutoff)
        self.assertEqual(result["scored_events"], 1)
        self.assertEqual(result["scored_strikes"], 1)
        self.assertAlmostEqual(result["market_brier"], .55 ** 2)
        self.assertAlmostEqual(result["options_brier"], .5 ** 2)
        pending = surface.score([observed], self.at, self.at + 24 * 3600 + 1)
        self.assertIsNone(pending["market_brier"])
        self.assertEqual(pending["events"][0]["status"], "Settlement unavailable at cutoff")
        starts_after_quote = surface.score([observed], self.at + 1, cutoff)
        self.assertEqual(starts_after_quote["scored_strikes"], 0)

    def test_rejects_duplicate_strikes_and_future_provider_clock(self):
        for extra_quote in (self.quote(90, 15), {**self.quote(80, 15), "ts": self.at}):
            frame = {**self.frame, "calls": [*self.frame["calls"], extra_quote]}
            with self.assertRaises(ValueError):
                surface.prepare(self.event(frames=[frame]))

    def test_inconsistent_call_shape_does_not_create_a_gap(self):
        self.frame["calls"][1] = self.quote(100, 12)
        result = surface.prepare(self.event())["frames"][0]["points"][0]
        self.assertEqual(result["flag"], "Inconsistent call-spread bounds")
        self.assertIsNone(result["difference"])

    def test_demo_includes_missing_data_and_excludes_all_scores(self):
        matched, different = surface.demo()
        self.assertEqual(len(matched["frames"]), 24)
        self.assertEqual(matched["frames"][5]["points"][5]["flag"], "Call quote unavailable or stale")
        self.assertTrue(all(point["difference"] is None for frame in different["frames"]
                            for point in frame["points"]))
        self.assertEqual(surface.score([matched, different], 1, 2000000000)["scored_events"], 0)
