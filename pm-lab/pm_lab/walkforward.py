"""Event-purged walk-forward calibration over first observed market quotes."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import math
import random
from statistics import fmean

from .store import epoch

WEEK = 7 * 86400
BUCKETS = 10
PRIOR_EVENTS = 20
MIN_EVENTS = 15
MODELS = ("market", "fixed", "expanding")


@dataclass(frozen=True)
class Quote:
    market: str
    event: str
    at: int
    midpoint: float

    @property
    def band(self):
        return min(BUCKETS - 1, int(self.midpoint * BUCKETS))


def read_archive(db, venue, source, asof):
    """Use one feed and the earliest usable two-sided quote in the archive."""
    histories = defaultdict(list)
    for row in db.execute("""
        SELECT market_id, payout, available_ts, observed_ts, clock
        FROM settlement WHERE venue=? AND available_ts<?
        ORDER BY market_id, observed_ts
    """, (venue, asof)):
        timeline = histories[row["market_id"]]
        payout = row["payout"]
        if timeline and timeline[-1][1] == payout:
            # A later fetch can discover the original public clock for the same payout.
            previous, _ = timeline[-1]
            if len(timeline) == 1 and row["clock"] == "official-publication":
                timeline[-1] = (min(previous, row["available_ts"]), payout)
        else:
            # A changed payout must never be backdated over a previous confirmation.
            available = (max(row["observed_ts"], timeline[-1][0] + 1) if timeline
                         else row["available_ts"])
            timeline.append((available, payout))

    quotes = []
    for row in db.execute("""
        SELECT q.market_id, q.available_ts, q.bid, q.ask, m.event_id
        FROM quote q JOIN market m USING (venue, market_id)
        WHERE q.venue=? AND q.source=? AND q.available_ts<? AND q.ts<=q.available_ts
          AND q.bid>=0 AND q.ask<=1 AND q.bid<q.ask
          AND (m.close_ts IS NULL OR q.available_ts<m.close_ts)
          AND coalesce(json_extract(m.raw,'$._pm_wallet_named'),0)=0
        ORDER BY q.market_id, q.available_ts, q.ts
    """, (venue, source, asof)):
        key = row["market_id"]
        if quotes and quotes[-1].market == key:
            continue
        at = row["available_ts"]
        if histories.get(key) and at >= histories[key][0][0]:
            continue
        quotes.append(Quote(key, row["event_id"], at, (row["bid"] + row["ask"]) / 2))
    return quotes, histories


def outcome(history, asof):
    for when, payout in reversed(history):
        if when < asof:
            return (when, int(payout)) if payout in (0, 1) else None
    return None


def fit(quotes, histories, cutoff, purge):
    rows = [(quote, outcome(histories.get(quote.market, ()), cutoff)) for quote in quotes
            if quote.at < cutoff and quote.event not in purge]
    training = [(quote, label) for quote, label in rows if label and quote.at < label[0]]
    event_size = Counter(q.event for q, _ in training)
    sums = [0.] * BUCKETS
    weights = [0.] * BUCKETS
    for quote, (_, payout) in training:
        weight = 1 / event_size[quote.event]
        sums[quote.band] += weight * (payout - quote.midpoint)
        weights[quote.band] += weight
    adjustments = [total / (weight + PRIOR_EVENTS) for total, weight in zip(sums, weights)]
    return {"cutoff": cutoff, "events": len(event_size), "markets": len(training),
            "latest_label": max((label[0] for _, label in training), default=None),
            "adjustments": adjustments, "weight": weights}


def predict(quote, model):
    return min(.999, max(.001, quote.midpoint + model["adjustments"][quote.band]))


def errors(p, yes):
    clipped = min(.999, max(.001, p))
    return (p - yes) ** 2, -math.log(clipped if yes else 1 - clipped)


def aggregate(rows):
    """Average each event first, then weight the events equally."""
    by_event = defaultdict(list)
    for row in rows:
        if row["outcome"] is not None:
            by_event[row["event"]].append(row)
    values = {model: [] for model in MODELS}
    for event in by_event.values():
        for model in MODELS:
            losses = [errors(row[model], row["outcome"]) for row in event]
            values[model].append(tuple(map(fmean, zip(*losses))))
    scores = {key: dict(zip(("brier", "log_loss"), map(fmean, zip(*vals))))
              for key, vals in values.items() if vals}
    return scores, len(by_event), values


def paired_range(values, model, baseline, metric):
    diffs = [p[metric] - m[metric] for p, m in zip(values[model], values[baseline])]
    if len(diffs) < 15:
        return None
    rng = random.Random(1984)
    distribution = sorted(fmean(rng.choices(diffs, k=len(diffs))) for _ in range(800))
    return [distribution[20], distribution[779]]


def evaluate(quotes, histories, *, venue, source, start, end, asof, synthetic=False):
    if not start < end <= asof or end - start > 52 * WEEK:
        raise ValueError("Use an increasing decision window of at most 52 weeks and a later scoring cutoff.")
    cohorts = defaultdict(list)
    for quote in sorted(quotes, key=lambda sample: (sample.at, sample.market)):
        if start <= quote.at < end:
            cohorts[(quote.at - start) // WEEK].append(quote)

    all_scored = []
    weeks = []
    for week, cutoff in enumerate(range(start, end, WEEK)):
        cohort = cohorts[week]
        purge = {q.event for q in cohort}
        fixed = fit(quotes, histories, start, purge)
        expanding = fit(quotes, histories, cutoff, purge)
        available = min(fixed["events"], expanding["events"]) >= MIN_EVENTS
        rows = []
        for quote in cohort:
            settled = outcome(histories.get(quote.market, ()), asof)
            payout = settled[1] if settled and settled[0] > quote.at else None
            rows.append({"market_id": quote.market, "event": quote.event, "decision": quote.at,
                         "market": quote.midpoint, "outcome": payout,
                         "settlement": settled[0] if payout is not None else None,
                         "band": quote.band,
                         "fixed": predict(quote, fixed) if available else None,
                         "expanding": predict(quote, expanding) if available else None})
        scores, events, _ = aggregate(rows if available else [])
        scored = sum(row["outcome"] is not None for row in rows) if available else 0
        if available:
            all_scored.extend(rows)
        bands = [{"band": band, "decisions": sum(row["band"] == band for row in rows),
                  "adjustment": expanding["adjustments"][band] if available else None,
                  "weight": expanding["weight"][band]} for band in range(BUCKETS)]
        # Includes every candidate in the counts, with a bounded chronological audit sample.
        weeks.append({"start": cutoff, "end": min(cutoff + WEEK, end), "decisions": len(rows),
                      "scored": scored, "scored_events": events, "available": available,
                      "fixed": fixed, "expanding": expanding, "scores": scores, "bands": bands,
                      "examples": rows[:12]})

    scores, events, values = aggregate(all_scored)
    return {"schema": 1, "venue": venue, "source": source, "synthetic": synthetic, "start": start,
            "end": end, "asof": asof, "weeks": weeks, "scores": scores, "scored_events": events,
            "decisions": sum(week["decisions"] for week in weeks),
            "scored": sum(week["scored"] for week in weeks),
            "ci": {key: {name: paired_range(values, model, baseline, index)
                         for index, name in enumerate(("brier", "log_loss"))}
                   for key, model, baseline in (("fixed", "fixed", "market"),
                                                ("expanding", "expanding", "market"),
                                                ("expanding_vs_fixed", "expanding", "fixed"))}}


def demo():
    start = epoch("2026-10-26T00:00:00Z")
    rng = random.Random(311)
    quotes, histories = [], {}
    for week in range(-8, 8):
        for index in range(50):
            p = .05 + .9 * rng.random()
            at = start + week * WEEK + rng.randrange(2 * 86400)
            key = f"SIM-{week + 9:02d}-{index + 1:02d}"
            quotes.append(Quote(key, f"EVENT-{week + 9:02d}-{index // 2 + 1:02d}", at, p))
            # Deliberate regime change to illustrate the lag in updates.
            tilt = .12 if week < 2 else -.17
            true_p = min(.98, max(.02, p + tilt * (2 * p - 1)))
            if not (week == 7 and index % 4 == 0):
                histories[key] = [(at + (3 + index % 9) * 86400, float(rng.random() < true_p))]
    return evaluate(quotes, histories, venue="simulation", source="seeded quotes", start=start,
                    end=start + 8 * WEEK, asof=start + 9 * WEEK, synthetic=True)
