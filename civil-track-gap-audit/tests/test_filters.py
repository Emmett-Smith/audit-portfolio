import math
import unittest

import numpy as np

from filters import Belief, adjust, imm_step, mixture, motion, predict, rolling_velocity


class MotionTests(unittest.TestCase):
    def test_linear_prediction_is_constant_velocity(self):
        start = np.array([1.0, 2.0, 3.0, 4.0, 0.5])
        predicted, _ = motion(start, 5, False)
        np.testing.assert_allclose(predicted, [16, 22, 3, 4, 0])

    def test_quarter_turn_and_jacobian(self):
        start = np.array([1.0, 2.0, 3.0, 0.0, math.pi / 10])
        predicted, jacobian = motion(start, 5, True)
        np.testing.assert_allclose(predicted[:4], [1 + 30 / math.pi, 2 + 30 / math.pi, 0, 3], atol=1e-10)
        delta = np.zeros(5)
        delta[-1] = 1e-6
        derivative = (motion(start + delta, 5, True)[0] - motion(start - delta, 5, True)[0]) / 2e-6
        np.testing.assert_allclose(jacobian[:, -1], derivative, rtol=1e-8, atol=1e-8)

    def test_zero_turn_derivative_matches_small_turn(self):
        start = np.array([1.0, 2.0, 3.0, 4.0, 0.0])
        _, jacobian = motion(start, 5, True)
        delta = np.array([0, 0, 0, 0, 1e-6])
        derivative = (motion(start + delta, 5, True)[0] - motion(start - delta, 5, True)[0]) / 2e-6
        np.testing.assert_allclose(jacobian[:, -1], derivative, atol=1e-7)

    def test_rolling_velocity_recovers_a_line(self):
        points = np.array([[2 * i, 3 * i] for i in range(7)])
        np.testing.assert_allclose(rolling_velocity(points, 15), [18, 27])


class FilterTests(unittest.TestCase):
    def test_predict_only_increases_position_uncertainty(self):
        start = Belief(np.zeros(5), np.eye(5))
        predicted = predict(start, 0.4)
        self.assertGreater(predicted.covariance[0, 0], 1)

    def test_measurement_moves_belief_and_keeps_covariance_psd(self):
        start = Belief(np.zeros(5), np.eye(5))
        updated, likelihood = adjust(start, np.array([3.0, -2.0]), 1)
        np.testing.assert_allclose(updated.mean[:2], [1.5, -1.0])
        self.assertTrue(np.all(np.linalg.eigvalsh(updated.covariance) >= 0))
        self.assertTrue(math.isfinite(likelihood))

    def test_mixture_accounts_for_disagreement(self):
        states = [Belief(np.zeros(5), np.eye(5)), Belief(np.ones(5) * 2, np.eye(5))]
        mixed = mixture(states, np.array([0.5, 0.5]))
        np.testing.assert_allclose(mixed.mean, np.ones(5))
        np.testing.assert_allclose(np.diag(mixed.covariance), np.ones(5) * 2)

    def test_imm_probabilities_sum_to_one_after_gap_and_observation(self):
        start = Belief(np.array([0., 0., 10., 0., 0.]), np.eye(5))
        state, weights = imm_step([start, start], np.array([0.8, 0.2]), 0.4, 10)
        self.assertAlmostEqual(weights.sum(), 1)
        state, weights = imm_step(state, weights, 0.4, 10, np.array([100., 0.]))
        self.assertAlmostEqual(weights.sum(), 1)
        self.assertTrue(np.all(weights > 0))


if __name__ == "__main__":
    unittest.main()
