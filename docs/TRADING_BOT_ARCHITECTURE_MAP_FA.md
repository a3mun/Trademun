# نقشه معماری و راهنمای عامل‌ها — ربات Paper تریدمون

> نقطه ورود اجباری برای هر عامل هوش مصنوعی یا توسعه‌دهنده‌ای که روی ربات معامله‌گر Nobitex کار می‌کند. این سند مسیرهای کد، قراردادهای بین لایه‌ها، ایمنی، تست و استقرار را مشخص می‌کند. در هر تغییر چندلایه، این سند، Roadmap و Spec را هم‌زمان به‌روزرسانی کنید.

## وضعیت و محدوده

- مخزن: a3mun/trademun
- شاخه کاری: feature/trading-bot-nobitex-v1
- محدوده فعلی: فقط Paper / Simulation؛ هیچ سفارش واقعی، برداشت یا انتقال وجهی از این قابلیت صادر نمی‌شود.
- آخرین مبنای ثبت‌شده در زمان نگارش: commit 503c197؛ اصلاحات P8.7 پس از آن روی همین شاخه ثبت شده‌اند.
- وضعیت انتشار: **آماده Deploy نیست** تا تست‌های پس از آخرین commit و build فرانت‌اند موفق شوند. آخرین build گزارش‌شده از سوی کاربر با TS2322 متوقف شده بود؛ اصلاح handler ثبت شده ولی باید دوباره build شود.

## مسیر خواندن پیشنهادی برای عامل جدید

1. این سند را کامل بخوانید.
2. docs/TRADING_BOT_ROADMAP_FA.md را برای تصمیم‌ها، فازها و وضعیت اجرا بخوانید.
3. docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md را برای قراردادهای مالی، سرمایه، ریسک، دفتر Paper و PnL بخوانید.
4. docs/UI_UX_DESIGN_SYSTEM.md را پیش از هر تغییر UI بخوانید.
5. docs/PRODUCTION_DEPLOYMENT_FA.md و .env.example را پیش از هر تغییر استقرار بخوانید.
6. AGENTS.md و دستورهای scope-specific را رعایت کنید. اگر graphify-out/graph.json در checkout موجود است، طبق دستور AGENTS ابتدا graphify query اجرا کنید؛ سپس از جست‌وجوی متنی برای یافتن محل دقیق کد استفاده کنید.
7. پیش از تغییر، شاخه و HEAD واقعی را با Git بررسی کنید؛ روی main مستقیم کار نکنید و commitهای محلی کاربر را overwrite نکنید.

## نقشه لایه‌ها

### Frontend

- صفحه/پنل اصلی: frontend/src/components/trading-bot/TradingBotPanel.tsx
- این فایل state و API calls مربوط به نشست Paper، تنظیمات ریسک، فرصت‌ها، ثبت/بستن موقعیت، دفتر موقعیت‌ها، رویدادها و گزارش را مدیریت می‌کند.
- پس از ثبت موفق فرصت، کاربر باید به نمای معاملات هدایت شود و بخش موقعیت‌های آزمایشی در دید قرار گیرد.
- فهرست موقعیت‌ها هر ۵ ثانیه refresh می‌شود. در UI باید «قیمت زنده» را از «آخرین کندل پردازش‌شده» تفکیک کنید؛ داده قدیمی را زنده نمایش ندهید.
- قبل از تغییر، design system و رفتار responsive موبایل/دسکتاپ را بررسی کنید. از تغییرهای تزئینی خارج از نیاز خودداری کنید.

### API

فایل اصلی: api/routers/trading_bot.py

مسیرهای Paper مهم:
- GET /trading-bot/paper/session — نشست جاری/آخرین نشست
- POST /trading-bot/paper/session — ایجاد نشست
- POST /trading-bot/paper/session/{session_id}/stop — توقف امن نشست
- GET /trading-bot/paper/positions — دفتر موقعیت‌های نشست
- POST /trading-bot/paper/positions/open — ثبت موقعیت Paper با تأیید کاربر
- POST /trading-bot/paper/positions/{position_id}/close — بستن Paper
- GET /trading-bot/paper/events — رویدادهای حسابرسی
- GET /trading-bot/paper/opportunities — فرصت‌های قابل بررسی
- GET/PUT /trading-bot/paper/risk-settings — تنظیمات ریسک
- GET /trading-bot/paper/risk-status و POST /trading-bot/paper/risk-preview — کنترل/پیش‌نمایش ریسک
- GET /trading-bot/paper/report — گزارش عملکرد
- PUT /trading-bot/paper/auto-entry — تنظیم جداگانه ورود خودکار؛ پیش‌فرض خاموش

هر endpoint باید user_id را از هویت احراز‌شده بگیرد، مالکیت session/position را بررسی کند، پاسخ خطا و idempotency را حفظ کند و هیچ شناسه کاربر ارسالی از کلاینت را مبنای مجوز قرار ندهد.

### Domain services

