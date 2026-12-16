"""The structured answer to an Atlas command, built only from the twin's dated rows.

One result feeds the screen (which tab, which mahalla, which indicator) and the voice (the
``speech`` text), so they never disagree. Numbers come from ``twin.service.overview``:
imported, confirmed, dated rows with their source. Nothing is estimated here; what is not
in the data is named in ``missing`` and said aloud ("… uchun hisobot yuklanmagan").

The speech follows the leader format: conclusion, verified numbers, causes the rows show,
recommended checks, source and date, next practical step.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from ezo_api.twin import forecast as projection
from ezo_api.twin.command import AtlasCommand

LABELS = {
    "unemployment": "ishsizlik",
    "poverty": "kambag'allik",
    "tax_arrears": "soliq qarzi",
    "employment": "bandlik",
    "population": "aholi soni",
}
PERCENT = {"unemployment", "poverty", "employment"}
LAYER_LABELS = {
    "school": "maktab",
    "kindergarten": "bog'cha",
    "hospital": "kasalxona",
    "clinic": "poliklinika",
    "gas": "gaz",
    "power": "elektr",
    "water": "suv",
    "road": "yo'l",
    "construction": "qurilish",
}
STALE_DAYS = 7
"""A report older than this does not confirm "today's" situation."""
TOTAL_AREAS = 69
# Simulator defaults the user changes on screen; they are assumptions, never data.
DEFAULT_JOB_COST_MLN = 50.0
DEFAULT_RESERVE_PERCENT = 10.0


def _fmt(value: float) -> str:
    text = f"{value:,.2f}".replace(",", " ").rstrip("0").rstrip(".")
    return text


def _value(indicator: str, value: float) -> str:
    return _fmt(value) + ("%" if indicator in PERCENT else "")


def budget_millions(text: str) -> float | None:
    """ "5 milliard" → 5000 (million so'm); None when no amount is said."""
    flat = re.sub(r"(\d)\s+(?=\d{3}\b)", r"\1", text.lower())
    found = re.search(r"(?:^|[^\d-])(\d+(?:[.,]\d+)?)\s*(milliard|mlrd|million|mln|млрд|млн)", flat)
    if not found:
        return None
    amount = float(found.group(1).replace(",", "."))
    amount *= 1000 if found.group(2) in ("milliard", "mlrd", "млрд") else 1
    return amount if 0 < amount <= 1e8 else None


def scenarios(budget: float, unit: float, reserve: float) -> list[dict[str, Any]]:
    """The same three cases as the web simulator: cost +20%, as entered, −20%."""
    available = budget * (100 - reserve) / 100
    rows = []
    for name, factor in (("Qimmatlashuv", 1.2), ("Asosiy", 1.0), ("Tejamkor", 0.8)):
        cost = unit * factor
        jobs = int(available / cost + 1e-10)
        rows.append(
            {
                "name": name,
                "cost": round(cost, 2),
                "jobs": jobs,
                "balance": round(available - jobs * cost, 2),
            }
        )
    return rows


def _latest(series: dict[str, list[list[Any]]], area: str) -> tuple[str, float] | None:
    rows = series.get(area) or []
    return (str(rows[-1][0]), float(rows[-1][1])) if rows else None


def _year_ago(rows: list[list[Any]], latest_day: str) -> tuple[str, float] | None:
    """The report closest to one year before the latest one (within ±45 days)."""
    target = date.fromisoformat(latest_day) - timedelta(days=365)
    best = None
    for day, value in rows:
        gap = abs((date.fromisoformat(str(day)) - target).days)
        if gap <= 45 and (best is None or gap < best[0]):
            best = (gap, str(day), float(value))
    return (best[1], best[2]) if best else None


def _reason(reason: dict[str, Any]) -> str:
    code = reason.get("code")
    label = LABELS.get(str(reason.get("indicator")), str(reason.get("indicator")))
    if code == "high":
        return (
            f"{label} {_value(reason['indicator'], reason['value'])} — tuman bo'yicha eng "
            f"yuqori chorakda (chegara {_value(reason['indicator'], reason['threshold'])}, "
            f"{reason['on']})"
        )
    if code == "rising":
        return (
            f"{label} {_value(reason['indicator'], reason['previous'])} dan "
            f"{_value(reason['indicator'], reason['value'])} ga oshgan ({reason['since']} → "
            f"{reason['on']})"
        )
    if code == "feature":
        kind = LAYER_LABELS.get(str(reason.get("kind")), str(reason.get("kind")))
        return f"{kind}: {reason['name']} — {reason.get('note') or 'muammo'} ({reason['on']})"
    return str(code)


def build(
    command: AtlasCommand,
    overview: dict[str, Any] | None,
    *,
    text: str = "",
    context_area: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """The structured result: {intent, agent, visualization, action, selected_area,
    indicator, layer, data, sources, verified, missing, speech, follow_up_actions}."""
    today = today or date.today()
    area = command.selected_area or (context_area if command.needs_context else None)
    result: dict[str, Any] = {
        "intent": "atlas." + command.kind,
        "agent": "district",
        "visualization": command.visualization,
        "action": {"close": "close", "back": "back", "simulate": "simulate"}.get(
            command.kind, "show"
        ),
        "selected_area": area,
        "indicator": command.indicator,
        "layer": command.layer,
        "data": {},
        "sources": [],
        "verified": False,
        "missing": [],
        "speech": "",
        "follow_up_actions": [],
    }
    if command.kind == "close":
        result["speech"] = "Xaritani yopdim."
        return result
    if command.kind == "simulate":
        return _simulate(result, text)
    overview = overview or {}
    indicators = {row["key"]: row for row in overview.get("indicators", [])}
    series = overview.get("series", {})
    unemployment = indicators.get("unemployment") or {}

    if command.needs_context and not area and command.kind in ("objects", "back"):
        result["missing"].append("Avval qaysi mahalla tanlangani ma'lum emas")
        result["speech"] = "Qaysi mahallani nazarda tutyapsiz? Mahalla nomini ayting."
        return result

    handler = {
        "status": _status,
        "problems": _problems,
        "indicator": _indicator,
        "select_area": _area,
        "back": _area,
        "objects": _objects,
        "compare": _compare,
        "forecast": _forecast,
    }.get(command.kind)
    if handler is None:  # open_map, streets
        result["speech"] = (
            "Yangirabot markazidagi ko'cha va bino qatlamini ochdim. Bino konturlari qisman, "
            "balandliklar shartli."
            if command.kind == "streets"
            else "Xatirchining raqamli egizagini ochdim: 69 mahalla xaritada. Mahallani tanlang "
            "yoki «bugungi holat» deng."
        )
        if unemployment.get("latest"):
            result["data"] = {
                "latest": unemployment["latest"],
                "reported": unemployment["reported"],
            }
        return result
    handler(result, indicators, series, overview, today)
    return result


def _sources(result: dict[str, Any], row: dict[str, Any]) -> None:
    for source in row.get("sources") or []:
        if source and source not in result["sources"]:
            result["sources"].append(source)


def _status(result, indicators, series, overview, today) -> None:  # type: ignore[no-untyped-def]
    unemployment = indicators.get("unemployment") or {}
    latest = unemployment.get("latest")
    if not latest:
        result["missing"].append("Mahallalar bo'yicha ishsizlik hisoboti yuklanmagan")
        result["speech"] = (
            "Xulosa: Xatirchining bugungi holatini tasdiqlaydigan hisobot Hamrohda yo'q. "
            "Yetishmaydi: mahallalar bo'yicha sanasi va manbasi ko'rsatilgan ishsizlik hisoboti. "
            "Keyingi qadam: administrator «Raqamli egizak» sahifasida hisobotni import qilsin."
        )
        result["follow_up_actions"] = ["import_report"]
        return
    stale = (today - date.fromisoformat(latest)).days > STALE_DAYS
    reported = unemployment.get("reported", 0)
    top = unemployment.get("max") or {}
    problems = overview.get("problems") or []
    _sources(result, unemployment)
    result["verified"] = True
    result["data"] = {
        "latest": latest,
        "reported": reported,
        "average": unemployment.get("average"),
        "max": top,
        "problems": [p["area"] for p in problems[:3]],
        "stale": stale,
    }
    others = [
        f"{LABELS[key]} {_value(key, row['average'])} ({row['latest']}, {row['reported']} mahalla)"
        for key, row in indicators.items()
        if key != "unemployment" and row.get("latest") and row.get("average") is not None
    ]
    missing_areas = TOTAL_AREAS - reported
    if missing_areas > 0:
        result["missing"].append(f"{missing_areas} ta mahallada {latest} sanali hisobot yo'q")
    if stale:
        result["missing"].append(
            f"{latest} dan keyingi hisobot yo'q — bugungi holat tasdiqlanmagan"
        )
    causes = [
        f"{p['area']}: " + "; ".join(_reason(r) for r in p["reasons"][:2]) for p in problems[:3]
    ]
    lines = [
        "Xulosa: "
        + (
            f"eng so'nggi hisobot {latest} sanali, u bugungi holatni tasdiqlamaydi."
            if stale
            else f"{latest} holatiga {reported} ta mahalla bo'yicha hisobot bor."
        ),
        f"Raqamlar: o'rtacha ishsizlik {_value('unemployment', unemployment['average'])}, "
        f"eng yuqori — {top.get('area')} ({_value('unemployment', top.get('value', 0))}); "
        f"{reported} / {TOTAL_AREAS} mahallada hisobot bor."
        + (" Boshqa ko'rsatkichlar: " + ", ".join(others) + "." if others else ""),
        "Sabablar (hisobotlar ko'rsatgani): "
        + (" | ".join(causes) if causes else "muammoli deb belgilangan mahalla yo'q."),
        "Tavsiya: "
        + (
            f"{problems[0]['area']} mahallasi bo'yicha mas'uldan sabab va reja so'ralsin; "
            "hisobot bermagan mahallalardan ma'lumot yig'ilsin."
            if problems
            else "hisobot bermagan mahallalardan ma'lumot yig'ilsin."
        ),
        "Manba: "
        + (", ".join(result["sources"]) or "import qilingan hisobot")
        + f", sana {latest}.",
        "Keyingi qadam: xaritada mahallani tanlang yoki «eng muammoli mahallalar» deng.",
    ]
    result["speech"] = "\n".join(lines)
    result["follow_up_actions"] = ["show_problems", "select_area"]


def _problems(result, indicators, series, overview, today) -> None:  # type: ignore[no-untyped-def]
    problems = overview.get("problems") or []
    if not problems:
        reported = (indicators.get("unemployment") or {}).get("reported", 0)
        result["missing"].append(
            "Muammoli mahallani aniqlash uchun kamida 4 mahalladan sanali hisobot yoki muammo "
            "deb belgilangan obyekt kerak"
            if reported < 4
            else "Qoidalar bo'yicha muammoli mahalla topilmadi"
        )
        result["speech"] = "Xulosa: " + result["missing"][0] + "."
        return
    for row in indicators.values():
        _sources(result, row)
    result["verified"] = True
    result["data"] = {"problems": problems[:5]}
    lines = [
        f"Xulosa: {len(problems)} ta mahalla hisobotlarga ko'ra muammoli. "
        f"Eng yuqori xavf — {problems[0]['area']}."
    ]
    lines += [
        f"{i}. {p['area']}: " + "; ".join(_reason(r) for r in p["reasons"][:3])
        for i, p in enumerate(problems[:5], 1)
    ]
    lines.append(f"Tavsiya: {problems[0]['area']} mas'ulidan sabab va reja so'ralsin.")
    lines.append("Manba: " + (", ".join(result["sources"]) or "import qilingan hisobotlar") + ".")
    lines.append("Keyingi qadam: mahallani ayting — tafsilotini ko'rsataman.")
    result["speech"] = "\n".join(lines)
    result["selected_area"] = problems[0]["area"]
    result["follow_up_actions"] = ["select_area", "ask_responsible"]


def _indicator(result, indicators, series, overview, today) -> None:  # type: ignore[no-untyped-def]
    key = result["indicator"] or "unemployment"
    row = indicators.get(key) or {}
    latest = row.get("latest")
    by_area = series.get(key) or {}
    today_rows = sorted(
        ((area, rows[-1][1]) for area, rows in by_area.items() if rows and rows[-1][0] == latest),
        key=lambda kv: -kv[1],
    )
    if not latest or not today_rows:
        result["missing"].append(f"Mahallalar bo'yicha {LABELS[key]} hisoboti yuklanmagan")
        result["speech"] = (
            f"Xulosa: {LABELS[key]} bo'yicha mahallalar kesimidagi hisobot Hamrohda yo'q."
        )
        return
    _sources(result, row)
    result["verified"] = True
    result["selected_area"] = today_rows[0][0]
    result["data"] = {"latest": latest, "top": today_rows[:5], "reported": len(today_rows)}
    top = ", ".join(f"{area} {_value(key, value)}" for area, value in today_rows[:5])
    result["speech"] = "\n".join(
        [
            f"Xulosa: {latest} holatiga {LABELS[key]} eng yuqori — {today_rows[0][0]} mahallasida.",
            f"Raqamlar: {top}. Hisobot {len(today_rows)} / {TOTAL_AREAS} mahallada bor.",
            "Manba: "
            + (", ".join(result["sources"]) or "import qilingan hisobot")
            + f", sana {latest}.",
            "Keyingi qadam: «muammoli mahallalar» yoki mahalla nomini ayting.",
        ]
    )
    if len(today_rows) < TOTAL_AREAS:
        result["missing"].append(
            f"{TOTAL_AREAS - len(today_rows)} ta mahallada {latest} sanali hisobot yo'q"
        )


def _area(result, indicators, series, overview, today) -> None:  # type: ignore[no-untyped-def]
    area = result["selected_area"]
    if not area:
        result["speech"] = "Oldingi mahalla esimda yo'q. Mahalla nomini ayting."
        result["missing"].append("Oldingi tanlangan mahalla yo'q")
        return
    figures = []
    for key, rows in series.items():
        latest = _latest(rows, area)
        if latest:
            figures.append((key, latest))
            _sources(result, indicators.get(key) or {})
    problem = next((p for p in overview.get("problems") or [] if p["area"] == area), None)
    features = [f for f in overview.get("features") or [] if f["area"] == area]
    result["data"] = {
        "figures": {k: {"on": d, "value": v} for k, (d, v) in figures},
        "objects": len(features),
        "reasons": problem["reasons"] if problem else [],
    }
    if not figures:
        result["missing"].append(f"{area} mahallasi bo'yicha sanali hisobot yuklanmagan")
        result["speech"] = (
            f"{area} mahallasini xaritada ko'rsatdim. Bu mahalla bo'yicha sanali hisobot yo'q."
        )
        return
    result["verified"] = True
    numbers = ", ".join(f"{LABELS.get(k, k)} {_value(k, v)} ({d})" for k, (d, v) in figures)
    lines = [f"{area} mahallasi: {numbers}."]
    if problem:
        lines.append("Sabablar: " + "; ".join(_reason(r) for r in problem["reasons"][:3]) + ".")
    lines.append(
        f"Hamrohda bu mahalladagi {len(features)} ta obyekt bor."
        if features
        else "Obyektlar (maktab, bog'cha, yo'l) bu mahalla uchun yuklanmagan."
    )
    lines.append("Manba: " + (", ".join(result["sources"]) or "import qilingan hisobot") + ".")
    result["speech"] = "\n".join(lines)
    result["follow_up_actions"] = ["show_objects", "compare_last_year"]


def _objects(result, indicators, series, overview, today) -> None:  # type: ignore[no-untyped-def]
    area, layer = result["selected_area"], result["layer"]
    label = LAYER_LABELS.get(layer or "", layer or "obyekt")
    rows = [f for f in overview.get("features") or [] if f["area"] == area and f["kind"] == layer]
    result["data"] = {"objects": rows}
    if not rows:
        result["missing"].append(f"{area} mahallasidagi {label} obyektlari Hamrohga yuklanmagan")
        result["speech"] = (
            f"{area} mahallasi uchun {label} ro'yxati Hamrohda yo'q. Xaritada "
            "yo'q obyektni haqiqiydek ko'rsatmayman."
        )
        return
    result["verified"] = True
    result["sources"] = sorted({f["source"] for f in rows if f.get("source")})
    problems = [f for f in rows if f["status"] == "problem"]
    names = "; ".join(f"{f['name']} ({f['status']}, {f['observed_on']})" for f in rows[:8])
    result["speech"] = (
        f"{area} mahallasida {len(rows)} ta {label}: {names}."
        + (f" Muammo belgilangan: {len(problems)} ta." if problems else "")
        + " Manba: "
        + ", ".join(result["sources"])
        + "."
    )


def _compare(result, indicators, series, overview, today) -> None:  # type: ignore[no-untyped-def]
    key = result["indicator"] or "unemployment"
    by_area = series.get(key) or {}
    area = result["selected_area"]
    pairs = []
    for name, rows in by_area.items():
        if (area and name != area) or not rows:
            continue
        before = _year_ago(rows, str(rows[-1][0]))
        if before:
            pairs.append((name, before, (str(rows[-1][0]), float(rows[-1][1]))))
    if not pairs:
        where = f"{area} mahallasi" if area else "mahallalar"
        result["missing"].append(f"{where} bo'yicha bir yil oldingi {LABELS[key]} hisoboti yo'q")
        result["speech"] = (
            f"Solishtirib bo'lmaydi: {where} bo'yicha bir yil oldingi {LABELS[key]} "
            "hisoboti Hamrohda yo'q. Taxminiy taqqoslash qilmayman."
        )
        return
    _sources(result, indicators.get(key) or {})
    result["verified"] = True
    pairs.sort(key=lambda p: -(p[2][1] - p[1][1]))
    result["data"] = {"pairs": [{"area": a, "before": b, "after": c} for a, b, c in pairs]}
    rose = [p for p in pairs if p[2][1] > p[1][1]]
    lines = [
        f"Xulosa: {len(pairs)} ta mahalla bo'yicha bir yil oldingi hisobot bor; "
        f"{len(rose)} tasida {LABELS[key]} oshgan."
    ]
    lines += [
        f"{a}: {_value(key, b[1])} ({b[0]}) → {_value(key, c[1])} ({c[0]})" for a, b, c in pairs[:5]
    ]
    lines.append("Manba: " + (", ".join(result["sources"]) or "import qilingan hisobotlar") + ".")
    result["speech"] = "\n".join(lines)


def _forecast(result, indicators, series, overview, today) -> None:  # type: ignore[no-untyped-def]
    key = result["indicator"] or "unemployment"
    top = (indicators.get(key) or {}).get("max") or {}
    area = result["selected_area"] or top.get("area")
    rows = (series.get(key) or {}).get(area or "", [])
    result["selected_area"] = area
    result["data"] = {"observations": len(rows)}
    found = projection.project(rows, percent=key in PERCENT)
    if found is None:
        result["missing"].append(
            f"Prognoz uchun kamida {projection.MIN_REPORTS} ta sanali hisobot "
            f"({projection.MIN_SPAN_DAYS} kundan uzoq davrda) kerak, "
            f"{area or 'mahalla'} uchun {len(rows)} ta bor"
        )
        result["speech"] = "Prognoz qilib bo'lmaydi: " + result["missing"][0] + "."
        return
    # The reports are confirmed; the forecast made from them is not a fact.
    result["verified"] = False
    _sources(result, indicators.get(key) or {})
    result["data"] = {"forecast": found.as_dict()}
    name = LABELS.get(key, key)
    words = [
        f"{area}: {name} {_value(key, found.latest)} ({found.latest_day}).",
        f"{found.day} uchun taxmin — {_value(key, found.value)}",
    ]
    if found.low is not None and found.high is not None and found.high > found.low:
        words[-1] += f", 80% oraliq {_fmt(found.low)}–{_fmt(found.high)}."
    elif found.low is not None:
        words[-1] += "; o'tgan hisobotlardagi sinovda xato bo'lmagan."
    else:
        words[-1] += "; ishonch oralig'ini hisoblash uchun tarix yetarli emas."
    if found.checks:
        words.append(
            f"Orqaga sinov: {found.checks} ta o'tgan hisobotda o'rtacha xato "
            f'{_fmt(found.mae or 0)} punkt ("o\'zgarmaydi" taxminida {_fmt(found.naive_mae or 0)}).'
        )
    level = {"low": "past", "medium": "o'rta", "high": "yuqori"}[found.confidence]
    words.append(f"Ishonch: {level} — {found.reason}.")
    if found.mixed:
        words.append("Yo'nalish o'zgarib turgan.")
    words.append("Bu prognoz, rasmiy raqam emas.")
    result["speech"] = " ".join(words)
    if found.confidence == "low":
        result["missing"].append("Ishonchli prognoz uchun ko'proq sanali hisobot kerak")


def _simulate(result: dict[str, Any], text: str) -> dict[str, Any]:
    budget = budget_millions(text)
    if budget is None:
        result["missing"].append("Budjet miqdori aytilmagan")
        result["speech"] = "Ssenariy oynasini ochdim. Budjet miqdorini ayting yoki kiriting."
        return result
    rows = scenarios(budget, DEFAULT_JOB_COST_MLN, DEFAULT_RESERVE_PERCENT)
    result["data"] = {
        "budget_mln": budget,
        "job_cost_mln": DEFAULT_JOB_COST_MLN,
        "reserve_percent": DEFAULT_RESERVE_PERCENT,
        "scenarios": rows,
        "assumptions": ["job_cost_mln", "reserve_percent"],
    }
    result["missing"].append("Bitta ish o'rni narxi va zaxira — shartli qiymatlar, real smeta emas")
    base = rows[1]
    result["speech"] = (
        f"Ssenariy: {_fmt(budget)} mln so'm, {_fmt(DEFAULT_RESERVE_PERCENT)}% zaxira ayirilganda "
        f"bitta ish o'rni {_fmt(DEFAULT_JOB_COST_MLN)} mln bo'lsa — "
        f"taxminan {base['jobs']} ta ish o'rni "
        f"(narx ±20%: {rows[0]['jobs']}–{rows[2]['jobs']}). Bu shartli hisob, kafolat emas: "
        "real narx va zaxirani ekranda kiriting."
    )
    result["follow_up_actions"] = ["edit_assumptions"]
    return result
