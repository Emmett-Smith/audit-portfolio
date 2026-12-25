"""Follow PROTOCOL.md. Writes web/results.js."""
import csv, json, pathlib
from datetime import date, timedelta
import numpy as np

ROOT = pathlib.Path(__file__).parent; FEE = np.datetime64("2025-01-06"); H = 84; BACK = 364


def holidays(days):
    """Column per holiday type: fixed dates, floating Mondays, Thanksgiving pair, late December."""
    nth = lambda y, m, wd, n: (d := date(y, m, 1)) + timedelta((wd - d.weekday()) % 7 + 7 * (n - 1)); C = {k: set() for k in ("newyear", "monday", "summer", "thanks", "after", "xmas", "eve", "week")}
    for y in range(2021, 2027):
        C["newyear"].add(date(y, 1, 1)); C["monday"] |= {nth(y, 1, 0, 3), nth(y, 2, 0, 3), nth(y, 10, 0, 2), nth(y, 9, 0, 1), nth(y, 6, 0, 1) - timedelta(7)}; C["summer"] |= {date(y, 7, 4), date(y, 6, 19)}; t = nth(y, 11, 3, 4); C["thanks"].add(t); C["after"].add(t + timedelta(1)); C["xmas"].add(date(y, 12, 25)); C["eve"] |= {date(y, 12, 24), date(y, 12, 31)}; C["week"] |= {date(y, 12, k) for k in (23, 26, 27, 28, 29, 30)} | {date(y, 1, 2)}
    D = days.astype(object); return np.array([[d in C[k] for k in C] for d in D], float)


def load():
    days = np.arange("2022-01-01", "2025-07-01", dtype="datetime64[D]"); T = np.zeros((len(days), 2, 2))
    for f in sorted((ROOT / "data/m").glob("*.csv")):
        for r in csv.DictReader(open(f)): T[(np.datetime64(r["day"]) - days[0]).astype(int), int(r["in_zone"]), int(r["app_booked"])] = float(r["trips"])
    W = np.full((len(days), 3), np.nan)
    for r in csv.DictReader(open(ROOT / "data/weather.csv")): W[(np.datetime64(r["DATE"]) - days[0]).astype(int)] = [float(r[k] or "nan") for k in ("PRCP", "SNOW", "TMAX")]
    W[:, :2] = np.log1p(np.nan_to_num(W[:, :2])); m = np.isnan(W[:, 2]); W[m, 2] = np.interp(np.flatnonzero(m), np.flatnonzero(~m), W[~m, 2]); return days, T, W


def design(days, W, out):
    wd = (days.astype(int) + 3) % 7; t = 2 * np.pi * (days - days.astype("datetime64[Y]")).astype(int) / 365.25; X = [np.eye(7)[wd][:, 1:], holidays(days), W, (W[:, 2:] - 15) ** 2 / 100, np.stack([f(k * t) for k in (1, 2, 3) for f in (np.sin, np.cos)], 1), np.arange(len(days))[:, None] / 365.25]
    if out is not None: X.append(np.log(out)[:, None])
    return np.concatenate(X, 1)


def model(y, X, i, ridge):
    a = slice(max(0, i - 730), i); mu, sd = X[a].mean(0), X[a].std(0) + 1e-9; Z = (X - mu) / sd; L = np.log(y[a]); b = np.linalg.solve(Z[a].T @ Z[a] + ridge * np.eye(Z.shape[1]), Z[a].T @ (L - L.mean())); f = Z @ b + L.mean(); return np.exp(f[i:i + H] + np.median(np.log(y[i - 28:i]) - f[i - 28:i]))


def last_year(y, i, c=None):
    g = y[i - 56:i].sum() / y[i - 56 - BACK:i - BACK].sum(); p = y[i - BACK:i - BACK + H] * g
    return p if c is None else p * (c[i:i + H] / c[i - BACK:i - BACK + H]) / (c[i - 56:i].sum() / c[i - 56 - BACK:i - BACK].sum())


def study(days, y, c, W):
    X = {k: design(days, W, c if k else None) for k in (0, 1)}; at = lambda s: int((np.datetime64(s) - days[0]).astype(int)); mon = [i for i in range(at("2023-01-02"), at("2024-10-14"), 14)]; choose = [i for i in mon if i < at("2024-01-01") - 0]; test = [i for i in mon if i >= at("2024-01-01") and i + H <= at("2025-01-05")]
    day = lambda p, i: float(np.mean(np.abs(p - y[i:i + H]) / y[i:i + H])); tot = lambda p, i: float(y[i:i + H].sum() / p.sum() - 1); grid = [dict(ridge=r, outside=k, error=float(np.mean([day(model(y, X[k], i, r), i) for i in choose]))) for r in (.1, 1., 10.) for k in (0, 1)]; g = min(grid, key=lambda v: v["error"])
    F = {"last year": lambda i: last_year(y, i), "last year + outside": lambda i: last_year(y, i, c), "model": lambda i: model(y, X[g["outside"]], i, g["ridge"])}; E = {k: np.array([day(f(i), i) for i in test]) for k, f in F.items()}; ref = min(("last year", "last year + outside"), key=lambda k: E[k].mean()); d = E["model"] - E[ref]; r = np.random.default_rng(0); n = len(d); starts = r.integers(0, n - 5, (4000, -(-n // 6))); q = d[(starts[..., None] + np.arange(6)).reshape(4000, -1)[:, :n]].mean(1)
    i = at(FEE); fake = {k: [tot(f(j), j) for j in test] for k, f in F.items()}; real = {k: tot(f(i), i) for k, f in F.items()}; p = F["model"](i)
    return dict(grid=grid, chosen=g, tests=len(test), daily_error={k: float(v.mean()) for k, v in E.items()}, best_baseline=ref, ci=np.percentile(q, [2.5, 97.5]).tolist(), win=bool(np.percentile(q, 97.5) < 0), effect=real, fake=fake, fake_dates=[str(days[j]) for j in test], spread={k: [float(min(v)), float(max(v))] for k, v in fake.items()}, more_extreme={k: int(sum(abs(v) >= abs(real[k]) for v in fake[k])) for k in F}, after=dict(days=[str(v) for v in days[i:i + H]], real=y[i:i + H].tolist(), model=p.round().tolist()), trips=float(y[i:i + H].sum()))


def main():
    days, T, W = load(); assert (T.sum((1, 2)) > 0).all(), "a day has no trips"; S = {"metered": T[:, :, 0], "all": T.sum(2), "app": T[:, :, 1]}; out = {k: study(days, S[k][:, 1], S[k][:, 0], W) for k in ("metered", "all")}
    mo = days.astype("datetime64[M]"); out["monthly"] = [dict(month=str(m), metered_in=float(T[mo == m, 1, 0].sum()), app_in=float(T[mo == m, 1, 1].sum()), metered_out=float(T[mo == m, 0, 0].sum()), app_out=float(T[mo == m, 0, 1].sum())) for m in np.unique(mo)]
    (ROOT / "web/results.js").write_text("window.DATA=" + json.dumps(out) + ";\n")
    for k in ("metered", "all"): print(k, json.dumps({a: b for a, b in out[k].items() if a not in ("after", "fake", "fake_dates", "grid")}))
    print([(r["month"], round(r["metered_in"] / 1e6, 2), round(r["app_in"] / 1e6, 2), round(r["metered_out"] / 1e6, 2), round(r["app_out"] / 1e6, 2)) for r in out["monthly"][::3]])


if __name__ == "__main__":
    main()
