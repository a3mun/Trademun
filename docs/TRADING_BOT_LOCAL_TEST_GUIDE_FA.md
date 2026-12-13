# راهنمای آزمون محلی ربات نوبیتکس — Paper Trading

این راهنما فقط برای شاخه توسعه و پوشه Preview است. اجرای آن نباید به دیتابیس Production، شاخه main یا workerهای معامله متصل شود.

## ۱. دریافت آخرین نسخه

در PowerShell و پوشه Preview:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar-TradingBot-Preview"
git status --short
git fetch origin
git pull --ff-only origin feature/trading-bot-nobitex-v1
git rev-parse --short HEAD
```

اگر `git status --short` تغییر محلی نشان داد، آن را بررسی کنید؛ `reset` یا پاک‌کردن تغییرات اجرا نکنید. این پوشه Worktree جداست؛ پوشه اصلی پروژه را برای این کار تغییر شاخه ندهید.

## ۲. جداسازی تنظیمات Preview

**فایل `.env` پوشه اصلی را به Preview کپی نکنید.** ممکن است `DATABASE_URL` آن به PostgreSQL تولید متصل باشد. برای Preview یک `.env` مستقل بسازید که فقط دیتابیس SQLite محلی و کلیدهای آزمایشی داشته باشد.

- کلیدهای API نوبیتکس در شروع خالی می‌مانند؛ برای اسکن عمومی لازم نیستند.
- انتقال داخلی وجه خاموش می‌ماند.
- هر دو Paper worker خاموش می‌مانند.
- کلید رمزنگاری Preview باید مستقل و ثابت بماند؛ آن را پس از ذخیره credential عوض نکنید و در GitHub یا چت نفرستید.
- هیچ‌گاه فایل `.env` را commit یا ارسال نکنید.

## ۳. اجرای API و Frontend

دستورهای کامل و جداسازی پورت‌ها در بخش ۸ آمده است. API روی پورت 8001 و Frontend روی 3000 اجرا می‌شود تا با اجرای احتمالی پروژه اصلی روی 8000 تداخل نداشته باشند.

## ۴. آماده‌سازی حساب آزمایشی

1. در داشبورد محلی وارد تب «ربات معامله‌گر» شوید و با حساب آزمایشی محلی وارد شوید.
2. برای اتصال نوبیتکس، فقط از کلیدی با مجوز **READ** استفاده کنید؛ Secret فقط در فرم امن خود برنامه وارد شود.
3. فهرست بازارهای تعهدی و محدودیت اهرم سمت خرید/فروش را بررسی کنید.
4. یک حساب Paper با سرمایه فرضی USDT ایجاد کنید.
5. موتور تحلیل همیشه با مبنای Aggressive + Swing + Futures کار می‌کند. پروفایل ریسک انتخابی کاربر فقط کنترل‌های اجرای Paper مانند اهرم، مارجین، حجم و محدودیت زیان را تنظیم می‌کند.
6. محدودیت سرمایه، مارجین هر معامله، زیان روزانه و تعداد موقعیت‌ها را ذخیره کنید.
7. نرخ کارمزد هر سمت و لغزش خروج را به‌عنوان **برآورد شخصی** وارد کنید؛ این فیلدها نرخ رسمی یا تأییدشده Nobitex نیستند. تا زمان تکمیل مدل زمان‌محور، هزینه تمدید تعهدی مثبت پشتیبانی نمی‌شود.

## ۵. آزمون نیمه‌خودکار

1. از فرصت‌های واجد شرایط یک نماد را انتخاب کنید.
2. ابتدا «محاسبه حجم با مدیریت ریسک» را بررسی کنید.
3. سپس «ثبت موقعیت آزمایشی» را بزنید.
4. سرور تحلیل را دوباره اجرا می‌کند و وضعیت بازار، delegation حساب، دفتر سفارش، عمق، کارمزد فرضی، مارجین و سقف‌های ریسک را بررسی می‌کند.
5. اگر عمق کافی نباشد یا هر کنترل رد شود، موقعیت ساخته نمی‌شود.
6. در فهرست موقعیت‌های آزمایشی، «بستن آزمایشی» را بزنید. اگر عمق دفتر برای بستن کامل کافی نباشد، مقدار پرشده بسته و باقیمانده باز می‌ماند.

این مسیر هیچ سفارش واقعی ارسال نمی‌کند و هیچ انتقال وجهی انجام نمی‌دهد.

## ۶. آزمون ورود خودکار — فقط پس از موفقیت آزمون دستی

این مرحله فعلاً اجرا نشود. برای آزمون‌های فعلی هر دو متغیر زیر باید `false` بمانند:

- `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=false`
- `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=false`

پس از تکمیل آزمون نیمه‌خودکار، فعال‌سازی workerها نیازمند بازبینی جداگانه است. در Local هم‌زمان `api.paper_worker` و `api.scheduler_worker` را اجرا نکنید.

## ۷. خروجی‌های لازم برای بررسی

پس از آزمون، فقط این موارد را ارسال کنید:

- نتیجه و پیام‌های UI (بدون هیچ کلید یا Secret)
- لاگ‌های API مربوط به خطا با حذف تلفن، شناسه کاربر و اطلاعات حساس
- تعداد موقعیت‌های Paper، مارجین ثبت‌شده، کارمزد فرضی، مقدار پرشده/باقی‌مانده
- نتیجه `git rev-parse --short HEAD`

هیچ‌وقت API Secret، کلید رمزنگاری، token، فایل `.env` یا خروجی کامل credential را ارسال نکنید.

## محدودیت‌های فعلی

- این نسخه فقط Paper Trading است؛ سفارش واقعی، لغو سفارش واقعی و انتقال وجه وجود ندارد.
- ورود نیمه‌خودکار و ورود خودکار فقط در دفتر آزمایشی ثبت می‌شوند.
- صف Limit، اولویت زمانی سفارش و تغییر دفتر سفارش در حین اجرا هنوز شبیه‌سازی نمی‌شوند؛ مدل فعلی depth-walk روی snapshot قابل‌مشاهده است.
- renewal fee تعهدی با زمان‌بندی واقعی حساب هنوز مدل نشده و مقدار غیرصفر آن worker را متوقف می‌کند.
- تا پایان آزمون محلی و بازبینی مستقل، هیچ workerای را روی Production فعال نکنید.

## ۸. راه‌اندازی پوشه Preview مستقل

اگر پوشه Preview قبلاً ساخته شده، فقط مراحل دریافت نسخه و اجرای سرویس‌ها را انجام دهید. اگر هنوز ساخته نشده، از پوشه اصلی پروژه یک بار اجرا کنید:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"
git status --short
git fetch origin
git worktree add --detach ..\TradeYar-TradingBot-Preview origin/feature/trading-bot-nobitex-v1
```

