# PUL TOPAR — music Shorts/Reels + haftalik uzun mix (avtomatik)

**Maqsad:** YouTube monetizatsiyasiga iloji boricha tezroq (va qoidalarga mos) chiqish, keyin barqaror daromad. Sifat > son.

## Nima qiladi
| Nima | Qachon | Qayerga |
|---|---|---|
| 1 ta Short/Reel (20–34 s) | kuniga 3 marta (13:15, 18:15, 23:15 UTC) | YouTube Shorts + Instagram Reels |
| 1 ta 45 daqiqalik mix (landshaft, tracklist + creditlar) | har yakshanba | YouTube (oddiy video) |

Har bir video noyob: har safar boshqa rang palitrasi, halqa qalinligi, matn; trek sifat filtridan o'tadi; bitta trek ko'pi bilan 2 videoda; faqat **bitta janr guruhi** (lofi, chillout, ambient, piano) — kanal nishasi aniq bo'lsin. Janrni `NICHE_GENRES` secret/env bilan o'zgartirish mumkin.

## Nega uzun mix ham bor
YouTube'da "qualified watch hours" faqat **ommaviy uzun videolardan** hisoblanadi; Shorts'dagi ko'rish vaqti bu soatlarga **qo'shilmaydi**. Shorts — tomoshabin va obunachi keltiradi, uzun mix — soatlarni yig'adi.

## MUHIM: monetizatsiya haqiqati (2026-noyabr holatiga ko'ra)
1. **Shartlar 1-fevral 2027 dan ikki baravar oshadi** (yangi arizachilar uchun): 1000 obunachi + 8000 soat yoki 20 mln Shorts ko'rish (90 kunda). Hozir: 1000 obunachi + 4000 soat yoki 10 mln. Fan-funding (a'zolik) darajasi: 500 obunachi + 3 yuklash + 3000 soat yoki 3 mln Shorts ko'rish. Yangi kanal uchun 2 oyda hozirgi shartga yetish juda qiyin — rejani 2027 shartiga qarab qiling.
2. **YPP faqat qo'llab-quvvatlanadigan mamlakatlarda.** Mening topgan manbalarimga ko'ra (2026-sentabr/oktabr) O'zbekiston hali YPP ro'yxatida yo'q, Markaziy Osiyoda faqat Qozog'iston bor; O'zbekiston va Google muzokaralari davom etmoqda, muddat e'lon qilinmagan. Kanal egasi haqiqatan YPP mavjud mamlakatda yashashi va o'z AdSense hisobidan foydalanishi kerak. **Lokatsiyani yolg'on ko'rsatmang, VPN bilan aldamang** — kanal o'chirilishi yoki to'lov berilmasligi mumkin. Shu sababli hozircha maqsad: auditoriyani yig'ish; YPP ochilganda tayyor bo'lasiz.
3. **"Generic / repetitive / template" siyosati.** YouTube bir xil shablonda ommaviy ishlab chiqarilgan videolarni monetizatsiyadan chiqaradi. Shuning uchun son kamaytirilgan va har video noyob qilingan, lekin 100% avtomat kanal baribir xavf ostida. Xavfni kamaytirish: kanalga aniq nom/banner/tavsif, playlistlar, uzun mix uchun chiroyli thumbnail (qo'lda 5 daqiqa), izohlarga javob berish, yaxshi treklarni o'zingiz tanlash (`music_library/`).
4. Shorts'dan daromad kichik (1000 ko'rishga odatda markazlar hisobida bir necha sent). Barqaror daromad uchun: uzun mixlar + qo'shimcha manbalar (affiliate havolalar, o'z raqamli mahsulotingiz, brend reklamalari).

## FAQAT SIZ QILADIGAN ishlar (bir martalik)
1. **GitHub**: public repo yarating, fayllarni (`.github` bilan) yuklang. Settings → Actions → General → Workflow permissions → *Read and write*.
2. **Kalitlar** (Settings → Secrets and variables → Actions):
   - `JAMENDO_CLIENT_ID` — devportal.jamendo.com
   - `GEMINI_API_KEY` — aistudio.google.com (bepul); `GROQ_API_KEY` — console.groq.com (zaxira)
   - `YOUTUBE_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET` — console.cloud.google.com: YouTube Data API v3 yoqing, API key va OAuth client (Desktop) yarating, OAuth consent screen holati **In production**
   - `YT_REFRESH_TOKEN` — kompyuteringizda `python auth_youtube.py CLIENT_ID CLIENT_SECRET`
   - `IG_USER_ID`, `IG_ACCESS_TOKEN` — Instagram Professional akkaunt + Facebook Page + Meta developer app; muddatsiz Page token oling
3. **YouTube API audit formasi** (support.google.com/youtube/contact/yt_api_form) — aks holda API orqali yuklangan videolar private bo'lib qoladi.
4. Actions → har ikkala workflow'da **Run workflow** bilan sinab ko'ring.

## Sozlamalar
- `config.py`: `YT_DAILY_CAP` (4), `IG_DAILY_CAP` (3), `NICHE_GENRES`.
- Jadval: `.github/workflows/run.yml` (Shorts), `weekly_mix.yml` (uzun mix).
- Oflayn sinov: `python main.py --demo`, `python longmix.py --demo`.
- Music_library: o'zingiz ishongan manbadan (YouTube Audio Library, Pixabay) mp3 qo'shsangiz, bot ularni ham ishlatadi.

## Cheklovlar (halol)
- Content ID da'volaridan 100% himoya yo'q (CC treklar ba'zan noto'g'ri ro'yxatdan o'tadi).
- Instagram/YouTube yuklash kodi internetsiz sinalmagan (video yasash, baza, mix yig'ish sinalgan). Birinchi ishga tushirishdagi xatoni log'dan menga yuboring.
- Jamendo API tijoriy foydalanish shartlarini monetizatsiya yoqishdan oldin o'qib chiqing.

`PROMPT.md` — shu tizimni noldan qayta yaratish uchun tayyor prompt.
