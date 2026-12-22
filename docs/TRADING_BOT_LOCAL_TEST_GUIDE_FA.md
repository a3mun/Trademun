# راهنمای آزمون محلی ربات نوبیتکس — حساب دمو

این راهنما بر پایه کامیت امن `6944f0792859ef1c2d023312e72cfe882b7a9d07` و اصلاح مستقل مدیر خروج Quote در شاخه `fix/paper-quote-exit-local-worker` تهیه شده است. تغییرات شاخه‌های دیگر مبنای این راهنما نیستند. تمام آزمون‌ها باید فقط از دیتابیس مستقل `data/trading_bot_local_qa.db` استفاده کنند؛ دیتابیس اصلی `data/trademun.db` و Production نباید تغییر کنند. این راهنما فقط برای آزمون محلی است و دستورهای آن را روی سرور اجرا نکنید.

## ۱. کنترل شاخه و وضعیت مخزن

در PowerShell:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"
git status --short --branch
git rev-parse HEAD
git show -s --oneline HEAD
```

اگر تغییر محلی مشاهده شد، پیش از هر اقدامی آن را بررسی و حفظ کنید؛ از `reset --hard` یا پاک‌کردن فایل‌ها استفاده نکنید. این گردش‌کار به Worktree یا پوشه Preview جداگانه نیاز ندارد.

## ۲. حفاظت از دیتابیس و تنظیمات

- دیتابیس آزمون: `data/trading_bot_local_qa.db`
- دیتابیس اصلی: `data/trademun.db` — فقط نگهداری شود و در این آزمون استفاده نشود.
- دیتابیس Production: مطلقاً به آن متصل نشوید.
- فایل `.env` پوشه اصلی را کپی، چاپ یا ارسال نکنید. کلید رمزنگاری محلی موجود برای خواندن credential ذخیره‌شده لازم است.
- متغیر `DATABASE_URL` را در **هر ترمینال API** صریحاً روی دیتابیس آزمون تنظیم کنید؛ متغیر محیطی بر مقدار احتمالی فایل `.env` اولویت دارد.
- هرگز API Key، Secret، JWT secret یا `TRADING_BOT_ENCRYPTION_KEY` را در Git، چت یا لاگ قابل اشتراک قرار ندهید.
- اعلان‌ها، Scheduler و هر دو Paper Worker باید خاموش بمانند.
- فقط مجوز READ نوبیتکس مجاز است. این آزمون فقط‌خواندنی است و هیچ سفارش یا تغییری در موجودی واقعی انجام نمی‌دهد.

پیش از شروع، وجود دیتابیس آزمون را کنترل کنید:

```powershell
$repo = "C:\Users\asemu\Desktop\TradeYar Asemun"
if (-not (Test-Path "$repo\data\trading_bot_local_qa.db")) {
    New-Item -ItemType File -Path "$repo\data\trading_bot_local_qa.db" | Out-Null
}
Test-Path "$repo\data\trading_bot_local_qa.db"
Get-Item "$repo\data\trading_bot_local_qa.db" | Select-Object FullName, Length
```

## ۳. اجرای API — ترمینال اول

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"

$python = ".\.venv\Scripts\python.exe"
$env:DATABASE_URL = "sqlite:///./data/trading_bot_local_qa.db"
$env:SCHEDULER_ENABLED = "false"
$env:TRADING_BOT_PAPER_POSITION_WORKER_ENABLED = "false"
$env:TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED = "false"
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
$env:DATABASE_URL = "sqlite:///./data/trading_bot_local_qa.db"
$env:SCHEDULER_ENABLED = "false"
$env:TRADING_BOT_PAPER_POSITION_WORKER_ENABLED = "false"
$env:TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED = "false"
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
- سفارش واقعی و لغو سفارش واقعی در این آزمون مجاز نیست.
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

## ۹. آزمون اختیاری ورود خودکار Paper — فقط روی دیتابیس محلی

این مرحله را فقط پس از موفقیت آزمون دستی، با دیتابیس مستقل `data/trading_bot_local_qa.db` و پس از بررسی تنظیمات ریسک انجام دهید. در این مرحله API و Worker هر دو باید به همان دیتابیس محلی متصل باشند؛ هرگز این مقادیر را روی Production تنظیم نکنید.

### ۹.۱ اجرای API با قابلیت Worker محلی

در ترمینال API، قبل از اجرای Uvicorn:

```powershell
$env:DATABASE_URL = "sqlite:///./data/trading_bot_local_qa.db"
$env:SCHEDULER_ENABLED = "false"

