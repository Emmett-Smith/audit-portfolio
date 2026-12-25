import unittest

import numpy as np
import pandas as pd

from audit import build_examples, feature_rows, late_labels, score


class CausalJoinTests(unittest.TestCase):
    def test_change_to_future_label_cannot_alter_features(self):
        events = pd.DataFrame({
            "event_id": [3, 3, 3, 3],
            "time_to_tca": [0.08, 2, 3, 4],
            "risk": [-3, -7, -9, -11],
        })
        before = build_examples(events, late_labels(events))
        events.loc[0, "risk"] = -15
        after = build_examples(events, late_labels(events))
        pd.testing.assert_frame_equal(before.drop(columns="outcome"), after.drop(columns="outcome"))
        self.assertEqual(before.loc[3, "outcome"], -3)
        self.assertEqual(after.loc[3, "outcome"], -15)
        self.assertEqual(before.loc[3, "early"], -11)
        self.assertEqual(before.loc[3, "slope"], 2)

    def test_event_without_issue_message_is_not_scored(self):
        messages = pd.DataFrame({"event_id": [1, 2], "time_to_tca": [1.8, 2.5], "risk": [-5, -7]})
        self.assertEqual(list(feature_rows(messages).index), [2])

    def test_official_prelabeled_events_do_not_need_a_second_time_field(self):
        labels = late_labels(pd.DataFrame({"event_id": [0, 1], "risk": [-6, -12]}))
        self.assertEqual(labels.to_dict(), {0: -6, 1: -12})

    def test_budget_counts_positive_events(self):
        report = score(np.arange(3), np.array([True, False, True]), np.array([0.9, 0.1, 0.8]))
        self.assertEqual((report["hits"], report["budget"], report["recall"]), (2, 3, 1))
        self.assertEqual(report["ap"], 1)


if __name__ == "__main__":
    unittest.main()
