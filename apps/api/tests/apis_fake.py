"""A fake internet for the data adapters (ezo_api.apis): one realistic answer per provider,
keyed by host and path, plus helpers to make any provider time out, rate-limit or misbehave."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from ezo_api.apis.catalog import ADAPTERS
from ezo_api.apis.core import ApiConfig, ApiHub

JSON = "application/json"

FULL_CONFIG = ApiConfig(
    contact="ops@example.org",
    commercial_mode=False,
    keys={
        "OPENAQ_API_KEY": "test-openaq",
        "OPENALEX_API_KEY": "test-openalex",
        "GEONAMES_USERNAME": "test-geonames",
        "OPEN_SKY_CLIENT_ID": "test-client",
        "OPEN_SKY_CLIENT_SECRET": "test-secret",
        "COMTRADE_API_KEY": "test-comtrade",
        "EZO_GITHUB_TOKEN": "test-github",
    },
    base_urls={"nominatim": "https://nominatim.example.org", "osrm": "https://osrm.example.org"},
)
"""Every source switched on (as if the owner set every variable)."""

MET_SERIES = [
    {
        "time": f"2026-12-05T{h:02d}:00:00Z",
        "data": {
            "instant": {
                "details": {
                    "air_temperature": t,
                    "relative_humidity": 81.0,
                    "wind_speed": 2.0,
                }
            },
            "next_1_hours": {
                "summary": {"symbol_code": "lightsnow"},
                "details": {"precipitation_amount": 0.3},
            },
        },
    }
    for h, t in ((7, -1.4), (8, -0.5), (9, 0.4), (10, 1.6))
] + [
    {
        "time": "2026-12-06T06:00:00Z",
        "data": {
            "instant": {"details": {"air_temperature": 3.5, "wind_speed": 4.0}},
            "next_6_hours": {
                "summary": {"symbol_code": "partlycloudy_day"},
                "details": {"precipitation_amount": 0.0},
            },
        },
    }
]

ARXIV = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2401.00001v1</id>
    <published>2024-01-01T00:00:00Z</published>
    <title>Irrigation  efficiency in Central Asia</title>
    <summary>We study water use.</summary>
    <author><name>A. Karimov</name></author>
  </entry>
</feed>"""

ARXIV_XXE = b"""<?xml version="1.0"?>
<!DOCTYPE feed [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>
<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>&xxe;</title></entry></feed>"""


def forecast_body(temp: float = 0.2, code: int = 73) -> dict[str, Any]:
    days = [f"2026-12-{d:02d}" for d in range(5, 12)]
    return {
        "latitude": 41.3,
        "longitude": 69.28,
        "timezone": "Asia/Tashkent",
        "current": {
            "time": "2026-12-05T12:15",
            "temperature_2m": temp,
            "apparent_temperature": -3.06,
            "relative_humidity_2m": 88,
            "precipitation": 0.4,
            "weather_code": code,
            "wind_speed_10m": 2.5,
        },
        "daily": {
            "time": days,
            "weather_code": [73, 3, 0, 61, 2, 1, 0],
            "temperature_2m_max": [3.1, 5.0, 7.2, 6.0, 4.4, 3.3, 2.0],
            "temperature_2m_min": [-2.0, -0.04, 1.0, 2.0, -1.0, -3.0, -4.0],
            "precipitation_probability_max": [80, 10, 0, 65, 5, 0, 0],
            "precipitation_sum": [3.2, 0.0, 0.0, 4.1, 0.0, 0.0, 0.0],
            "wind_speed_10m_max": [12.0, 8.0, 6.5, 15.0, 9.0, 7.0, 5.0],
        },
    }


def _cbu_row(code: str, rate: str, nominal: str = "1") -> dict[str, Any]:
    return {
        "Ccy": code,
        "CcyNm_UZ": {"USD": "AQSH dollari", "EUR": "EVRO", "RUB": "Rossiya rubli"}[code],
        "Nominal": nominal,
        "Rate": rate,
        "Diff": "-5.10",
        "Date": "05.12.2026",
    }


def _wikipedia(request: httpx.Request) -> Any:
    if request.url.params.get("list") == "search":
        return {"query": {"search": [{"title": "Navoiy"}, {"title": "Navoiy viloyati"}]}}
    return {"query": {"pages": {"1": {"extract": "Navoiy — O'zbekistondagi shahar."}}}}