$env:TRADING_BOT_PAPER_POSITION_WORKER_ENABLED = "true"
$env:TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED = "false"
$env:DISABLE_NOTIFICATIONS = "true"

& ".\.venv\Scripts\python.exe" -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8001
```

در این حالت Scheduler اصلی تریدمون اجرا نمی‌شود. فقط API محلی اجازه می‌دهد کنترل ورود خودکار پس از تأیید پیش‌نیازها در UI فعال شود.

### ۹.۲ اجرای Worker مستقل Paper

در ترمینال سوم، همان دیتابیس و flagها را تنظیم و Worker محدود به مدیریت/ورود Paper را اجرا کنید:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"
$env:DATABASE_URL = "sqlite:///./data/trading_bot_local_qa.db"

$env:TRADING_BOT_PAPER_POSITION_WORKER_ENABLED = "true"
$env:TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED = "false"
$env:DISABLE_NOTIFICATIONS = "true"

& ".\.venv\Scripts\python.exe" -m api.paper_worker
```

- این Worker یک پردازش مستقل است و باید در ترمینال سوم باز بماند؛ روشن بودن API به‌تنهایی به معنی فعال بودن مدیر حد ضرر نیست. فید عمومی WebSocket نوبیتکس در همین پردازش راه‌اندازی می‌شود و مدیر خروج مبتنی بر دفتر سفارش/عمق هر ۲ ثانیه اجرا می‌شود.
- اگر راه‌اندازی فید WebSocket شکست بخورد یا Thread فعال نباشد، Worker با کد خروج ۳ متوقف می‌شود و Quote Exit را بدون داده زنده ثبت نمی‌کند.
- مدیر کندل‌های بسته‌شده هر ۱ دقیقه اجرا می‌شود. ورود خودکار فقط در صورت روشن‌بودن جداگانه `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED`، هر ۵ دقیقه اجرا می‌شود.
- `api.scheduler_worker` را هم‌زمان اجرا نکنید؛ در این آزمون فقط `api.paper_worker` مسئول Workerهای Paper و فید WebSocket آن است.
- این دستورها برای آزمون صرفاً خروج موقعیت‌های موجود هستند؛ ورود خودکار در هر دو پردازش خاموش است و موقعیت جدیدی ساخته نمی‌شود. مدیر موقعیت و Quote Exit فعال می‌مانند.
- فقط برای آزمون جداگانه ورود خودکار، پس از تکمیل آزمون خروج و با تأیید صریح، مقدار این متغیر را در هر دو پردازش روی `true` قرار دهید.
- فقط اگر هدف جداگانه آزمون ورود خودکار است، این متغیر را در هر دو پردازش روی `true` قرار دهید و opt-in حساب را در رابط کاربری فعال کنید.
- تا زمانی که هر دو flag در API و Worker روشن نباشند، UI اجازه فعال‌سازی ورود خودکار را نمی‌دهد.
- ابتدا تنظیمات نماد/تایم‌فریم، ریسک و هزینه را ذخیره کنید؛ اتصال نوبیتکس باید فقط مجوز `READ` داشته باشد.
- کلید توقف ورودهای جدید باید خاموش باشد. سپس دکمه «فعال‌سازی ورود خودکار Paper» را با تأیید صریح فعال کنید.
- برای توقف ورودهای جدید، از کلید توقف در پنل استفاده کنید یا دکمه «توقف ورود خودکار» را بزنید. مدیریت موقعیت‌های باز ادامه می‌یابد؛ برای توقف پردازش کامل، Worker را با `Ctrl+C` متوقف کنید.
- اگر سیگنال از نظر سابقه آماری، جهت، بازار، ظرفیت واگذاری، عمق سفارش یا محدودیت ریسک پذیرفته نشود، معامله‌ای ساخته نمی‌شود و علت در رویدادها/لاگ Worker ثبت می‌شود.
- هر چرخه ورود خودکار یک رویداد `paper_auto_entry_scan` در «سوابق فعالیت ربات» ثبت می‌کند؛ تعداد فرصت‌های رتبه‌بندی‌شده، فرصت‌های مطابق ترجیحات، ثبت موفق/تکراری و علت ردشدن قابل بررسی است.
- با غیرفعال‌شدن یا انقضای اشتراک افزونه، ورود خودکار همان نشست به‌صورت ایمن خاموش می‌شود؛ موقعیت‌های باز همچنان توسط مدیر موقعیت Paper مدیریت می‌شوند.
- این شبیه‌سازی صف سفارش Limit، تأخیر واقعی، تغییرات درون‌کندلی، هزینه تمدید زمان‌محور و اجرای واقعی صرافی را بازسازی نمی‌کند. نتیجه کوتاه‌مدت را سودآوری قابل انتظار در بازار واقعی تلقی نکنید.
- پس از پایان آزمون، Worker را متوقف و هر دو flag را در ترمینال API به `false` برگردانید. این تنظیمات هرگز نباید به `.env.example` یا تنظیمات Production منتقل شوند.


