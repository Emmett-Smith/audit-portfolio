"""One row per airport, issue hour and lead. Writes data/rows/<airport>.npz."""
import csv, gzip, math, pathlib, sys
import numpy as np
from download import DATA, NEAR, YEARS
from winds import H, M, Taf, cross, latest, nearest, signed, take

LEADS = (1, 2, 3); LIMIT = 15.0
STATION = ["lead", "xw", "side", "head", "speed", "gusting", "xw_1h", "xw_2h", "xw_3h", "xw_max6", "alti_3h", "temp", "dewgap", "sun_sin", "sun_cos", "year_sin", "year_cos"]
TAF = ["taf_xw", "taf_tempo_xw", "taf_speed", "taf_age", "taf_miss_now"]
LAMP = ["lamp_xw", "lamp_speed", "lamp_miss_now"]
NEIGH = ["near_xw_mean", "near_xw_max", "near_speed", "near_xw_change", "near_count"]
COLS = STATION + TAF + LAMP + NEIGH


def rows(path):
    with gzip.open(path, "rt") as f:
        yield from csv.DictReader(f)


num = lambda v: float(v) if v not in ("", "M", None, "None") else math.nan


def asos(s):
    R = list(rows(DATA / f"asos/{s}.csv.gz")); t = np.array([r["valid"].replace(" ", "T") for r in R], "datetime64[m]")
    d = {k: np.array([num(r[k]) for r in R]) for k in ("drct", "sknt", "gust", "tmpf", "dwpf", "alti")}
    bad = ~((d["sknt"] >= 0) & (d["sknt"] < 100)); d["gust"][~(d["gust"] < 130)] = np.nan
    d["drct"][(d["sknt"] == 0)] = 0
    keep = ~bad; o = np.argsort(t[keep], kind="stable")
    return t[keep][o], {k: v[keep][o] for k, v in d.items()}


def runway(a):
    best = max((r for r in rows(DATA / "runways.csv.gz") if r["airport_ident"] == "K" + a and r["closed"] == "0" and r["le_heading_degT"]), key=lambda r: float(r["length_ft"] or 0))
    return float(best["le_heading_degT"]), f'{best["le_ident"]}/{best["he_ident"]}', float(best["le_longitude_deg"])


def build(a):
    axis, name, lon = runway(a); t, d = asos(a); xw = cross(d["sknt"], d["gust"], d["drct"], axis)
    T0 = np.arange(np.datetime64("2021-01-02T00:00", "m"), np.datetime64("2026-11-30T20:00", "m"), H)
    now = latest(t, T0, 75 * M); T0, now = T0[now >= 0], now[now >= 0]
    side, head = signed(d["sknt"], d["drct"], axis); past = [take(xw, latest(t, T0 - k * H, 75 * M)) for k in range(1, 7)]
    sun = 2 * np.pi * (((T0 - T0.astype("datetime64[D]")) / H) + lon / 15) / 24; yr = 2 * np.pi * ((T0 - T0.astype("datetime64[Y]")) / H) / 8766
    base = [xw[now], np.abs(side[now]), head[now] * 0 + np.abs(head[now]), d["sknt"][now], ~np.isnan(d["gust"][now]), past[0], past[1], past[2],
            np.fmax.reduce([xw[now], *past]), d["alti"][now] - take(d["alti"], latest(t, T0 - 3 * H, 75 * M)), d["tmpf"][now], d["tmpf"][now] - d["dwpf"][now],
            np.sin(sun), np.cos(sun), np.sin(yr), np.cos(yr)]
    R = [r for y in YEARS for r in rows(DATA / f"taf/{a}-{y}.csv.gz")]; stamp = lambda k: np.array([(r[k] or "NaT").replace(" ", "T")[:16] for r in R], "datetime64[m]")
    s, g, w = (np.array([num(r[k]) for r in R]) for k in ("sknt", "gust", "drct")); ok = np.ones(len(R), bool)
    s = np.where(np.isnan(s) & np.isnan(w) & np.array([r["is_tempo"] != "True" for r in R]), 4.0, s)   # VRB groups arrive blank: light and variable
    g = np.where(g == 0, np.nan, g); taf = Taf(stamp("valid")[ok], stamp("fx_valid")[ok], stamp("fx_valid_end")[ok], np.array([r["is_tempo"] == "True" for r in R])[ok], cross(s, g, w, axis)[ok], s[ok])
    lamp = {}
    for y in YEARS:
        for r in rows(DATA / f"lamp/{a}-{y}.csv.gz"):
            v, u = num(r["wsp"]), num(r["wdr"]); gu = num(r.get("wgs") or "")
            if v < 99:
                lamp[np.datetime64(r["runtime"].replace(" ", "T")[:16], "m").astype(int), np.datetime64(r["ftime"].replace(" ", "T")[:16], "m").astype(int)] = (float(cross(np.float64(v), np.float64(gu if gu < 99 else math.nan), np.float64(u), axis)), v)
    def guide(target):
        out = np.full((len(T0), 2), np.nan)
        for i, (c, q) in enumerate(zip(T0.astype(int), target.astype(int))):
            for back in range(60, 361, 60):                   # newest run at least an hour old; archive has 00, 06, 12, 18Z
                if (c - back, q) in lamp:
                    out[i] = lamp[c - back, q]; break
        return out
    N = []
    for s_ in NEAR[a].split():
        tn, dn = asos(s_)
        if len(tn) > 1000:
            x = cross(dn["sknt"], dn["gust"], dn["drct"], axis); i = latest(tn, T0, 75 * M); N.append((take(x, i), take(dn["sknt"], i), take(x, latest(tn, T0 - H, 75 * M))))
    import warnings; warnings.simplefilter("ignore")
    nx, nv, n1 = (np.stack([n[k] for n in N]) for k in range(3)); near = [np.nanmean(nx, 0), np.nanmax(nx, 0), np.nanmean(nv, 0), np.nanmean(nx - n1, 0), (~np.isnan(nx)).sum(0)]
    tn_ = taf.at(T0 - 5 * M, T0); ln = guide(T0); X, y, when, L = [], [], [], []
    for lead in LEADS:
        q = T0 + lead * H; j = nearest(t, q, 15 * M); keep = (j >= 0) & (t[np.maximum(j, 0)] > T0)
        tf = taf.at(T0 - 5 * M, q); lm = guide(q)
        F = np.column_stack([np.full(len(T0), lead), *base, tf, tn_[:, 0] - xw[now], lm, ln[:, 0] - xw[now], *near]).astype(np.float32)
        X.append(F[keep]); y.append(xw[j][keep]); when.append(T0[keep]); L.append(np.full(keep.sum(), lead))
    (DATA / "rows").mkdir(exist_ok=True)
    np.savez_compressed(DATA / f"rows/{a}.npz", X=np.concatenate(X), xw=np.concatenate(y), t=np.concatenate(when), axis=axis, runway=name)
    X = np.concatenate(X); y = np.concatenate(y)
    print(a, name, axis, X.shape, "rate %.3f" % (y >= LIMIT).mean(), "taf %.2f lamp %.2f near %.2f" % tuple(1 - np.isnan(X[:, [COLS.index(c) for c in ("taf_xw", "lamp_xw", "near_xw_mean")]]).mean(0)), flush=True)


if __name__ == "__main__":
    for a in sys.argv[1:] or NEAR:
        build(a)
