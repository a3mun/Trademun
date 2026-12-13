# راهنمای آزمون محلی ربات نوبیتکس — Paper Trading

این راهنما برای اجرای آزمون روی **پوشه اصلی پروژه** و شاخه توسعه `feature/trading-bot-nobitex-v1` است. اجرای آن فقط باید از دیتابیس مستقل `data/trading_bot_merged_preview.db` استفاده کند؛ دیتابیس اصلی `data/trademun.db` و Production نباید تغییر کنند.

## ۱. کنترل شاخه و وضعیت مخزن

در PowerShell:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"
git status --short --branch
git fetch origin
git pull --ff-only origin feature/trading-bot-nobitex-v1
git rev-parse --short HEAD
```

اگر تغییر محلی مشاهده شد، پیش از هر اقدامی آن را بررسی و حفظ کنید؛ از `reset --hard` یا پاک‌کردن فایل‌ها استفاده نکنید. این گردش‌کار به Worktree یا پوشه Preview جداگانه نیاز ندارد.

## ۲. حفاظت از دیتابیس و تنظیمات

- دیتابیس آزمون: `data/trading_bot_merged_preview.db`
- دیتابیس اصلی: `data/trademun.db` — فقط نگهداری شود و در این آزمون استفاده نشود.
- دیتابیس Production: مطلقاً به آن متصل نشوید.
- فایل `.env` پوشه اصلی را کپی، چاپ یا ارسال نکنید. کلید رمزنگاری محلی موجود برای خواندن credential ذخیره‌شده لازم است.
- متغیر `DATABASE_URL` را در **هر ترمینال API** صریحاً روی دیتابیس آزمون تنظیم کنید؛ متغیر محیطی بر مقدار احتمالی فایل `.env` اولویت دارد.
- هرگز API Key، Secret، JWT secret یا `TRADING_BOT_ENCRYPTION_KEY` را در Git، چت یا لاگ قابل اشتراک قرار ندهید.
- انتقال داخلی وجه، اعلان‌ها، Scheduler و هر دو Paper Worker باید خاموش بمانند.
- فقط مجوز READ نوبیتکس مجاز است. این آزمون سفارش واقعی یا انتقال وجه انجام نمی‌دهد.

پیش از شروع، وجود دیتابیس آزمون را کنترل کنید:

```powershell
$repo = "C:\Users\asemu\Desktop\TradeYar Asemun"
Test-Path "$repo\data\trading_bot_merged_preview.db"
Get-Item "$repo\data\trading_bot_merged_preview.db" | Select-Object FullName, Length
```

## ۳. اجرای API — ترمینال اول

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"

$python = ".\.venv\Scripts\python.exe"
$env:DATABASE_URL = "sqlite:///./data/trading_bot_merged_preview.db"
$env:SCHEDULER_ENABLED = "false"
$env:TRADING_BOT_PAPER_POSITION_WORKER_ENABLED = "false"
$env:TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED = "false"
$env:TRADING_BOT_INTERNAL_TRANSFERS_ENABLED = "false"
$env:DISABLE_NOTIFICATIONS = "true"

& $python -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8001
```

این متغیرها فقط برای همین پردازش PowerShell هستند. پنجره API را باز نگه دارید. هیچ Worker جداگانه‌ای اجرا نکنید.

## ۴. اجرای Frontend — ترمینال دوم

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun\frontend"
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8001"
npm run dev -- --port 3000
```

سپس `http://localhost:3000` را باز کنید. اگر خطای فایل‌های JavaScript قدیمی یا آیکون‌های Lucide مشاهده شد، در Chrome وارد **DevTools → Application → Service Workers** شوید، Service Worker مربوط به localhost را Unregister کنید و از **Storage → Clear site data** داده‌های سایت را پاک کنید؛ سپس صفحه را دوباره بارگذاری کنید.

## ۵. قواعد آزمون ربات

1. موتور تحلیل با مبنای ثابت **Aggressive + Swing + Futures** فرصت‌ها را ارزیابی می‌کند.
2. پروفایل ریسک کاربر فقط کنترل‌های اجرای Paper مانند اهرم، مارجین، حجم، حد زیان و سقف موقعیت‌ها را تعیین می‌کند؛ این پروفایل نباید آستانه‌های تحلیل موتور را تغییر دهد.
3. ابتدا اسکن فرصت‌ها را اجرا و خروجی تشخیصی نمادها و تایم‌فریم‌ها را بررسی کنید.
4. پیش از ثبت هر موقعیت Paper، محاسبه حجم، مارجین، کارمزد فرضی، لغزش و محدودیت‌های ریسک را بررسی کنید.
5. ورود دستی Paper فقط در دفتر آزمایشی ثبت می‌شود. هیچ سفارش واقعی نباید ارسال شود.
6. ورود خودکار و مدیریت خودکار موقعیت‌ها در این مرحله غیرفعال می‌مانند. فعال‌سازی آن‌ها نیازمند بازبینی مستقل و مجوز صریح است.
7. تنظیمات ریسک ذخیره‌شده حساب را بدون تصمیم آگاهانه تغییر ندهید.

