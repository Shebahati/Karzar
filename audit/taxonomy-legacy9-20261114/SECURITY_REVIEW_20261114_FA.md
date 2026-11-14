# PR #598 — گزارش کنترل امنیتی و اجرای محلی، ۱۴ نوامبر ۲۰۲۶

**محیط آزمون:** Runtime محلی دستیار، Python 3.13.5؛ بدون Docker و PostgreSQL. ارتباط به Production در هیچ مرحله استفاده نشد.

## گیت‌هایی که واقعاً اجرا شدند

| گیت | نتیجه | شواهد |
|---|---|---|
| ۲۱ آزمون Python موجود در TestLegacy9 | **PASS 21/21** | `python3 -m unittest discover -s tests -p test_legacy9_migration.py -v`، اجرای محلی |
| ممیزی واقعی فایل‌های ۰۱/۰۲ آپلودشده | **PASS** | `LEGACY9_READONLY_AUDIT_PASS`، ۱۳۸۵ محصول یکتا؛ ۹ دسته؛ آمار ۳۷۷/۲/۲۰/۳۵۷/۳۶۷/۲۶۲ |
| SHA256 دو CSV Snapshot | **PASS** | Category: `bdfb6a39d87120a882cf12484dcf309a629c283cc675281cb08cf399df4c31db` / Products: `fd304dd51d7266509a01420d934a7e8115ddb1ca4d59703a6857c2fb2ae0fc0b` |
| تولید SQL COMMIT مستقیم بدون authorization | **BLOCKED as expected** | `production_apply_not_explicitly_authorized_at_sql_renderer` |
| ساخت SQL sandbox برای DB موقت | **PASS** | فقط `current_database() <> 'karzar_legacy9_sandbox'`؛ بدون `karzar_staging` |
| تولید SQL rollback در sandbox | **PASS** | فقط `current_database()<>'karzar_legacy9_sandbox'`؛ بدون `karzar_staging` |
| تلاش استفاده از `karzar_staging` به‌عنوان sandbox | **BLOCKED as expected, both paths** | `GateError` |
| `python3 -m py_compile` برای migration و rollback | **PASS** | در Runtime محلی |
| `bash -n` روی `legacy9_local_verify.sh` | **PASS** | بدون اجرای فرمان‌های اسکریپت |

**هشدار:** موارد بالا اعتبارسنجی آفلاین/ایستا هستند. گیت‌های زیر هنوز **اجرا نشده‌اند** و PASS محسوب نمی‌شوند:

1. آزمون‌های جدید افزوده‌شده به TestLegacy9 پس از ۲۱ تست قبلی — برای اجرای کامل از `legacy9_local_verify.sh` استفاده شود.
2. SQL روی PostgreSQL 16 واقعیِ موقت، شامل APPLY و ROLLBACK آزمایشی.
3. Vitest/TypeScript/ESLint روی Checkout کامل Frontend پس از PR.
4. بازخوانی مجدد READ-ONLY از Production در روز انتشار.

## اصلاح امنیتی انجام‌شده

- فراخوان مستقیم `render_sql(..., commit=True)` اکنون حتی با دورزدن CLI هم `authorize_production_apply=true` را لازم دارد.
- برای Harness آزمایشی تنها نام DB `karzar_legacy9_sandbox` و مرجع مجوز تستی دقیق `KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION` پذیرفته می‌شود. حتی اگر SQL تولیدشده به Production منتقل شود، شرط نام دیتابیس باید آن را متوقف کند.
- Rollback آزمایشی نیز نام DB جداگانه دارد.
- اجرای مثبت PostgreSQL روی VPS زنده ممنوع است؛ فقط Docker محلی ایزوله `--network none` و بدون Port/Volume.
- `legacy9_local_verify.sh` کل زنجیره آزمون‌های Python، Snapshot، PostgreSQL موقت و Storefront را روی Ubuntu اپراتور اجرا می‌کند؛ بدون SSH یا دسترسی نوشتن به Production.

## محدودیت مجوز

قالب مجوز JSON خودش یک امضای رمزنگاری‌شده نیست؛ بنابراین **کنترل انسانی مستقل، تأیید هویت سرور، بررسی Manifest و فرمان APPLY جداگانه** هنوز قبل از هر DML/DDL الزامی است. مثبت‌شدن این تست‌ها هیچ مجوز Production ایجاد نمی‌کند.

**CHECKPOINT:** `SECURITY_REVIEW_PATCHED — EXISTING_21_PASS — NEW_TESTS_AND_PG_PENDING — NO_PRODUCTION_APPLY`.
