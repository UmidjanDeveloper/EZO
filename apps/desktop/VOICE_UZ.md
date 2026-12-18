# Hamroh · Windows ovozli boshqaruvi

Windows 10/11 x64 va mikrofon kerak. Python va modellar o‘rnatuvchiga kiritilgan.
Windows sozlamalarida ish stoli dasturlariga mikrofon ruxsatini bering.

1. Hamroh-Setup-0.4.2.exe ni ishga tushiring. Hamroh ochilganda «Tinglash»ni bosing. Server va token kerak emas.
2. Kerakli dastur, ovoz va ekran ruxsatlarini yoqing. Ish rejimi mahalliy dasturlar va ovoz uchun seans davomida umumiy ruxsat beradi. Ruxsatni o‘zgartirish faol seansni to‘xtatadi.
3. Ixtiyoriy «Ovozimni tanitish» uchun tinch joyda ekranda chiqqan uch jumlani alohida o‘qing. Har biridan keyin yangi jumlani kuting. Bu qulaylik filtri. Yozuv orqali takrorlashdan himoya qilmaydi, autentifikatsiya sifatida ishlatmang. Profil bo‘lmasa atrofdagilar ham buyruq bera oladi.
4. Zarur bo‘lsa Office va saytlarni shu seans uchun yoqing. «Tinglash»ni bosing. Tayyor xabari chiqqach «Hamroh» va buyruqni bitta gapda ayting. Bir oz jim turing. Natija shu oynada ko‘rinadi.

## Ovozli suhbat

Suzuvchi oynada mikrofon tugmasi yoki o‘zingiz tanlagan klaviatura birikmasi bilan suhbatni boshlang. Bu rejimda nutq serverda matnga aylantiriladi. Hamroh javobini savol belgisi bilan tugatsa, ovoz tugagach mikrofon qayta ochiladi. O‘sha suhbatda javob berish uchun 15 soniya ichida gap boshlang. Jimlikda mikrofon yopiladi. To‘xtatish uchun ■ ni bosing yoki «Suhbatni tugat» deng. Sozlamalarda savoldan keyin tinglashni o‘chirishingiz mumkin. Matnli suhbatda mikrofon avtomatik yoqilmaydi.

Mahalliy «Tinglash» rejimi alohida ishlaydi. «Telegramni och» uchun Telegram hisobini Hamrohga bog‘lash shart emas. Nutq «Hamroq» deb yozilsa ham buyruq taniladi.

| Buyruq | Natija |
| --- | --- |
| Telegramni och | Telegram Desktop odatiy joylardan ishga tushiriladi. Ishga tushmasa, Telegram Web ochiladi |
| Xromdan Telegramni och | Telegram Web Chrome orqali ochiladi |
| Hamroh, Xromdan YouTube’ni och | YouTube bosh sahifasi Chrome orqali ochiladi |
| Hamroh, Telegramda @example ga yoz: Majlis soat o‘nda | Telegram Desktop’da qoralama. Jo‘natishni o‘zingiz bosing |
| Hamroh, Word faylini tahlil qil | Word’da ochiq saqlangan mahalliy DOCX yoki bir marta tanlangan fayl. So‘zlar, muddatlar va vazifa parchalari |
| Hamroh, YouTube’da Xatirchi haqida video och | Qidiruv va birinchi videoni ochishga urinish |
| Hamroh, Yandex’da musiqa qo‘y | Yandex Music oynasi. Hisob, obuna yoki Play tugmasi talab qilinishi mumkin |
| Chromdan GitHubni och | Chrome orqali GitHub’ni ochadi. Chrome topilmasa standart brauzerni ishlatadi. |
| YouTube ni och | Tinglash rejimida «Hamroh»siz ham standart brauzerda YouTube bosh sahifasini ochadi. Video qidirish uchun «Hamroh» deng |
| Hamroh, soat necha? | Kompyuter vaqti |
| Hamroh, kalkulyatorni och | Kalkulyator. Bloknot, Paint va provodnik ham bor |
| Hamroh, ovozni oshir | Ovoz tugmasi. Pasaytir va o‘chir ham bor, o‘chir tugmasi ovozni qayta yoqishi ham mumkin |
| Hamroh, yig‘ilish rejimini yoq | PowerPoint va Bloknot |
| Hamroh, Word ni och | Office. Excel, PowerPoint va Chrome ham bor |
| Hamroh, Lex.uz ni och | Brauzerda sayt. Gov.uz va 987.uz ham bor |
| Hamroh, ekranni tushuntir | Ekran ruxsati va har safar tasdiq kerak. Oldindan Ollama o‘rnating va `ollama pull gemma3:4b` bajaring. Asosiy ekran tasviri mahalliy 127.0.0.1:11434 ga beriladi |

Oynani kichraytirish tinglashni saqlaydi. To‘xtatish, oynani yopish, qulflash yoki uyqu rejimi uni tugatadi.
Tinglashda YouTube va GitHub bosh sahifalarini ochish uchun «Hamroh» shart emas. Boshqa saytlar uchun «Hamroh, Chrome orqali lex.uz ni och» kabi ayting. Kichik oynadagi oddiy mikrofon nutqdan keyingi pauzada avtomatik yakunlanadi va server orqali taniladi.

