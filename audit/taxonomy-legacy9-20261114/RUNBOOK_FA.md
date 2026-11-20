# کارزار — راهنمای اجرای مستقل از Cursor برای PR #598

**وضعیت: CODE + LOCAL OFFLINE TESTS — NO PRODUCTION APPLY.**

## نقطه شروع و مبنا

PR: https://github.com/Shebahati/Karzar/pull/598  
Branch: `fix/issue-354-legacy9-taxonomy-resolution`

Snapshot read-only مورخ ۲۰۲۶-۱۱-۱۲؛ تولیدشده از کانتینر `lathe_postgres` روی VPS مجاز:

- `01_ALL_CATEGORIES.csv` — ۱۳۵ دسته، SHA256 `bdfb6a39d87120a882cf12484dcf309a629c283cc675281cb08cf399df4c31db`
- `02_LEGACY_9_PRODUCTS.csv` — ۱۳۸۵ محصول، SHA256 `fd304dd51d7266509a01420d934a7e8115ddb1ca4d59703a6857c2fb2ae0fc0b`

روی سیستم مالک، ابتدا فایل‌ها را در مسیر واقعی زیر قرار بده:

`$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324/`

### ممیزی آفلاین واقعی (صفر دسترسی به شبکه/دیتابیس)

```bash
cd /path/to/worktree-of-PR598  # باید شاخه fix/issue-354-legacy9-taxonomy-resolution باشد
ROOT="$(git rev-parse --show-toplevel)"
DATA="$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324"
python3 "$ROOT/scripts/catalog_target/legacy9_migration.py" audit \
 --products "$DATA/02_LEGACY_9_PRODUCTS.csv" \
 --categories "$DATA/01_ALL_CATEGORIES.csv" \
 --output "$HOME/Downloads/KARZAR_LEGACY9_PR598_AUDIT"
```

این اسکریپت با کتابخانه استاندارد Python اجرا می‌شود؛ هیچ اتصال DB و هیچ DDL/DML انجام نمی‌دهد.

### آزمون‌های محلی

```bash
cd "$(git rev-parse --show-toplevel)"
python3 -m unittest discover -s tests -p 'test_legacy9_migration.py' -v
python3 -m py_compile scripts/catalog_target/legacy9_migration.py scripts/catalog_target/legacy9_rollback.py
```

تست‌ها از داده ساختگیِ مبتنی بر فایل تصمیم‌های قفل‌شده و یک Fixture دسته‌ها استفاده می‌کنند. PASS این تست‌ها **معادل تست PostgreSQL زنده یا اجرای SQL نیست**.

## گیت‌های تأیید و اجرای مهاجرت

1. `locked_sku_decisions_1385.csv` فقط **پیشنهاد** است و همه ۱۳۸۵ ردیف همچنان در وضعیت `PENDING/NO_APPLY` هستند.
2. تصمیم مالک برای ۶ دسته جدید (۳ ضروری، ۳ مشروط) و برای `TX-OWNER-001` باید جداگانه ثبت شود. ۲ دسته `POLICY_BLOCKED` هیچ مجوز ساختی ندارند.
3. تحقیق ۳۶۷ `HOLD` و رفع اختلاف سیاستی ۲۶۲ `HOLD_POLICY` تا حل قطعی مانع محسوب می‌شوند.
4. Snapshot تازه با READ-ONLY باید از همان Production DB استخراج و ممیزی شود. Snapshot قدیمی ممکن است به علت تغییرات زنده دیگر معتبر نباشد.
5. `prepare-validate` و `prepare-apply` هر دو نیازمند **فایل انتشار تأییدشده مالک** هستند؛ این مخزن **هیچ فایل مجوز فعال** ندارد.
6. پیش از APPLY، SQL تولیدشده باید روی PostgreSQL هم‌نسخه در تراکنش `ROLLBACK` تست شود. سپس با مجوز جداگانه مالک، اجرای صریح روی VPS ممکن است.
7. هر `COMMIT` از جانب اپراتور و نه ChatGPT یا Cursor انجام می‌شود. اسکریپت Python فقط SQL تولید می‌کند و آن را اجرا نمی‌کند.

