> **وضعیت سند:** این راهنما نسخه تاریخی V6 است و مرجع اجرایی انتشار فعلی نیست. پیش از هر عملیات، `docs/PRODUCTION_DEPLOYMENT_FA.md` و `docs/DEPLOYMENT_OPERATIONS_FA.md` را مبنا قرار دهید و SHA/وضعیت واقعی سرور را فقط‌خواندنی بررسی کنید. وجود دستور در این سند به معنی مجوز اجرا نیست.
# Trademun — دستورالعمل دیپلوی نسخه ۶ (V6)

**هدف:** انتشارهای Trademun به‌صورت مرحله‌ای، قابل‌ممیزی و کم‌ریسک؛ با حفظ داده‌ها، فایل‌های runtime و امکان بازگشت کنترل‌شده. این نسخه بر اساس تجربه انتشار 2.1.0 در ۱۰ دسامبر ۲۰۲۶ به‌روزرسانی شده است.

> این سند برای توسعه‌دهنده، اپراتور یا AI Agent نوشته شده است. ابتدا فقط بررسی و گزارش انجام شود. هیچ مرحله تغییردهنده‌ای بدون تأیید صریح کاربر اجرا نشود.

## ۱. اصول غیرقابل‌مذاکره

- مسیر سرور: `/opt/trademun`؛ سرویس‌ها: `api`, `scheduler`, `frontend`, `postgres`, `caddy`.
- قبل از انتشار، Git، نسخه فعال، Image IDها، سلامت DB، فضای دیسک و فایل‌های untracked بررسی شوند.
- قبل از pull/build/restart، بکاپ معتبر DB، runtime، Git bundle و imageهای لازم تهیه و صحت آن‌ها بررسی شود.
- `data/scheduler_status.json` و `scripts_backup_signals_log.sh` فایل‌های runtime/محلی‌اند؛ حذف، overwrite یا commit نشوند مگر با دستور صریح کاربر.
- ممنوع: `git reset --hard`, `git clean`, `docker compose down`, `docker volume prune`, `docker system prune`, `docker image prune -af` و حذف/بازسازی دیتابیس.
- هیچ‌گاه `.env`، JWT، API Key، رمزها، توکن‌ها یا هدرهای Authorization را چاپ یا در چت منتشر نکن.
- API و Scheduler باید در پایان از Image ID دقیقاً یکسان استفاده کنند.
- هیچ migration یا startup code نباید `signals_log` را حذف، truncate یا بازسازی کند.
- نام branch و SHA را با هم اشتباه نگیر. سرور می‌تواند روی `deploy/*` باشد و همان commit شاخه feature را اجرا کند.
- PR را merge نکن و شاخه اصلی را تغییر نده، مگر کاربر صریحاً تأیید کند.

## ۲. تعیین هدف و محدوده

قبل از هر دستور تغییردهنده، این موارد باید مشخص باشند:
- شاخه و SHA دقیق Commit مورد تأیید
- محدوده تغییر: فقط Frontend یا Backend/API و Scheduler یا هر سه
- وجود migration، تغییر Compose، Caddyfile، env یا ساختار DB
- تست‌های لازم و امکان نیاز به توقف سرویس

اگر هدف یا Commit مبهم است، متوقف شو و فقط سؤال ضروری را بپرس.

## ۳. پیش‌بررسی فقط‌خواندنی

روی سرور:

```bash
cd /opt/trademun
printf '\n===== GIT =====\n'
git branch --show-current
git rev-parse HEAD
git status --short
git log -1 --oneline

printf '\n===== SERVICES =====\n'
docker compose ps

printf '\n===== API / SCHEDULER IMAGE IDS =====\n'
docker inspect trademun-api trademun-scheduler --format '{{.Name}} {{.Image}}'

printf '\n===== DISK =====\n'
df -h /

printf '\n===== DB READINESS =====\n'
docker exec trademun-postgres pg_isready -U trademun -d trademun

printf '\n===== SIGNAL HISTORY BASELINE =====\n'
docker exec trademun-postgres psql -U trademun -d trademun -Atc "
SELECT COUNT(*), MIN(id), MAX(id),
MD5(COALESCE(STRING_AGG(id::text, ',' ORDER BY id),''))
FROM signals_log;
"
```

خروجی را ثبت کن. اگر tracked changes، سرویس ناسالم، DB غیرقابل‌دسترسی یا فضای ناکافی وجود دارد، انتشار را متوقف و علت را گزارش کن.

## ۴. بکاپ اجباری

از روش بکاپ معتبر و موجود پروژه استفاده کن؛ مسیر بکاپ جدید و زمان‌دار باشد. حداقل موارد زیر لازم‌اند:

1. PostgreSQL با فرمت قابل‌بازیابی؛ آرشیو با `pg_restore -l` بررسی شود.
2. baseline تاریخچه `signals_log`: تعداد، حداقل/حداکثر ID و MD5 فهرست مرتب IDها ذخیره شود.
3. Git repository bundle و metadata نسخه فعلی.
4. فایل‌های runtime و backupهای موردنیاز، به‌خصوص `data/scheduler_status.json` و `scripts_backup_signals_log.sh`.
5. image فعلی Backend و در صورت نیاز Frontend؛ فایل و حجم خروجی بررسی شود.
6. فضای دیسک بعد از بکاپ کنترل شود.

بکاپ ناقص، صفر بایت یا غیرقابل‌خواندن قابل‌قبول نیست. تا تأیید بکاپ، pull/build/restart ممنوع است.

## ۵. بررسی تغییرات پیش از انتشار

- تغییرات branch هدف را با commit فعلی مقایسه کن.
- این بخش‌ها را جداگانه بررسی کن: `api/database.py`, مدل‌ها، migrationها، Compose، `Caddyfile`، تنظیمات امنیتی و notifier/scheduler.
- هر SQL شامل `DROP`, `TRUNCATE`, حذف جدول، بازسازی جدول یا تغییر مخرب داده باید متوقف و گزارش شود.
- تغییرات `signals_log` فقط با منطق سازگار و غیرمخرب مجازند. حذف constraint قدیمی فقط پس از اثبات وجود جایگزین و بررسی duplicateها مجاز است.
- نام متغیرهای محیطی را بررسی کن، نه مقدار Secret را.
- تست اجرا‌نشده را Pass اعلام نکن.

## ۶. دریافت نسخه تأییدشده

از `reset --hard` استفاده نکن. پس از بررسی working tree و فایل‌های محلی:

```bash
cd /opt/trademun
git fetch origin
git status --short
git pull --ff-only origin <TARGET_BRANCH>
git rev-parse HEAD
```

SHA نهایی باید دقیقاً با Commit تأییدشده برابر باشد. اگر fast-forward ممکن نیست یا working tree تغییر کرده، متوقف شو؛ rebase/reset/clean خودکار انجام نده.

## ۶.۱. Migration اجباری تاریخچه بازپرداخت

این نسخه تغییر schema مربوط به `refund_requests` دارد که به‌صورت خودکار توسط `create_all` یا `migrate_db` تکمیل نمی‌شود. پس از pull نسخه تأییدشده و **قبل از بالا آوردن API جدید**، بکاپ بخش ۴ باید تأیید شده باشد؛ سپس migration زیر را روی PostgreSQL Production اجرا کن:

```bash
cd /opt/trademun
docker exec -i trademun-postgres psql -v ON_ERROR_STOP=1 -U trademun -d trademun < migrations/20261124_subscription_refund_history.sql
```

این migration:
- ستون `subscription_id_snapshot` را به‌صورت idempotent اضافه می‌کند.
- شناسه اشتراک فعلی را برای سوابق بازپرداخت در ستون snapshot کپی می‌کند.
- ستون `subscription_id` را nullable می‌کند تا سابقه بازپرداخت پس از حذف اشتراک باقی بماند.
- index مربوط به snapshot را ایجاد می‌کند.

اعتبارسنجی اجباری:

```sql
SELECT column_name, is_nullable
FROM information_schema.columns
WHERE table_schema='public' AND table_name='refund_requests'
  AND column_name IN ('subscription_id', 'subscription_id_snapshot')
ORDER BY column_name;

SELECT COUNT(*) AS missing_snapshot
FROM refund_requests
WHERE subscription_id IS NOT NULL
  AND subscription_id_snapshot IS NULL;
```

انتظار: هر دو ستون وجود داشته باشند؛ `subscription_id` nullable باشد؛ شناسه‌های قبلی در ستون snapshot حفظ شده باشند و `missing_snapshot=0` باشد. اگر migration یا بررسی نتیجه ناموفق شد، API جدید را بالا نیاور و ادامه انتشار را متوقف کن. فایل SQL برای PostgreSQL 16 است؛ آن را روی SQLite اجرا نکن.

## ۶.۲. کلید رمزنگاری اطلاعات اتصال ربات

پیش از فعال‌کردن اتصال نوبیتکس، مقدار `TRADING_BOT_ENCRYPTION_KEY` باید در `.env` سرور تنظیم شده باشد. این مقدار باید Base64 URL-safe از دقیقاً ۳۲ بایت تصادفی باشد؛ نمونه تولید محلی:

```bash
python -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))"
```