Mahalliy rejim tovushli gaplarni qurilmaning o‘zida matnga aylantirib, so‘ng chaqiruv so‘zini tekshiradi. Audio fayl yozmaydi. Oddiy mikrofon, chapak va serverli suhbat alohida ishlaydi. Faqat lokal foydalanish uchun chapakni o‘chiring va oddiy mikrofon tugmasini ishlatmang.

Profil Windows hisobida Electron safeStorage bilan shifrlanadi. «Profilni o‘chirish» uni o‘chiradi. Yangi modullar Hamroh bilan birga o‘chiriladi. 0.1.0 da qo‘lda yuklangan modullar userData ichidagi `local-voice` papkasida qolishi mumkin.

Ovoz filtri OpenUltron kodidan moslashtirildi. Manbalar va litsenziya voice/NOTICE hamda voice/LICENSE fayllarida.

## Hisob bilan ishlash

987.uz login va parolingiz bilan «Kirish va JARVIS’ni ulash»ni bosing. Ikki bosqichli himoya yoqilgan hisoblarda yangi 6 raqamli kodni kiriting. Server manzilini yoki tokenni qo‘lda kiritish shart emas. Parol saqlanmaydi. Seans kaliti Windows tizimida shifrlanadi. Masofaviy topshiriqlar uchun papka va kompyuter ruxsatlari alohida qoladi. Mahalliy Word tahlili papkani ulashni talab qilmaydi.

## Telegram · Javob va hisobot

1. Hamroh hisobingizga kiring. Sozlamalarda **Telegram · Javob va hisobot** bo‘limini oching. Bu ulanish Hamroh loginidan alohida.
2. [my.telegram.org](https://my.telegram.org) saytining API development tools bo‘limidan o‘z ilovangizning API ID va API hash qiymatlarini oling. Faqat Windows oynasiga kiriting. Chatga yubormang.
3. **QR kod olish** tugmasini bosing. Telefonda Telegram → Sozlamalar → Qurilmalar → Kompyuterga ulash orqali skanerlang. Ikki bosqichli himoya yoqilgan bo‘lsa, Telegram parolini mahalliy oynaga kiriting.
4. «Hamroh, Telegramda @example ga nomimdan javob ber» deb ayting. @example o‘rniga aniq username kiriting. Shaxsiy suhbatdagi oxirgi 25 xabardan eng yangi kiruvchi xabar olinadi. Bot, guruh va kanallarga yuborilmaydi.
5. Ism, username va xabarni tekshiring. Boshlang‘ich javob qisqa andozadan tuziladi. Matnni tahrirlang yoki **Ollama bilan yozish** orqali mahalliy gemma3:4b modelidan foydalaning. **Nomimdan yuborish** bosilgandagina javob ketadi. 5 daqiqadan so‘ng, suhbatdosh o‘zgarsa yoki kiruvchi xabar yangilansa, qoralamani yangilang.
6. «Hamroh, Telegram hisobotini ko‘rsat» orqali Telegram tasdiqlagan javoblarni ko‘ring. Qabul qiluvchining o‘qigani tekshirilmaydi. Ulanmagan holda Telegram Desktop’ga uzatilgan qoralamalar bu hisobotga kirmaydi.

Seans va so‘nggi 30 ta javob hisoboti Windows hisobida shifrlanadi. Hisobotni tozalash Telegram chatini o‘chirmaydi. Qurilmani boshqa odamga berishdan oldin **Telegramni uzish** tugmasini bosing va Telegram’dagi Qurilmalar ro‘yxatini tekshiring. Hamroh hisobidan chiqish mahalliy Telegram seansi va hisobotni ham o‘chiradi.

## Hujjatlar

«Hamroh, hujjatni tahlil qil» — DOCX, PDF, TXT, XLSX yoki CSV faylini tanlang. Fayl serverga uzatilmaydi. Word, PDF va matndan muhim sana, topshiriq va mas’ullarga oid parchalar olinadi. Matn qatlamisiz PDF uchun OCR kerak. PDF dastlabki 30 sahifa bilan cheklanadi. Jadvalning birinchi varag‘idan 50 tagacha ustun va dastlabki 10 000 qator olinadi. Jami qiymatlar arifmetik yig‘indi, formulalar qayta hisoblanmaydi. Fayl hajmi 25 MB gacha, UTF-8 TXT va CSV uchun 4 MB gacha.

## Ochilgan YouTube videosini boshqarish

«Hamroh, YouTube’da Xatirchi haqida video och» deb boshlang. Hamroh media oynasida video yuklangach quyidagi buyruqlar ishlaydi.

- «Hamroh, YouTubedagi videoni ozroq o‘tkazib o‘rtasiga qo‘y»
- «Hamroh, videoni 30 soniya oldinga o‘tkaz»
- «Hamroh, videoni bir daqiqa orqaga qaytar»
- «Hamroh, videoni 02:35 ga qo‘y»
- «Hamroh, videoni 75 foizga o‘tkaz»
- «Hamroh, videoni to‘xtat» yoki «Hamroh, videoni davom ettir»

Buyruqlar faqat Hamrohning o‘z YouTube oynasiga ta’sir qiladi. Alohida Chrome oynasi va jonli efirda vaqtni o‘zgartirish qo‘llanmaydi. Reklama tugashini kuting.
