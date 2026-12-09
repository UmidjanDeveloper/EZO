# EZO'ni Vercel + Supabase'ga joylash

EZO ikki qismdan iborat: **API** (Python, `apps/api`) va **veb** (Next.js, `apps/web`).
Ikkalasi alohida Vercel loyihasi bo‘ladi, ma'lumotlar bazasi va fayllar esa Supabase'da turadi.

> Kalit va parollarni faqat o‘zingiz Vercel/Supabase/GitHub sozlamalariga yozasiz.
> Ularni chatga, kodga yoki faylga yozmang.

## Cheklovlar (Vercel'da serverless rejim)

- Fon jarayonlari doimiy ishlamaydi. Ular o‘rniga `/api/cron/tick` manzili chaqiriladi:
  GitHub Actions uni har 10 daqiqada chaqiradi, Vercel'ning o‘z cron'i esa kuniga bir marta
  (zaxira sifatida). Shu chaqiruvlarda Jadval ishlari, xodimlarning Telegram hisobotlari
  va yangi qarorlar kuzatuvi bajariladi.
- Yuklanadigan fayl 4 MB gacha bo‘lishi mumkin (Vercel cheklovi).
- PDF/DOCX/EPUB'ni o‘qiydigan alohida yopiq ishchi (Docker) va SkillForge qafasi
  Vercel'da ishlamaydi. TXT, MD va CSV doim ishlaydi. PDF, Word, Excel, PowerPoint va
  rasmlar iLovePDF kalitlari qo‘shilsa o‘qiladi (pastdagi «iLovePDF» bo‘limi).
- Vercel **Hobby** tarifi faqat notijorat foydalanish uchun. Hokimiyat ishi uchun **Pro**
  tarifi kerak (~$20/oy). Tarifni egasi o‘zi tanlaydi.

## 1. Supabase

1. EZO uchun **yangi** loyiha oching (boshqa loyihalar bilan aralashtirmang), mintaqa:
   `eu-central-1` (Frankfurt).
2. **Database → Extensions** bo‘limida `vector` kengaytmasini yoqing.
3. **SQL Editor**'da `deploy/supabase-private-beta-role.sql` faylini ishga tushiring,
   so‘ng **Database → Roles** bo‘limida `ezo_app` roliga kuchli parol qo‘ying.
4. **Storage** bo‘limida `ezo-private` nomli **private** bucket yarating.
5. Jadvallarni yaratish (migratsiyalar): buni EZO yordamchisi (Claude) bajaradi yoki
   kompyuteringizda `apps/api` papkasida `DATABASE_URL=... uv run alembic upgrade head`
   buyrug‘ini ishga tushirasiz.

## 2. Vercel: API loyihasi

1. **Add New → Project**, GitHub'dagi `EZO` repozitoriyasini tanlang.
2. **Root Directory**: `apps/api`. Framework avtomatik tanlanadi (FastAPI).
3. **Environment Variables** bo‘limiga `deploy/serverless.env.example` faylidagi
   o‘zgaruvchilarni qo‘shing.
   - `EZO_API_TOKEN` va `EZO_CRON_SECRET` uchun kamida 32 belgili tasodifiy qatorlar
     yarating (masalan `openssl rand -hex 32`).
   - `CRON_SECRET` qiymati `EZO_CRON_SECRET` bilan bir xil bo‘lsin.
   - `DATABASE_URL` oxiri: `sslmode=verify-full&sslrootcert=/var/task/certs/supabase-root-2021.crt`.
     Supabase pooler sertifikati tizim ishonch ro‘yxatida yo‘q (`sslrootcert=system`
     "certificate verify failed" beradi); sertifikat `apps/api/certs/` ichida keladi.
   - Paroldagi `@ : / ? # %` belgilari manzilni buzadi: ularni `%40 %3A %2F %3F %23 %25`
     ko‘rinishida yozing yoki parolni faqat harf va raqamdan tuzing.
4. **Deploy** tugmasini bosing. Tekshirish: `https://<api>.vercel.app/api/health` sahifasi
   `{"status":"ok"}` qaytarishi kerak.

## 3. Vercel: veb loyihasi

