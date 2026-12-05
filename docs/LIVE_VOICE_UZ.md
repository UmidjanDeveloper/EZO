# EZO bilan jonli suhbat (gapni bo'lish mumkin)

EZO endi odam bilan gaplashgandek gaplashadi:

- siz gapirasiz → EZO darhol eshitadi (yozib, keyin yuborish yo'q);
- EZO gapirayotganda gapirsangiz → **EZO shu zahoti to'xtaydi** va sizni tinglaydi;
- o'zbekcha birinchi til: shevalar (Xatirchi, Navoiy, Samarqand) tushuniladi, rus yoki ingliz tilida gapirsangiz o'sha tilda javob beradi;
- ob-havo, valyuta, qonunlar, hujjatlar, xotira, vazifalar kabi savollarda jonli ovoz EZO'ning o'ziga murojaat qiladi (`ezo` asbobi). Javob oddiy chatdagi agentlar, bilim bazasi va ruxsatlar orqali olinadi va suhbat tarixiga yoziladi.

## Qanday ishlaydi

| Xizmat | Ulanish | Kalit |
|---|---|---|
| **Gemini Live** (asosiy) | Brauzer Google bilan WebSocket orqali gaplashadi. Server **bir martalik, qisqa muddatli token** beradi; ko'rsatma va asbob token ichida qulflangan | `GEMINI_API_KEY` |
| **OpenAI Realtime** (zaxira) | WebRTC. Brauzerning ulanish taklifi (SDP) server orqali yuboriladi | `OPENAI_API_KEY` |

API kalitlari brauzerga **hech qachon** chiqmaydi. Ovoz EZO serveridan o'tmaydi va saqlanmaydi; u to'g'ridan-to'g'ri tanlangan xizmatga boradi.

Gapni bo'lish:

- **OpenAI**: serverdagi `semantic_vad` + `interrupt_response`. Siz gapira boshlaganingizda OpenAI javobni bekor qiladi va navbatdagi ovozni tozalaydi.
- **Gemini**: EZO gapirayotganda mikrofon ovozi Gemini'ga yuborilmaydi, aks holda EZO o'z ovozini "foydalanuvchi" deb eshitib qoladi. Mikrofonda baland va davomli ovoz (~0,2 soniya) paydo bo'lsa, EZO ovozi darhol o'chadi. So'ng gapingizning boshi (~0,4 soniya) ham Gemini'ga yuboriladi va u javobni to'xtatadi.

Jonli ulanish ishlamasa (kalit yo'q, kvota tugagan, tarmoq), EZO buni ekranda aytadi va eski navbatma-navbat ovozli rejimga o'tadi. Bu rejimda ham kompyuterda EZO gapirayotganda gapirsangiz, u to'xtab tinglaydi. iPhone/iPad'da robotga bosib to'xtatiladi.

## Vercel'da yoqish

Vercel → EZO API loyihasi → Settings → Environment Variables:

| Nom | Qiymat |
|---|---|
| `GEMINI_API_KEY` | Google AI Studio kaliti. Uni o'zingiz kiritasiz, chatga yubormang |
| `EZO_REALTIME_PROVIDER` | ixtiyoriy: `auto` (odatiy: Gemini, keyin OpenAI), `gemini`, `openai` yoki `off` |
| `EZO_GEMINI_LIVE_MODEL` | bo'sh qoldiring: kalitingizda mavjud eng mos Live model o'zi tanlanadi |
| `EZO_GEMINI_LIVE_VOICE` | ixtiyoriy ovoz nomi (masalan `Puck`, `Kore`); bo'sh bo'lsa Gemini'ning odatiy ovozi |
| `EZO_REALTIME_MAX_MINUTES` | bitta suhbatning eng uzun vaqti (odatiy 15) |
| `EZO_REALTIME_SESSIONS_PER_DAY` | bir foydalanuvchi uchun kunlik yangi jonli suhbatlar soni (odatiy 60) |

Keyin **Redeploy** qiling. Ovozli rejimni ochganingizda tepada yashil **«Jonli»** belgisi chiqadi.

Faqat OpenAI ishlatmoqchi bo'lsangiz: `EZO_REALTIME_PROVIDER=openai`. Jonli ovozni butunlay o'chirish: `EZO_REALTIME_PROVIDER=off`. Bunda eski ovozli rejim qoladi.

## Narx (muhim)

Jonli ovoz **daqiqasiga pul to'lanadigan** xizmat: Gemini Live ham, OpenAI Realtime ham shunday. EZO xarajatni cheklaydi:

- bitta suhbat ko'pi bilan `EZO_REALTIME_MAX_MINUTES` daqiqa davom etadi;
- 3 daqiqa hech kim gapirmasa, suhbat avtomatik yopiladi;
- har foydalanuvchiga kuniga `EZO_REALTIME_SESSIONS_PER_DAY` ta yangi suhbat;
- robotni bosish yoki oynani yopish suhbatni ikkala tomonda ham tugatadi.

Google AI Studio'da kalit «Free tier» bo'lsa, Live API kvotasi kichik bo'lishi mumkin. Bepul darajadagi so'rovlarni Google mahsulotlarini yaxshilash uchun ishlatishi mumkin. Rasmiy ish uchun pullik darajani tanlash va shartlarni tekshirish tavsiya etiladi.

## Sozlamalar (foydalanuvchi uchun)

Ovozli rejim → ⚙️:

- **«Jonli suhbat (gapimni bo'lish mumkin)»**: yoqish yoki o'chirish (odatda yoqilgan);
- **til**: «Auto» tanlansa, o'zbekcha birinchi bo'ladi; `uz`, `en` yoki `ru` tanlansa, tanib olish shu tilga sozlanadi.

## Tekshiruv chegaralari

- Server: OpenAI/Gemini so'rovlarining shakli, imzolangan sessiya, `ezo` asbobi, limitlar va xatolar soxta provayder bilan tekshirilgan (`tests/unit/test_voice_realtime.py`, `tests/integration/test_realtime_voice.py`).
- Brauzer: Gemini Live haqiqiy Chromium'da tekshirildi (`tests/e2e/specs/voice-live.spec.ts`): ulanish, ovoz chiqishi, gapni bo'lish, asbob chaqiruvi va yopish. Google soketi va mikrofon soxta.
- Haqiqiy Gemini/OpenAI bilan, telefonda va xonada (aks-sado, shovqin) **sinalmagan**. Qurilish muhitidan bu xizmatlarga ulanib bo'lmaydi. Kalitni Vercel'ga qo'ygach, telefonda bir marta sinab ko'ring. Gapni bo'lish sezgirligi (`BARGE_IN_RMS`) haqiqiy qurilmada sozlanishi mumkin.