- services/trading_bot_paper_persistence.py — ساخت/بازیابی نشست و ذخیره‌سازی رویدادها و موقعیت‌ها.
- services/trading_bot_paper_risk.py — اعتبارسنجی و نرمال‌سازی تنظیمات ریسک.
- services/trading_bot_paper_entry_guard.py — gate نهایی ورود: سقف موقعیت، سقف ورود روزانه، سرمایه/مارجین، ریسک، تازگی بازار و شروط ایمنی.
- services/trading_bot_paper_entry.py — ساخت موقعیت Paper پس از تأیید، بررسی تکراری‌نبودن و ثبت رویداد.
- api/routers/trading_bot.py — orchestration و قرارداد API؛ منطق مالی جدید را بی‌دلیل داخل route تکثیر نکنید.

قبل از تغییر منطق close، worker، قیمت mark یا هزینه‌ها، از importها و call siteهای همین شاخه مسیر سرویس تخصصی را دنبال کنید؛ نام فایل/تابع را حدس نزنید.

## قراردادهای مالی و ریسک

- پیش‌فرض نشست جدید: ریسک هر موقعیت ۰٫۵٪، حد زیان روزانه ۳٪، حداکثر ۵ موقعیت هم‌زمان، ۵ ورود روزانه و اهرم محافظه‌کار ۳x. این ترکیب ریسک باز تجمیعی ۲٫۵٪ را زیر سقف زیان روزانه ۳٪ نگه می‌دارد. تنظیمات ذخیره‌شده قدیمی تغییر خودکار نمی‌کنند.
- initial_equity مبنای حسابداری نشست است و پس از ایجاد نشست immutable می‌ماند. تغییر آن در همان نشست ممنوع است؛ برای سرمایه جدید، نشست قبلی باید امن متوقف و نشست جدید ساخته شود.
- حالت سرمایه اولیه: مبلغ ثابت یا درصدی از موجودی فعال کیف‌پول تعهدی (margin_active_usdt). درصد فقط با valuation کامل و snapshot قابل اتکا پذیرفته شود. این یک محاسبه شبیه‌سازی است، نه انتقال سرمایه.
- allocation_usdt سقف سرمایه اختصاص‌یافته به ربات است.
- max_margin_per_trade_pct درصدی از allocation_usdt است، نه درصدی از کل کیف‌پول و نه درصدی از initial_equity؛ خروجی محاسبه‌شده باید با max_margin_per_trade_usdt سازگار باشد.
- max_concurrent_positions سقف سخت محصول: ۵. مقدار ذخیره‌شده قدیمی ۲ ممکن است همچنان در تنظیمات کاربر دیده شود؛ آن را بی‌صدا overwrite نکنید. کاربر باید مقدار ۵ را ذخیره کند.
- max_daily_trades تعداد ورودهای جدید روزانه است (سقف مجاز policy تا ۲۰). خروج/بستن موقعیت برای کنترل ریسک باید حتی پس از رسیدن به سقف ورود مجاز بماند.
- aggregate_open_risk باید با max_daily_loss_pct سازگار باشد؛ تعداد موقعیت هم‌زمان را قبل از محاسبه aggregate risk parse کنید.
- stop-loss برای ورود الزامی است. اهداف/حد ضرر در Paper Engine مدیریت می‌شوند و نباید به‌عنوان سفارش واقعی به Nobitex توصیف شوند.
- هر تغییر در دقت Decimal، fee/slippage، محاسبه leverage یا PnL نیازمند تست عددی مستقل است؛ برای سبزشدن تست، precision محاسبات را کم نکنید.

## دفتر موقعیت‌ها و قیمت زنده

- Paper position در دیتابیس Trademun ذخیره می‌شود؛ در پنل Nobitex نمایش داده نمی‌شود، چون هیچ سفارش صرافی ارسال نشده است.
- GET positions باید position_id، symbol، timeframe، direction، entry/stop/targets، status، timestamps و PnL/mark fields موجود در قرارداد جاری را برگرداند.
- قیمت mark زنده فقط از snapshot مشترک WebSocket معتبر است و freshness limit فعلی ۱۵ ثانیه است. اگر snapshot تازه نباشد، UI باید منبع جایگزین (آخرین کندل پردازش‌شده) را صریحاً نشان دهد.
- refresh پنج‌ثانیه‌ای UI به معنی feed پنج‌ثانیه‌ای نیست؛ freshness منبع قیمت را جداگانه نمایش دهید.
- PnL شناور تخمینی است؛ PnL تحقق‌یافته و ledger رویدادها مرجع حسابداری باقی می‌مانند.
- ثبت موفق فرصت باید شناسه موقعیت را در پیام تأیید نشان دهد و کاربر را به دفتر موقعیت‌ها هدایت کند.

## Worker و تنظیمات Production

منبع env: .env.example. پرچم‌های زیر در حالت امن خاموش هستند:
- TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED
- TRADING_BOT_PAPER_POSITION_WORKER_ENABLED
- TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED
- TRADING_BOT_INTERNAL_TRANSFERS_ENABLED