### ترمینال اول — API و دیتابیس محلی

این دستورها را در ترمینال اول اجرا کنید. اگر در Preview فایل `.env` وجود دارد، آن را بیرون از پوشه پروژه نگه دارید تا تنظیمات احتمالی Production ناخواسته بارگذاری نشود؛ نسخه پشتیبان حذف نمی‌شود:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar-TradingBot-Preview"

if (Test-Path ".env") {
    $backup = "..\TradeYar-TradingBot-Preview-env-backup-$(Get-Date -Format 'yyyyMMdd_HHmmss')"
    Move-Item ".env" $backup
}

$python = "C:\Users\asemu\Desktop\TradeYar Asemun\.venv\Scripts\python.exe"
$jwtSecret = & $python -c "import secrets; print(secrets.token_hex(32))"
$encryptionKey = & $python -c "import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='))"

$envContent = @"
DEBUG=true
DATABASE_URL=sqlite:///./data/trademun-preview.db
ZIBAL_MERCHANT=local-preview-placeholder
JWT_SECRET=$jwtSecret
ENFORCE_AUTH=true
DISABLE_NOTIFICATIONS=true
SCHEDULER_ENABLED=false
NOBITEX_API_KEY=
NOBITEX_SECRET_KEY=
TRADING_BOT_ENCRYPTION_KEY=$encryptionKey
TRADING_BOT_INTERNAL_TRANSFERS_ENABLED=false
TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=false
TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=false
"@
[System.IO.File]::WriteAllText((Join-Path $PWD ".env"), $envContent, [System.Text.UTF8Encoding]::new($false))

& $python -m uvicorn api.main:app --reload --host 127.0.0.1 --port 8001
```

این فایل `.env` فقط برای Preview است و به‌واسطه `.gitignore` نباید وارد Git شود. دیتابیس در `data/trademun-preview.db` ساخته می‌شود؛ دیتابیس پوشه اصلی و PostgreSQL تولید استفاده نمی‌شوند.

### ترمینال دوم — Frontend

```powershell
cd "C:\Users\asemu\Desktop\TradeYar-TradingBot-Preview\frontend"
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8001"
npm ci
if (Test-Path ".next") { Remove-Item -Recurse -Force ".next" }
npm run dev
```

سپس `http://localhost:3000` را باز کنید. چون نسخه‌های قبلی Service Worker فایل‌های `/_next/static/` را cache می‌کردند، یک بار در Chrome به مسیر **DevTools → Application → Service Workers** بروید، Service Worker مربوط به `localhost` را **Unregister** کنید و از **Storage → Clear site data** داده‌های سایت را پاک کنید. پس از آن صفحه را دوباره بارگذاری کنید. کد جدید در محیط توسعه دیگر Service Worker را ثبت نمی‌کند و cache قدیمی `trademun-static-*` را پاک می‌کند.

برای اجرای فعلی هیچ Paper worker جداگانه‌ای اجرا نکنید. برای اسکن فرصت‌ها فقط یک بار درخواست اسکن را بزنید و نتیجه را همراه با لاگ همان درخواست بررسی کنید.

### حذف Preview پس از پایان کار

فقط پس از توقف ترمینال‌های API و Frontend، از پوشه اصلی اجرا کنید:

```powershell
cd "C:\Users\asemu\Desktop\TradeYar Asemun"
git worktree remove ..\TradeYar-TradingBot-Preview
```

این کار شاخه اصلی و تغییرات محلی پوشه اصلی را تغییر نمی‌دهد.