- کلید را فقط روی سرور تولید و در Secret Manager یا فایل `.env` با دسترسی محدود نگه‌داری کن؛ هرگز در Git، لاگ، خروجی ترمینال قابل اشتراک یا چت قرار نده.
- کلید باید بین تمام restartها و deployها ثابت بماند. تغییر آن بدون برنامه مهاجرت/رمزگشایی مجدد، کلیدهای API ذخیره‌شده کاربران را غیرقابل‌بازیابی می‌کند.
- قبل از فعال‌سازی اتصال، وجود متغیر را بدون چاپ مقدار بررسی و آزمون رمزگذاری/رمزگشایی یک credential آزمایشی را انجام بده.
- در صورت نبود یا نامعتبر بودن کلید، اتصال جدید باید fail-closed بماند؛ برای دورزدن خطا، رمزنگاری را غیرفعال نکن.

## ۷. Compose و build

```bash
cd /opt/trademun
docker compose config --quiet
```

فقط سرویس‌های تغییرکرده را build کن. برای انتشار کامل Backend و Frontend:

```bash
docker compose build api frontend
```

imageهای ساخته‌شده و فضای دیسک را ثبت کن. هیچ prune یا پاک‌سازی خودکار انجام نده.

## ۸. Rollout مرحله‌ای

### ۸.۱ Backend

```bash
docker compose up -d api
docker compose ps api
docker compose logs --tail=80 api
curl -fsS http://127.0.0.1:8000/health
```

منتظر healthy شدن API بمان. اگر startup، migration یا health check خطا دارد، ادامه نده.

### ۸.۲ Scheduler

فقط پس از سالم شدن API:

```bash
docker compose up -d scheduler
docker compose ps scheduler
docker inspect trademun-api trademun-scheduler --format '{{.Name}} {{.Image}}'
```

Image ID دقیق API و Scheduler باید یکسان باشد.

### ۸.۳ Frontend

```bash
docker compose up -d frontend
docker compose ps frontend
curl -sS -o /dev/null -w 'HTTP %{http_code}\n' http://127.0.0.1:3000/
docker compose logs --tail=80 frontend
```

اگر Caddyfile تغییر کرده است، ابتدا اعتبارسنجی و سپس reload/restart کنترل‌شده انجام بده. اگر تغییر نکرده، صرفاً برای عادت Caddy را restart نکن.

## ۹. اعتبارسنجی DB و تاریخچه سیگنال‌ها

- جدول‌های موردنیاز نسخه باید وجود داشته باشند.
- تعداد، MIN/MAX ID و MD5 رکوردهای baseline باید با قبل از انتشار برابر بماند.
- برای baseline دارای MAX ID مشخص، مقایسه تاریخی فقط روی `id <= baseline_max_id` انجام شود تا سیگنال‌های جدید باعث mismatch نشوند.
- تعداد کل فعلی ممکن است بعد از فعال‌شدن Scheduler بیشتر شود؛ افزایش رکورد جدید به‌تنهایی خطا نیست.
- duplicateهای سیگنال باز و وضعیت indexهای dedup بررسی شوند.
- هیچ رکورد تاریخی را برای سبز کردن تست حذف نکن.

## ۱۰. اجرای Audit خودکار V6

اسکریپت در مسیر `scripts/deploy_audit.sh` قرار می‌گیرد:

```bash
cd /opt/trademun
chmod +x scripts/deploy_audit.sh
./scripts/deploy_audit.sh
```

برای تطبیق SHA دقیق:

```bash
TRADEMUN_EXPECTED_COMMIT=<FULL_COMMIT_SHA> ./scripts/deploy_audit.sh
```

Audit فقط‌خواندنی است و Git، کانتینرها، Image IDها، DB، جدول‌ها، baseline سیگنال‌ها، endpointهای عمومی/محلی، Caddy و دیسک را بررسی می‌کند.

- `PASS`: بررسی موفق
- `WARN`: نیازمند بازبینی
- `FAIL`: مشکل یا بررسی ناموفق؛ علت باید مشخص شود
- `INFO`: اطلاعات تشخیصی

`not-configured` برای Docker healthcheck به معنی unhealthy نیست؛ در این حالت running بودن و تست کاربردی ملاک‌اند. اختلاف نام branch با SHA هدف اشتباه گرفته نشود.

## ۱۱. فعال‌سازی کنترل‌شده معاملات خودکار دمو

معاملات خودکار این نسخه فقط در حساب شبیه‌سازی (Paper) اجرا می‌شوند. فعال‌بودن گزینه کاربر به‌تنهایی کافی نیست؛ Scheduler نیز باید هر دو Worker زیر را اجرا کند.