### ساختار JSON مجوز (فقط الگو، نه مجوز)

`owner_release_template.json` آگاهانه `PENDING` و `false` است. پس از بررسی مالک، باید سند دارای شناسه تأیید واقعی، SHA256 سه فایل، فهرست صریح محصول‌ها، و جدول دسته‌های جدید با Slug و Parent تأییدشده باشد.

`approved_product_ids` تنها می‌تواند شامل شناسه‌هایی باشد که در برنامه فعلی `MOVE_EXISTING_REVIEW` یا `MOVE_NEW_REVIEW` هستند. `KEEP`، `HOLD` و `HOLD_POLICY` تحت هیچ شرایطی با جعل Approval ساده وارد این مرحله نمی‌شوند.

برای Preview با مجوز آماده و معتبر:

```bash
python3 scripts/catalog_target/legacy9_migration.py prepare-validate \
 --products "$DATA/02_LEGACY_9_PRODUCTS.csv" \
 --categories "$DATA/01_ALL_CATEGORIES.csv" \
 --owner-release /path/to/OWNER_APPROVED_RELEASE.json \
 --output /tmp/legacy9-owner-review
```

این دستور **SQL با پایان ROLLBACK** می‌سازد. آن را به‌طور خودکار اجرا نمی‌کند.

در حالت `prepare-apply` تولید فایل `COMMIT` فقط وقتی مجاز می‌شود که در سند مستقل `authorize_production_apply` دقیقاً `true` باشد. در حالت `prepare-rollback` مجوز جداگانه `authorize_production_rollback=true` و `rollback_approval_reference` لازم است. کدهای اپراتوری هیچ حذف دسته، قیمت، موجودی یا وضعیت فعال ندارند.

**نکته درباره بازگشت:** برای تولید Rollback باید `approval_reference` همان ارجاع Apply اصلی باشد تا رسیدهای Audit شناسایی شوند؛ مجوز جدید بازگشت باید در `rollback_approval_reference` ثبت شود و `authorize_production_apply=false` باشد. خود دسته‌های تازه‌ساخته‌شده پس از بازگشت محصولات، برای جلوگیری از شکست لینک‌های SEO حذف خودکار نمی‌شوند.

## وضعیت ظاهری فروشگاه

دسته‌های فعلی با نام و Slug موجود حفظ می‌شوند؛ دسته جدید صرفاً پس از ایجاد واقعی و داشتن محصول در API می‌تواند به لینک خریدار تبدیل شود. متن `دسته‌های قدیمی در انتظار بازطبقه‌بندی` نباید تا حل همه موارد حذف شود. هر ادعای "SEO Redirect PASS" مستلزم آزمون HTTP واقعی است.

## معیار خروج از Draft

- گیت‌های محصولی/دسته‌ای تأییدشده، مانده HOLD صفر یا تصمیم رسمی و صریح برای نگهداری دسته‌ها.
- آزمون SQL روی PostgreSQL و شواهد Rollback واقعی روی محیط غیرتولیدی.
- بررسی URLهای قدیمی و Product SEO؛ عدم ساخت لینک به دسته غایب.
- ممیزی محلی Storefront/Vitest/TypeScript/Build (GH Actions در دسترس نیست).
- بازبینی دستی مالک. **بدون مجوز تازه، نه Merge و نه Deploy و نه Production APPLY انجام نمی‌شود.**

## آزمون مستقل PostgreSQL 16 بدون دسترسی Production (افزوده‌شده ۱۴ نوامبر)

اسکریپت `scripts/catalog_target/legacy9_pg_isolated.py` برای آزمایش SQL تولیدی روی **یک PostgreSQL کاملاً موقت و ایزوله** طراحی شده است، نه برای اجرا روی VPS زنده.

