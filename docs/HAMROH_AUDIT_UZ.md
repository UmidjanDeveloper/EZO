# Hamroh — audit va tuzatishlar (GPT PR #195–#198)

Sana: 2026-12-16. Audit qilingan production: `cc83f15`.

Belgilar: **WORKING** (ishlaydi, testlangan) · **PARTIAL** (qisman) · **BROKEN** (buzilgan) ·
**MISSING** (yo'q) · **UNVERIFIED** (real provayderda tekshirilmagan).

> Muhim: GPT keltirgan 337 web unit, 117 e2e, 17 voice API va 7/7 CI testlari **mock**
> asosida ishlaydi. Ular real Gemini Live, ElevenLabs yoki LEX.UZ ishlashini isbotlamaydi.
> Bu sandbox 987.uz ga ham, Google/ElevenLabs'ga ham chiqa olmaydi, shuning uchun jonli
> provayder qismi quyida **UNVERIFIED** deb yozilgan.

## 1. Live Talk routing (#198)

| Funksiya | #198 dan keyin | Hozir (1-bosqich) |
|---|---|---|
| "Raqamli egizakni ko'rsat", "3D kartani och", "Xaritani chiqar" (ovoz) | WORKING (mock) | WORKING (mock), UNVERIFIED (live) |
| Xuddi shu buyruq **matnli chatda** | **BROKEN** — `grounding` qoidasi Research agentga yuborardi | WORKING — `atlas` qoidasi web qidiruvdan oldin |
| "Xatirchining bugungi holati qanday?" | **PARTIAL** — xarita ochilardi, lekin raqamsiz tayyor gap aytilardi; matnli chatda qadimiy obidalar haqida web natija | WORKING — egizakning sanali hisobotlaridan rahbar formatidagi javob + xarita |
| "Dehqonobodni ko'rsat" | MISSING | WORKING |
| "Eng muammoli mahallalar qaysilar?" | PARTIAL — boshqa panel (loyihalar) ochilardi | WORKING — rangli xarita + qoida bo'yicha sabablar |
| "Ishsizlik qayerda yuqori?" | PARTIAL — loyiha paneli | WORKING — mahallalar reytingi, sana, manba |
| "Yangirabot ko'chalarini ko'rsat" | WORKING | WORKING |
| "5 milliardni bandlikka ajratsak-chi?" | WORKING | WORKING (shartli qiymatlar ochiq aytiladi) |
| "O'tgan yil bilan solishtir" | PARTIAL — devonxona paneli | WORKING — bir yil oldingi sanali hisobot bo'lsa taqqoslaydi, bo'lmasa "yo'q" deydi |
| "Xaritani yop" | MISSING | WORKING |
| "Oldingi mahallaga qayt" | MISSING | WORKING (suhbat tarixi bo'yicha) |
| "Endi shu mahalladagi maktablarni ko'rsat" | MISSING | WORKING — yuklanmagan obyekt "yo'q" deb aytiladi |
| Konstitutsiya moddasi, 60-sonli qaror | WORKING (xarita ochilmaydi) | WORKING |
| Ob-havo | WORKING | WORKING |
| Rus/ingliz: "открой карту", "open the map", "закрой карту" | MISSING | WORKING |
| Kirill, sheva, xato yozuv ("Xatrchi", "xolati qanaqa", "ochvor") | PARTIAL | WORKING |
| Gemini asbob natijasidan oldin gapirishi | PARTIAL (faqat mahalliy buyruqlar) | Hybrid (Gemini → ElevenLabs): WORKING (mock) — raqamli savolda modelning o'z so'zlari aytilmaydi, asbob chaqirilmasa foydalanuvchining aynan so'zlari Hamrohga uzatiladi. Native audio rejimida faqat yo'riqnoma — PARTIAL |

### Yangi arxitektura

```
Nutq/matn → (ASR) → normallashtirish (lotin/kirill, sheva) → atlas_command (deterministik)
  → ruxsat (egizak egasining ma'lumoti, workspace) → DistrictAgent/atlas → twin.overview
  → twin.brief (faqat sanali qatorlar, yetishmaydiganlar ro'yxati)
  → {intent, agent, visualization, action, selected_area, indicator, layer,
     data, sources, verified, missing, speech, follow_up_actions}
  → xabar metadata.presentation va realtime tool `presentation` → 3D Atlas + ovoz
```

- API: `apps/api/src/ezo_api/twin/command.py`, `twin/brief.py`, `agents/district.py`
  (`_atlas`), `core/ezo_core.py` (web qidiruvdan oldingi `atlas` qoidasi).
- Web: `apps/web/lib/intent/command.ts` (API bilan bir xil qoidalar va jadval testi),
  `components/robot/atlas-model.ts`, `components/chat/VoiceStage.tsx`, `lib/voice/live.ts`.
- Rahbar formati: xulosa → tasdiqlangan raqamlar → sabablar → tavsiya (tekshiruv sifatida)
  → manba va sana → keyingi amal. Hisobot 7 kundan eski bo'lsa "bugungi holat
  tasdiqlanmagan" deyiladi.

## 2. Hamroh Atlas (#197)

| Funksiya | Holat |
|---|---|
| Kirgan foydalanuvchi uchun `/api/twin` dan real hisobotlar | WORKING |
| `/hamroh-demo` namunasi | WORKING — sintetik, "Namuna" deb belgilangan |
| 69 mahalla geometriyasi | PARTIAL — sxematik xarita, WGS84 emas (hujjatda aytilgan) |
| Yangirabot 34 bino konturi (OpenFreeMap/OSM, ODbL) | PARTIAL — qisman qamrov, balandliklar shartli; litsenziya ko'rsatilgan |
| Prognoz (Theil–Sen, ≤12 kuzatuv, ≥4 hisobot, ≥30 kun) | WORKING hisob; ishonch oralig'i, backtest, mavsumiylik — MISSING (4-bosqich) |
| Qaror simulyatori (budjet − zaxira, ±20%) | WORKING hisob; moliyaviy cheklov, risk, ko'p ssenariy — MISSING (4-bosqich) |
| Studiya ob-havosi (Open-Meteo) | UNVERIFIED (sandbox tarmog'i) |

## 3. Humanoid (#195, #196)

Egasining ko'rsatmasi bo'yicha robot ko'rinishiga **tegilmadi**. `studio.glb`, `art/hamroh.py`,
`office-rig.js` o'zgarmadi. Harakat testlari (stride) mock bilan o'tadi; real qurilmada
vizual tekshiruv — UNVERIFIED.

## 4. LEX.UZ dalil studiyasi (#195)

`LegalPassport`, `official/lookup.py` o'zgarishlari testlarda WORKING (fixture). Jonli LEX.UZ
tekshiruvi 2-bosqichda alohida qilinadi.

## 5. Tekshiruv natijalari (1-bosqich)

Mock/fixture testlar (real provayder emas):

- API unit: `tests/unit/test_atlas_command.py` — 16 majburiy buyruq + sheva, kirill, rus,
  ingliz, xato yozuv variantlari; xarita ochilmasligi kerak bo'lgan holatlar.
- API integratsiya: `tests/integration/test_atlas_routing.py` — chat orqali holat, egizak,
  mahalla, "shu mahalladagi maktablar", "oldingi mahalla", o'tgan yil bilan taqqoslash,
  yo'q ma'lumot; qonun savollari xaritaga bormasligi.
- Web: `lib/intent/command.test.ts` (API bilan bir xil jadval), `lib/voice/live-room.test.ts`
  (foydalanuvchining aynan so'zlari serverga, modelning erkin javobi aytilmaydi),
  `lib/voice/live-gemini-hybrid.test.ts`.
- E2E: `tests/e2e/specs/voice-live.spec.ts` — Gemini Live mock: egizak mahalliy ochiladi,
  holat serverdan raqam bilan keladi.

Real provayder: **BLOCKED** — sandboxdan Gemini Live, ElevenLabs va 987.uz ga ulanib
bo'lmaydi. 987.uz da tekshirish uchun quyidagilarni ayting: "Xatirchining bugungi holati
qanday?", "Eng muammoli mahallalar qaysilar?", "Dehqonobodni ko'rsat", "Endi shu
mahalladagi maktablarni ko'rsat", "Oldingi mahallaga qayt", "Xaritani yop".

## 6. Kalit so'zlar: Hamroh gapirayotganda yoki ishlayotganda uni to'xtatish

Hamroh gapirib yoki topshiriqni bajarib turganida egasining qisqa so'zlari uni darhol to'xtatadi va tinglashga o'tkazadi (`apps/web/lib/voice/interrupt.ts`):

| Tur | Misollar | Nima bo'ladi |
|---|---|---|
| Chaqirish | "Hamroh", "Hamroh, eshit", "Ҳамроҳ", "Хамрох" | Ovoz to'xtaydi, tinglaydi. Topshiriq **davom etadi**, natijasi keyin aytiladi. Shovqinli xonada mikrofon qayta ochiladi |
| To'xtatish | "to'xta", "bas", "jim bo'l", "yetadi", "kutib turing", "bekor qil", "стоп", "хватит", "stop", "wait" | Ovoz va bajarilayotgan topshiriq to'xtaydi; model davom ettirmaydi, keyingi gapni kutadi |
| Tuzatish | "yo'q, unaqa demadim", "yo'q, unaqa emas", "men unday demadim", "noto'g'ri tushunding", "не так", "я не это сказал", "that's not what I said" | Ovoz va noto'g'ri tushunilgan topshiriq bekor bo'ladi; model nimani nazarda tutganingizni qisqa so'raydi |

Qoidalar:
- 8 so'zdan uzun gap kalit so'z emas, balki yangi savol hisoblanadi (uni provayderning o'z barge-in'i boshqaradi).
- Hamrohning o'z ovozi mikrofonga qaytib kirsa (aytayotgan matnidagi ibora), bu e'tiborga olinmaydi.
- "yo'q" yolg'iz o'zi Hamrohning savoliga javob bo'lishi mumkin, shuning uchun kalit so'z emas.

Rejimlar:
- **Jonli suhbat:** provayder (Gemini/OpenAI/ElevenLabs) eshitgan so'z tekshiriladi. Gemini va OpenAI ovozi darhol uziladi (`interrupt`). Shovqinli xona rejimida Hamroh ishlayotganda mikrofon yopiq turadi, shuning uchun brauzer fonda faqat kalit so'zlarni tinglaydi (kompyuterda; telefonda ikkinchi tinglovchi ochilmaydi).
- **Navbatma-navbat rejim:** gapirish va o'ylash paytida kalit so'zlar ishlaydi. Shovqinli xonada faqat ular ishlaydi (boshqalarning gapi to'xtatmaydi), oddiy rejimda esa avvalgidek har qanday baland ovoz to'xtatadi. Telefonda (har startda signal chalinadi) eski ovoz-balandligi usuli qoladi.

Testlar (mock): `interrupt.test.ts` 47 ta, `live-room.test.ts` 5 ta yangi, `speech.test.ts` 3 ta yangi, e2e `voice.spec.ts` "to'xta" testi. Haqiqiy provayderlar va mikrofon bilan sinov: **BLOCKED** (sandboxda mikrofon va production kalitlari yo'q).
