# Prognoz va ssenariy: tekshirilgan, oraliqli, halol ishonch bilan (4-bosqich)

## Prognoz (mahalla ko'rsatkichi, 30 kun oldinga)

Usul ataylab oddiy va ekranda ham, ovozda ham bir xil ishlaydi (`apps/api/src/ezo_api/twin/forecast.py` va `apps/web/components/robot/atlas-model.ts`):

1. **Hisobotlar.** Sanali hisobotlar olinadi: kuniga bittadan, eng oxirgi 12 tasi. Foiz ko'rsatkichlari 0–100 oralig'ida bo'lishi kerak.
2. **Shartlar.** Kamida 4 ta hisobot kerak, va ular 30 kundan uzoq davrni qamrashi kerak. Aks holda prognoz qilinmaydi va nima yetishmasligi aytiladi.
3. **Taxmin.** Har ikki hisobot orasidagi 30 kunlik o'zgarishlarning medianasi (Theil–Sen) oxirgi qiymatga qo'shiladi.
4. **Orqaga sinov (backtest).** O'tgan har bir hisobot o'zidan oldingi hisobotlar asosida taxmin qilinadi va haqiqiy qiymat bilan solishtiriladi. Natija eng oddiy taxmin — "o'zgarmaydi" (oxirgi qiymat) — bilan ham solishtiriladi.
5. **80% oraliq.** Orqaga sinov xatolarining 80-foizligidan olinadi. Hisobotlar 30 kundan tez-tez kelgan bo'lsa, oraliq √(30/odatiy oraliq) ga kengaytiriladi. 3 tadan kam sinov bo'lsa, oraliq **berilmaydi**.
6. **Ishonch:**
   - **past:** 3 tadan kam sinov bor, yoki usul "o'zgarmaydi" taxminidan aniqroq bo'lmagan;
   - **o'rta:** "o'zgarmaydi" taxminidan aniqroq;
   - **yuqori:** kamida 6 ta sinov, xato oddiy taxmindan kamida 2 baravar kichik, oraliq 2 punktdan tor.

Ovozda tartib quyidagicha: hozirgi qiymat va sanasi → taxmin va oraliq → orqaga sinov xatosi → ishonch va uning sababi → "Bu prognoz, rasmiy raqam emas." Tuzilgan natijada `verified: false` bo'ladi: hisobotlar tasdiqlangan, lekin ulardan chiqarilgan prognoz fakt emas.

## Ssenariy (budjet → ish o'rni)

- Ish o'rni narxi va zaxira foizi **shartli**: standart qiymatlari 50 mln va 10%. Ular ekranda o'zgartiriladi.
- Hisob uchta variantda (±20% narx) beriladi.
- Natija "shartli hisob, kafolat emas" deb yoziladi va aytiladi (`verified: false`, `assumptions`).

## Testlar

Mock/unit testlar:
- API: `tests/unit/test_twin_forecast.py` — 9 ta test.
- Web: `atlas-model.test.ts` — xuddi shu qatorlar bo'yicha bir xil raqamlar chiqadi.

Haqiqiy hisobotlar bo'yicha aniqlik: **BLOCKED.** Production bazasidagi mahalla hisobotlariga sandboxdan kirish yo'q. Ular kiritilgach, orqaga sinov natijasini har bir prognoz o'zi ko'rsatadi.
