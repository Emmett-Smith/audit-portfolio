from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pm_lab import ladders
from pm_lab.demo import seed_ladder
from pm_lab.store import MARKET_SQL, QUOTE_SQL, connect, pack, settlement


class LadderTest(unittest.TestCase):
    def setUp(self):
        self.stamp = 1_790_000_000
        directory = self.enterContext(TemporaryDirectory())
        self.db = self.enterContext(closing(connect(Path(directory) / "ladder.sqlite")))

    def test_monotone_fit_and_probability_mass(self):
        curve = ladders.fit([(1, "a", .6, .8), (2, "b", .7, .9), (3, "c", .1, .3)])
        self.assertEqual(curve["inversions"], 1)
        self.assertAlmostEqual(curve["box_conflict"], 0)
        self.assertEqual([point["fit"] for point in curve["points"]], [.75, .75, .2])
        self.assertAlmostEqual(sum(curve["bands"]), 1)
        self.assertTrue(all(mass >= 0 for mass in curve["bands"]))
        severe = ladders.fit([(1, "a", .2, .25), (2, "b", .24, .35), (3, "c", .30, .4)])
        self.assertAlmostEqual(severe["box_conflict"], .05)

    def test_replay_rejects_mixed_timestamps_and_quotes_after_resolution(self):
        seed_ladder(self.db, self.stamp)
        event = "DEMO-CORE-CPI"
        latest = ladders.replay(self.db, event)["snapshot"]
        at = self.stamp - ladders.DAY
        self.assertEqual(latest["at"], at)
        self.assertEqual(len(latest["points"]), 7)
        for point in latest["points"][:5]:
            market = point["market_id"]
            self.db.execute("UPDATE quote SET available_ts=? WHERE market_id=? AND ts=?", (at + 1, market, at))
            settlement(self.db, "kalshi", market, 0., at + 1, at + 1)
        with self.assertRaises(ValueError):
            ladders.replay(self.db, event, at, at, "synthetic-ladder")
        with self.assertRaises(ValueError):
            ladders.replay(self.db, event, at + 1, at, "synthetic-ladder")
        self.assertEqual(ladders.replay(self.db, event)["snapshot"]["at"], at - ladders.DAY)

    def test_only_shared_rules_and_fixed_horizon_are_scored(self):
        for strike, mid, payout in ((1, .4, 1.), (2, .6, 0.), (3, .2, 0.), (4, .1, 0.)):
            key = f"GDP-{strike}"
            definition = "Real GDP" if strike < 4 else "Nominal GDP"
            raw = {"strike_type": "greater", "floor_strike": strike,
                   "rules_primary": f"{definition} increases by more than {strike}%."}
            self.db.execute(MARKET_SQL, ("kalshi", key, "GDP", "KXGDP", "GDP", "Economics",
                                        "closed", self.stamp, self.stamp, None, None, self.stamp, pack(raw)))
            for before in (ladders.DAY, 5):
                at = self.stamp - before
                price = mid if before == ladders.DAY else .1
                self.db.execute(QUOTE_SQL, ("kalshi", key, at, "book", at, price - .01,
                                            price + .01, None, None, at))
            settlement(self.db, "kalshi", key, payout, self.stamp + 60, self.stamp + 50)
        report = ladders.score(self.db)
        row = report["events"][0]
        self.assertEqual(report["scored"], 1)
        self.assertEqual(row["at"], self.stamp - ladders.DAY)
        self.assertEqual(row["strikes"], 3)
        self.assertLess(report["fit"], report["mid"])
