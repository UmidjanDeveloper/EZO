"""Status of every data adapter in this installation.

    uv run python -m ezo_api.apis.report          # statuses from the environment (no network)
    uv run python -m ezo_api.apis.report --live   # also one real request per enabled adapter

Prints names of environment variables only, never their values.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import date, timedelta
from typing import Any

from ezo_api.apis.core import ApiHub
from ezo_api.apis.tool import build_hub
from ezo_api.settings import Settings

TASHKENT = {"lat": 41.3111, "lon": 69.2797}

SAMPLES: dict[str, dict[str, Any]] = {
    "cbu_rates": {"codes": ["USD"], "amount": "100"},
    "cbu_history": {"code": "USD", "day": (date.today() - timedelta(days=7)).isoformat()},
    "fx_global": {"base": "USD", "symbols": ["EUR"], "amount": "1"},
    "weather_met": {**TASHKENT, "timezone": "Asia/Tashkent", "days": 2},
    "weather_open_meteo": {**TASHKENT, "timezone": "Asia/Tashkent", "days": 2},
    "weather_archive": {
        **TASHKENT,
        "start": (date.today() - timedelta(days=10)).isoformat(),
        "end": (date.today() - timedelta(days=9)).isoformat(),
        "timezone": "Asia/Tashkent",
    },
    "air_quality_open_meteo": TASHKENT,
    "air_quality_openaq": TASHKENT,
    "earthquakes": {**TASHKENT, "radius_km": 500, "days": 30},
    "natural_events": {},
    "solar_climate": TASHKENT,
    "news_search": {"q": "Uzbekistan", "limit": 3},
    "wikipedia_search": {"q": "Navoiy", "lang": "uz", "limit": 1},
    "wikidata_search": {"q": "Navoiy", "limit": 1},
    "papers_openalex": {"q": "irrigation Uzbekistan", "limit": 2},
    "papers_crossref": {"q": "irrigation Uzbekistan", "limit": 2},
    "papers_arxiv": {"q": "irrigation", "limit": 2},
    "books": {"q": "Alisher Navoiy", "limit": 2},
    "geocode": {"q": "Navoiy", "limit": 1},
    "geocode_open_meteo": {"q": "Navoiy", "limit": 1},
    "geonames": {"q": "Navoiy", "limit": 1},
    "places": {**TASHKENT, "category": "hospital", "radius_m": 2000},
    "routes": {"from_lat": 41.3111, "from_lon": 69.2797, "to_lat": 39.6542, "to_lon": 66.9597},
    "flights": {"lamin": 40.3, "lomin": 68.3, "lamax": 42.3, "lomax": 70.3},
    "local_time": {"timezone": "Asia/Tashkent"},
    "worldbank": {"country": "UZB", "indicator": "SP.POP.TOTL"},
    "trade": {"flow": "X", "year": date.today().year - 2},
    "food_product": {"code": "3017620422003"},
    "github_search": {"q": "uzbek language", "limit": 2},
}


def table(hub: ApiHub) -> list[tuple[str, str, str, str, str]]:
    rows: list[tuple[str, str, str, str, str]] = []
    for name, adapter in sorted(hub.adapters.items()):
        status, why = hub.status(name)
        env = ", ".join(adapter.env) or "-"
        rows.append((name, adapter.provider, status, env, why or adapter.license))
    return rows


async def smoke(hub: ApiHub) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    for name in sorted(hub.adapters):
        if not hub.enabled(name) or name not in SAMPLES:
            continue
        result = await hub.call(name, SAMPLES[name])
        results.append(
            (name, "ok" if result.ok else f"{result.error_code}: {result.error_message[:80]}")
        )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--live", action="store_true", help="one real request per adapter")
    args = parser.parse_args(argv)
    hub = build_hub(Settings())
    for name, provider, status, env, why in table(hub):
        print(f"{name:24} {provider:14} {status:19} {env:42} {why}")
    if args.live:
        print()
        failed = 0
        for name, outcome in asyncio.run(smoke(hub)):
            failed += outcome != "ok"
            print(f"{name:24} {outcome}")
        return 1 if failed else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
