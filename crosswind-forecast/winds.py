"""Crosswind arithmetic and as-of joins. Everything here is time-safe: each lookup takes a cutoff."""
import numpy as np

H = np.timedelta64(1, "h"); M = np.timedelta64(1, "m")


def cross(speed, gust, direction, axis):
    """Unsigned crosswind in knots, gust first. Variable or missing direction counts in full."""
    v = np.fmax(speed, gust)
    s = np.abs(np.sin(np.radians(direction - axis)))
    return np.where(np.isnan(direction), v, v * s)


def signed(speed, direction, axis):
    r = np.radians(np.where(np.isnan(direction), axis, direction) - axis)
    return speed * np.sin(r), speed * np.cos(r)


def latest(times, cutoff, max_age):
    """Row of the last report at or before each cutoff, -1 where it is too old. `times` sorted."""
    i = np.searchsorted(times, cutoff, "right") - 1
    ok = i >= 0
    ok[ok] &= (cutoff[ok] - times[i[ok]]) <= max_age
    return np.where(ok, i, -1)


def nearest(times, target, tol):
    j = np.clip(np.searchsorted(times, target), 1, len(times) - 1)
    j = np.where(target - times[j - 1] <= times[j] - target, j - 1, j)
    return np.where(np.abs(times[j] - target) <= tol, j, -1)


def take(a, i):
    return np.where(i >= 0, a[np.maximum(i, 0)], np.nan)


class Taf:
    """Forecast groups sorted by (issued, start). Looks up what the newest eligible TAF says about a time."""

    def __init__(self, issued, start, end, tempo, xw, speed):
        o = np.lexsort((start, issued)); self.start, self.end, self.tempo = start[o], end[o], tempo[o]
        self.xw, self.speed = xw[o], speed[o]
        self.when, self.first = np.unique(issued[o], return_index=True); self.stop = np.r_[self.first[1:], len(o)]

    def at(self, cutoff, target, max_age=8 * H):
        """Columns: main crosswind, temporary crosswind (or main), main speed, age in hours."""
        out = np.full((len(cutoff), 4), np.nan); k = latest(self.when, cutoff, max_age)
        for r in np.flatnonzero(k >= 0):
            a, b = self.first[k[r]], self.stop[k[r]]; s, t = self.start[a:b], self.tempo[a:b]
            main = np.flatnonzero(~t & (s <= target[r]))
            if not len(main):
                continue
            m = a + main[-1]; x = self.xw[m]
            tmp = t & (s <= target[r]) & (self.end[a:b] > target[r])
            hi = np.nanmax(np.r_[x, self.xw[a:b][tmp]]) if tmp.any() else x
            out[r] = x, hi, self.speed[m], (cutoff[r] - self.when[k[r]]) / H
        return out