## ۶. اجرای تست‌ها

از پوشه اصلی و با همان دیتابیس آزمون استفاده کنید. برای مثال:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"
$env:DATABASE_URL = "sqlite:///./data/trading_bot_merged_preview.db"
$env:SCHEDULER_ENABLED = "false"
$env:TRADING_BOT_PAPER_POSITION_WORKER_ENABLED = "false"
$env:TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED = "false"
$env:TRADING_BOT_INTERNAL_TRANSFERS_ENABLED = "false"
$env:DISABLE_NOTIFICATIONS = "true"

& ".\.venv\Scripts\python.exe" -m pytest -q tests/test_trading_bot_api.py tests/test_trading_bot_signal_provider.py tests/test_trading_bot_opportunity_selector.py tests/test_trading_bot_paper_auto_worker.py tests/test_trading_bot_paper_market_data.py tests/test_trading_bot_paper_cost_ledger.py
```

برای اجرای مجموعه کامل تست‌های ربات، فایل‌های رسمی `tests/test_trading_bot_*.py` و تست‌های مرتبط نوبیتکس را به‌صورت صریح انتخاب کنید. از اجرای تست‌های ناشناخته یا فایل‌های محلی خارج از Git بدون بررسی قبلی خودداری کنید.

## ۷. اطلاعات قابل ارسال برای بررسی

فقط موارد غیرحساس زیر را ارسال کنید:

- نتیجه تست‌ها و خطاهای UI
- لاگ محدود به خطای مربوط، پس از حذف تلفن، شناسه کاربر، token و هر داده محرمانه
- تعداد موقعیت‌های Paper و مقادیر تجمیعی مارجین، کارمزد فرضی و مقدار پرشده/باقی‌مانده
- خروجی `git rev-parse --short HEAD`

هرگز فایل `.env`، کلید API، Secret، کلید رمزنگاری یا خروجی کامل credential را ارسال نکنید.

## محدودیت‌ها و ممنوعیت‌های فعلی

- حالت اجرا فقط Paper است و `execution_authorized` باید `false` بماند.
- سفارش واقعی، لغو سفارش واقعی و انتقال وجه در این آزمون مجاز نیست.
- هر دو Paper Worker و Scheduler خاموش می‌مانند.
- مدل فعلی دفتر سفارش مبتنی بر عمق قابل مشاهده است؛ صف Limit، اولویت زمانی سفارش و تغییرات لحظه‌ای دفتر در حین اجرا به‌طور کامل شبیه‌سازی نمی‌شوند.
- هزینه تمدید تعهدی زمان‌محور هنوز پشتیبانی کامل ندارد؛ هزینه غیرصفر نباید با حدس یا مقدار ساختگی ثبت شود.
- هیچ تغییری در `main`، Production یا دیتابیس اصلی بدون بازبینی، نسخه پشتیبان مستقل و تأیید صریح انجام نشود.


## ۸. مرجع آماری تأییدشده‌ی تریدمون

برای اینکه اجرای لوکال از آمار تجمیعی ۵۰۰ سیگنال بسته‌شده‌ی سرور استفاده کند، پس از انتشار endpoint فقط همین متغیر را در پنجره‌ی PowerShell مربوط به API تنظیم کنید:

```powershell
$env:TRADING_BOT_BENCHMARK_URL = "https://api.trademun.ir/trading-bot/paper/historical-benchmark"
```

این endpoint فقط گزارش آماری تجمیعی را برمی‌گرداند؛ هیچ ردیف خام سیگنال، شناسه کاربر یا اطلاعات حساب دریافت نمی‌شود. در رتبه‌بندی، نرخ موفقیت از کل سیگنال‌های بسته‌شده محاسبه می‌شود و سیگنال‌های خنثی در مخرج باقی می‌مانند؛ نرخ برد نتایج قطعی (فقط برد/باخت) جداگانه نمایش داده می‌شود تا حذف نتایج خنثی باعث بزرگ‌نمایی عملکرد نشود. در صورت عدم دسترسی به سرور، ربات به گزارش دیتابیس محلی برمی‌گردد و منبع را با وضعیت `local_fallback` مشخص می‌کند. در Production این متغیر خالی می‌ماند تا API سرور گزارش را مستقیماً از دیتابیس خودش بسازد. این endpoint با `X-API-Key` ادمین محافظت می‌شود؛ اگر `ADMIN_API_KEY` لوکال با سرور یکسان نیست، کلید سرور را فقط در متغیر محیطی `TRADING_BOT_BENCHMARK_API_KEY` پنجره‌ی محلی تنظیم کنید. این کلید را در Git یا لاگ قرار ندهید.
