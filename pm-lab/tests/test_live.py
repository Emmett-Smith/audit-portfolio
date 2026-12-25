from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pm_lab.collect import fee_terms, poly_market, save_book
from pm_lab.copy_replay import replay_cohort
from pm_lab.store import MARKET_SQL, connect, pack
from pm_lab.terminal import MATCHES, gap_for_sizes, latest_books, orderbook_view, pair_review, review_match
from pm_lab.wallets import board_view


KAL_FEE = ("0.07", "1", "1", "kalshi-quadratic")
POLY_FEE = ("0.05", "1", "1", "polymarket")
WALLET = "0x" + "1" * 40


class LiveTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db = self.enterContext(closing(connect(Path(directory) / "live.sqlite")))

    def market_pair(self):
        self.db.execute(MARKET_SQL, ("kalshi", "K-EXAMPLE", "K", "K", "Example", "Other", "active",
                                    300, None, None, None, 10, pack({"rules_primary": "Releases at 10am."})))
        poly_market(self.db, {"id": "42", "question": "Example", "description": "Releases at 10am.",
                              "outcomes": '["Yes","No"]', "clobTokenIds": '["100","101"]'}, 10)

    def trade(self, key, trade_ts, observed, side, price, size):
        self.db.execute("INSERT INTO wallet_trade VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (WALLET, key, trade_ts, observed, None, "100", side, price, size, "Example", "Yes"))

    def cohort(self):
        self.db.execute("INSERT INTO wallet_cohort VALUES (?,?,?,?)", (1, 100, "month", "overall"))
        self.db.execute("INSERT INTO wallet_member VALUES (?,?,?,?,?,?)", (1, WALLET, 1, "Wallet", 500., 900.))

    def poly_book(self, stamp, bids, asks):
        save_book(self.db, "polymarket", "42", stamp, "yes", stamp, bids, asks, POLY_FEE, 1)

    def test_common_size_and_venue_costs(self):
        self.market_pair()
        save_book(self.db, "kalshi", "K-EXAMPLE", 112, "yes", None, [], [(0.45, 2), (0.5, 2)], KAL_FEE, 1)
        save_book(self.db, "polymarket", "42", 114, "no", 114, [], [(0.49, 3)], POLY_FEE, 1)
        k = latest_books(self.db, "kalshi", "K-EXAMPLE", 120)
        p = latest_books(self.db, "polymarket", "42", 120)
        yes, no = gap_for_sizes(k, p, 120, 25, "same")
        self.assertEqual(no["status"], "missing depth")
        self.assertEqual(yes["status"], "priced")
        self.assertEqual(yes["size"], 3)
        self.assertAlmostEqual(yes["principal"], 2.87)
        self.assertAlmostEqual(yes["fees"], .09749)
        self.assertAlmostEqual(yes["net"], .03251)
        self.assertAlmostEqual(yes["mismatch_floor"], -2.96749)
        self.assertEqual(gap_for_sizes(k, p, 220, 25, "same")[0]["status"], "stale or unsynchronized")

    def test_rule_edits_invalidate_review_evidence(self):
        self.market_pair()
        self.db.execute("INSERT INTO match_candidate VALUES (?,?,?,?)", ("K-EXAMPLE", "42", 1., 10))
        review_match(self.db, "K-EXAMPLE", "42", "reviewed", "same",
                     "Both rules name the same release at 10 a.m. with the same cutoff.")
        row = self.db.execute(MATCHES).fetchone()
        self.assertEqual(pair_review(self.db, row)[0], "reviewed")
        self.db.execute("UPDATE market SET raw=? WHERE venue='kalshi'",
                        (pack({"rules_primary": "Releases at 11am."}),))
        self.assertEqual(pair_review(self.db, self.db.execute(MATCHES).fetchone())[0], "review stale")

    def test_frozen_cohort_copies_only_later_fresh_signals_at_later_books(self):
        self.market_pair()
        self.cohort()
        self.trade("before", 99, 110, "BUY", .45, 5)
        self.trade("at-freeze", 100, 110, "BUY", .45, 5)
        self.trade("buy", 104, 110, "BUY", .45, 5)
        self.trade("sell", 131, 133, "SELL", .54, 2)
        self.poly_book(114, [(.40, 10)], [(.42, 10)])
        self.poly_book(119, [(.44, 10)], [(.46, 5)])
        self.poly_book(140, [(.55, 8)], [(.56, 8)])
        result = replay_cohort(self.db, 1, asof=145, latency=5)
        account = result["accounts"][0]
        self.assertEqual(account["fills"], 2)
        self.assertEqual([t["ts"] for t in account["ledger"]], [119, 140])
        self.assertGreater(account["realized_pnl"], 0)
        self.assertEqual(account["positions"][0]["quantity"], 3)
        self.assertGreater(account["fees"], 0)
        self.assertIsNotNone(account["net_pnl"])

    def test_does_not_reuse_displayed_depth_across_wallet_orders(self):
        self.market_pair()
        self.cohort()
        self.trade("a", 104, 110, "BUY", .45, 5)
        self.trade("b", 106, 111, "BUY", .45, 5)
        self.poly_book(130, [(.44, 2)], [(.46, 5)])
        account = replay_cohort(self.db, 1, asof=140, latency=5)["accounts"][0]
        self.assertEqual(account["fills"], 1)
        self.assertEqual(account["positions"][0]["quantity"], 5)
        self.assertEqual(account["positions"][0]["marked_size"], 2)
        self.assertIsNone(account["net_pnl"])
        self.assertEqual(account["unmarked_positions"], 1)

    def test_terminal_replay_hides_later_books_and_wallet_signals(self):
        self.market_pair()
        self.cohort()
        self.trade("seen", 104, 110, "BUY", .45, 5)
        self.trade("unseen", 105, 130, "BUY", .45, 5)
        self.poly_book(119, [(.44, 10)], [(.46, 5)])
        self.poly_book(140, [(.55, 8)], [(.56, 8)])
        book = orderbook_view(self.db, "polymarket", "42", at=125)
        self.assertEqual(book["sides"]["yes"]["ts"], 119)
        self.assertEqual([price["ts"] for price in book["history"]], [119])
        wallet = board_view(self.db, 1, WALLET, at=125)
        self.assertEqual(wallet["members"][0]["later_trades"], 1)
        self.assertEqual(len(wallet["activity"]), 1)

    def test_wallet_resolution_can_track_named_outcomes_without_guessing(self):
        market = {"id": "44", "question": "Team A or Team B?", "outcomes": '["A","B"]',
                  "clobTokenIds": '["201","202"]', "outcomePrices": '["0","1"]',
                  "closed": True, "resolutionStatus": "resolved"}
        self.assertIsNone(poly_market(self.db, market, 120))
        self.assertEqual(poly_market(self.db, market, 120, allow_named=True), ("44", "201", "202"))
        self.assertEqual(self.db.execute("SELECT payout FROM settlement").fetchone()[0], 0.)
        self.assertEqual(fee_terms("polymarket", {"feesEnabled": True,
                                               "feeSchedule": {"rate": 0, "exponent": 1}}),
                         ("0.0", "1.0", "1", "polymarket"))


if __name__ == "__main__":
    unittest.main()
