"""Problem areas from the twin's own rows — rules, not guesses.

Each flagged mahalla carries the reasons that put it there (the figure, the threshold, the
date it rose since, the object reported as broken), so a reader can check every one:

- ``high``: the latest figure of a "higher is worse" indicator is in the district's top
  quarter (at or above the 75th percentile of the mahallas reported that day) and above 0;
- ``rising``: the latest figure rose against the same mahalla's previous report;
- ``feature``: an object in the mahalla (school, gas line …) is reported as a problem.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Indicators where a larger number means a worse situation.
WORSE_WHEN_HIGHER = ("unemployment", "poverty", "tax_arrears")
MIN_AREAS_FOR_QUARTILE = 4
RISE_POINTS = 0.5  # percentage points (or units) — smaller moves are noise in these reports
RISE_SHARE = 0.10  # or a tenth more than before, whichever is larger in absolute terms

Series = dict[str, list[tuple[str, float]]]  # area -> [(iso day, value)] ascending


@dataclass
class Problem:
    area: str
    score: float = 0.0
    reasons: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"area": self.area, "score": round(self.score, 2), "reasons": self.reasons}


def percentile(values: list[float], share: float) -> float:
    """Linear-interpolated percentile (the same as spreadsheets' PERCENTILE.INC)."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * share
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _rose(previous: float, latest: float) -> bool:
    return latest - previous >= max(RISE_POINTS, abs(previous) * RISE_SHARE)


def find(
    series: dict[str, Series], features: list[dict[str, Any]], limit: int = 20
) -> list[dict[str, Any]]:
    """Flag mahallas from ``series`` (indicator -> area -> history) and ``features``."""
    found: dict[str, Problem] = {}

    def problem(area: str) -> Problem:
        return found.setdefault(area, Problem(area))

    for indicator in WORSE_WHEN_HIGHER:
        by_area = series.get(indicator) or {}
        latest = {area: rows[-1] for area, rows in by_area.items() if rows}
        if not latest:
            continue
        newest_day = max(day for day, _ in latest.values())
        today = [value for day, value in latest.values() if day == newest_day]
        threshold = percentile(today, 0.75) if len(today) >= MIN_AREAS_FOR_QUARTILE else None
        for area, (day, value) in latest.items():
            if threshold is not None and day == newest_day and value > 0 and value >= threshold:
                item = problem(area)
                item.score += 2 + (value - threshold) / (threshold or 1)
                item.reasons.append(
                    {
                        "code": "high",
                        "indicator": indicator,
                        "value": value,
                        "threshold": round(threshold, 2),
                        "on": day,
                    }
                )
            rows = by_area[area]
            if len(rows) >= 2 and _rose(rows[-2][1], value):
                item = problem(area)
                item.score += 1 + min((value - rows[-2][1]) / (abs(rows[-2][1]) or 1), 2)
                item.reasons.append(
                    {
                        "code": "rising",
                        "indicator": indicator,
                        "value": value,
                        "previous": rows[-2][1],
                        "since": rows[-2][0],
                        "on": day,
                    }
                )

    for feature in features:
        if feature.get("status") != "problem":
            continue
        item = problem(str(feature["area"]))
        item.score += 2
        item.reasons.append(
            {
                "code": "feature",
                "kind": feature.get("kind"),
                "name": feature.get("name"),
                "note": feature.get("note") or "",
                "on": feature.get("observed_on"),
            }
        )

    ranked = sorted(found.values(), key=lambda p: (-p.score, p.area))
    return [p.as_dict() for p in ranked[:limit]]
