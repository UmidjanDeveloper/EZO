"""A mahalla's next figure, with how wrong the same method was on its own past reports.

The method is deliberately plain and the same as the Atlas screen's (`atlas-model.ts`):
the median of the per-30-day changes between every pair of reports (Theil–Sen), added to
the latest figure. Before it is shown, it is back-tested: each past report is predicted from
the reports before it, and the error is compared with the plainest guess, "nothing changes".
The 80% range comes from those errors; with too few of them there is no range, and the
confidence is said to be low. Nothing here is an official figure.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

HORIZON_DAYS = 30
MIN_REPORTS = 4
MIN_SPAN_DAYS = 30
MIN_CHECKS = 3
MAX_REPORTS = 12
INTERVAL_SHARE = 0.8


@dataclass(frozen=True, slots=True)
class Forecast:
    latest_day: str
    latest: float
    day: str
    value: float
    low: float | None
    high: float | None
    checks: int
    mae: float | None
    naive_mae: float | None
    confidence: str  # "low" | "medium" | "high"
    reason: str
    mixed: bool
    observations: int

    def as_dict(self) -> dict[str, Any]:
        return {
            "latest_day": self.latest_day,
            "latest": self.latest,
            "day": self.day,
            "value": self.value,
            "low": self.low,
            "high": self.high,
            "interval": INTERVAL_SHARE if self.low is not None else None,
            "checks": self.checks,
            "mae": self.mae,
            "naive_mae": self.naive_mae,
            "confidence": self.confidence,
            "reason": self.reason,
            "mixed": self.mixed,
            "observations": self.observations,
            "method": "theil_sen_30d",
        }


def _clamp(value: float, percent: bool = True) -> float:
    return min(100.0, max(0.0, value)) if percent else max(0.0, value)


def clean(
    rows: list[list[Any]] | list[tuple[str, float]], *, percent: bool = True
) -> list[tuple[date, float]]:
    """Dated figures (percentages: 0–100), one per day (the last wins), oldest first, the
    latest 12."""
    by_day: dict[date, float] = {}
    for day, value in rows:
        try:
            when = date.fromisoformat(str(day))
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number) and number >= 0 and (number <= 100 or not percent):
            by_day[when] = number
    return sorted(by_day.items())[-MAX_REPORTS:]


def slope(rows: list[tuple[date, float]]) -> float | None:
    """Median change per 30 days over every pair of reports."""
    changes = sorted(
        (later - value) * HORIZON_DAYS / (day2 - day1).days
        for i, (day1, value) in enumerate(rows)
        for day2, later in rows[i + 1 :]
        if (day2 - day1).days > 0
    )
    if not changes:
        return None
    mid = len(changes) / 2
    return (changes[math.floor(mid)] + changes[math.ceil(mid) - 1]) / 2


def backtest(rows: list[tuple[date, float]], *, percent: bool = True) -> list[tuple[float, float]]:
    """(method error, "nothing changes" error) for each report predicted from the ones before."""
    out = []
    for i in range(MIN_CHECKS, len(rows)):
        train = rows[:i]
        change = slope(train)
        if change is None:
            continue
        gap = (rows[i][0] - train[-1][0]).days
        guess = _clamp(train[-1][1] + change * gap / HORIZON_DAYS, percent)
        out.append((abs(guess - rows[i][1]), abs(train[-1][1] - rows[i][1])))
    return out


def _quantile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def _round(value: float) -> float:
    return round(value, 2)


def project(
    rows: list[list[Any]] | list[tuple[str, float]], *, percent: bool = True
) -> Forecast | None:
    data = clean(rows, percent=percent)
    if len(data) < MIN_REPORTS or (data[-1][0] - data[0][0]).days < MIN_SPAN_DAYS:
        return None
    change = slope(data)
    assert change is not None  # at least two distinct days
    latest_day, latest = data[-1]
    value = _clamp(latest + change, percent)
    errors = backtest(data, percent=percent)
    checks = len(errors)
    mae = sum(e for e, _ in errors) / checks if checks else None
    naive = sum(n for _, n in errors) / checks if checks else None
    low = high = None
    if checks >= MIN_CHECKS:
        gaps = sorted((b[0] - a[0]).days for a, b in itertools.pairwise(data))
        typical_gap = max(1, gaps[len(gaps) // 2])
        spread = _quantile([e for e, _ in errors], INTERVAL_SHARE)
        spread *= math.sqrt(max(1.0, HORIZON_DAYS / typical_gap))
        low = _round(_clamp(value - spread, percent))
        high = _round(_clamp(value + spread, percent))
    if checks < MIN_CHECKS:
        confidence = "low"
        reason = f"orqaga sinov uchun {checks} ta nuqta bor, kamida {MIN_CHECKS} ta kerak"
    elif mae is not None and naive is not None and mae >= naive:
        confidence = "low"
        reason = "usul o'tgan hisobotlarda \"o'zgarmaydi\" taxminidan aniqroq bo'lmagan"
    elif (
        checks >= 6
        and mae is not None
        and naive is not None
        and mae <= 0.5 * naive
        and high is not None
        and low is not None
        and high - low <= 2
    ):
        confidence = "high"
        reason = "o'tgan hisobotlarda xato kichik va oddiy taxmindan ikki baravar aniq"
    else:
        confidence = "medium"
        reason = "o'tgan hisobotlarda oddiy taxmindan aniqroq, lekin xato bor"
    pair_changes = [b[1] - a[1] for a, b in itertools.pairwise(data)]
    return Forecast(
        latest_day=latest_day.isoformat(),
        latest=latest,
        day=(latest_day + timedelta(days=HORIZON_DAYS)).isoformat(),
        value=_round(value),
        low=low,
        high=high,
        checks=checks,
        mae=_round(mae) if mae is not None else None,
        naive_mae=_round(naive) if naive is not None else None,
        confidence=confidence,
        reason=reason,
        mixed=min(pair_changes) < 0 < max(pair_changes),
        observations=len(data),
    )