قواعد:
- در تست محلی، workerهای پس‌زمینه، auto-entry، internal transfers و notifications را خاموش نگه دارید مگر تست مشخصاً برای همان worker باشد.
- در Production، API و Scheduler باید از image hash یکسان اجرا شوند.
- برای مدیریت خودکار حد ضرر/اهداف موقعیت‌های Paper، TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=true را فقط برای فرایند Scheduler فعال کنید؛ job آن هر ۱ دقیقه اجرا می‌شود. در صورت خاموش‌بودن این پرچم، UI همچنان می‌تواند snapshot قیمت/PnL را نمایش دهد اما worker مدیریت SL/TP اجرا نمی‌شود.
- paper position manager را از مسیر Scheduler عملیاتی کنید؛ api.paper_worker را هم‌زمان با job معادل Scheduler فعال نکنید تا پردازش تکراری ایجاد نشود.
- auto-entry مستقل از position management است و تا تأیید صریح، خاموش بماند.
- WALLET_TRANSFER، TRADE و WITHDRAW مجوزهای جداگانه‌اند؛ دسترسی READ به معنی اجازه معامله یا انتقال نیست.
- قبل از هر Deploy، backup دیتابیس، ثبت image ID فعلی، بررسی health، migration review و rollback plan لازم است. دستورهای مخرب docker compose و حذف volume ممنوع است.

## تست‌های مرجع

مجموعه‌های مرتبط شناخته‌شده:
- tests/test_trading_bot_paper_api.py
- tests/test_trading_bot_paper_risk_api.py
- tests/test_trading_bot_paper_risk.py
- tests/test_trading_bot_paper_entry_guard.py
- tests/test_nobitex_wallet_valuation.py
- tests/test_trading_bot_api.py

اجرای focused backend از ریشه مخزن:
```powershell
$env:DATABASE_URL = "sqlite:///./data/trading_bot_local_qa.db"
$env:TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED = "false"
$env:TRADING_BOT_PAPER_POSITION_WORKER_ENABLED = "false"
$env:TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED = "false"
$env:TRADING_BOT_INTERNAL_TRANSFERS_ENABLED = "false"
$env:DISABLE_NOTIFICATIONS = "true"
..venv\Scripts\python.exe -m pytest tests/test_trading_bot_paper_api.py tests/test_trading_bot_paper_risk_api.py tests/test_trading_bot_paper_risk.py tests/test_trading_bot_paper_entry_guard.py tests/test_nobitex_wallet_valuation.py tests/test_trading_bot_api.py -q
```

Frontend build:
```powershell
cd frontend
npm run build
```

تست کامل repo/CI نیز باید اجرا شود؛ این focused suite جایگزین کل تست‌ها نیست. پس از هر تغییر چندلایه، حداقل تست‌های مرتبط، build فرانت‌اند و lint/type-checkهای تعریف‌شده در package scripts را اجرا کنید. نتیجه موفق را فقط پس از دیدن خروجی واقعی ثبت کنید.

## Known gaps / نکات شفاف

- در زمان ثبت این نقشه، کاربر گزارش کرده بود که ۸۳ تست Backend روی commit 503c197 موفق و build فرانت‌اند با TS2322 ناموفق شده است. اصلاحات P8.7 بعد از آن commit هنوز نیازمند اجرای مجدد تست و build هستند.
- API نشست، آخرین نشست را برمی‌گرداند؛ انتخاب/مرور کامل نشست‌های آرشیوی از UI در این مرحله قرارداد تأییدشده‌ای ندارد. قبل از ادعای وجود آرشیو قابل انتخاب در UI، endpoint و UX آن را پیاده‌سازی و تست کنید.
- هیچ‌گاه به کاربر نگویید Nobitex موقعیت Paper را می‌بیند. موقعیت فقط در دفتر Trademun است.


## آخرین نتیجه CI و پیش‌فرض‌ها — 2026-12-14

- پیش‌فرض ریسک هر معامله ۰٫۵٪ است؛ با ۵ موقعیت هم‌زمان و حد زیان روزانه ۳٪، aggregate risk برابر ۲٫۵٪ می‌شود. تنظیمات ذخیره‌شده قبلی (مثلاً ۱٪ ریسک و ۲ موقعیت) خودکار تغییر نمی‌کنند؛ اگر کاربر سقف موقعیت را به ۵ افزایش دهد، باید ریسک هر معامله را نیز با سقف زیان روزانه سازگار کند.
- UI خطای aggregate risk را با پیام قابل‌فهم نمایش می‌دهد و fallback کنترل ظرفیت موقعیت روی ۵ است.
- CI برای commit 7a6af4d: Ubuntu backend 765 passed / 15 skipped / 1 warning؛ frontend lint/build موفق؛ signal analytics و paper cost ledger موفق. Windows و CI commit جاری 745a66f در زمان آخرین بررسی هنوز pending/in progress بودند.


## نتیجه CI کد P8.7

GitHub Actions روی commit کد e1b05dc موفق شد: 765 تست Backend در Ubuntu، 15 تست skipped، 1 warning؛ تست کامل Backend در Windows موفق؛ frontend lint/build موفق؛ signal analytics و paper cost ledger موفق. بعد از این commit فقط فایل‌های مستندات تغییر کرده‌اند؛ CI آخرین commit مستندات جداگانه در صف است. تا انجام smoke test محلی و مسیر رسمی merge، Deploy انجام نشده است.