def _openaq(request: httpx.Request) -> Any:
    if request.url.path.endswith("/latest"):
        return {
            "results": [
                {"sensorsId": 11, "value": 38.0, "datetime": {"utc": "2026-12-05T06:00:00Z"}}
            ]
        }
    return {
        "results": [
            {
                "id": 7,
                "name": "Tashkent US Embassy",
                "locality": "Tashkent",
                "distance": 4200.0,
                "sensors": [{"id": 11, "parameter": {"name": "pm25", "units": "µg/m³"}}],
            }
        ]
    }


ROUTES: dict[tuple[str, str], Any] = {
    ("cbu.uz", "/uz/arkhiv-kursov-valyut/json/"): [
        _cbu_row("USD", "12750.42"),
        _cbu_row("EUR", "13850.10"),
        _cbu_row("RUB", "140.5"),
    ],
    ("cbu.uz", "/ru/arkhiv-kursov-valyut/json/USD/2026-11-01/"): [_cbu_row("USD", "12600.00")],
    ("api.frankfurter.dev", "/v1/latest"): {
        "base": "USD",
        "date": "2026-12-04",
        "rates": {"EUR": 0.92},
    },
    ("api.worldbank.org", "/v2/country/UZB/indicator/SP.POP.TOTL"): [
        {"page": 1},
        [
            {
                "country": {"value": "Uzbekistan"},
                "indicator": {"value": "Population, total"},
                "date": "2025",
                "value": 37000000,
                "unit": "",
            },
            {"date": "2024", "value": 36400000},
        ],
    ],
    ("comtradeapi.un.org", "/data/v1/get/C/A/HS"): {
        "data": [
            {
                "reporterDesc": "Uzbekistan",
                "flowDesc": "Export",
                "partnerDesc": "World",
                "period": 2025,
                "primaryValue": 26900000000,
            }
        ]
    },
    ("comtradeapi.un.org", "/public/v1/preview/C/A/HS"): {
        "data": [{"reporterDesc": "Uzbekistan", "period": 2025, "primaryValue": 1}]
    },
    ("api.met.no", "/weatherapi/locationforecast/2.0/compact"): {
        "properties": {"meta": {"updated_at": "2026-12-05T06:30:00Z"}, "timeseries": MET_SERIES}
    },
    ("api.open-meteo.com", "/v1/forecast"): forecast_body(),
    ("archive-api.open-meteo.com", "/v1/archive"): {
        "daily": {
            "time": ["2025-01-10"],
            "temperature_2m_max": [4.0],
            "temperature_2m_min": [-3.5],
            "precipitation_sum": [0.0],
        },
        "daily_units": {"temperature_2m_max": "°C"},
    },
    ("air-quality-api.open-meteo.com", "/v1/air-quality"): {
        "current": {"time": "2026-12-05T12:00", "pm2_5": 41.2, "pm10": 60.0, "us_aqi": 114},
        "current_units": {"pm2_5": "μg/m³", "us_aqi": "USAQI"},
    },
    ("api.openaq.org", "/v3/locations"): _openaq,
    ("api.openaq.org", "/v3/locations/7/latest"): _openaq,
    ("earthquake.usgs.gov", "/fdsnws/event/1/query"): {
        "type": "FeatureCollection",
        "features": [
            {
                "properties": {
                    "mag": 4.6,
                    "place": "45 km SW of Namangan, Uzbekistan",
                    "time": 1764900000000,
                    "url": "https://earthquake.usgs.gov/earthquakes/eventpage/x",
                },
                "geometry": {"coordinates": [71.2, 40.7, 10.0]},
            }
        ],
    },
    ("eonet.gsfc.nasa.gov", "/api/v3/events"): {
        "events": [
            {
                "title": "Wildfire in Kazakhstan",
                "categories": [{"title": "Wildfires"}],
                "geometry": [{"date": "2026-12-01T00:00:00Z", "coordinates": [70.0, 45.0]}],
            }
        ]
    },
    ("power.larc.nasa.gov", "/api/temporal/daily/point"): {
        "header": {"fill_value": -999.0},
        "properties": {
            "parameter": {
                "ALLSKY_SFC_SW_DWN": {"20261125": 2.1, "20261126": -999.0},
                "T2M": {"20261125": 1.5},
            }
        },
        "parameters": {"ALLSKY_SFC_SW_DWN": {"units": "kW-hr/m^2/day"}, "T2M": {"units": "C"}},
    },
    ("api.gdeltproject.org", "/api/v2/doc/doc"): {
        "articles": [
            {
                "title": "Uzbekistan opens new water project",
                "url": "https://news.example.uz/a",
                "domain": "news.example.uz",
                "language": "English",
                "seendate": "20261205T080000Z",
            }
        ]
    },
    ("uz.wikipedia.org", "/w/api.php"): _wikipedia,
    ("en.wikipedia.org", "/w/api.php"): _wikipedia,
    ("www.wikidata.org", "/w/api.php"): {
        "search": [{"id": "Q185110", "label": "Navoiy", "description": "city in Uzbekistan"}]
    },
    ("api.openalex.org", "/works"): {
        "meta": {"count": 120},
        "results": [
            {
                "display_name": "Irrigation in Uzbekistan",
                "publication_year": 2023,
                "doi": "https://doi.org/10.1/abc",
                "cited_by_count": 12,
                "primary_location": {"source": {"display_name": "Water Journal"}},
                "authorships": [{"author": {"display_name": "B. Tursunov"}}],
            }
        ],
    },
    ("api.crossref.org", "/works"): {
        "status": "ok",
        "message": {
            "items": [
                {
                    "title": ["Irrigation in Uzbekistan"],
                    "DOI": "10.1/abc",
                    "issued": {"date-parts": [[2023, 5]]},
                    "container-title": ["Water Journal"],
                    "author": [{"given": "B.", "family": "Tursunov"}],
                }
            ]
        },
    },
    ("export.arxiv.org", "/api/query"): ARXIV,
    ("openlibrary.org", "/search.json"): {
        "numFound": 3,
        "docs": [
            {
                "title": "Xamsa",
                "author_name": ["Alisher Navoiy"],
                "first_publish_year": 1485,
                "key": "/works/OL1W",
            }
        ],
    },
    ("world.openfoodfacts.org", "/api/v2/product/3017620422003.json"): {
        "status": 1,
        "product": {"product_name": "Nutella", "brands": "Ferrero"},
    },
    ("api.github.com", "/search/repositories"): {
        "total_count": 1,
        "items": [
            {
                "full_name": "example/uzbek-nlp",
                "html_url": "https://github.com/example/uzbek-nlp",
                "stargazers_count": 120,
                "language": "Python",
                "description": "Uzbek NLP tools",
                "updated_at": "2026-11-01T00:00:00Z",
            }
        ],
    },
    ("nominatim.example.org", "/search"): [
        {"display_name": "Navoiy, O'zbekiston", "lat": "40.0844", "lon": "65.3792", "type": "city"}
    ],
    ("geocoding-api.open-meteo.com", "/v1/search"): {
        "results": [
            {
                "name": "Navoiy",
                "latitude": 40.0844,
                "longitude": 65.3792,
                "country": "O'zbekiston",
                "admin1": "Navoiy",
            }
        ]
    },
    ("secure.geonames.org", "/searchJSON"): {
        "geonames": [
            {"name": "Navoiy", "lat": "40.08", "lng": "65.37", "countryName": "Uzbekistan"}
        ]
    },
    ("overpass-api.de", "/api/interpreter"): {
        "elements": [
            {
                "lat": 41.31,
                "lon": 69.28,
                "tags": {"name": "Shahar shifoxonasi", "amenity": "hospital"},
            }
        ]
    },
    ("osrm.example.org", "/route/v1/driving/69.27970,41.31110;66.95970,39.65420"): {
        "code": "Ok",
        "routes": [{"distance": 307400.0, "duration": 15000.0}],
    },
    ("auth.opensky-network.org", "/auth/realms/opensky-network/protocol/openid-connect/token"): {
        "access_token": "token-1"
    },
    ("opensky-network.org", "/api/states/all"): {
        "time": 1764900000,
        "states": [
            ["abc", "UZB101 ", "Uzbekistan", 0, 0, 69.3, 41.3, 10000.0, False],
            ["def", "TUR22 ", "Turkey", 0, 0, 69.0, 41.0, 11000.0, False],
            ["ghi", "UZB7 ", "Uzbekistan", 0, 0, 69.2, 41.2, 0.0, True],
        ],
    },
}

