# راهنمای استقرار Production — فقط Storefront (`karzar_shop`)

این سند مکانیزم دائمی **Deploy Storefront Only** را توضیح می‌دهد. این workflow جایگزین `Deploy Production` یا `deploy-frontend.sh` **نیست**؛ فقط کانتینر فروشگاه را عوض می‌کند.

## ۱. محل workflow در GitHub

1. مخزن `Shebahati/Karzar` → تب **Actions**
2. در لیست سمت چپ: **Deploy Storefront Only**
3. دکمه **Run workflow**
4. شاخه را حتماً **`main`** بگذارید (نه شاخه feature)

## ۲. حالت `validate-only`

| ورودی | مقدار |
|--------|--------|
| **mode** | `validate-only` |
| **expected_sha** | SHA کامل ۴۰ کاراکتری همان commit روی `main` که می‌خواهید منتشر شود |
| **confirmation** | خالی بماند |

این حالت:

- تصویر Docker فروشگاه را می‌سازد و checksum / برچسب OCI را بررسی می‌کند
- تست‌های Vitest مربوط به checkout و پس‌زمینه سفید کارت را اجرا می‌کند
- روی VPS تصویر را load می‌کند، کانتینر **candidate** روی `127.0.0.1:3010` smoke می‌زند
- **`karzar_shop` production (`127.0.0.1:3000`) را دست نمی‌زند**

برای هر release جدید، **اول** همیشه `validate-only` بزنید.

## ۳. پیدا کردن SHA دقیق `main`

```bash
git fetch origin
git rev-parse origin/main
```

یا در GitHub: صفحه commit روی `main` → کپی کامل SHA.

**مهم:** مقدار `expected_sha` باید **دقیقاً** همان revision باشد که workflow روی آن dispatch شده است (GitHub Actions `github.sha` همان run). SHA قدیمی با workflow تازه روی `main` رد می‌شود.

## ۴. حالت `deploy`

| ورودی | مقدار |
|--------|--------|
| **mode** | `deploy` |
| **expected_sha** | همان SHA تأییدشده در validate-only |
| **confirmation** | دقیقاً: `deploy-storefront-only` |

پس از gateها، job **VPS deploy karzar_shop** با Environment **`production`** اجرا می‌شود (تأیید Owner در GitHub).

## ۵. تأیید Production در GitHub

Environment **`production`** باید reviewer اجباری داشته باشد (مثلاً Owner). تا approve نشود، swap کانتینer انجام نمی‌شود. workflow هیچ bypass برای reviewer ندارد.

## ۶. خواندن نتیجه smoke

در log jobهای `VPS validate` و `VPS deploy` دنبال این خطوط باشید:

- `SMOKE_STOREFRONT_ONLY_OK`
- `STOREFRONT_ONLY_VALIDATE_OK`
- `STOREFRONT_ONLY_DEPLOY_OK`
- در صورت شکست: `ROLLBACK_OK` یا `MANUAL_RECOVERY_REQUIRED`

Smoke شامل: خانه فروشگاه، `/catalog`, API `/ready`, Admin `/login` (بدون restart), و بررسی read-only که bundle checkout فیلد `acquisition` را با flag غیرفعال ارسال نکند.

## ۷. تصویر قبلی (rollback)

قبل از swap، state در VPS ذخیره می‌شود:

`/opt/karzar/incoming/<SHA>/storefront-only/state/rollback.env`

فیلد `PREVIOUS_SHOP_IMAGE` همان tag/image قبلی است (مثلاً `karzar-shop:sha-…`). تصویر قبلی **حذف نمی‌شود**.

## ۸. وضعیت rollback خودکار

| خروجی | معنی |
|--------|------|
| `DEPLOY_RECOVERED_AFTER_ROLLBACK` | swap شکست خورد؛ `karzar_shop` به image قبلی برگشت |
| `ROLLBACK_FAILED` / `MANUAL_RECOVERY_REQUIRED` | بازگشت خودکار ناموفق — مداخله دستی روی VPS لازم است |

## ۹. توقف در زمان Deployment Freeze

اگر variable **`KARZAR_DEPLOY_FREEZE`** = `true` باشد، workflow در gate اول (و قبل از deploy روی VPS) **fail-closed** می‌شود. تا Owner freeze را بردارد و incident را مستند کند، dispatch نکنید.

## ۱۰. کانتینرهایی که این workflow **حق دست زدن ندارد**

| سرویس | کانتینر | مجاز |
|--------|---------|------|
| API | `lathe_api` | فقط health read-only |
| Admin | `karzar_admin` | فقط health read-only |
| DB | `lathe_postgres` | ممنوع |
| Redis | `lathe_redis` | ممنوع |
| Storefront | `karzar_shop` | **تنها هدف deploy** |

همچنین ممنوع: `deploy-production.yml`, `deploy-backend.sh`, `deploy-frontend.sh`, تغییر Nginx، `/opt/karzar/Karzar` sync، آپلودها، دیتابیس.

## مثال: اولین استقرار پس از merge شدن PR #576 (workflow + اصلاحات ایمنی)

Workflow فقط SHAای را می‌پذیرد که **همان commit اجرای Actions** باشد (`expected_sha == github.sha`).

پس از merge شدن PR #576 روی `main`:

1. آخرین commit روی `main` را بگیرید:

```bash
git fetch origin
git rev-parse origin/main
```

2. در GitHub Actions شاخه **`main`** را انتخاب کنید (Run workflow روی tip فعلی `main`).

3. **`expected_sha`** را برابر همان SHA چاپ‌شده بگذارید — نه یک merge قدیمی‌تر مثل `e7f27e02…` مگر اینکه هنوز HEAD باشد.

Release معتبر باید شامل hotfix checkout PR #574 (`dce2eb8c…` ancestor) **و** تغییرات PR #575 (پس‌زمینه سفید) **و** خود workflow PR #576 باشد؛ merge commit جدید `main` همه را دارد.

**گام ۱ — validate-only**

- mode: `validate-only`
- expected_sha: `<خروجی git rev-parse origin/main پس از merge PR #576>`

**گام ۲ — deploy**

- mode: `deploy`
- expected_sha: همان SHA بالا
- confirmation: `deploy-storefront-only`

Build-args ثابت: `NEXT_PUBLIC_USE_MOCK=false`, API/SITE/GA4 production, **`NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION=false`**.

### مرجع تاریخی (قبل از PR #576)

| merge PR #575 | `e7f27e029dee3680dd86edddbe8f83b7a19c4835` |
| merge PR #574 | `70ed0bdc0702aa58026a5dcf28d221404cbcd2b2` |

این SHAها فقط وقتی معتبرند که **HEAD فعلی `main`** باشند؛ پس از mergeهای بعدی باید SHA جدید استفاده شود.

---

مرجع فنی: `.github/workflows/deploy-storefront-only.yml`, اسکریپت‌ها در `deploy/staging/scripts/deploy-storefront-only.sh`.
