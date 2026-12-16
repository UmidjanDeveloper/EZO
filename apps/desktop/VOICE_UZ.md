# Hamroh · Windows ovozli boshqaruvi

Windows 10/11 x64, mikrofon, Python 3.11 x64 va Python Launcher kerak.
PowerShell oynasida `py -3.11 --version` ishlashi kerak. Windows sozlamalarida desktop dasturlariga mikrofon ruxsatini bering.

1. Hamroh → Sozlamalar → Ovozli boshqaruv → Modullarni yuklash. Internet kerak. PyPI paketlari, Whisper small va WeSpeaker yuklanadi. Kamida 2 GB bo‘sh joy tavsiya qilinadi.
2. Kerakli dastur, ovoz va ekran ruxsatlarini yoqing. Bloknot uchun alohida ruxsat kerak. Ruxsatni o‘zgartirish faol seansni to‘xtatadi.
3. Ixtiyoriy «Ovozimni tanitish» uchun tinch joyda ekranda chiqqan uch jumlani alohida o‘qing. Har biridan keyin yangi jumlani kuting. Bu qulaylik filtri. Yozuv orqali takrorlashdan himoya qilmaydi, autentifikatsiya sifatida ishlatmang. Profil bo‘lmasa atrofdagilar ham buyruq bera oladi.
4. Zarur bo‘lsa Office va saytlarni shu seans uchun yoqing. «Tinglash»ni bosing. Tayyor xabari chiqqach «Hamroh» va buyruqni bitta gapda ayting. Bir oz jim turing. Natija shu oynada ko‘rinadi.

| Buyruq | Natija |
| --- | --- |
| Hamroh, soat necha? | Kompyuter vaqti |
| Hamroh, kalkulyatorni och | Kalkulyator. Bloknot, Paint va provodnik ham bor |
| Hamroh, ovozni oshir | Ovoz tugmasi. Pasaytir va o‘chir ham bor, o‘chir tugmasi ovozni qayta yoqishi ham mumkin |
| Hamroh, yig‘ilish rejimini yoq | PowerPoint va Bloknot |
| Hamroh, Word ni och | Office. Excel, PowerPoint va Chrome ham bor |
| Hamroh, Lex.uz ni och | Brauzerda sayt. Gov.uz va 987.uz ham bor |
| Hamroh, ekranni tushuntir | Ekran ruxsati va har safar tasdiq kerak. Oldindan Ollama o‘rnating va `ollama pull gemma3:4b` bajaring. Asosiy ekran tasviri mahalliy 127.0.0.1:11434 ga beriladi |

Oynani kichraytirish tinglashni saqlaydi. To‘xtatish, oynani yopish, qulflash yoki uyqu rejimi uni tugatadi.
Mahalliy rejim tovushli gaplarni qurilmaning o‘zida matnga aylantirib, so‘ng chaqiruv so‘zini tekshiradi. Audio fayl yozmaydi. Oddiy mikrofon, chapak va serverli suhbat alohida ishlaydi. Faqat lokal foydalanish uchun chapakni o‘chiring va oddiy mikrofon tugmasini ishlatmang.

Profil Windows hisobida Electron safeStorage bilan shifrlanadi. «Profilni o‘chirish» uni o‘chiradi. Barcha mahalliy modullarni olib tashlash uchun Hamrohni yoping va dastur userData katalogidagi `local-voice` papkasini o‘chiring.

Ovoz filtri OpenUltron kodidan moslashtirildi. Manbalar va litsenziya voice/NOTICE hamda voice/LICENSE fayllarida.