پیش‌شرط‌ها: Docker محلی و تصویر `postgres:16-bookworm` موجود باشد. اسکریپت اگر `DOCKER_HOST` یا `DOCKER_CONTEXT` تنظیم باشد، اتصال Docker ریموت باشد، یا نام سرور VPS با محیط اجرا مطابقت داشته باشد، **مسدود می‌شود**. کانتینر با `--network none` و `--tmpfs` ساخته و در پایان حذف می‌شود؛ هیچ Volume یا Port عمومی تخصیص داده نمی‌شود.

```bash
cd /path/to/PR598-worktree
DATA="$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324"
docker image inspect postgres:16-bookworm >/dev/null || docker pull postgres:16-bookworm
python3 scripts/catalog_target/legacy9_pg_isolated.py \
  --products "$DATA/02_LEGACY_9_PRODUCTS.csv" \
  --categories "$DATA/01_ALL_CATEGORIES.csv" \
  --report "$HOME/Downloads/PR598_POSTGRES_ISOLATED_TEST.json"
```

آزمون‌ها در کانتینر موقت شامل `validate-only` با ROLLBACK، آزمون منفی Drift نام، اجرای `APPLY` آزمایشی ۳۷۷ انتقال و ساخت ۶ دسته فقط داخل Sandbox، اجرای Rollback و رد اجرای Rollback تکراری است. برای Sandbox **مجوز ساختگی صرفاً در حافظه / فایل موقت** استفاده می‌شود و این هیچ مجوز واقعی Production ایجاد نمی‌کند.

**وضعیت فعلی:** این اسکریپت روی GitHub ثبت شده ولی در محیط دستیار Docker و PostgreSQL محلی وجود ندارد؛ بنابراین اجرای مثبت، نتیجه PASS یا نتیجه Rollback واقعی هنوز قابل ادعا نیست. بعد از اجرای آن روی ایستگاه کاری، گزارش JSON و خروجی کامل باید در شواهد PR ثبت شود.

**معیار حفاظت:** هیچ `--network host`، اتصال VPS، Port، Volume پایدار، تغییر `karzar_staging` واقعی، Merge یا Deploy توسط این آزمون مجاز نیست.

## تک‌دستور آزمایش محلی (همه گیت‌های بدون GitHub Actions)

پس از Fetch شاخه `fix/issue-354-legacy9-taxonomy-resolution` در یک Worktree مستقل و اطمینان از پاک‌بودن `git status`:

```bash
docker image inspect postgres:16-bookworm >/dev/null || docker pull postgres:16-bookworm
bash scripts/catalog_target/legacy9_local_verify.sh \
  "$HOME/Downloads/KARZAR_LEGACY_9_AUDIT_20261112_134324"
```

این Runner قبل از هر آزمون، SHA256 دو خروجی تاریخی ۱۳۵ دسته و ۱۳۸۵ محصول را کنترل می‌کند؛ آزمون‌های Python و ممیزی بدون تغییر را انجام می‌دهد، سپس از PostgreSQL موقت با نام **`karzar_legacy9_sandbox`** (نه دیتابیس Production با نام `karzar_staging`) برای آزمون تراکنش استفاده می‌کند، و در پایان Vitest/TypeScript/ESLint را روی Storefront بررسی می‌کند.

**نکته امنیتی:** فایل مجوز آزمایشی صرفاً نام/کد Snapshot اصلی را به‌عنوان شناسه پژوهش نگه می‌دارد؛ ولی **تمام SQLهای Sandbox با `current_database()='karzar_legacy9_sandbox'` قفل شده‌اند**. پس انتقال SQL آزمایش به دیتابیس زنده `karzar_staging` باید متوقف شود.

این Runner مجوز Production نیست؛ خود به سرور وصل نمی‌شود، هیچ HTTP POST یا SSH ندارد، و با خطا Fail-Closed می‌ماند. نصب Docker باید روی ایستگاه کاری محلی و Context آن Unix-local باشد؛ `DOCKER_HOST`/Context از راه دور توسط ابزار آزمایشی رد می‌شود.

**تا قبل از ارسال لاگ واقعی Runner، وضعیت PostgreSQL و Next.js همچنان `NOT_EXECUTED` است.**
