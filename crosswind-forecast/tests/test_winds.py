import pathlib, sys, unittest
import numpy as np
sys.path.insert(0, str(pathlib.Path(__file__).parents[1]))
from winds import H, M, Taf, cross, latest, nearest, signed
t = lambda *s: np.array([f"2025-01-01T{x}" for x in s], "datetime64[m]"); nan = np.nan


class Winds(unittest.TestCase):
    def test_crosswind_geometry(self):
        a = np.array
        np.testing.assert_allclose(cross(a([20., 20, 20, 20, 5]), a([nan, nan, nan, 30, nan]), a([90., 0, 30, 270, nan]), 0), [20, 0, 10, 30, 5], atol=1e-9)
        np.testing.assert_allclose(cross(a([20.]), a([nan]), a([200.]), 10), cross(a([20.]), a([nan]), a([200.]), 190))   # either runway end
        np.testing.assert_allclose(np.hypot(*signed(a([17.]), a([233.]), 10)), 17)

    def test_latest_never_looks_ahead_and_drops_stale(self):
        r = t("00:53", "01:53", "04:53")
        self.assertEqual(latest(r, t("00:52", "01:00", "02:00", "04:30", "04:53"), 75 * M).tolist(), [-1, 0, 1, -1, 2])

    def test_nearest_tolerance(self):
        self.assertEqual(nearest(t("00:53", "01:53", "02:05"), t("01:00", "02:00", "03:00"), 15 * M).tolist(), [0, 2, -1])

    def test_taf_uses_newest_issued_group_and_tempo(self):
        b = lambda *x: np.array(x)
        f = Taf(t("00:00", "00:00", "00:00", "06:00"), t("00:00", "03:00", "02:00", "06:00"), np.array(["NaT", "NaT", "2025-01-01T04:00", "NaT"], "datetime64[m]"),
                b(False, False, True, False), b(5., 12, 25, 1), b(6., 13, 26, 2))
        o = f.at(t("01:00", "01:00", "01:00", "05:59", "06:00"), t("01:00", "03:30", "05:00", "07:00", "07:00"))
        self.assertEqual(o[:, 0].tolist(), [5, 12, 12, 12, 1]); self.assertEqual(o[:, 1].tolist(), [5, 25, 12, 12, 1])
        self.assertTrue(np.isnan(f.at(t("20:00"), t("21:00"))).all())                    # too old


if __name__ == "__main__":
    unittest.main()