1. Yana **Add New → Project**, shu repozitoriy, **Root Directory**: `apps/web`.
2. Environment Variables: `EZO_API_URL=https://<api>.vercel.app`.
3. **Deploy** qiling. So‘ng veb manzilini API loyihasidagi `EZO_CORS_ORIGINS`'ga yozib,
   API'ni qayta deploy qiling.
4. API loyihasiga `EZO_ADMIN_PASSWORD` (Secret, kamida 8 belgi) qo‘shing va API'ni qayta
   deploy qiling. Vebda kirish sahifasida `EZO_OWNER_EMAIL` va shu parol bilan kirasiz —
   ro‘yxatdan o‘tish ham, kalit ham kerak emas. Kirgach, **Mening profilim** sahifasida
   o‘zingizga yangi parol qo‘yishingiz mumkin (Vercel'dagi parol ham ishlashda davom etadi).
5. **Hisob xatlari (ixtiyoriy).** Xodim ro‘yxatdan o‘tganda emailiga tasdiqlash havolasi
   borishi va «Parolni unutdingizmi?» ishlashi uchun API loyihasiga pochta qutisi
   sozlamalarini qo‘shing: `EZO_SMTP_HOST`, `EZO_SMTP_PORT` (465 yoki 587),
   `EZO_SMTP_USER`, `EZO_SMTP_PASSWORD` (Secret) va ixtiyoriy `EZO_EMAIL_FROM`. Masalan,
   domen hostingida `noreply@987.uz` qutisini ochib, uning SMTP ma'lumotlarini yozasiz.
   Ular bo‘lmasa, yangi xodimni administrator yoki hokim tasdiqlaydi.

## Rollar

- **Administrator** — hamma narsani boshqaradi: xodimlar, rollar, texnik sozlamalar.
- **Hokim** — barcha imkoniyatlardan Hamroh bilan suhbat orqali foydalanadi; yon
  menyuning pastidagi asboblar qatori unga ko‘rsatilmaydi. Xodimlarni tasdiqlash
  **Mening profilim** sahifasidagi havola orqali. Hamroh uni doim «Hurmatli tuman
  hokimi» deb chaqiradi. Hokim chatda «Madaminga ayt…» deb xodimlarga Telegram orqali
  hokim nomidan xabar yuboradi: administrator yuklagan xodimlar ro‘yxati (JARVIS sahifasi)
  ishlatiladi. Javob va hisobotlar ro‘yxatda «hisobotlar keladi» deb belgilangan
  chatlarga boradi — hokimning o‘z Telegramini shu belgi bilan qo‘ying.
- **Xodim** — `/signup` sahifasida ism, familiya, email va o‘z parolini yozadi. Hisob
  xatlari sozlangan bo‘lsa, emailga kelgan havolani bosib hisobni o‘zi faollashtiradi;
  aks holda administrator yoki hokim tasdiqlaydi. Chat, prezentatsiya, ofis hujjatlari,
  bilimlar, qarorlar, devonxona va jadvaldan foydalanadi. Hamroh uni ismi bilan chaqiradi.
- **Mening profilim** (`/profile`) — har kim ism-familiya, profil rasmi va parolini
  o‘zi almashtiradi.
- Hokim rolini faqat administrator beradi (**Admin → Hisoblar → Rol**).

## 4. GitHub: har 10 daqiqalik cron

Repozitoriyada **Settings → Secrets and variables → Actions** bo‘limiga ikkita secret
qo‘shing:

- `EZO_CRON_URL` = `https://<api>.vercel.app/api/cron/tick`
- `EZO_CRON_SECRET` = Vercel'dagi `EZO_CRON_SECRET` bilan bir xil qiymat

**Actions → EZO cron → Run workflow** tugmasi bilan darhol sinab ko‘rishingiz mumkin.

## 5. Telegram bot (ixtiyoriy)

`EZO_TELEGRAM_BOT_TOKEN`'ni qo‘shsangiz, xodimlarning hisobotlari har cron chaqiruvida
(~10 daqiqada) o‘qiladi.

### Topshiriq va yig‘ilish xabarlari (Telegram + ovoz)

Hokim chatda yoki ovozda aytadi: «Madamga ayt, shu topshiriqni bugunoq bajarsin» yoki
«Ertaga soat 10 da yig‘ilish haqida barchaga xabar ber». EZO faqat qisqa tasdiq so‘raydi
(«Umidjonga yig‘ilish xabarini yuboraymi — ertaga soat 16:00, Ushun mahallasida?»); to‘liq
matn chatdagi kartada ko‘rinadi. «Ha» yoki kartadagi «Yuborish» bosilgandan keyingina har bir
odamga matn va ovozli xabar (🔊 EZO yordamchisi ovozi, sun’iy) ketadi. Yig‘ilish
xabarida [✅ Qatnashaman] [❌ Kela olmayman] tugmalari bo‘ladi. «Kela olmayman» bosilsa,
bot sababini so‘raydi; sabab bazaga yoziladi va hokimning Telegram’iga darhol yuboriladi.
«Kim keladi?» deb so‘ralsa, EZO javob beradi. «Hisobotni telegramimga yubor» deyilsa,
hisobot matn, ovoz va Word fayl ko‘rinishida keladi.

Sozlash (bir marta):

1. Vercel'da (ezo-api) `EZO_TELEGRAM_BOT_TOKEN` (BotFather'dan) va
   `EZO_TELEGRAM_WEBHOOK_SECRET` (16+ belgi: harf, raqam, `_` yoki `-`) qo‘shing, keyin redeploy qiling.
