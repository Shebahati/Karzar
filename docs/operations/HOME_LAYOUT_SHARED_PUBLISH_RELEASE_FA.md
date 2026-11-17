# انتشار قابل‌تأیید کروسل‌های صفحه اصلی — مرحلهٔ ۱

**وضعیت:** PR در حالت Draft است. مالک در ۱۷ نوامبر ۲۰۲۶ فقط فایل مشترک میزبان و پشتیبان را آماده کرده است؛ **هیچ کانتینری تغییر نکرده، هیچ کدی مستقر نشده و دیتابیس دست‌نخورده است.**

## علت و محدوده

پیش از این، `POST /api/home-layout/publish` در Admin داخل کانتینر خود فایل
`public/home-layout.json` را می‌نوشت و سپس تلاش می‌کرد مسیر نسبی `../Storefront/public`
را هم بنویسد. چون `karzar_admin` و `karzar_shop` کانتینرهای جدا هستند، عملیات
می‌توانست موفق اعلام شود ولی `karzar_shop` فایل image-baked قدیمی را سرو کند.

در Snapshot واقعی 2026-11-17:

- Admin: `publishedAt=2026-11-15T14:48:17.655Z`
- Admin: `carousel-industrial.enabled=false`
- Admin: `carousel-industrial.categoryId=121` و `categorySlug=دستگاه-ابزار-تیزکن`
- Storefront: `publishedAt=null` و `carousel-industrial.enabled=true`

**همین Snapshot ادمین منبع مهاجرت است؛ از فایل پیش‌فرض Storefront استفاده نکنید.**

## معماری موقت مرحلهٔ ۱

- یک دایرکتوری پایدار روی **میزبان**، به‌صورت bind-mount در هر دو کانتینر
  (`/app/runtime/home-layout`) در دسترس است.
- Admin فقط پس از اعتبارسنجی نشست امضاشدهٔ مدیر، Origin و بدنهٔ JSON، فایل
  `home-layout.json` را در این مسیر با replace اتمیک می‌نویسد.
- Storefront فایل را از `GET /api/storefront/home-layout` در زمان درخواست
  می‌خواند (`no-store`، بدون cache فایل image-baked).
- Admin بعد از نوشتن، **همان مسیر عمومی Storefront** را درخواست می‌کند؛ فقط در
  صورت انطباق `publishedAt` و همهٔ `sections` پاسخ موفق می‌دهد.
- اگر متغیرهای محیطی یا mount تنظیم نشده باشند، **انتشار 503** می‌دهد؛ اگر
  Storefront همان داده را تأیید نکند، **502** می‌دهد (نوشتن شاید موفق شده باشد).
- تا پیش از cutover، Storefront همچنان از فایل استاتیک خود می‌خواند؛ Admin
  پیش‌نویس محلی را نمایش می‌دهد اما انتشار جدید را قبول نمی‌کند.

این راه‌حل **موقت** است. مرحلهٔ ۲ دیتابیس/API مرکزی با تاریخچه و مجوز مستقل است.

## پیش‌نیازها (بدون اجرا در این PR)

۱. برنامهٔ rollback، image tags و مشخصات فعلی docker هر دو کانتینر را ثبت کنید.
   هیچ کانتینر candidate/DB/API را لمس نکنید.
۲. نسخهٔ Admin را از کانتینر فعلی **قبل از هر بازاستقرار** بردارید و در جای امن
   backup کنید. هش هر دو فایل و ID کانتینرها را حفظ کنید.
۳. فضای میزبان پیشنهادشده: `/opt/karzar/state/home-layout/`. بررسی واقعی
   2026-11-17 نشان داد هر دو کانتینر با `uid=1001(nextjs)` و
   `gid=65534(nogroup)` اجرا می‌شوند و `HostConfig.Binds=null` است.
   مسیر میزبان با `owner=1001:65534` و `mode=0750`، فایل با
   `owner=1001:65534` و `mode=0640` ساخته شود؛ هرگز `chmod 777` نشود.
   `docker cp` از کانتینر را root-owned فرض کنید و پس از کپی، مالکیت
   فایل مشترک را صریحاً تعیین کنید. فایل backup جداگانه و root-only بماند.
