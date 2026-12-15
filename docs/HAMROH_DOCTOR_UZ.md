# Hamroh doktori — nazorat ostida o‘z-o‘zini yaxshilash

Sahifa: **/doctor** (faqat super admin). API: `/api/admin/doctor`.

## Nima qiladi

| Qism | Qanday ishlaydi | Model / pullik API |
|---|---|---|
| **Xatolar va sabablari** | Har bir javob yurishi (`agent_runs`) va vosita chaqiruvi (`tool_calls`) o‘qiladi. Bir xil xatolar bitta guruhga yig‘iladi: raqamlar, UUID, kalitga o‘xshash matnlar yashiriladi. Har guruhga sabab va yechim yoziladi (kalit rad etildi, limit tugadi, provayder ishlamayapti, kech javob, model nomi xato, so‘rov shakli xato, vosita xatosi). Zaxira provayder bilan tiklangan holatlar alohida sanaladi. | Yo‘q |
| **Agentlar reytingi** | Har agent uchun: yurishlar soni, muvaffaqiyat %, zaxiraga o‘tish %, p50 / p95 javob vaqti, o‘rtacha token, 0–100 ball. Kamida 5 yurish bo‘lsa baholanadi: xato > 10% → «Xato ko‘p», p95 > 20 s → «Sekin». | Yo‘q |
| **Bilim salomatligi** | Hujjatlarning necha foizi o‘qilgan, qismanlar, o‘qilmaganlar, navbatdagilar; 30 kundan beri tekshirilmagan va yangilanmay qolgan manbalar. | Yo‘q |
| **O‘z-o‘zini sinash** | 5 to‘plam: agent tanlash (≥98%), takroriy vazifalar (≥98%), sheva → adabiy til (≥95%), eslash so‘rovlari (≥95%), internet yo‘naltirish (≥95%). Har natija `eval_runs` jadvalida saqlanadi. | Yo‘q |
| **Tavsiyalar va o‘zgarishlar** | Xato guruhidan tavsiya chiqadi: provayderni pauzaga qo‘yish yoki boshqasini birinchi qo‘yish. Siz «Taklif qilish» → «Tasdiqlash va qo‘llash» bosasiz. | Yo‘q |

## Tasdiqlangan o‘zgarish qanday ishga tushadi

1. **Taklif** — `runtime_changes` jadvaliga `proposed` holatda yoziladi (audit: `improve.change_proposed`).
2. **Tasdiqlash** — qayta tasdiqlash (TOTP yoki parol, step-up) so‘raladi.
3. **O‘z-o‘zini sinash** — o‘tmasa, o‘zgarish qo‘llanmaydi (audit: `improve.change_blocked`).
4. **Qo‘llash** — oxirgi 24 soatdagi xato ulushi va p95 «oldin» sifatida saqlanadi; o‘zgarish barcha server nusxalarida 30 soniya ichida kuchga kiradi (audit: `improve.change_applied`).
5. **Kuzatish (24 soat)** — kamida 10 javob to‘plangach solishtiriladi. Xato ulushi 1,5 baravardan va 5 foiz punktdan ko‘proq oshsa, o‘zgarish **o‘zi qaytariladi** (audit: `improve.auto_rollback`). Tekshiruv har cron yurishida va sahifa ochilganda bo‘ladi.
6. **Qaytarish** — istalgan payt bir bosishda, step-up bilan (audit: `improve.change_rolled_back`).

## Chegaralar (ataylab)

- Hamroh **kodni o‘zi o‘zgartirmaydi va o‘zi deploy qilmaydi**. Runtime o‘zgarishlar faqat ikki tur: provayder pauzasi va provayder tartibi. Model nomi yoki so‘rov shakli xatosi — kod o‘zgarishi: taklif → ko‘rib chiqish → CI.
- Yagona ishlab turgan provayderni pauzaga qo‘yib bo‘lmaydi.
- Pauzadagi provayder hech qachon birinchi qo‘yilmaydi; hammasi pauzada qolsa, router baribir javob berish uchun ularni ishlatadi.
- Tashxis kalit qiymatlarini ko‘rsatmaydi va log’ga yozmaydi.

## Tekshirilgan

- Backend: `apps/api/tests/integration/test_self_improvement.py` (tashxis, sinov, qo‘llash/rad etish/qaytarish, avto-qaytarish, ko‘p nusxali sinxron, step-up).
- Web: `apps/web/components/doctor/DoctorPage.test.tsx`, e2e `tests/e2e/specs/doctor.spec.ts` (API mock bilan: e2e foydalanuvchisi super admin emas) + axe a11y.
- Jonli provayder xatolari bilan sinov: production’da haqiqiy xato yig‘ilgandagina ko‘rinadi.
