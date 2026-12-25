import unittest

import numpy as np

from physics import NOMINAL, advance, cohort, derivatives, lqr, wrap


class DynamicsTests(unittest.TestCase):
    def test_upright_and_hanging_are_equilibria_without_force(self):
        state = np.array([[0, 0, 0, 0], [0, 0, np.pi, 0]])
        plant = np.repeat(NOMINAL[None, :], 2, axis=0)
        np.testing.assert_allclose(derivatives(state, [0, 0], plant), 0, atol=1e-12)

    def test_rightward_force_accelerates_cart_and_tips_pole_left(self):
        value = derivatives(np.zeros((1, 4)), [1], NOMINAL[None, :])[0]
        self.assertGreater(value[1], 0)
        self.assertLess(value[3], 0)

    def test_small_displacement_lqr_moves_toward_its_linear_equilibrium(self):
        gain = lqr([10, 3, 90, 4], 0.5)
        state = np.array([[0., 0., 0.05, 0.]])
        for _ in range(400):
            state = advance(state, -(state @ gain), NOMINAL[None, :])
        self.assertLess(np.linalg.norm(state), 0.015)

    def test_noise_and_delay_are_repeatable(self):
        first, second = (cohort(range(3), "latency") for _ in range(2))
        np.testing.assert_array_equal(first.noise, second.noise)
        np.testing.assert_array_equal(first.delay, second.delay)

    def test_wrapping_preserves_angle_across_equal_revolutions(self):
        np.testing.assert_allclose(wrap(np.array([0.2, 0.2 - 4 * np.pi, 0.2 + 2 * np.pi])), 0.2)


if __name__ == "__main__":
    unittest.main()
