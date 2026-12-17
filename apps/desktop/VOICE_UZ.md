# Hamroh · Windows ovozli boshqaruvi

Windows 10/11 x64 va mikrofon kerak. Python va modellar o‘rnatuvchiga kiritilgan.
Windows sozlamalarida ish stoli dasturlariga mikrofon ruxsatini bering.

1. Hamroh-Setup-0.3.1.exe ni ishga tushiring. Hamroh ochilganda «Tinglash»ni bosing. Server va token kerak emas.
2. Kerakli dastur, ovoz va ekran ruxsatlarini yoqing. Ish rejimi mahalliy dasturlar va ovoz uchun seans davomida umumiy ruxsat beradi. Ruxsatni o‘zgartirish faol seansni to‘xtatadi.
3. Ixtiyoriy «Ovozimni tanitish» uchun tinch joyda ekranda chiqqan uch jumlani alohida o‘qing. Har biridan keyin yangi jumlani kuting. Bu qulaylik filtri. Yozuv orqali takrorlashdan himoya qilmaydi, autentifikatsiya sifatida ishlatmang. Profil bo‘lmasa atrofdagilar ham buyruq bera oladi.
4. Zarur bo‘lsa Office va saytlarni shu seans uchun yoqing. «Tinglash»ni bosing. Tayyor xabari chiqqach «Hamroh» va buyruqni bitta gapda ayting. Bir oz jim turing. Natija shu oynada ko‘rinadi.

| Buyruq | Natija |
| --- | --- |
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