2. JARVIS sahifasi → «Xodimlar ro‘yxati»: Excel (.xlsx) yoki CSV yuklang — ustunlar
   F.I.Sh., Lavozim, Soha, Guruh, Telefon (sarlavha o‘zbek, rus yoki ingliz tilida bo‘lishi
   mumkin). «Taklif havolasini yaratish»ni bosing va bitta havolani hammaga yuboring.
   Har bir xodim havolani ochib «📱 Raqamimni yuborish»ni bosadi: Telegram uning o‘z raqamini
   tasdiqlaydi (birovning kontaktini yuborsa, qabul qilinmaydi), EZO esa uni ro‘yxatdagi telefon
   bo‘yicha ulaydi. Telegram ismi yoki username ahamiyatsiz. Ro‘yxatda yo‘q raqam «ulanishni
   so‘ramoqda» bo‘lib turadi — «Tasdiqlash»ni bosmaguningizcha unga hech narsa yuborilmaydi.
   O‘zingizning Telegram’ingizni ham ulab, «Hisobotlar shu yerga» belgisini qo‘ying.

   Shundan keyin hokim odamlarni ismi, lavozimi yoki guruhi bilan aytadi: «bandlik bo‘yicha
   o‘rinbosarimga ayt…», «hokim yordamchilariga ertaga majlis borligini ayt». EZO ro‘yxatdan
   tanlaydi va o‘qib berishda kimga ketishini (lavozimi, guruhdagi soni, hali ulanmaganlar)
   aytadi. Ikki kishiga mos kelsa — taxmin qilmaydi, qaysi biri ekanini so‘raydi.

   Hokim shevada yoki shoshib gapirsa ham bo‘ladi («Umiddan so‘ra, nimaga qimagan, davay
   tez»): EZO ma’nosini tushunadi va xodimga rasmiy, hurmatli matn yozadi («Hurmatli …,
   … sababini zudlik bilan ma’lum qilishingizni so‘rayman»). Xabar sarlavhasi va ovozli xabarda
   kim nomidan ekani aytiladi — standart: «Xatirchi tumani hokimi» (`EZO_DISPATCH_SENDER` bilan
   o‘zgartiriladi). Savol («nega qilmadi?») ostida «✍️ Javob yozish» tugmasi bo‘ladi; xodimning
   javobi darhol hokimning Telegram’iga keladi va hisobotga yoziladi.

   Yig‘ilish joyi aytilmasa («ertaga soat 9 da yig‘ilish»), EZO «Yig‘ilish qayerda bo‘ladi?»
   deb so‘raydi; javob («hokimiyatda», «Uyshun mahallasida», «3-maktabda») xabarga «📍 Joyi»
   bo‘lib qo‘shiladi. Joysiz yig‘ilish xabari yuborilmaydi. Xodim tugmani bossa, xabarning
   o‘zida javobi ko‘rinadi («✅ Javobingiz: qatnashaman») va bot qisqa tasdiq yozadi.

   Live Talk'da ham shunday: «ha» yoki «yubor» deyilsa, jonli ovoz buni EZO'ga uzatadi va xabar
   haqiqatan yuboriladi (jonli ovoz «Umidjonga xabar yuborilsin: …» deb qayta aytsa ham, matn
   qoralamadagidan farq qilmasa — bu tasdiq). Yangi narsa qo‘shilsa (boshqa vaqt, boshqa odam),
   EZO yangi qoralama tayyorlaydi va eskisini bekor qiladi. Chatdagi karta holati o‘zi yangilanadi.
   ElevenLabs agentining o‘z ko‘rsatmasi ElevenLabs sahifasida turadi: unga ham «"Yuboraymi?"dan
   keyingi "ha"ni ezo asbobiga aynan uzat, asbob "yuborildi" demaguncha yuborildi dema» qatorini
   qo‘shing.
