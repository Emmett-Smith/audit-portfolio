import unittest

import numpy as np

from replay import replay
from source import selected


class ReplayTests(unittest.TestCase):
    def test_gap_truth_cannot_change_estimates_at_issue(self):
        reference = np.array([[4 * step, 7 * step] for step in range(150)])
        previous = replay("fixture", reference, "primary", 0.4, include_imm=True, show=True)[0]
        reference[37:] += 800
        revised = replay("fixture", reference, "primary", 0.4, include_imm=True, show=True)[0]
        self.assertEqual(previous["view"]["estimates"], revised["view"]["estimates"])
        self.assertNotEqual(previous["error"], revised["error"])

    def test_public_file_selection_is_deterministic_and_disjoint(self):
        names = [f"CSV/TRAIN_2025-{month:02d}-02_flight{index}.csv"
                 for month in (4, 5, 8, 10, 11) for index in range(8)]
        dev = selected(names, "development")
        test = selected(names, "holdout")
        self.assertEqual(dev, selected(names[::-1], "development"))
        self.assertTrue(set(dev).isdisjoint(test))
        self.assertEqual((len(dev), len(test)), (4, 6))


if __name__ == "__main__":
    unittest.main()
