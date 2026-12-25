import sqlite3
import unittest

from pm_lab import walkforward as replay
from pm_lab.store import MARKET_SQL, QUOTE_SQL, SCHEMA


class WalkForwardTests(unittest.TestCase):
    def test_archive_prefers_first_quote_and_preserves_correction_clock(self):
        with sqlite3.connect(":memory:") as db:
            db.row_factory = sqlite3.Row
            db.executescript(SCHEMA)
            db.execute(MARKET_SQL, ("kalshi", "A", "event-a", None, "Example", None, "settled",
                                   80, None, None, None, 150, "{}"))
            db.executemany(QUOTE_SQL, [
                ("kalshi", "A", 15, "wrong-source", 15, .3, .4, None, None, 15),
                ("kalshi", "A", 25, "test-feed", 20, .3, .5, None, None, 40),
                ("kalshi", "A", 25, "test-feed", 31, .2, .4, None, None, 31),
                ("kalshi", "A", 30, "test-feed", 30, .4, .8, None, None, 30),
            ])
            db.executemany("INSERT INTO settlement VALUES (?, ?, ?, ?, ?, ?)", [
                ("kalshi", "A", 0, 100, 100, "first-observed"),
                ("kalshi", "A", 0, 85, 110, "official-publication"),
                ("kalshi", "A", 1, 90, 120, "official-publication"),
            ])
            quotes, histories = replay.read_archive(db, "kalshi", "test-feed", 150)
        self.assertEqual(len(quotes), 1)
        self.assertAlmostEqual(quotes[0].midpoint, .6)
        self.assertIsNone(replay.outcome(histories["A"], 85))
        self.assertEqual(replay.outcome(histories["A"], 101), (85, 0))
        self.assertEqual(replay.outcome(histories["A"], 120), (85, 0))
        self.assertEqual(replay.outcome(histories["A"], 121), (120, 1))

    def test_weekly_training_uses_only_prior_labels_and_purges_shared_events(self):
        start = 3 * replay.WEEK
        quotes = [replay.Quote(str(i), f"old-{i}", start - 100, .55) for i in range(20)]
        histories = {q.market: [(start - 10, 0)] for q in quotes}
        quotes += [replay.Quote("related", "held-out", start - 100, .55),
                   replay.Quote("after-cutoff", "delayed", start - 100, .55),
                   replay.Quote("first-test", "held-out", start + 30, .55),
                   replay.Quote("second-test", "new", start + replay.WEEK + 30, .55)]
        histories.update({"related": [(start - 10, 1)], "after-cutoff": [(start, 1)],
                          "first-test": [(start + 200, 1)],
                          "second-test": [(start + 2 * replay.WEEK + 200, 1)]})
        result = replay.evaluate(quotes, histories, venue="kalshi", source="test", start=start,
                                 end=start + 2 * replay.WEEK, asof=start + 2 * replay.WEEK + 100)
        first, second = result["weeks"]
        self.assertEqual(first["expanding"]["events"], 20)
        self.assertEqual(first["expanding"]["latest_label"], start - 10)
        self.assertEqual(second["fixed"]["events"], 21)
        self.assertEqual(second["expanding"]["events"], 22)
        self.assertEqual(first["scored"], 1)
        self.assertEqual(second["scored"], 0)
        self.assertIsNotNone(second["examples"][0]["expanding"])
        self.assertIsNone(second["examples"][0]["outcome"])
        self.assertEqual(result["scored"], 1)

    def test_aggregate_weights_by_event_and_keeps_metrics_paired(self):
        rows = [{"event": "many", "outcome": 0, "market": .5, "fixed": .5, "expanding": .5}] * 12
        rows += [{"event": "one", "outcome": 0, "market": .2, "fixed": .2, "expanding": .2},
                 {"event": "pending", "outcome": None, "market": .9, "fixed": .9, "expanding": .9}]
        result, events, _ = replay.aggregate(rows)
        self.assertEqual(events, 2)
        self.assertAlmostEqual(result["market"]["brier"], (.25 + .04) / 2)
        self.assertEqual(result["fixed"], result["expanding"])


if __name__ == "__main__":
    unittest.main()
