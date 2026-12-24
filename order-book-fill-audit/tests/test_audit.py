import tempfile
import unittest
from pathlib import Path

from audit import OPEN, SECOND, Row, parse_time, read_rows, replay, study, synthetic


def bid(offset, kind, order, size, depth, *, price=10000, bid_price=10000):
    return Row(OPEN + offset, kind, order, size, price, 1, 10500, 100, bid_price, depth)


class ReplayTests(unittest.TestCase):
    def test_known_behind_cancellation_never_advances_queue(self):
        example = synthetic()
        self.assertEqual(example["steps"][1][3:5], [120, 120])
        self.assertEqual(example["steps"][2][3:5], [120, 0])
        self.assertEqual(example["fills"], {"touch": 50, "trade": 0, "fifo": 50})

    def test_trades_consume_ahead_volume_and_fill_partially_then_fully(self):
        rows = [
            bid(0, 1, 1, 20, 20),
            bid(1, 1, 2, 40, 60),
            bid(2, 4, 1, 20, 40),
            bid(3, 4, 2, 12, 28),
            bid(4, 4, 2, 28, 10, bid_price=9900),
        ]
        fills, stop, trace = replay(rows, 0, OPEN, 1, 25, 1, trace=True)
        self.assertEqual(trace[2][-3:], [25, 12, 12])
        self.assertEqual(fills, {"touch": 25, "trade": 25, "fifo": 25})
        self.assertEqual(stop, "Best quote moved")

    def test_hidden_exec_and_quote_exit_do_not_imply_fills(self):
        rows = [
            bid(0, 1, 1, 20, 20),
            bid(1, 5, 0, 100, 20),
            bid(2, 3, 1, 20, 40, bid_price=9900),
            bid(3, 4, 2, 30, 10, price=9900, bid_price=9900),
        ]
        fills, stop, _ = replay(rows, 0, OPEN, 1, 20, 1)
        self.assertEqual(fills, {"touch": 0, "trade": 0, "fifo": 0})
        self.assertEqual(stop, "Best quote moved")

    def test_expiry_is_exclusive(self):
        rows = [bid(0, 1, 1, 20, 20), bid(SECOND, 4, 1, 5, 15)]
        fills, stop, _ = replay(rows, 0, OPEN, 1, 10, 1)
        self.assertEqual(fills["touch"], 0)
        self.assertEqual(stop, "Timed out")

    def test_disagreeing_snapshots_and_priority_are_flagged(self):
        entry = bid(0, 1, 1, 20, 20)
        mismatch = [entry, bid(1, 1, 2, 10, 25)]
        conflict = [entry, bid(1, 1, 2, 10, 30), bid(2, 4, 2, 5, 25)]
        self.assertEqual(replay(mismatch, 0, OPEN, 1, 10, 1)[1], "Depth mismatch")
        self.assertEqual(replay(conflict, 0, OPEN, 1, 10, 1)[1], "Priority conflict")

    def test_ask_side_and_grid_tie_use_last_available_row(self):
        rows = [
            Row(OPEN, 1, 1, 20, 10500, -1, 10500, 20, 10000, 100),
            Row(OPEN, 4, 1, 10, 10500, -1, 10500, 10, 10000, 100),
            Row(OPEN + 1, 1, 2, 30, 10500, -1, 10500, 40, 10000, 100),
            Row(OPEN + 2, 4, 1, 10, 10500, -1, 10500, 30, 10000, 100),
            Row(OPEN + 3, 4, 2, 20, 10500, -1, 10500, 10, 10000, 100),
            Row(OPEN + SECOND, 5, 0, 1, 10500, -1, 10500, 10, 10000, 100),
        ]
        result, = (g for g in study(rows) if g["side"] == "ask" and g["seconds"] == 1 and g["size"] == 10)
        self.assertEqual(result["eligible"], 1)
        self.assertEqual(result["policies"]["fifo"]["full"], 1)
        self.assertEqual(result["policies"]["trade"]["full"], 1)

    def test_trade_status_prevents_credit_after_halt(self):
        halt = Row(OPEN + 1, 7, 0, 0, -1, -1, 10500, 100, 10000, 20)
        rows = [bid(0, 1, 1, 20, 20), halt, bid(2, 4, 1, 5, 15)]
        fills, stop, _ = replay(rows, 0, OPEN, 1, 10, 1)
        self.assertEqual(fills["touch"], 0)
        self.assertEqual(stop, "Trading status changed")

    def test_parser_preserves_ns_and_refuses_unpaired_files(self):
        self.assertEqual(parse_time("34200.000000003"), OPEN + 3)
        with tempfile.TemporaryDirectory() as directory:
            messages = Path(directory) / "messages.csv"
            book = Path(directory) / "book.csv"
            messages.write_text("34200.000000003,1,1,20,10000,1\n")
            book.write_text("10500,100,10000,20\n")
            self.assertEqual(list(read_rows(messages, book))[0].time, OPEN + 3)
            book.write_text("10500,100,10000,20\n10500,100,10000,20\n")
            with self.assertRaisesRegex(ValueError, "aligned"):
                list(read_rows(messages, book))


if __name__ == "__main__":
    unittest.main()
