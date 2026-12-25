"""Bundle scores and one replay week per airport (the test week with the most events, not a hand-picked one)."""
import json
import numpy as np
from build import LIMIT
from download import DATA, NEAR, UNSEEN
from evaluate import ROOT

d = dict(np.load(DATA / "test_predictions.npz")); week = (d["t"].astype("datetime64[D]").astype(int) + 3) // 7; replay = {}
for a in NEAR:
    m = d["a"] == a; w = np.unique(week[m]); best = w[np.argmax([d["y"][m & (week == k)].sum() for k in w])]; k = m & (week == best); r = np.load(DATA / f"rows/{a}.npz")
    out = dict(runway=str(r["runway"]), unseen=a in UNSEEN, leads={})
    for lead in (1, 2, 3):
        q = k & (d["lead"] == lead); o = np.argsort(d["t"][q]); g = lambda n, p: np.round(d[n][q][o], p).tolist()
        now = m & (d["lead"] == lead); wind = dict(zip(d["t"][now].tolist(), d["xw"][now].tolist())); t = d["t"][q][o]
        out["leads"][lead] = dict(t=[str(v)[:16] for v in t + np.timedelta64(lead, "h")], full=g("full", 3), blend=g("blend", 3), taf=g("taf", 1), lamp=g("lamp", 1), hit=d["y"][q][o].astype(int).tolist(),
                                  seen=[None if (v := wind.get(x)) is None else round(v, 1) for x in (t + np.timedelta64(lead, "h")).tolist()])
    replay[a] = out
load = lambda n: json.loads((ROOT / "web" / n).read_text())
(ROOT / "web/data.js").write_text("window.DATA=" + json.dumps(dict(results=load("results.json"), checks=load("checks.json"), replay=replay, limit=LIMIT)) + ";\n"); print((ROOT / "web/data.js").stat().st_size // 1024, "KB")