۴. مقدار اولیهٔ `home-layout.json` باید دقیقاً فایل فعلی `karzar_admin`
   باشد. با `python3 -m json.tool` اعتبارسنجی کنید. علاوه بر آن **assert**
   کنید `publishedAt` برابر Snapshot بالا و `carousel-industrial.enabled`
   برابر `false` باشد. اگر فرق کرده، توقف و تصمیم با مالک.
۵. پیش از انتشار تصویر جدید، کد test/typecheck/lint و تست smoke محیط staging
   انجام شود.

## قرارداد mount و runtime env

دایرکتوری میزبان باید در هر دو کانتینر به یک مسیر **یکسان** وصل شود:

| کانتینر | Bind mount | Environment |
|---|---|---|
| `karzar_shop` | `/opt/karzar/state/home-layout:/app/runtime/home-layout:ro` | `HOME_LAYOUT_SHARED_DIR=/app/runtime/home-layout` |
| `karzar_admin` | `/opt/karzar/state/home-layout:/app/runtime/home-layout:rw` | `HOME_LAYOUT_SHARED_DIR=/app/runtime/home-layout`, `HOME_LAYOUT_ADMIN_ORIGIN=https://admin.karzartools.com`, `HOME_LAYOUT_VERIFY_URL=https://www.karzartools.com/api/storefront/home-layout` |

**مهم:** mount را نمی‌توان با `docker update` به کانتینر درحال‌اجرا افزود؛
استقرار با capture/restore مشخصات فعلی و رویهٔ rollback لازم است.
رویه‌های Storefront-only و Admin-only بعدی باید **bind mount و متغیرها را حفظ کنند**.
اجرای کورکورانهٔ `deploy-frontend.sh` که volume را پاس نمی‌دهد ممنوع است؛
قبل از release، آن مسیر را سازگار کنید یا از مسیر استقرار حفظ‌کنندهٔ spec استفاده کنید.

## ترتیب release با مالک

۱. Backup و seed و sanity-check روی میزبان، قبل از توقف هر کانتینر.
۲. Shop image مرحلهٔ ۱ در staging، با mount read-only و env، تست:
   `GET /api/storefront/home-layout` → HTTP 200 و هدر `X-Home-Layout-Source: shared`.
۳. تأیید کنید `publishedAt` همان تاریخ Admin است، و کروسل دستگاه صنعتی
   غیرفعال شده است؛ دستهٔ ID 121 صرفاً نگهداری شود، بدون تغییر taxonomy.
۴. Admin image مرحلهٔ ۱ را با mount write و متغیرهای ذکرشده در staging مستقر کنید.
۵. از پنل، تغییر بی‌خطر متن یک کروسل و Publish؛ پاسخ فقط در صورت read-back
   کامل موفق شود. یک درخواست ناشناس/Origin نامعتبر باید 401/403 بگیرد.
۶. تست شکست: mount غایب → 503؛ URL verify نادرست → 502، بدون toast موفق.
۷. بعد از تمام gateها، **با اجازهٔ مجدد مالک** cutover Production و smoke:
   - `curl -i https://www.karzartools.com/api/storefront/home-layout`
   - تطبیق `publishedAt` و `sections` با فایل host
   - چک روشن/خاموش و ترتیب کروسل در دسکتاپ/موبایل
   - کنترل اینکه تغییرات جدید پس از refresh دیده می‌شوند
۸. اطمینان از دوام تنظیمات پس از redeploy **نامرتبط** هر کدام از دو سرویس.

## Rollback

از image و run spec قبلی هر کانتینر استفاده شود؛ backup میزبان **حذف نشود**.
در صورت شکست verified publish، بدون تکرار کورکورانه، ابتدا
`/api/storefront/home-layout` و فایل host را مقایسه کنید؛ پاسخ 502 به
معنای «وضعیت نامشخص» است و **به معنی rollback خودکار نیست**.
هیچ UPDATE/DELETE در دیتابیس یا تغییر category انجام نمی‌شود.

