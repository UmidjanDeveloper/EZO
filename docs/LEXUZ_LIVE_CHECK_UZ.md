# LEX.UZ — haqiqiy sayt bilan oxirigacha tekshiruv (2-bosqich)

Sana: 2026-12-16. Testlar haqiqiy **lex.uz** saytini Hamrohning odobli mijozi orqali o'qiydi: robots.txt ga amal qilinadi, so'rovlar orasida kamida 5 soniya. Model esa soxta (fake), shuning uchun testlar **manba zanjirini** isbotlaydi: savol → aktni topish → rasmiy sahifani o'qish → lex.uz ro'yxatidagi holat → moddaning aynan matni va havola. Haqiqiy modelning javob uslubini isbotlamaydi.

Ishga tushirish (CI'da o'tkazib yuboriladi):

```
cd apps/api && EZO_LIVE_LEXUZ=1 .venv/bin/python -m pytest tests/live -q -p no:cacheprovider
```

## Natija (haqiqiy lex.uz, 2026-12-16)

| Savol | Natija |
|---|---|
| "Mehnat kodeksining 131-moddasini aytib ber" | O'TDI: 131-modda aynan matni, `https://lex.uz/docs/<id>` havolasi, holat "in_force" |
| "Меҳнат кодексининг 131-моддаси нима дейди?" (kirill) | O'TDI |
| "Что говорит статья 131 Трудового кодекса?" (rus) | **Avval YIQILDI**, tuzatildi, endi O'TDI |
| "What does article 131 of the Labour Code say?" (ingliz) | **Avval YIQILDI**, tuzatildi, endi O'TDI |
| "Статья 47 Кодекса об административной ответственности" | **Avval YIQILDI**, tuzatildi, endi O'TDI |
| "Konstitutsiyaning 5-moddasini ko'rsat" | O'TDI: lex.uz/docs/6445145, "5-modda" qismi |
| "O'RQ-682 qonunining 1-moddasi" (raqam bo'yicha qidiruv) | O'TDI: ЎРҚ-682 topildi, 1-modda aynan |
| 1995 yilgi Mehnat kodeksi (lex.uz 142859) | O'TDI: holat "repealed" (lex.uz ro'yxatidagi belgi bo'yicha) |

## Topilgan va tuzatilgan xato

Rus va ingliz tilidagi kodeks nomlari ("Трудовой кодекс", "Labour Code", "Кодекс об административной ответственности") lex.uz qidiruviga xom holda ("статья 131 трудового кодекси") yuborilardi. lex.uz da kodekslar o'zbekcha nomlangani uchun hech narsa topilmasdi. Endi bunday nomlar o'zbekcha nomga aylantiriladi (Меҳнат, Оила, Солиқ, Фуқаролик, Жиноят, Жиноят-процессуал, Ер, Уй-жой, Божхона, Бюджет, Шаҳарсозлик, Маъмурий жавобгарлик тўғрисидаги кодекс) — `apps/api/src/ezo_api/official/lookup.py`.

## Mock va haqiqiy sinovlar

- **Mock/fixture:** `tests/integration/test_legal_research.py`, `test_official_sync.py`, `tests/unit/test_official_lookup.py` — 104 o'tdi.
- **Haqiqiy lex.uz:** `tests/live/test_lexuz_live.py` — 8/8 o'tdi (yuqoridagi jadval).
- **Haqiqiy model bilan javob sifati:** BLOCKED. Sandboxda production LLM kaliti yo'q.
- **987.uz da tekshiruv:** BLOCKED. Sandbox proxy'si 987.uz ga ruxsat bermaydi.
