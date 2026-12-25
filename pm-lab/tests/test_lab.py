from contextlib import closing
from decimal import Decimal
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pm_lab.collect import fee_terms, poly_market, save_book
from pm_lab.imports import asof, features_asof
from pm_lab.releases import coverage_audit, reaction, release_feed
from pm_lab.replay import fees, replay
from pm_lab.research import Sample, cohort, known_outcomes
from pm_lab.store import MARKET_SQL, QUOTE_SQL, connect, settlement
from pm_lab.web import find_markets, market_view


class LabTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db = self.enterContext(closing(connect(Path(directory) / "lab.sqlite")))

    def market(self, key, event=None, close=None):
        self.db.execute(MARKET_SQL, ("kalshi", key, event or key, "SERIES", f"Market {key}",
                                    "Economics", "active", close, None, None, None, 10, "{}"))

    def quote(self, key, stamp):
        self.db.execute(QUOTE_SQL, ("kalshi", key, stamp, "kpm-snapshot-4h", stamp, .45, .5,
                                    None, 100., stamp))

    def test_release_and_revision_clocks(self):
        self.market("KXBTC")
        self.db.executemany("INSERT INTO observation VALUES (?,?,?,?,?,?,?)", [
            ("archive", "BTC", 80, 82, 120, 100., "supplied-publication"),
            ("archive", "BTC", 90, 100, 120, 110., "supplied-publication"),
            ("archive", "BTC", 90, 130, 140, 120., "supplied-publication"),
            ("archive", "BTC", 135, 110, 140, 125., "supplied-publication"),
        ])
        self.db.execute("INSERT INTO market_feature VALUES (?,?,?,?,?)", ("kalshi", "KXBTC", "archive", "BTC", 95))
        self.assertFalse(features_asof(self.db, "kalshi", "KXBTC", 94))
        self.assertEqual(asof(self.db, "archive", "BTC", 99)["value"], 100.)
        self.assertEqual(asof(self.db, "archive", "BTC", 120)["value"], 110.)
        self.assertEqual(asof(self.db, "archive", "BTC", 131)["value"], 120.)
        self.assertAlmostEqual(features_asof(self.db, "kalshi", "KXBTC", 110)["archive/BTC"]["change"], .1)

    def test_closed_is_not_resolved_and_polymarket_labels_can_be_reversed(self):
        market = {"id": 123, "closed": True, "outcomes": '["No","Yes"]', "clobTokenIds": '["N","Y"]',
                  "outcomePrices": '["0","1"]', "closedTime": "2026-05-01T00:00:00Z"}
        observed = 1790000000
        poly_market(self.db, market, observed)
        self.assertEqual(known_outcomes(self.db, observed), {})
        poly_market(self.db, market | {"resolutionStatus": "resolved"}, observed)
        self.assertEqual(known_outcomes(self.db, observed - 1), {})
        self.assertEqual(known_outcomes(self.db, observed), {("polymarket", "123"): (1., observed)})
        self.assertEqual(self.db.execute("SELECT yes_token FROM market").fetchone()[0], "Y")

    def test_point_in_time_labels_and_event_disjoint_forecasts(self):
        for key, event in [("clean", "X"), ("train-sibling", "Y"), ("test-sibling", "Y"),
                           ("late-label", "Z"), ("embargo", "Q"),
                           ("train-gap", "V"), ("embargo-sibling", "V")]:
            self.market(key, event)
        for key in ("clean", "train-sibling", "late-label", "train-gap"):
            self.quote(key, 30)
        self.quote("test-sibling", 120)
        self.quote("embargo-sibling", 102)
        self.quote("embargo", 100)
        self.quote("embargo", 105)
        for key in ("clean", "train-sibling", "train-gap"):
            settlement(self.db, "kalshi", key, 1., 200, 70)
        settlement(self.db, "kalshi", "late-label", 0., 160)
        train_labels, end_labels = known_outcomes(self.db, 99), known_outcomes(self.db, 210)
        train, test, _, _, purged = cohort(self.db, 100, 105, 210, train_labels, end_labels)
        self.assertEqual([(s.key, y) for s, y in train], [("clean", 1.)])
        self.assertEqual([s.ts for s in test if s.key == "embargo"], [105])
        self.assertEqual(purged, 2)

    def test_replay_uses_next_book_real_sizes_and_cash(self):
        first = Sample("kalshi", "first", "E", "C", 100, 300, .4, .5, 0.)
        second = Sample("kalshi", "second", "E2", "C", 100, 300, .4, .5, 0.)
        terms = fee_terms("kalshi", {"fee_type": "quadratic", "fee_multiplier": 1})
        for sample in (first, second):
            self.market(sample.key)
            save_book(self.db, "kalshi", sample.key, 101, "yes", None, [], [(.1, 5)], terms, 1.)
            save_book(self.db, "kalshi", sample.key, 110, "yes", None, [(.4, 1)], [(.5, 2), (.57, 1)],
                      terms, 1.)
        result = replay(self.db, [(first, .9), (second, .9)], {first.market: (1., 160)},
                        end=220, cash=2.8, size=5, edge=.05, latency=5, window=20)
        self.assertEqual(result["fills"], 2)
        self.assertEqual(result["settled"], 1)
        self.assertEqual(result["recent_trades"][0]["fill_ts"], 110)
        self.assertEqual(result["recent_trades"][0]["quantity"], 3)
        self.assertAlmostEqual(result["recent_trades"][0]["fee"], .06, places=6)
        self.assertEqual(result["recent_trades"][1]["quantity"], 1)
        self.assertGreaterEqual(result["cash"], 0)

    def test_quote_without_depth_cannot_fill(self):
        self.market("quotes")
        self.quote("quotes", 110)
        sample = Sample("kalshi", "quotes", "E", "C", 100, 300, .4, .5, 0.)
        result = replay(self.db, [(sample, .9)], {}, end=220, cash=100., size=5, edge=.05, latency=5, window=20)
        self.assertEqual(result["fills"], 0)
        self.assertEqual(result["skipped"], {"No next depth snapshot": 1})

    def test_polymarket_fee_precision(self):
        terms = fee_terms("polymarket", {"feesEnabled": True, "feeSchedule": {"rate": .05, "exponent": 1}})
        book = dict(zip(("fee_rate", "fee_exponent", "fee_multiplier", "fee_kind"), terms))
        self.assertEqual(fees(book, [(Decimal(".5"), Decimal(100))]), Decimal("1.25000"))
        self.assertEqual(fees(book, [(Decimal(".1"), Decimal(".00001"))]), Decimal(0))

    def test_release_reaction_keeps_feeds_and_cutoff_separate(self):
        self.market("CPI", close=110)
        self.db.executemany("INSERT INTO observation VALUES (?,?,?,?,?,?,?)", [
            ("Public archive", "CPI", 50, 100, 200, 3.7, "supplied-publication"),
            ("Public archive", "CPI", 50, 140, 200, 3.8, "supplied-publication"),
            ("Public archive", "CPI", 60, 135, 200, 3.6, "cache-import"),
        ])
        self.db.execute("INSERT INTO market_feature VALUES (?,?,?,?,?)",
                        ("kalshi", "CPI", "Public archive", "CPI", 200))
        self.db.executemany(QUOTE_SQL, [
            ("kalshi", "CPI", 92, "book", 92, .34, .40, None, None, 92),
            ("kalshi", "CPI", 97, "book", 97, .39, .43, None, None, 97),
            ("kalshi", "CPI", 90, "book", 100, .7, .8, None, None, 100),
            ("kalshi", "CPI", 101, "candle-60m", 101, .6, .7, None, None, 102),
            ("kalshi", "CPI", 103, "kpm-snapshot-4h", 103, .65, .7, None, None, 200),
            ("kalshi", "CPI", 104, "book", 104, .59, .63, None, None, 104),
            ("kalshi", "CPI", 110, "book", 110, .89, .93, None, None, 110),
        ])
        revision, release = release_feed(self.db)
        self.assertEqual((revision["value"], revision["revision"]), (3.8, 1))
        self.assertEqual((release["value"], release["revision"]), (3.7, 0))
        self.assertTrue(reaction(self.db, revision, 15)["closed_before_release"])
        result = reaction(self.db, release, 15)
        book, archive = result["feeds"]
        self.assertAlmostEqual(book["move"], .20)
        self.assertEqual([quote["stamp"] for quote in book["quotes"]], [92, 97, 104])
        self.assertIsNone(archive["move"])
        settlement(self.db, "kalshi", "CPI", 1., 150, 103)
        book, = reaction(self.db, release, 15)["feeds"]
        self.assertIsNone(book["after"])
        self.assertIsNone(book["move"])

    def test_release_replay_filters_preissued_quotes_and_pairs_control_with_same_feed(self):
        stamp = 200_000
        self.market("A", "E", close=stamp + 7200)
        quotes = [
            (stamp-86430, stamp-86430, "book", .25, .27),
            (stamp-86355, stamp-86355, "book", .26, .28),
            (stamp-50, stamp-50, "book", .30, .34),
            (stamp-1, stamp+1, "book", .39, .43),
            (stamp, stamp+2, "book", .40, .44),
            (stamp+25, stamp+10, "book", .42, .46),
            (stamp+30, stamp+35, "book", .47, .53),
            (stamp+40, stamp+40, "kpm-snapshot-4h", .62, .66),
        ]
        self.db.executemany(QUOTE_SQL, [
            ("kalshi", "A", event, source, available, bid, ask, None, None, available)
            for event, available, source, bid, ask in quotes
        ])
        event = {"venue": "kalshi", "market_id": "A", "available_ts": stamp, "close_ts": stamp+7200}
        result = reaction(self.db, event, 15)
        book, archive = result["feeds"]
        self.assertEqual([q["offset"] for q in book["quotes"]], [-50, 35])
        self.assertAlmostEqual(book["move"], .18)
        self.assertAlmostEqual(book["quote_move_range"][0], .13)
        self.assertAlmostEqual(book["quote_move_range"][1], .23)
        self.assertAlmostEqual(book["control"]["move"], .01)
        self.assertIsNone(archive["control"]["move"])
        self.assertIsNone(archive["move"])

    def test_release_audit_retains_no_quote_contracts_and_exact_event_boundaries(self):
        stamp = 200_000
        self.market("closed", "E", close=stamp-2)
        self.market("quiet", "E")
        self.market("split", "E")
        self.market("book", "E")
        self.market("other", "OTHER")
        self.quote("closed", stamp-3)
        self.quote("split", stamp-5)
        for market_id, offset in (("split", 5), ("book", -6), ("book", 6), ("other", 8)):
            ts = stamp + offset
            self.db.execute(QUOTE_SQL, ("kalshi", market_id, ts, "book", ts, .25, .29,
                                        None, None, ts))
        manifest = StringIO("venue,event_id,release_utc\n"
                            "kalshi,E,1970-01-03T07:33:20Z\n"
                            "kalshi,MISSING,1970-01-03T07:33:20Z\n")
        group, missing = coverage_audit(self.db, manifest)["groups"]
        self.assertEqual(group["markets"], 4)
        self.assertEqual(missing["markets"], 0)
        for window in group["windows"]:
            self.assertEqual((window["closed"], window["closed_with_pre"], window["no_quotes"],
                              window["split_feeds"], window["paired"], window["control_paired"]),
                             (1, 1, 1, 1, 1, 0))

    def test_search_treats_wildcards_as_literal_text(self):
        self.market("ABC_DEF")
        self.market("ABCXDEF")
        results = find_markets(self.db, {"q": ["ABC_DEF"]})
        self.assertEqual([row["market_id"] for row in results], ["ABC_DEF"])
        self.assertEqual(market_view(self.db, {"venue": ["kalshi"], "id": ["ABC_DEF"]})["market"]["title"],
                         "Market ABC_DEF")


if __name__ == "__main__":
    unittest.main()
