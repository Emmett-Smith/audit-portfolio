"""Time-ordered research cohorts, market baselines, and event-clustered uncertainty."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
import itertools
import os
from pathlib import Path
from statistics import fmean

import numpy as np

from .imports import features_asof
from .replay import replay
from .store import iso, now, pack, unpack


DAY = 86400
HORIZONS = ((6, "Under 6h"), (24, "6–24h"), (72, "1–3d"), (168, "3–7d"), (float("inf"), "7d+"))


@dataclass(frozen=True)
class Sample:
    venue: str
    key: str
    event: str
    category: str
    ts: int
    close_ts: int | None
    bid: float
    ask: float
    change: float

    @property
    def mid(self):
        return (self.bid + self.ask) / 2

    @property
    def market(self):
        return self.venue, self.key

    @property
    def cluster(self):
        return self.venue, self.event


def known_outcomes(db, asof):
    by_market = defaultdict(list)
    for r in db.execute("""
        SELECT * FROM settlement WHERE available_ts<=?
        ORDER BY venue, market_id, observed_ts, available_ts
    """, (asof,)):
        by_market[r["venue"], r["market_id"]].append(r)
    outcomes = {}
    for key, rows in by_market.items():
        latest = rows[-1]["payout"]
        # Keep only the contiguous run of confirmations after the most recent different result.
        agreed = itertools.takewhile(lambda row: row["payout"] == latest, reversed(rows))
        outcomes[key] = (latest, min(r["available_ts"] for r in agreed))
    return outcomes


def market_quotes(db, end):
    query = """
        SELECT q.venue,q.market_id,q.available_ts,q.source,q.bid,q.ask,m.event_id,m.category,m.close_ts
        FROM quote q JOIN market m USING (venue,market_id)
        WHERE q.source NOT LIKE 'candle-%' AND q.available_ts<=?
          AND coalesce(json_extract(m.raw,'$._pm_wallet_named'),0)=0
          AND q.bid>0 AND q.ask<1 AND q.bid<q.ask
        ORDER BY q.venue,q.market_id,q.available_ts,q.source
    """
    rows = db.execute(query, (end,))
    for key, group in itertools.groupby(rows, key=lambda row: (row["venue"], row["market_id"])):
        yield key, group


def quantile(values, p):
    return float(np.quantile(values, p)) if len(values) else None


def horizon(close, stamp):
    if close is None or close <= stamp:
        return None
    hours = (close - stamp) / 3600
    return next(label for upper, label in HORIZONS if hours < upper)


def cohort(db, split, test_start, end, training_outcomes, outcomes):
    training, testing, diagnostic = [], [], []
    heldout_events = set()
    micro = defaultdict(lambda: {"spread": [], "gap": [], "markets": set()})
    for key, quotes in market_quotes(db, end):
        pre, post, previous = None, None, None
        buckets = set()
        outcome = outcomes.get(key)
        training_outcome = training_outcomes.get(key)
        for _, same_time in itertools.groupby(quotes, key=lambda r: r["available_ts"]):
            # Prefer direct depth over a legacy quote. Stable fallback is the smallest sampling interval.
            r = min(same_time, key=lambda row: (row["source"] != "book",
                                              int(row["source"].rsplit("-", 1)[-1][:-1])
                                              if row["source"].startswith("kpm-snapshot-") else 0))
            stamp = r["available_ts"]
            close = r["close_ts"]
            if (close is not None and stamp >= close) or (outcome and stamp >= outcome[1]):
                continue
            group = micro[r["venue"], r["category"] or "Unclassified"]
            group["spread"].append(r["ask"] - r["bid"])
            group["markets"].add(key)
            change = 0.
            if previous is not None:
                gap = stamp - previous.ts
                group["gap"].append(gap)
                if gap <= DAY:
                    change = (r["ask"] + r["bid"]) / 2 - previous.mid
            sample = Sample(*key, r["event_id"], r["category"] or "Unclassified", stamp, close,
                            r["bid"], r["ask"], change)
            previous = sample
            if stamp < split and pre is None and training_outcome and training_outcome[0] in (0., 1.):
                if stamp < training_outcome[1]:
                    pre = sample
            if stamp >= split:
                heldout_events.add(sample.cluster)
            if stamp >= test_start and post is None:
                post = sample
            bucket = horizon(close, stamp)
            # These retrospective strata use amended/actual close and are never model inputs.
            if stamp >= test_start and outcome and outcome[0] in (0., 1.) and bucket and bucket not in buckets:
                diagnostic.append((sample, outcome[0], bucket))
                buckets.add(bucket)
        if pre:
            training.append((pre, training_outcome[0]))
        if post:
            testing.append(post)
    # A later decision window can change evaluation rows, but cannot add training events.
    before = len(training)
    training = [(s, y) for s, y in training if s.cluster not in heldout_events]
    return training, testing, diagnostic, micro, before - len(training)


def cluster_ci(samples, values, *, seed=20261224):
    grouped = defaultdict(list)
    for sample, val in zip(samples, values):
        grouped[sample.cluster].append(float(val))
    if len(grouped) < 8:
        return None
    totals = np.array([sum(xs) for xs in grouped.values()])
    counts = np.array([len(xs) for xs in grouped.values()])
    rng = np.random.default_rng(seed)
    diffs = []
    for _ in range(8):
        idx = rng.integers(0, len(totals), size=(100, len(totals)))
        diffs.extend(totals[idx].sum(axis=1) / counts[idx].sum(axis=1))
    return [quantile(diffs, .025), quantile(diffs, .975)]


def loss(p, y):
    p = np.clip(np.asarray(p), .001, .999)
    y = np.asarray(y)
    return -(y * np.log(p) + (1 - y) * np.log1p(-p)), (p - y) ** 2


def reliability(samples, payouts, forecasts):
    groups = defaultdict(list)
    for idx, p in enumerate(forecasts):
        groups[min(9, int(p * 10))].append(idx)
    return [{
        "bucket": f"{i * 10}–{(i + 1) * 10}%", "n": len(idx),
        "p": fmean(forecasts[j] for j in idx), "y": fmean(payouts[j] for j in idx),
        "events": len({samples[j].cluster for j in idx}),
    } for i, idx in sorted(groups.items())]


def calibration(diagnostic):
    strata = defaultdict(list)
    for sample, label, bucket in diagnostic:
        # Summaries by category and horizon reuse exactly one observation per market/horizon.
        strata[sample.venue, sample.category, bucket].append((sample, label))
    report = []
    for (venue, category, bucket), rows in strata.items():
        samples, ys = zip(*rows)
        ps = [s.mid for s in samples]
        ll, brier = loss(ps, ys)
        gap = np.asarray(ys) - ps
        report.append({"venue": venue, "category": category, "horizon": bucket, "n": len(samples),
                       "events": len({s.cluster for s in samples}), "mean_price": fmean(ps),
                       "observed": fmean(ys), "gap": float(gap.mean()), "gap_ci": cluster_ci(samples, gap),
                       "log_loss": float(ll.mean()), "brier": float(brier.mean()),
                       "curve": reliability(samples, ys, ps)})
    return sorted(report, key=lambda r: (-r["n"], r["venue"], r["category"], r["horizon"]))


def inputs(sample, model, outside):
    p = min(.999, max(.001, sample.mid))
    logit = float(np.log(p / (1 - p)))
    values = [1., logit]
    if model in {"Quote context", "Quote + release"}:
        values += [10 * (sample.ask - sample.bid), 10 * sample.change]
    if model == "Quote + release":
        values += [min(.5, max(-.5, outside)) * 10]
    return values


def logistic(x):
    return 1. / (1. + np.exp(-np.clip(x, -30., 30.)))


def fit(train, model, release):
    x = np.array([inputs(s, model, release.get(s, 0.)) for s, _ in train])
    y = np.array([y for _, y in train])
    w = np.array([0., 1.] + [0.] * (x.shape[1] - 2))
    prior = w.copy()
    n = x.shape[0]
    ridge = np.diag([.002] + [.02] * (x.shape[1] - 1))

    def objective(v):
        z = x @ v
        return np.mean(np.logaddexp(0, z) - y * z) + .5 * (v - prior) @ ridge @ (v - prior)

    for _ in range(30):
        p = logistic(x @ w)
        gradient = x.T @ (p - y) / n + ridge @ (w - prior)
        if np.linalg.norm(gradient) < 1e-7:
            break
        curvature = x.T @ (x * (p * (1 - p))[:, None]) / n + ridge
        delta = np.linalg.solve(curvature, gradient)
        for shrink in (1., .5, .25, .125, .0625):
            trial = w - shrink * delta
            if objective(trial) < objective(w):
                w = trial
                break
        else:
            break
    return w


def forecast(db, training, testing, outcomes):
    train_by_venue = defaultdict(list)
    test_by_venue = defaultdict(list)
    outside = {}
    for sample, y in training:
        train_by_venue[sample.venue].append((sample, y))
    for sample in testing:
        test_by_venue[sample.venue].append(sample)
    for s in itertools.chain((s for s, _ in training), testing):
        features = features_asof(db, s.venue, s.key, s.ts)
        changes = [v["change"] for v in features.values() if v["change"] is not None]
        if len(changes) == 1:
            outside[s] = changes[0]

    results, predictions, coverage = [], [], []
    for venue in sorted(set(train_by_venue) | set(test_by_venue)):
        train, test = train_by_venue[venue], test_by_venue[venue]
        matured = [(s, outcomes[s.market][0]) for s in test
                   if s.market in outcomes and outcomes[s.market][0] in (0., 1.)]
        coverage.append({"venue": venue, "train": len(train), "test": len(test), "scored": len(matured),
                         "train_events": len({s.cluster for s, _ in train}),
                         "test_events": len({s.cluster for s in test}),
                         "eligible_release_features": sum(s in outside for s in test),
                         "status": "scored" if matured else "awaiting outcomes"})
        cases = [("Market midpoint", train, test)]
        if len(train) >= 40 and len({s.cluster for s, _ in train}) >= 15 and len({y for _, y in train}) == 2:
            cases += [("Logistic calibration", train, test), ("Quote context", train, test)]
        release_train = [(s, y) for s, y in train if s in outside]
        if (len(release_train) >= 40 and len({s.cluster for s, _ in release_train}) >= 15
                and len({y for _, y in release_train}) == 2):
            cases.append(("Quote + release", release_train, [s for s in test if s in outside]))

        for name, learn, candidates in cases:
            if name == "Market midpoint":
                probs = {s: s.mid for s in candidates}
            else:
                w = fit(learn, name, outside)
                probs = {s: float(logistic(np.array(inputs(s, name, outside.get(s, 0.))) @ w))
                         for s in candidates}
            if name == "Quote context":
                predictions.extend(probs.items())
            same = [(s, y) for s, y in matured if s in probs]
            if not same:
                continue
            samples, y = zip(*same)
            p = [probs[s] for s in samples]
            ll, brier = loss(p, y)
            market_ll, market_brier = loss([s.mid for s in samples], y)
            results.append({"venue": venue, "name": name, "n": len(same),
                            "events": len({s.cluster for s in samples}), "train": len(learn) if name != "Market midpoint" else 0,
                            "log_loss": float(ll.mean()), "brier": float(brier.mean()),
                            "market_log_loss": float(market_ll.mean()), "market_brier": float(market_brier.mean()),
                            "log_loss_delta": float((ll - market_ll).mean()),
                            "log_loss_ci": cluster_ci(samples, ll - market_ll) if name != "Market midpoint" else None,
                            "brier_delta": float((brier - market_brier).mean()),
                            "brier_ci": cluster_ci(samples, brier - market_brier) if name != "Market midpoint" else None,
                            "curve": reliability(samples, y, p)})
    return results, predictions, coverage


def microstructure(db, micro, end):
    liquidity = [{
        "venue": venue, "category": category, "quotes": len(d["spread"]), "markets": len(d["markets"]),
        "spread_p50": quantile(d["spread"], .5), "spread_p90": quantile(d["spread"], .9),
        "gap_p50_minutes": quantile(np.array(d["gap"]) / 60, .5),
    } for (venue, category), d in micro.items()]
    books = defaultdict(lambda: {"imbalance": [], "depth": [], "paired": [], "markets": set()})
    prior = {}
    for row in db.execute("""
        SELECT b.*, m.category FROM book b JOIN market m USING (venue,market_id)
        WHERE side='yes' AND ts<=? AND (exchange_ts IS NULL OR abs(ts-exchange_ts)<=120)
        ORDER BY venue,market_id,ts
    """, (end,)):
        bids, asks = unpack(row["bids"]), unpack(row["asks"])
        if not bids or not asks or bids[0][0] >= asks[0][0]:
            continue
        key = row["venue"], row["market_id"]
        group = books[row["venue"], row["category"] or "Unclassified"]
        bid, ask = bids[0][0], asks[0][0]
        bid_qty = sum(q for p, q in bids if bid - p <= .05)
        ask_qty = sum(q for p, q in asks if p - ask <= .05)
        imbalance = (bid_qty - ask_qty) / (bid_qty + ask_qty)
        midpoint = (bid + ask) / 2
        group["markets"].add(key)
        group["imbalance"].append(imbalance)
        group["depth"].append(bid_qty + ask_qty)
        previous = prior.get(key)
        if previous and 30 <= row["ts"] - previous[0] <= 3600:
            group["paired"].append((previous[1], midpoint - previous[2]))
        prior[key] = (row["ts"], imbalance, midpoint)
    depth = []
    for (venue, category), d in books.items():
        points = np.array(d["paired"])
        corr = None
        if len(points) >= 20 and np.all(np.std(points, axis=0) > 0):
            corr = float(np.corrcoef(points.T)[0, 1])
        depth.append({"venue": venue, "category": category, "books": len(d["depth"]),
                      "markets": len(d["markets"]), "depth_p50": quantile(d["depth"], .5),
                      "abs_imbalance_p50": quantile(np.abs(d["imbalance"]), .5),
                      "paired_moves": len(points), "next_mid_correlation": corr})
    return sorted(liquidity, key=lambda r: -r["quotes"]), sorted(depth, key=lambda r: -r["books"])


def run_study(db, args):
    end = args.asof if args.asof is not None else now()
    test_start = args.decision_start if args.decision_start is not None else args.split
    if not args.split <= test_start < end <= now():
        raise ValueError("Require train cutoff <= decision start < report as-of <= now")
    outcomes = known_outcomes(db, end)
    training_outcomes = known_outcomes(db, args.split - 1)
    train, test, diagnostic, micro, purged = cohort(db, args.split, test_start, end,
                                                    training_outcomes, outcomes)
    scores, predictions, coverage = forecast(db, train, test, outcomes)
    liquidity, depth = microstructure(db, micro, end)
    replay_report = replay(db, predictions, outcomes, end=end, cash=args.cash, size=args.size,
                           edge=args.edge, latency=args.latency, window=args.book_window)
    return {
        "asof": iso(end), "split": iso(args.split), "decision_start": iso(test_start),
        "train": len(train), "test": len(test),
        "purged": purged, "coverage": coverage, "scores": scores, "calibration": calibration(diagnostic),
        "liquidity": liquidity, "depth": depth, "replay": replay_report,
        "counts": {table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                   for table in ("market", "quote", "book", "observation", "market_feature")},
        "feeds": [dict(r) for r in db.execute("""
            SELECT venue,source,count(*) AS rows,min(ts) AS first_ts,max(ts) AS last_ts
            FROM quote GROUP BY venue,source ORDER BY venue,source
        """)],
        "clocks": dict(Counter(r[0] for r in db.execute("SELECT clock FROM settlement"))),
        "outside_sources": [dict(r) for r in db.execute("""
            SELECT source,series,count(*) AS observations,min(available_ts) AS earliest_available,
                   max(valid_ts) AS latest_valid
            FROM observation GROUP BY source,series ORDER BY source,series
        """)],
    }


def write_report(db, args):
    report = run_study(db, args)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    path = Path(str(args.output) + f".{os.getpid()}.tmp")
    try:
        path.write_text(pack(report), encoding="utf-8")
        path.replace(args.output)
    finally:
        path.unlink(missing_ok=True)
    return {"report": str(args.output.resolve()), "split": report["split"],
            "decision_start": report["decision_start"], "coverage": report["coverage"],
            "scores": [{k: v for k, v in row.items() if k != "curve"} for row in report["scores"]],
            "fills": report["replay"]["fills"]}