SAMPLE_ARGS: dict[str, dict[str, Any]] = {
    "cbu_rates": {"codes": ["USD"], "amount": "100"},
    "cbu_history": {"code": "USD", "day": "2026-11-01"},
    "fx_global": {"base": "USD", "symbols": ["EUR"], "amount": "10"},
    "worldbank": {"country": "UZB", "indicator": "SP.POP.TOTL"},
    "trade": {"flow": "X", "year": 2025},
    "weather_met": {"lat": 41.3111, "lon": 69.2797, "timezone": "Asia/Tashkent", "days": 2},
    "weather_open_meteo": {"lat": 41.3111, "lon": 69.2797, "timezone": "Asia/Tashkent"},
    "weather_archive": {"lat": 41.3, "lon": 69.3, "start": "2025-01-10", "end": "2025-01-10"},
    "air_quality_open_meteo": {"lat": 41.3, "lon": 69.3},
    "air_quality_openaq": {"lat": 41.3, "lon": 69.3},
    "earthquakes": {"lat": 41.3, "lon": 69.3},
    "natural_events": {},
    "solar_climate": {"lat": 41.3, "lon": 69.3},
    "news_search": {"q": "Uzbekistan water", "limit": 3},
    "wikipedia_search": {"q": "Navoiy", "lang": "uz", "limit": 2},
    "wikidata_search": {"q": "Navoiy", "limit": 1},
    "papers_openalex": {"q": "irrigation Uzbekistan", "limit": 2},
    "papers_crossref": {"q": "irrigation Uzbekistan", "limit": 2},
    "papers_arxiv": {"q": "irrigation", "limit": 2},
    "books": {"q": "Alisher Navoiy", "limit": 2},
    "geocode": {"q": "Navoiy", "limit": 1},
    "geocode_open_meteo": {"q": "Navoiy", "limit": 1},
    "geonames": {"q": "Navoiy", "limit": 1},
    "places": {"lat": 41.31, "lon": 69.28, "category": "hospital", "radius_m": 2000},
    "routes": {"from_lat": 41.3111, "from_lon": 69.2797, "to_lat": 39.6542, "to_lon": 66.9597},
    "flights": {"lamin": 40.3, "lomin": 68.3, "lamax": 42.3, "lomax": 70.3},
    "local_time": {"timezone": "America/New_York"},
    "food_product": {"code": "3017620422003"},
    "github_search": {"q": "uzbek nlp", "limit": 2},
}

