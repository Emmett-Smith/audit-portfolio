"""Follow PROTOCOL.md. Writes web/results.json."""
import json, pathlib, sys
import numpy as np
import warnings; warnings.filterwarnings("ignore", category=FutureWarning)
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from build import COLS, LAMP, LEADS, LIMIT, NEIGH, STATION, TAF
from download import DATA, NEAR, UNSEEN

ROOT = pathlib.Path(__file__).parent; I = {c: i for i, c in enumerate(COLS)}
STEPS = {"station": STATION, "+ TAF": STATION + TAF, "+ LAMP": STATION + TAF + LAMP, "+ neighbours": COLS}
BASES = {"persistence": ["xw"], "TAF": ["taf_xw", "taf_tempo_xw"], "LAMP": ["lamp_xw"], "blend": ["xw", "taf_xw", "taf_tempo_xw", "lamp_xw"]}


def load():
    X, y, t, a = [], [], [], []
    for k in NEAR:
        d = np.load(DATA / f"rows/{k}.npz"); X.append(d["X"]); y.append(d["xw"] >= LIMIT); t.append(d["t"]); a.append(np.full(len(d["t"]), k))
    X, y, t, a = map(np.concatenate, (X, y, t, a))
    ok = ~np.isnan(X[:, [I["taf_xw"], I["taf_tempo_xw"], I["lamp_xw"]]]).any(1)      # every method scores the same rows
    print("rows", len(y), "with all sources %.3f" % ok.mean())
    return X[ok], y[ok], t[ok], a[ok], float(ok.mean())


class Base:
    """Per-lead logistic on kinked inputs, so a baseline can bend around the 15 kt line."""
    def __init__(self, cols): self.c = [I[k] for k in cols]
    def z(self, X): v = X[:, self.c]; return np.c_[v, np.maximum(v - 10, 0), np.maximum(v - 15, 0)]
    def fit(self, X, y): self.m = {l: LogisticRegression(C=10, max_iter=500).fit(self.z(X[X[:, 0] == l]), y[X[:, 0] == l]) for l in LEADS}; return self
    def predict(self, X):
        p = np.zeros(len(X))
        for l, m in self.m.items(): k = X[:, 0] == l; p[k] = m.predict_proba(self.z(X[k]))[:, 1]
        return p


def trees(X, y, cols, lr, leaves, n):
    return HistGradientBoostingClassifier(learning_rate=lr, max_leaf_nodes=leaves, max_iter=n, min_samples_leaf=200, l2_regularization=1.0, early_stopping=False, random_state=0).fit(X[:, [I[c] for c in cols]], y)


ll = lambda y, p: -np.log(np.clip(np.where(y, p, 1 - p), 1e-6, 1))
br = lambda y, p: (p - y) ** 2


def week_ci(diff, week, n=2000):
    u, inv = np.unique(week, return_inverse=True); s = np.bincount(inv, diff); c = np.bincount(inv)
    k = np.random.default_rng(0).integers(0, len(u), (n, len(u)))
    return np.percentile(s[k].sum(1) / c[k].sum(1), [2.5, 97.5]).tolist()


def ap(y, p):
    o = np.argsort(-p); h = y[o]; return float((np.cumsum(h) / np.arange(1, len(h) + 1))[h].mean())


def main():
    X, y, t, a, cover = load(); seen = ~np.isin(a, UNSEEN); yr = t.astype("datetime64[Y]").astype(int) + 1970; rng = np.random.default_rng(0)
    third = np.zeros(len(y), bool); third[rng.random(len(y)) < 1 / 3] = True          # neighbouring hours are near copies: fit on a third
    fit, val, refit, test = seen & (yr <= 2023) & third, seen & (yr == 2024), seen & (yr <= 2024) & third, yr >= 2025
    grid = []
    for lr, n in ((0.05, 300), (0.1, 150)):
        for leaves in (15, 31):
            p = trees(X[fit], y[fit], COLS, lr, leaves, n).predict_proba(X[val])[:, 1]; grid.append(dict(lr=lr, n=n, leaves=leaves, val_logloss=float(ll(y[val], p).mean()))); print(grid[-1], flush=True)
    g = min(grid, key=lambda r: r["val_logloss"]); P = {}
    for k, c in BASES.items(): P[k] = Base(c).fit(X[refit], y[refit]).predict(X[test])
    pick = lambda c: X[np.ix_(np.flatnonzero(test), [I[q] for q in c])]
    for k, c in STEPS.items(): P[k] = trees(X[refit], y[refit], c, g["lr"], g["leaves"], g["n"]).predict_proba(pick(c))[:, 1]
    Y, A, T, L = y[test], a[test], t[test], X[test, 0]; W = (T.astype("datetime64[D]").astype(int) + 3) // 7
    def score(m):
        o = dict(rows=int(m.sum()), events=float(Y[m].mean()), methods={k: dict(logloss=float(ll(Y[m], p[m]).mean()), brier=float(br(Y[m], p[m]).mean()), ap=ap(Y[m], p[m]), mean=float(p[m].mean())) for k, p in P.items()})
        o["vs_blend"] = {n: dict(diff=float((f(Y[m], P["+ neighbours"][m]) - f(Y[m], P["blend"][m])).mean()), ci=week_ci(f(Y[m], P["+ neighbours"][m]) - f(Y[m], P["blend"][m]), W[m])) for n, f in (("logloss", ll), ("brier", br))}
        return o
    U = np.isin(A, UNSEEN); out = dict(grid=grid, chosen=g, coverage=cover, fit_rows=int(refit.sum()), weeks=len(np.unique(W)), seen=score(~U), unseen=score(U), airport={k: score(A == k) for k in NEAR}, lead={l: score(L == l) for l in LEADS})
    out["win"] = all(out[s]["vs_blend"][m]["ci"][1] < 0 for s in ("seen", "unseen") for m in ("logloss", "brier"))
    full = P["+ neighbours"]; e = np.quantile(full, np.linspace(0, 1, 21)[1:-1]); b = np.digitize(full, e)
    out["reliability"] = [dict(p=float(full[b == i].mean()), seen=float(Y[b == i].mean()), n=int((b == i).sum())) for i in np.unique(b)]
    (ROOT / "web/results.json").write_text(json.dumps(out, indent=1)); np.savez_compressed(DATA / "test_predictions.npz", y=Y, a=A, t=T, lead=L, xw=X[test, I["xw"]], taf=X[test, I["taf_xw"]], lamp=X[test, I["lamp_xw"]], blend=P["blend"], full=full)
    for s in ("seen", "unseen"): print(s, json.dumps({k: {m: round(v, 5) for m, v in d.items()} for k, d in out[s]["methods"].items()}), out[s]["vs_blend"], out[s]["events"])
    print("WIN" if out["win"] else "NOT A WIN")


if __name__ == "__main__":
    main()