در فایل محلی سرور `.env` (نه در Git) فقط پس از smoke test حساب دمو، این دو متغیر را فعال کن:

```dotenv
TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=true
TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=true
```

سپس فقط Scheduler را با همان image نسخه تأییدشده بازآفرینی کن و لاگ شروع Workerها را بررسی کن. قبل از rollout، تأیید کن:
- حساب Paper فعال است و حالت حساب روی Paper مانده است.
- کاربر واجد اشتراک ربات است (به‌جز مدیر)، تنظیم «ورود خودکار» را صریحاً روشن کرده و تنظیمات ریسک و هزینه‌های شبیه‌سازی را تأیید کرده است.
- نمادها، تایم‌فریم‌ها و جهت‌های موردنظر انتخاب شده‌اند.
- Worker مدیریت موقعیت و Worker ورود خودکار هر دو فعال‌اند؛ ورود خودکار بدون مدیریت موقعیت زمان‌بندی نمی‌شود.
- `execution_authorized=false`، مجوز API فقط READ و انتقال داخلی/سفارش واقعی/برداشت غیرفعال باقی می‌مانند.

چرخه ورود خودکار هر ۵ دقیقه اجرا می‌شود. حتی با روشن بودن Worker ممکن است معامله‌ای ایجاد نشود: نبود فرصت معتبر، نبود شواهد تاریخی کافی (حداقل ۲۰ نمونه گروهی)، نرخ برد کمتر از ۵۰٪، R:R خالص کمتر از ۱، بازار/سمت/اهرم غیرمجاز، محدودیت حجم/عمق یا سقف ریسک باعث رد فرصت می‌شوند. این رفتار حفاظتی است و نباید با حذف کنترل‌ها دور زده شود.

`TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED` فقط اسکن و نمایش فرصت‌ها را فعال می‌کند و جایگزین دو Worker بالا نیست.

برای بررسی پس از راه‌اندازی:

```bash
docker compose logs --since=15m scheduler | grep -E 'PaperWorker|PaperAutoEntry|OpportunityScanner'
```

اگر یکی از دو پیام فعال‌سازی Worker در لاگ نیست، معاملات خودکار را فعال‌شده فرض نکن. هرگز این تنظیمات را با مجوز سفارش زنده اشتباه نگیر.

## ۱۲. تست دستی اجباری

Audit جایگزین تست UI نیست. حداقل این موارد تست شوند:

- صفحه عمومی بدون ورود، SEO و مسیرهای اصلی
- ورود OTP، ورود با رمز، خروج و ورود مجدد
- داشبورد کاربر عادی، مدیر، اشتراک فعال و منقضی
- قیمت‌ها، ساعت بازار و WebSocket
- کارت سیگنال، جدول تایم‌فریم، عمق بازار و چیدمان کارت‌ها
- قفل بخش‌های ویژه برای مهمان و CTA یکسان
- Fear & Greed، Support/Resistance و Market Depth در چیدمان دسکتاپ
- موبایل و Bottom Navigation
- همه Modalها؛ × روی متن نیفتد و در جای درست باشد
- اعلان‌ها، آلارم‌ها، Scanner و مسیرهای مدیریتی
- Scheduler و ثبت سیگنال جدید بدون اعلان تکراری یا سیل پیام

موارد تست‌نشده صریحاً «تست‌نشده» گزارش شوند.

## ۱۳. توقف و rollback

در صورت FAIL مهم:
1. rollout بعدی را متوقف کن.
2. لاگ محدود و پالایش‌شده بگیر؛ JWT، Authorization، شماره تلفن یا Secret را منتشر نکن.
3. علت را مشخص کن؛ از restartهای تکراری و تغییرات تصادفی خودداری کن.
4. قبل از rollback، تفاوت نسخه DB/schema و image قبلی بررسی شود.
5. rollback فقط با بکاپ/image معتبر و پس از تأیید کاربر انجام شود.
6. دیتابیس را برای rollback کورکورانه restore نکن؛ ممکن است داده‌های تازه حذف شوند.

## ۱۴. گزارش پایان انتشار

گزارش نهایی شامل:
- نسخه/branch و SHA نهایی
- محدوده تغییرات و Image IDهای API/Scheduler/Frontend
- وضعیت پنج سرویس
- نتیجه endpointهای عمومی و محلی
- نتیجه DB و مقایسه baseline
- نتیجه Audit: PASS/WARN/FAIL
- تست‌های دستی انجام‌شده و تست‌نشده
- مسیر بکاپ و اعتبارسنجی آن
- مشکلات باقیمانده

صرفاً با HTTP 200 یا running بودن کانتینر، انتشار را کاملاً سالم اعلام نکن.