NETWORKED = sorted(n for n, a in ADAPTERS.items() if a.run is not None and a.hosts)
"""Adapters that send requests (local_time computes the answer locally)."""


@dataclass
class FakeApis:
    routes: dict[tuple[str, str], Any] = field(default_factory=lambda: dict(ROUTES))
    requests: list[httpx.Request] = field(default_factory=list)
    override: dict[str, Callable[[httpx.Request], httpx.Response]] = field(default_factory=dict)
    """host → handler that replaces the normal answer (timeouts, 429, garbage, ...)."""

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        host = request.url.host
        if host in self.override:
            return self.override[host](request)
        body = self.routes.get((host, request.url.path))
        if callable(body):
            body = body(request)
        if body is None:
            return httpx.Response(404, headers={"content-type": "text/plain"}, content=b"nope")
        if isinstance(body, bytes):
            return httpx.Response(
                200, headers={"content-type": "application/atom+xml"}, content=body
            )
        return httpx.Response(
            200, headers={"content-type": JSON}, content=json.dumps(body).encode()
        )

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)

    def fail(self, host: str, handler: Callable[[httpx.Request], httpx.Response]) -> None:
        self.override[host] = handler

    def hosts_called(self) -> set[str]:
        return {r.url.host for r in self.requests}


def make_hub(
    fake: FakeApis, config: ApiConfig = FULL_CONFIG, slept: list[float] | None = None
) -> ApiHub:
    async def sleep(seconds: float) -> None:
        if slept is not None:
            slept.append(seconds)

    return ApiHub(config, ADAPTERS, transport=fake.transport(), sleep=sleep)
