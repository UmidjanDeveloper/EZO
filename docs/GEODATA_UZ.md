# Hamroh Atlas — geografik ma'lumotlar, litsenziya va qamrov (3-bosqich)

Hamroh xaritada faqat kelib chiqishi ma'lum ma'lumotni ko'rsatadi. Har bir qatlam uchun manba, litsenziya, aniqlik va qamrov:

| Qatlam | Fayl | Manba | Litsenziya | Aniqlik va qamrov |
|---|---|---|---|---|
| 69 mahalla chegarasi | `apps/web/lib/geo/xatirchi-villages.json` | Egasi bergan Xatirchi mahallalar xaritasi (chegara fayli) | Hokimiyatning ichki materiali; egasi ruxsati bilan ishlatiladi. Ommaviy tarqatish uchun hokimiyat tasdig'i kerak | SVG sxema, **georeferensiyasiz** (aniq kenglik/uzunlik emas). Masofa, maydon yoki GPS uchun ishlatilmaydi. 69/69 mahalla |
| Yangirabot markazi: 34 bino konturi, 155 ko'cha chizig'i | `apps/web/lib/geo/yangirabot.json` | OpenStreetMap, OpenFreeMap vektor plitkasidan (`planet/20261214…/14/11194/6200.pbf`) | ODbL 1.0: "© OpenStreetMap contributors" yozuvi ekranda ko'rsatiladi, GeoJSON yuklab olish ham mumkin | Faqat Yangirabot markazidagi bir plitka (qisman qamrov). Bino balandliklari OSM da yo'q, shuning uchun ular **shartli** (6 m) va ekranda shunday yoziladi |
| Foydalanuvchi GeoJSON fayli | qurilmada qoladi | Foydalanuvchi | Foydalanuvchining o'zi javobgar | "Hudud mosligini tekshiring" ogohlantirishi bilan |
| Ko'rsatkichlar (ishsizlik, kambag'allik, soliq qarzi, bandlik, aholi) | API `twin.overview` | Tasdiqlangan importlar (manba nomi import paytida yoziladi) | Hokimiyatning ichki hisobotlari | Har mahalla uchun sana bilan. Hisobot bo'lmasa raqam ko'rsatilmaydi. Taxminiy qiymat qo'yilmaydi |
| Obyektlar (maktab, bog'cha, yo'l...) | API `twin.overview.features` | Tasdiqlangan importlar | Ichki | Har biri manba va sana bilan |
| `/hamroh-demo` sahifasidagi raqamlar | `Atlas.tsx` (`sample`) | Namuna | — | Har doim "Namuna raqamlar — haqiqiy hisobot emas" deb yoziladi |

## Ekranda nima yoziladi (Atlas, xarita yorlig'i)

Xarita ostida bitta qatorda (`provenance()`, `components/robot/atlas-model.ts`) quyidagilar yoziladi:
- **Manba:** import manbalari nomi.
- **Eskirgan hisobot:** oxirgi hisobot 7 kundan eski bo'lsa, "diqqat: oxirgi hisobot N kun oldin".
- **To'liq bo'lmagan qamrov:** "qamrov N/69 — qolgan mahallalarda hisobot yo'q".
- **Hisobot yo'q:** "Hisobot yuklanmagan: xaritada raqam ko'rsatilmaydi".
- **Chegaralar:** har doim "hokimiyat bergan mahallalar xaritasi (sxema, aniq koordinata emas)".

## Hali yo'q narsalar (sintetik ma'lumot bilan to'ldirilmaydi)

- Butun tuman uchun georeferensiyalangan chegaralar (GeoJSON, WGS84). Buning uchun hokimiyat yoki kadastrdan rasmiy shape/GeoJSON fayli kerak.
- Butun tuman bo'yicha OSM binolar va yo'llar. Sandboxdan OSM, Geofabrik va OpenFreeMap serverlariga ulanib bo'lmaydi (proxy 403), shuning uchun yangi plitkalar yuklab olinmadi. **BLOCKED.**
- Haqiqiy bino balandliklari: OSM da yo'q.