## ۱۰. وضعیت فعال‌سازی ورود خودکار در رابط کاربری

- در تب «تنظیمات ربات ← تنظیمات دمو»، وضعیت دو Worker با برچسب مستقل نمایش داده می‌شود: «مدیریت موقعیت» و «ورود خودکار».
- دکمه فعال‌سازی همیشه در حساب دمو فعال و دارای تنظیمات معتبر قابل مشاهده است؛ با انتخاب آن، API وضعیت Workerها را بررسی می‌کند و علت دقیق مانع را برمی‌گرداند. نمایش دکمه به‌معنای فعال بودن Worker یا اجرای معامله نیست.
- برای آزمون واقعی ورود خودکار محلی، بخش ۹ را کامل اجرا کنید: API و پردازش مستقل `api.paper_worker` باید هر دو با همان دیتابیس آزمون و هر دو flag روشن اجرا شوند.
- اگر یکی از Workerها خاموش باشد، API باید با خطای مشخص `paper_position_worker_not_enabled` یا `paper_auto_entry_worker_not_enabled` درخواست را رد کند؛ این محدودیت نباید با دور زدن کنترل رابط کاربری حذف شود.
- مقدار پیش‌فرض Workerها در کد Scheduler با مقدارهای صریح این راهنمای آزمون محلی یکی نیست؛ در آزمون محلی همیشه envهای هر پردازش را صریح تنظیم کنید. این راهنما Workerها را در شروع خاموش می‌کند و فقط در بخش‌های اختیاری، برای همان آزمون محلی روشن می‌کند.

## ۱۱. آزمون پایش خودکار فرصت‌ها (فقط تحلیل؛ بدون ورود خودکار)

این آزمون با دو Paper Worker تفاوت دارد: فقط فرصت‌ها را با موتور تحلیل تریدمون پیدا می‌کند و هیچ موقعیت دمو یا سفارش واقعی ایجاد نمی‌کند.

1. در ترمینال API، پیش از اجرای API این مقدار را تنظیم کنید:
   `$env:TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED = "true"`
2. API را با همان دیتابیس مستقل آزمون اجرا کنید. مقدار Worker باید در پردازش API و پردازش اسکن یکسان باشد تا رابط وضعیت درست را نشان دهد.
3. در ربات، به «تنظیمات ربات ← تنظیمات دمو ← تنظیمات اسکن» بروید و «پایش خودکار فرصت‌ها» را فعال کنید. این گزینه با «ورود خودکار» فرق دارد؛ ورود خودکار باید خاموش بماند.
4. برای اجرای یک چرخه اسکن مستقل، در ترمینال سوم از ریشه پروژه اجرا کنید:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"
$python = ".\.venv\Scripts\python.exe"
$env:DATABASE_URL = "sqlite:///./data/trading_bot_local_qa.db"
$env:TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED = "true"
& $python -c "from sqlmodel import Session; from api.database import engine; from services.trading_bot_background_scanner import process_background_opportunity_scans; db=Session(engine); print(process_background_opportunity_scans(db)); db.close()"
```

5. پس از اجرای موفق، حداکثر طی ۳۰ ثانیه رویداد «پایش خودکار بازار» و فرصت‌های تازه باید در ربات نمایش داده شوند؛ برای چرخه بعدی همین فرمان را دوباره اجرا کنید.
6. در Production، زمان‌بندی موجود Scheduler هر ۱۰ دقیقه این چرخه را اجرا می‌کند؛ برای آزمون محلی، Scheduler کامل را صرفاً به‌خاطر این قابلیت روشن نکنید، چون وظایف دیگر بازار و بک‌تست را نیز اجرا می‌کند.
7. در این آزمون این متغیرها همچنان خاموش بمانند:
   - `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=false`
   - `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=false`

اگر Worker پایش خاموش باشد، API فعال‌سازی را با خطای مشخص رد می‌کند؛ رابط نباید وضعیت فعال را به‌صورت کاذب نشان دهد. پس از پایان آزمون، مقدار Worker پایش را نیز به `false` برگردانید.
