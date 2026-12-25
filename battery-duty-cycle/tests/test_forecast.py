import unittest

import numpy as np

from extract import extract_checkpoints, integrate
from forecast import DEVELOPMENT, examples, fit, forecast_inputs, mae, validate


def checkpoint(index, capacity):
    return {
        "end_s": index * 86400,
        "capacity_mah": capacity,
        "discharge_ah": index * 5,
        "charge_ah": index * 4,
        "discharge_s": index * 9000,
        "high_current_s": index * 4000,
        "discharge_temp_s": index * 9000 * 25,
        "discharge_temp_valid_s": index * 9000,
    }


class ForecastTest(unittest.TestCase):
    def test_exact_two_checkpoint_target(self):
        rows = examples(1, [checkpoint(i, 2000 - 20 * i) for i in range(8)])
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["checkpoint"], 3)
        self.assertEqual(rows[0]["persist"], 1960)
        self.assertEqual(rows[0]["throughput"], 1920)
        self.assertEqual(rows[0]["actual"], 1920)
        self.assertEqual(rows[0]["target_s"] - rows[0]["issue_s"], 172800)

    def test_future_profile_cannot_change_issued_forecast(self):
        checkpoints = [checkpoint(i, 2000 - 20 * i) for i in range(8)]
        first = examples(1, checkpoints)[0]
        checkpoints[4]["discharge_ah"] *= 3
        checkpoints[4]["capacity_mah"] -= 100
        changed = examples(1, checkpoints)[0]
        self.assertEqual(first["features"], changed["features"])
        self.assertEqual(first["throughput"], changed["throughput"])
        self.assertNotEqual(first["actual"], changed["actual"])

    def test_zero_throughput_falls_back_to_latest_capacity(self):
        prior = checkpoint(0, 2000)
        current = {**prior, "capacity_mah": 1990}
        result = forecast_inputs(prior, prior, current)
        self.assertEqual(result["throughput"], 1990)
        self.assertTrue(np.isfinite(result["features"]).all())

    def test_ridge_recovers_a_constant_throughput_residual(self):
        rows = examples(1, [checkpoint(i, 2000 - 20 * i) for i in range(8)])
        rows = [{**row, "actual": row["throughput"] - 10} for row in rows]
        self.assertAlmostEqual(mae(rows, "ridge", fit(rows, 1)), 0.0)

    def test_holdout_cannot_affect_validation(self):
        training = {cell: examples(cell, [checkpoint(i, 1900 - 10 * i) for i in range(9)])
                    for cell in DEVELOPMENT}
        contaminated = {**training, 7: examples(7, [checkpoint(i, 1900 - 90 * i) for i in range(9)])}
        self.assertEqual(validate(training), validate(contaminated))


def step(kind, comment, start, amps=2):
    return {
        "type": kind, "comment": comment,
        "relativeTime": [0, 1800, 3600],
        "time": [start, start + 1800, start + 3600],
        "current": [amps, amps, amps],
        "temperature": [25, 25, 25],
    }


class ExtractionTest(unittest.TestCase):
    def test_integration_uses_irregular_sample_intervals(self):
        event = step("D", "reference discharge", 10)
        event["relativeTime"] = [0, 300, 3600]
        event["time"] = [10, 310, 3610]
        event["current"] = [1, 1, 3]
        end, charge, duration, high, temp, valid = integrate(event)
        self.assertEqual(end, 3610)
        self.assertAlmostEqual(charge, 6900 / 3600)
        self.assertEqual(duration, 3600)
        self.assertEqual(high, 3300)
        self.assertEqual(temp, 90000)
        self.assertEqual(valid, 3600)

    def test_impossible_temperature_does_not_discard_current(self):
        event = step("D", "discharge (random walk)", 0)
        event["temperature"][0] = -4094
        _, ah, duration, _, temp, valid = integrate(event)
        self.assertEqual((ah, duration, temp, valid), (2, 3600, 45000, 1800))
        now = {**checkpoint(1, 1990), "discharge_temp_valid_s": 0}
        result = forecast_inputs(checkpoint(0, 2000), checkpoint(0, 2000), now)
        self.assertEqual(result["features"][-2], 25.0)

    def test_only_the_first_reference_in_each_cluster_is_used(self):
        steps = []
        for block in range(6):
            start = block * 16000
            steps += [step("D", "reference discharge", start),
                      step("D", "reference discharge", start + 4000, 1.9),
                      step("D", "discharge (random walk)", start + 8000),
                      step("C", "charge (after random walk discharge)", start + 12000)]
        rows = extract_checkpoints(1, steps)
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[2]["discharge_ah"], 4)
        self.assertEqual(rows[2]["charge_ah"], 4)
        self.assertEqual(rows[2]["capacity_mah"], 2000)


if __name__ == "__main__":
    unittest.main()
