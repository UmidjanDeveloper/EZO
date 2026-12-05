# EZO ochiq ma'lumot API'lari: integratsiya hisoboti

EZO endi savolga qarab kerakli ochiq ma'lumot manbasini o'zi tanlaydi va javobni o'sha manbaning
raqamlaridan beradi. Masalan:

- valyuta kursi: Markaziy bank;
- ob-havo: MET Norway yoki Open-Meteo;
- aholi va statistika: Jahon banki;
- zilzilalar: USGS;
- yangiliklar: GDELT;
- ilmiy maqolalar: OpenAlex, Crossref yoki arXiv;
- vaqt mintaqasi: IANA.

Javobda manba, sana va o'lchov birligi ko'rsatiladi. Manba javob bermasa, EZO raqamni taxmin
qilmaydi.

## Qanday ishlaydi

| Qism | Fayl | Vazifasi |
| --- | --- | --- |
| HTTP mijoz | `apps/api/src/ezo_api/apis/core.py` | Faqat ro'yxatdagi (allowlist) HTTPS hostlarga so'rov yuboradi. Qayta yo'naltirishlar (redirect) ham shu ro'yxat bo'yicha tekshiriladi. Kalit faqat o'z hostiga yuboriladi. |
| Adapterlar | `apps/api/src/ezo_api/apis/catalog.py` | Har bir provayder uchun alohida adapter: argumentlari tiplangan, javobi bir xil shaklda. |
| Tanlovchi | `apps/api/src/ezo_api/apis/router.py` | Savolni tahlil qilib, kerakli manbalarni zanjir tartibida tanlaydi (bitta savolga ko'pi bilan 3 ta). |
| Asboblar | `apps/api/src/ezo_api/apis/tool.py` | Har bir adapter EZO'ning asboblar ro'yxatida (ToolRegistry) ro'yxatdan o'tadi va har bir chaqiruv `ToolCall` sifatida yoziladi. |
| Hisobot | `apps/api/src/ezo_api/apis/report.py` | Barcha manbalarning holatini ko'rsatadi. |

HTTP mijoz quyidagilarni ham ta'minlaydi:

- Kutish vaqti 15 soniya, javob hajmi 2 MB gacha.
- Har bir provayderga so'rovlar orasida tanaffus qilinadi.
- 429 javobida `Retry-After` hurmat qilinadi: 5 soniyagacha bo'lsa bir marta kutib qayta uriniladi, undan uzoq bo'lsa provayder vaqtincha to'xtatiladi.
- 5xx xatolarida 2 marta qayta uriniladi. 401/403 va kutish vaqti tugaganda qayta urinilmaydi: suhbat uzoq kutib qolmasligi uchun.
- arXiv XML javobi `defusedxml` bilan o'qiladi, tashqi entity'lar rad etiladi.

Har bir natija bir xil shaklda qaytadi:

```
ok, provider, tool, retrieved_at, data_as_of, source_url, data, units, warnings, cached
```

Xatoda esa `error.code` va `retryable` qaytadi. `error.code` qiymatlari:

- `AUTH_REQUIRED`
- `RATE_LIMITED`
- `UNAVAILABLE`
- `NO_DATA`
- `POLICY_DISABLED`
- `INVALID_INPUT`

Javoblar keshlanadi:

| Ma'lumot | Kesh muddati |
| --- | --- |
| Ob-havo | 30 daqiqa |
| Valyuta kursi (Markaziy bank) | 1 soat |
| Yangiliklar | 15 daqiqa |
| Statistika va geografiya | 24 soat |

Agar provayder `Expires` sarlavhasini yuborsa, o'sha muddat ustun turadi.

Model "tashqi ma'lumot" blokini faqat ma'lumot sifatida o'qiydi. Undagi yangilik sarlavhalari,
maqola annotatsiyalari va repozitoriy tavsiflaridagi buyruqlarga amal qilinmaydi.

## Holatlar (sozlamasiz, standart holat)

| Asbob | Provayder | Holat | Env nomi | Litsenziya |
| --- | --- | --- | --- | --- |
| `cbu_rates` | Markaziy bank | enabled | — | CBU, ochiq |
| `cbu_history` | Markaziy bank | enabled | — | CBU, ochiq |
| `fx_global` | Frankfurter (ECB) | enabled | — | ECB rasmiy kurslari |
| `worldbank` | Jahon banki | enabled | — | CC BY 4.0 |
| `trade` | UN Comtrade | enabled (kalitsiz "preview" rejimi) | COMTRADE_API_KEY (ixtiyoriy) | UN Comtrade |
| `earthquakes` | USGS | enabled | — | public domain |
| `natural_events` | NASA EONET | enabled | — | public domain |
| `solar_climate` | NASA POWER | enabled | — | public domain |
| `news_search` | GDELT | enabled | — | GDELT, ochiq |
| `papers_openalex` | OpenAlex | enabled | OPENALEX_API_KEY (ixtiyoriy) | CC0 |
| `papers_arxiv` | arXiv | enabled | — | CC0 metadata |
| `github_search` | GitHub | enabled | EZO_GITHUB_TOKEN (ixtiyoriy) | GitHub API shartlari |
| `places` | Overpass (OSM) | enabled | — | ODbL |
| `local_time` | IANA tz (lokal hisoblanadi) | enabled | — | public domain |
| `uz_law` | LEX.UZ | enabled (mavjud LEX.UZ moduli orqali) | — | — |
| `weather_met` | MET Norway | needs_key | EZO_API_CONTACT | CC BY 4.0 |
| `wikipedia_search` | Wikipedia | needs_key | EZO_API_CONTACT | CC BY-SA 4.0 |
| `wikidata_search` | Wikidata | needs_key | EZO_API_CONTACT | CC0 |
| `papers_crossref` | Crossref | needs_key | EZO_API_CONTACT | CC0 |
| `books` | Open Library | needs_key | EZO_API_CONTACT | CC0/ODbL |
| `food_product` | Open Food Facts | needs_key | EZO_API_CONTACT | ODbL |
| `air_quality_openaq` | OpenAQ | needs_key | OPENAQ_API_KEY | CC BY 4.0 |
| `geonames` | GeoNames | needs_key | GEONAMES_USERNAME | CC BY 4.0 |
| `weather_open_meteo` | Open-Meteo | policy_disabled | EZO_COMMERCIAL_MODE / EZO_OPEN_METEO_BASE_URL | CC BY 4.0, bepul faqat notijorat |
| `weather_archive` | Open-Meteo | policy_disabled | EZO_COMMERCIAL_MODE / EZO_OPEN_METEO_BASE_URL | xuddi shu |
| `air_quality_open_meteo` | Open-Meteo | policy_disabled | EZO_COMMERCIAL_MODE / EZO_OPEN_METEO_BASE_URL | xuddi shu |
| `geocode_open_meteo` | Open-Meteo | policy_disabled | EZO_COMMERCIAL_MODE / EZO_OPEN_METEO_BASE_URL | xuddi shu |
| `flights` | OpenSky | policy_disabled | EZO_COMMERCIAL_MODE (+ OPEN_SKY_CLIENT_ID/SECRET) | faqat notijorat |
| `routes` | OSRM | policy_disabled | EZO_OSRM_BASE_URL (yoki notijorat rejim) | ODbL |
| `geocode` | Nominatim | policy_disabled | EZO_NOMINATIM_BASE_URL | ODbL |
| `siat_indicator` | stat.uz (SIAT) | needs_verification | — | Rasmiy URL va indikator ID'lari tasdiqlanmagan |
| `uz_open_data` | data.egov.uz | needs_verification | — | Rasmiy eksport/API tasdiqlanmagan |
| `uz_meteo` | O'zgidromet | needs_verification | — | Kirish shartlari tasdiqlanmagan |
| `imf` | IMF | needs_verification | — | Joriy SDMX API tasdiqlanmagan; eski manzil taxmin qilinmadi |

Hech bir adapter pullik emas. `EZO_ALLOW_PAID=false` turgan ekan, pullik manba umuman ishlatilmaydi.

## Egasi qaror qiladigan ikki narsa

1. **`EZO_API_CONTACT`**: EZO operatorining e-pochtasi yoki sayti. U so'rovlarning User-Agent
   sarlavhasiga qo'yiladi. MET Norway ob-havosi, Wikipedia, Wikidata, Crossref, Open Library va
   Open Food Facts shusiz ishlamaydi. EZO bu manzilni o'zi o'ylab topmaydi.
2. **`EZO_COMMERCIAL_MODE`**: standart qiymati `true`. Bu rejimda faqat notijorat foydalanish
   uchun bepul bo'lgan manbalar o'chiq turadi: ochiq Open-Meteo serverlari va OpenSky.
   - Agar EZO haqiqatan notijorat maqsadda ishlatilsa, `false` qo'yish mumkin. Shunda Open-Meteo
     ob-havosi, ob-havo arxivi, havo sifati va OSRM yo'nalishlari yoqiladi.
   - Bu litsenziya bo'yicha qaror, uni egasi qabul qiladi.

## Ishga tushirish

```bash
cd apps/api
uv run python -m ezo_api.apis.report          # holatlar (tarmoqsiz, faqat env nomlari)
uv run python -m ezo_api.apis.report --live   # har bir yoqilgan manbaga bitta haqiqiy so'rov
uv run pytest tests/unit/test_apis_core.py tests/unit/test_apis_adapters.py \
  tests/unit/test_apis_router.py tests/unit/test_weather.py \
  tests/integration/test_live_data_chat.py tests/integration/test_weather_chat.py
```

## Env nomlari

Barcha env nomlari `.env.example` faylida, bo'sh qiymat bilan:

- `EZO_API_CONTACT`
- `EZO_COMMERCIAL_MODE=true`
- `EZO_ALLOW_PAID=false`
- `OPENAQ_API_KEY`
- `OPENALEX_API_KEY`
- `GEONAMES_USERNAME`
- `OPEN_SKY_CLIENT_ID`
- `OPEN_SKY_CLIENT_SECRET`
- `COMTRADE_API_KEY`
- GitHub qidiruvi mavjud `EZO_GITHUB_TOKEN` nomini ishlatadi. Umumiy `GITHUB_TOKEN` ataylab o'qilmaydi: serverda u boshqa maqsadda bo'lishi mumkin va bepul-beta himoyasini buzadi.
- `EZO_NOMINATIM_BASE_URL`
- `EZO_OSRM_BASE_URL`
- `EZO_OPEN_METEO_BASE_URL`
- `EZO_WEATHER_PLACE`

## Testlar

Har bir adapter uchun quyidagi holatlar tekshiriladi:

- soxta muvaffaqiyatli javob;
- kutish vaqti tugashi (timeout);
- 429 javobi;
- buzuq yoki noto'g'ri shakldagi javob;
- kalit yo'qligi;
- tijorat rejimi siyosati.

HTTP mijoz uchun quyidagilar tekshiriladi:

- allowlist'dan tashqariga redirect qilinmasligi;
- HTTP'ga o'tishning rad etilishi;
- kalitning boshqa hostga yuborilmasligi;
- kesh;
- `Expires` sarlavhasi;
- 401 da qayta urinilmasligi;
- `Retry-After`;
- 5xx dan keyin tiklanish;
- hajm cheklovi;
- tanaffus (pacing);
- zaxira zanjiri (fallback).

To'liq chat orqali (E2E) quyidagi savollar tekshirildi:

- Toshkentdagi ob-havo;
- 100 USD necha so'm;
- O'zbekiston aholisi va statistik yil;
- maqola qidirish;
- umumiy yangiliklar;
- vaqt mintaqasi;
- zilzilalar.

Oddiy suhbatda ("Salom") hech qanday API chaqirilmasligi ham tekshirildi.

## Cheklovlar

- Bu muhitdan haqiqiy tashqi hostlarga chiqib bo'lmaydi (proxy 403 qaytaradi), shuning uchun
  barcha testlar soxta (mock) javoblar bilan o'tkazildi. Haqiqiy tekshiruvni deploy'dan keyin
  `--live` buyrug'i bilan qilish kerak.
- "Ilmiy maqolalar top" kabi so'rovlar avvalgidek akademik agentga boradi: u OpenAlex orqali
  ishlaydi va natijani fayl qilib beradi. Yangi tanlovchi faqat qolgan maqola savollariga
  javob beradi.
