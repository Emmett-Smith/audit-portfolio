import pathlib, sys, unittest
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
import evaluate as E
days = np.arange("2022-01-01", "2025-07-01", dtype="datetime64[D]"); n = len(days); r = np.random.default_rng(0)
W = np.stack([np.log1p(r.exponential(2, n)), np.zeros(n), 15 + 10 * np.sin(np.arange(n) / 58)], 1); c = np.exp(9 + .1 * np.sin(np.arange(n) / 90) + r.normal(0, .02, n)); y = 5 * c * np.exp(.1 * np.eye(7)[(days.astype(int) + 3) % 7][:, 5] - .05 * W[:, 0] + r.normal(0, .02, n))


class T(unittest.TestCase):
    def test_holidays(self):
        H = E.holidays(np.array(["2024-11-28", "2024-11-29", "2025-01-20", "2024-05-27", "2024-07-04", "2024-03-06"], "datetime64[D]")); self.assertEqual(H.argmax(1)[:5].tolist(), [3, 4, 1, 1, 2]); self.assertEqual(H[5].sum(), 0)
    def test_planted_drop_is_recovered_and_no_drop_is_zero(self):
        i = int((E.FEE - days[0]).astype(int))
        for size in (0, -.1):
            z = y.copy(); z[i:] *= 1 + size; self.assertAlmostEqual(E.study(days, z, c, W)["effect"]["model"], size, delta=.02)
    def test_taxi_counts_after_the_start_date_are_not_used(self):
        i = 900; X = E.design(days, W, c); z = y.copy(); z[i:] = 1; np.testing.assert_array_equal(E.model(y, X, i, 1.), E.model(z, X, i, 1.)); np.testing.assert_array_equal(E.last_year(y, i), E.last_year(z, i))


if __name__ == "__main__":
    unittest.main()
