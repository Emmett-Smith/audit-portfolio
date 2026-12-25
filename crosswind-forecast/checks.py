"""After the result: try to break it. Writes web/checks.json. None of this chose the model."""
import json
import numpy as np
import evaluate as V
from download import NEAR, UNSEEN


def main():
    X, y, t, a, _ = V.load(); g = json.loads((V.ROOT / "web/results.json").read_text())["chosen"]; yr = t.astype("datetime64[Y]").astype(int) + 1970
    pick = np.random.default_rng(0).random(len(y)) < 1 / 3; refit = ~np.isin(a, UNSEEN) & (yr <= 2024) & pick; test = np.flatnonzero(yr >= 2025)
    d = np.load(V.DATA / "test_predictions.npz"); assert (d["y"] == y[test]).all() and (d["a"] == a[test]).all()
    U = np.isin(a[test], UNSEEN); W = (t[test].astype("datetime64[D]").astype(int) + 3) // 7; Y = y[test]; out = {}
    def run(cols, label=y):
        c = [V.I[k] for k in cols]; return V.trees(X[refit], label[refit], cols, g["lr"], g["leaves"], g["n"]).predict_proba(X[np.ix_(test, c)])[:, 1]
    same = run(["lead"] + V.BASES["blend"])
    out["trees_on_blend_inputs"] = {n: dict(logloss=float(V.ll(Y[m], same[m]).mean()), full_minus_this=V.week_ci(V.ll(Y[m], d["full"][m]) - V.ll(Y[m], same[m]), W[m])) for n, m in (("seen", ~U), ("unseen", U))}
    fake = y.copy(); r = np.random.default_rng(1)                       # labels moved to random other weeks: skill must vanish
    for k in set(NEAR) - set(UNSEEN):
        i = np.flatnonzero((a == k) & refit); fake[i] = np.roll(y[i], r.integers(len(i) // 4, len(i) // 2))
    p = run(V.COLS, fake); out["shifted_labels_ap"] = dict(ap=V.ap(Y[~U], p[~U]), base_rate=float(Y[~U].mean()))
    # hard case: calm now, windy later. Ranking alone cannot come from persistence here
    for n, m in (("seen", ~U), ("unseen", U)):
        q = m & (d["xw"] < 10); out[f"onset_{n}"] = dict(rows=int(q.sum()), events=int(Y[q].sum()), full_ap=V.ap(Y[q], d["full"][q]), blend_ap=V.ap(Y[q], d["blend"][q]), logloss_diff_ci=V.week_ci(V.ll(Y[q], d["full"][q]) - V.ll(Y[q], d["blend"][q]), W[q]))
        w = {}
        for k in ("blend", "full"):                                        # alarms at the same false-alarm budget
            s = d[k][m]; thr = np.quantile(s[~Y[m]], 0.98); w[k] = float((s[Y[m]] > thr).mean())
        out[f"caught_at_2pct_false_{n}"] = w
    out["airport_logloss_diff"] = {k: dict(diff=float((V.ll(Y[m], d["full"][m]) - V.ll(Y[m], d["blend"][m])).mean() / V.ll(Y[m], d["blend"][m]).mean()), ci=V.week_ci(V.ll(Y[m], d["full"][m]) - V.ll(Y[m], d["blend"][m]), W[m])) for k in NEAR for m in [a[test] == k]}
    out["year_logloss_diff"] = {str(v): float((V.ll(Y[m], d["full"][m]) - V.ll(Y[m], d["blend"][m])).mean()) for v in (2025, 2026) for m in [yr[test] == v]}
    (V.ROOT / "web/checks.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))


main()
