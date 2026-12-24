"""Expanding-window GDP nowcast replay at the end of each calendar quarter."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path

import numpy as np

from archive import (
    FIRST_YEAR, LAST_YEAR, REVISED_VINTAGE, as_of_forecast, month, quarter,
    quarter_name, read_atlanta_archive, read_targets, read_vintages,
)

ROOT = Path(__file__).resolve().parent
VALIDATION_YEAR = 2008
TEST_YEAR = 2015
SERIES = (
    ("spending.xlsx", "RCONM", "Real consumption"),
    ("production.xlsx", "IPT", "Industrial production"),
    ("payrolls.xlsx", "EMPLOY", "Nonfarm payrolls"),
    ("housing.xlsx", "HSTARTS", "Housing starts"),
)
PENALTIES = (0.02, 0.1, 0.5, 2.0)


@dataclass
class Observation:
    period: int
    cutoff: date
    target: float
    real_time: list[float]
    revised: list[float]
    coverage: list[int]
    available_targets: frozenset[int]
    gdpnow: tuple[date, float] | None


def annualized_growth(current, previous):
    if current <= 0 or previous <= 0:
        raise ValueError("Growth requires positive levels")
    return 100 * ((current / previous) ** 4 - 1)


def monthly_bridge(real_time, revised, first_month):
    """Compare averages over the same observed month positions in adjacent quarters."""
    positions = []
    for current in range(first_month, first_month + 3):
        if current not in real_time or current - 3 not in real_time:
            break
        positions.append(current)
    if not positions or any(day not in revised for current in positions for day in (current, current - 3)):
        return None
    return [
        annualized_growth(sum(vintage[p] for p in positions), sum(vintage[p - 3] for p in positions))
        for vintage in (real_time, revised)
    ] + [len(positions)]


def observations():
    labels = read_targets()
    external_forecasts, release_dates = read_atlanta_archive()
    gdp = read_vintages("gdp-vintages.xlsx", "ROUTPUT", quarter(FIRST_YEAR - 1, 1))
    monthly = [
        read_vintages(file, prefix, month(FIRST_YEAR - 1, 1))
        for file, prefix, label in SERIES
    ]
    rows, excluded = [], {}
    for period in range(quarter(FIRST_YEAR, 1), quarter(LAST_YEAR, 4) + 1):
        year, quarter_offset = divmod(period, 4)
        end_month = (quarter_offset + 1) * 3
        cutoff = date(year, end_month, monthrange(year, end_month)[1])
        vintage = month(year, end_month)
        current_gdp = gdp.get(vintage, {})
        if period not in labels:
            excluded[quarter_name(period)] = "No first-release target in Philadelphia Fed archive"
            continue
        if period in current_gdp or release_dates.get(period, date.max) <= cutoff:
            excluded[quarter_name(period)] = "Output release could precede the cutoff"
            continue
        if period - 1 not in current_gdp or period - 2 not in current_gdp:
            excluded[quarter_name(period)] = "Previous quarter’s GDP unavailable in snapshot"
            continue
        signals = [
            monthly_bridge(feed.get(vintage, {}), feed[REVISED_VINTAGE], vintage - 2)
            for feed in monthly
        ]
        if any(signal is None for signal in signals):
            excluded[quarter_name(period)] = "At least one feed has no comparable monthly observations"
            continue
        revised = gdp[REVISED_VINTAGE]
        rows.append(Observation(
            period, cutoff, labels[period],
            [annualized_growth(current_gdp[period - 1], current_gdp[period - 2])]
            + [signal[0] for signal in signals],
            [annualized_growth(revised[period - 1], revised[period - 2])]
            + [signal[1] for signal in signals],
            [signal[2] for signal in signals],
            frozenset(current_gdp),
            as_of_forecast(external_forecasts.get(period, {}), cutoff),
        ))
    return rows, excluded


def prior_rows(rows, target):
    # Documented presence in a visible vintage is evidence that a label has been published.
    # Leave an additional one-quarter gap for first-release timing uncertainty.
    return [row for row in rows if row.period <= target.period - 2 and row.period in target.available_targets]


def predict(history, target, features, penalty=0, vintage="real_time"):
    x = np.array([getattr(row, vintage)[:features] for row in history])
    y = np.array([row.target for row in history])
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale == 0] = 1
    z = (x - mean) / scale
    coefficients = np.linalg.lstsq(
        z.T @ z + len(y) * penalty * np.eye(features), z.T @ (y - y.mean()), rcond=None
    )[0]
    current = (np.asarray(getattr(target, vintage)[:features]) - mean) / scale
    return float(y.mean() + current @ coefficients)


def rmse(errors):
    return float(np.sqrt(np.mean(np.square(errors))))


def metrics(errors):
    return {"mae": round(float(np.mean(np.abs(errors))), 4), "rmse": round(rmse(errors), 4)}


def run():
    rows, excluded = observations()
    validation = [row for row in rows if VALIDATION_YEAR <= row.cutoff.year < TEST_YEAR]
    holdout = [row for row in rows if row.cutoff.year >= TEST_YEAR]
    if not validation or not holdout or min(len(prior_rows(rows, row)) for row in validation) < 24:
        raise ValueError("Insufficient complete data for the declared splits")
    scores = {}
    for penalty in PENALTIES:
        errors = [predict(prior_rows(rows, row), row, 5, penalty) - row.target for row in validation]
        scores[penalty] = rmse(errors)
    selected = min(scores, key=scores.get)
    forecasts, external = [], []
    for row in holdout:
        history = prior_rows(rows, row)
        record = {
            "quarter": quarter_name(row.period), "cutoff": row.cutoff.isoformat(),
            "actual": row.target, "history": len(history),
            "history_end": quarter_name(history[-1].period),
            "ar": predict(history, row, 1),
            "bridge": predict(history, row, 5, selected),
            "revised": predict(history, row, 5, selected, "revised"),
            "coverage": row.coverage,
        }
        forecasts.append(record)
        if row.gdpnow:
            issued, value = row.gdpnow
            external.append((record, (row.cutoff - issued).days, value))

    scores = {str(key): round(value, 4) for key, value in scores.items()}
    cohorts = {
        "All quarters": forecasts,
        "2015–2019": [p for p in forecasts if p["cutoff"][:4] < "2020"],
        "2020–2021": [p for p in forecasts if "2020" <= p["cutoff"][:4] <= "2021"],
        "2022–2025": [p for p in forecasts if p["cutoff"][:4] >= "2022"],
    }
    summary = {
        name: {"n": len(group), **{
            model: metrics([record[model] - record["actual"] for record in group])
            for model in ("ar", "bridge", "revised")
        }}
        for name, group in cohorts.items() if group
    }
    external_summary = None
    if external:
        external_summary = {
            "n": len(external),
            "median_days_old": float(np.median([age for _, age, _ in external])),
            "max_days_old": max(age for _, age, _ in external),
            "gdpnow": metrics([value - record["actual"] for record, _, value in external]),
            **{
                model: metrics([record[model] - record["actual"] for record, _, _ in external])
                for model in ("ar", "bridge")
            },
        }

    results = {
        "validation_count": len(validation), "validation_rmse": scores,
        "selected_penalty": selected, "signals": [label for _, _, label in SERIES],
        "summary": summary, "external_summary": external_summary, "excluded": excluded,
        "forecasts": forecasts,
    }
    (ROOT / "web" / "results.js").write_text("const replay = " + json.dumps(results, indent=2) + ";\n")
    print(json.dumps({key: value for key, value in results.items() if key != "forecasts"}, indent=2))


if __name__ == "__main__":
    run()
