# Hamroh kabineti

## Sinov va ishga tushirish

Bu o‘zgarishlar dd81b4c ustiga tayyorlandi. Ishlayotgan bazani zaxiralang. API va vebni bir versiyada tarqating. Avval sinov bazasida migratsiyani tekshiring.

```sh
cd apps/api
uv run alembic upgrade head
uv run alembic current
```

0041 migratsiyasi takror ishlatilgan TOTP kodlarini rad etish uchun jadval yaratadi. Agar boshqa tarmoqda 0041 ishlatilgan bo‘lsa, migratsiya raqamlarini birlashtirishdan oldin moslang.

## Kirish

EZO_AUTH_MODE=token rejimida EZO_TOTP_KEYS server siri sifatida saqlanadi. Qiymat JSON obyekt bo‘lib, kalit hisobning kichik harflardagi email manzili, qiymat esa har bir foydalanuvchi uchun alohida, tasodifiy, kamida 20 baytli Base32 siridir. Uni ishonchli kanal orqali Authenticator ilovasiga kiriting. SHA-1, 30 soniya, 6 raqam ishlatiladi. Server soati sinxron bo‘lishi kerak. Avval bitta sinov hisobida tekshiring.

Faqat ro‘yxatdagi hisoblarda yangi veb sessiyasi yaratish TOTP talab qiladi. Mavjud sessiyalar, o‘rnatish tokeni va API tokenlari alohida boshqariladi. Ularni ham himoyalang. Kirish shaklida 2FA bo‘limini oching. Telefon yoki kompyuter uchun boshqa mijozlar OTP jo‘natishni qo‘llashini hisobga oling. Sirni repozitoriyga yozmang.

## Ovozli sahna

O‘zbek tilida Brifing tugmasi yoki sozlamalardagi Kirganda brifingni ochish orqali ishlaydi. Avtomatik ochish sozlamasi shu brauzerda saqlanadi. Ovozli o‘qish uchun Tinglashni bosing. Ovoz xizmatiga umumiy sonlar beriladi. Jami sonlar serverning vaqt mintaqasi asosida hisoblanadi. Eski API bilan zaxira hisob Toshkent vaqtini va yuklangan yozuvlarni ishlatadi. Ro‘yxatlarda 500 tadan topshiriq va murojaat, 200 ta bayonnoma chegarasi bor.

Loyihalarda tuman ma’lumotlaridagi hudud nomi xaritadagi mahalla nomiga mos va rejasi musbat bo‘lishi kerak. Hisob jami bajarilgan ishning jami rejaga nisbati asosida. Balandlik 100 foizda chegaralanadi, aniq son ro‘yxatda ko‘rinadi. Lex.uz bo‘limi kuzatuv tizimidagi yangi muhim hujjatlarni ko‘rsatadi.

Yig‘ilish rejimida ovoz xizmati ishlaydi. Ovozga qarab ajratish ixtiyoriy va server orqali nutq tanishda bitta saqlangan profilni solishtiradi. Ishtirokchilar roziligini oling. Qaydlarni tekshirgach bayonnoma yaratish agentni ishga tushiradi.

Yopiq yig‘ilish tugmasi uchun faol ovozli suhbat va qarsak mikrofonini to‘xtating. Faqat yozma matn, har bir topshiriq alohida qatorda, masalan:

```text
Hisobotni tayyorlash | Aliyev Botir | 2027-01-15
```

Bu rejimda Hamroh serveri Word va PDF tayyorlaydi, ma’lumotni o‘z bazasi va fayl saqlash tizimiga yozadi. Tashqi model chaqirilmaydi. Maxfiy hujjatlar uchun ushbu server va saqlash tizimining joylashuvi va ruxsatlarini alohida tekshiring.

Ijro yoki Yig‘ilishlar ichida xabar qoralamasini yaratish topshiriqni umumiy xabarnomalarga ko‘chiradi. Yuborishdan oldin matn, mas’ul va kanallarni tekshiring. Telegram hamda SMS sozlangan bo‘lsa, ikkala kanal ishlatilishi mumkin. Haqiqiy jo‘natishni avval sinov oluvchisi bilan tekshiring.
