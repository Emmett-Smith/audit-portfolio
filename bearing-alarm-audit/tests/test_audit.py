import unittest
from datetime import datetime, timedelta

import audit

START = datetime(2026, 1, 1)


def snapshot(minute, level):
    scores = {bearing: (0, 0, 0) for bearing in audit.BEARINGS}
    scores[3] = (level, level, level)
    return START + timedelta(minutes=minute), scores


class AlarmTests(unittest.TestCase):
    def test_timestamp_is_third_crossing_and_a_persistent_signal_alerts_once(self):
        snapshots = [snapshot(minute, 1) for minute in range(0, 50, 10)]
        self.assertEqual(list(audit.episodes(snapshots, "rms", 0.5)), [(snapshots[2][0], 3)])

    def test_data_gap_resets_pending_and_active_alarms(self):
        snapshots = [snapshot(minute, 1) for minute in (0, 10, 55, 65, 75, 120, 130, 140)]
        self.assertEqual(list(audit.episodes(snapshots, "rms", 0.5)), [
            (snapshots[4][0], 3), (snapshots[7][0], 3),
        ])

    def test_no_retroactive_credit_for_active_premature_episode(self):
        snapshots = [snapshot(minute, 1) for minute in range(0, 2881, 10)]
        result = audit.evaluate(audit.Run(3, START, snapshots), "rms", 0.5)
        self.assertIsNone(result["lead_hours"][3])
        self.assertEqual(result["premature"], 1)
        self.assertEqual(result["bystander"], 0)
        self.assertAlmostEqual(result["exposure_weeks"], 4 / 7)

    def test_exact_endpoint_window_and_bystander_are_scored_separately(self):
        snapshots = [snapshot(minute, int(1420 <= minute <= 1450)) for minute in range(0, 2881, 10)]
        for time, scores in snapshots:
            scores[1] = scores[3]
        result = audit.evaluate(audit.Run(3, START, snapshots), "rms", 0.5)
        self.assertEqual(result["lead_hours"][3], 24)
        self.assertEqual(result["bystander"], 1)
        self.assertEqual(result["premature"], 0)

    def test_future_records_cannot_change_scores_for_existing_records(self):
        snapshots = [
            (START + timedelta(minutes=10 * index), {
                bearing: (bearing, index / 100, 0.1, 0.2)
                for bearing in audit.BEARINGS
            })
            for index in range(80)
        ]
        extension = (START + timedelta(hours=16), {
            bearing: (bearing, 9.0, 0.5, 1.0)
            for bearing in audit.BEARINGS
        })
        before = audit.score_run(3, snapshots)
        after = audit.score_run(3, [*snapshots, extension])
        self.assertEqual(before.snapshots, after.snapshots[:-1])

    def test_relative_rms_removes_a_synchronized_common_mode_shift(self):
        snapshots = [
            (START + timedelta(minutes=10 * index), {
                bearing: (bearing, 0.5 if index >= 72 else 0, 0.1, 0.2)
                for bearing in audit.BEARINGS
            })
            for index in range(74)
        ]
        result = audit.score_run(3, snapshots)
        self.assertEqual(result.snapshots[-1][1][3][:2], (0.5, 0.0))


if __name__ == "__main__":
    unittest.main()