3. Webhook'ni bir marta ro‘yxatdan o‘tkazing (egasi akkaunti bilan):
   `POST /api/telegram/webhook/register`. Holatini `GET /api/telegram/webhook/status` ko‘rsatadi.
   Webhook yoqilgach, cron Telegram'ni o‘qimaydi (Telegram ikkalasiga birdan ruxsat bermaydi).

## 6. iLovePDF: hujjatlarni o‘qish (ixtiyoriy)

Vercel'da PDF, Word (DOC/DOCX), Excel (XLS/XLSX), PowerPoint (PPT/PPTX), ODT/ODS/ODP va
rasmlarni (JPG, PNG, …) iLovePDF o‘qiydi. Fayl iLovePDF serverlariga yuboriladi, EZO
faqat chiqarilgan matnni saqlaydi va qidiruvga qo‘shadi. Asl fayl saqlanmaydi.

1. developer.ilovepdf.com'dagi loyihangizdan **Public key** va **Secret key**ni oling.
2. Vercel → **ezo-api** → Settings → Environment Variables (Production) bo‘limiga qo‘shing:
   `EZO_ILOVEPDF_PUBLIC_KEY` va `EZO_ILOVEPDF_SECRET_KEY`. Kalitlarni chatga yozmang.
3. API'ni qayta deploy qiling (o‘zgaruvchilar faqat yangi deploy'da o‘qiladi).
4. Tekshirish (egasi akkaunti bilan):
   - `GET /api/status/documents` hech narsani chaqirmaydi. U faqat `reader: "ilovepdf"`
     ekanini va kalitlar qo‘yilgan-qo‘yilmaganini ko‘rsatadi.
   - `POST /api/status/documents/test` iLovePDF'ga bitta haqiqiy so‘rov yuboradi. U faqat
     vazifa ochadi, fayl yuklamaydi. Javobda `ok` / `auth` / `quota` holati va qolgan fayl
     limiti (`remaining_files`) bo‘ladi.

Qanday ishlaydi:

- Matnli PDF bir qadamda o‘qiladi (`extract`).
- Word, Excel va PowerPoint avval PDF'ga aylantiriladi (`officepdf`), keyin o‘qiladi.
- Skaner qilingan PDF va rasmlar uchun OCR (`pdfocr`) ishlatiladi. U o‘zbek (lotin va
  kirill), rus va ingliz tillarini taniydi.
- Har bir qadam iLovePDF hisobidagi fayl limitidan sarflanadi. Bir xil fayl o‘sha nom bilan qayta
  yuklansa, iLovePDF'ga qayta yuborilmaydi.
- Lokal Docker'da `documents` ishchisi yoqilgan bo‘lsa, fayllar serverda qoladi va
  iLovePDF ishlatilmaydi.

## Eslatma: avtomatik deploy o‘chirilgan

`apps/web/vercel.json` va API loyihasida GitHub'ga har push qilinganda avtomatik deploy
qilinmaydi (xavfsizlik qarori). Yangi versiyani chiqarish uchun Vercel'da
**Deployments → Create Deployment** bo‘limida `claude/gifted-goodall-bpf01s` branch'ini
tanlang.