## استقرار از وضعیت واقعی ۱۷ نوامبر ۲۰۲۶

بررسی مالک در VPS (خواندنی):

| سرویس | Image revision | Image digest |
| --- | --- | --- |
| Shop | `ce04154af8db541ed6e6eea493dffa7e62bb9f08` | `sha256:6d9d0fc3cf721419ee0b2aecdb32538bd6f8f5c2f34f404a4eed920b7d2d0677` |
| Admin | `f6dfe3c3a43d52b86e2b2220c05447df18a25df9` | `sha256:26b4485c6248556a4261ea38f25ca4fd67693ece1d7421c7d7df61186bf0f130` |

- هر دو `bridge`، `unless-stopped`، `Binds=null` هستند. Shop روی
  `127.0.0.1:3000` و Admin روی `127.0.0.1:3001` فعال‌اند. در زمان
  بررسی `3010` و `3011` شنونده نداشتند؛ هنگام candidate دوباره چک شوند.
- فضای خالی root filesystem حدود **۱۵ GiB** است (۸۵٪ پر). **روی VPS build نکنید**؛
  تنها images از قبل ساخته‌شده با بررسی digest و برچسب revision وارد شود.
  قبل از `docker load` اندازهٔ bundle و `docker system df` بررسی شود.
- **Admin روی `f6dfe3c3` قدیمی‌تر از Shop روی `ce04154a` است**؛
  جهش به یک image ساخته‌شده از main به‌معنی تغییرات غیرمرتبط Admin نیز
  هست. انتشار مستقل Admin/Shop نیازمند diff audit و تأیید مالک است؛
  فرض برسان‌بودن کد تولید وجود ندارد.
- فایل مشترک روی میزبان **با تأیید کاربر ساخته شده**، بدون تعویض کانتینر:
  `/opt/karzar/state/home-layout/home-layout.json` (UID 1001,
  GID 65534, mode 0640). فایل پشتیبان:
  `/opt/karzar/state/home-layout-backups/admin-20261117T094047Z.json`.
  SHA256 مشترک:
  `41dc02419b9762360cc3112d4b2234af7fca27b0de8f7e22adf9b8f8e09bc5a5`.
  بعد از هر مرحله قبل از publish جدید، وضعیت را دوباره چک کنید.
- **`deploy-frontend.sh` فعلی unsafe است**: هر دو container را حذف
  و بدون volume و rollback می‌سازد. برای این پروژه از آن استفاده
  نکنید. حتی deploymentهای storefront-only/admin-only فعلی snapshot
  کانتینر **قدیمی و بدون mount** را capture می‌کنند؛ پس قبل از اولین
  cutover به release path اختصاصی و تست‌شده برای inject کردن mount
  و runtime env نیاز است، نه اجرای اسکریپت قدیمی به‌شکل عادی.
- Candidate باید فایل stage جدا از live داشته باشد؛ هرگز کپی shared live
  را با Admin candidate در حالت write mount نکنید. برای smoke publish،
  آدرس verify باید Shop candidate را هدف بگیرد، نه Shop اصلی.
- گیت‌های CI قبلی pass نشده‌اند. PR باید Draft بماند تا typecheck،
  lint، test و candidate smoke واقعی با نتیجه ثبت‌شده تمام شود.

## خارج از محدوده

Hero Studio و API-read هیرو، انتخاب محصولات پرفروش، taxonomy phase 1،
و مهاجرت مرکزی Home Layout به PostgreSQL در این PR تغییر نمی‌کنند.

## وضعیت runtime مشاهده‌شده (2026-11-17)

```
karzar_admin: User=nextjs, uid=1001, gid=65534, Binds=null
karzar_shop:  User=nextjs, uid=1001, gid=65534, Binds=null
```

این داده‌ها فقط وضعیت زمان بررسی را توصیف می‌کنند. پیش از cutover باید دوباره
`docker inspect` و `docker exec ... id` بررسی شوند. تا زمان تصویب و اجرای
release، هیچ تغییر برنامه‌ای در این دو کانتینر نباید اعمال شود.
