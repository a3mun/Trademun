# وضعیت انتشار Production — 2027-01-02

> این سند snapshot عملیاتی انتشار واقعی است و بر وضعیت‌های قدیمی‌تر داخل handoffها، READMEها و چک‌لیست‌ها اولویت دارد. مرجع کد، HEAD شاخه و مرجع اجرای واقعی، شواهد همین انتشار هستند.

## شناسه نسخه

- مخزن: `a3mun/Trademun`
- شاخه: `fix/paper-quote-exit-local-worker`
- SHA منتشرشده: `c64e0f6e49aab0ad656e1ea80648a407298738e3`
- Commit: `fix(paper): validate prerequisites before first auto-entry activation`
- GitHub Actions: [Trading bot foundation validation](https://github.com/a3mun/Trademun/actions/runs/53207411061) — موفق، روی همین SHA.
- Production deployment: 2027-01-02؛ سرور با Fast-forward به همین SHA به‌روزرسانی شد.
- شاخه `main` در این انتشار تغییر نکرده و هیچ Merge به `main` انجام نشده است.

## نتیجه بررسی Production پس از انتشار

- API: کانتینر Healthy؛ endpoint سلامت عمومی `https://api.trademun.ir/health` پاسخ HTTP 200.
- Frontend: کانتینر Running؛ `https://trademun.ir/` پاسخ HTTP 200.
- Scheduler: کانتینر Running.
- Caddy: کانتینر Running؛ پیکربندی Caddy معتبرسنجی شد و کانتینر به‌روزرسانی شد.
- PostgreSQL: کانتینر Healthy.
- API و Scheduler از image مشترک ساخته و هم‌زمان به‌روزرسانی شدند.
- هر چهار فلگ زیر در محیط Production، در هر دو کانتینر API و Scheduler، مقدار `true` دارند:
  - `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED`
  - `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED`
  - `TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED`
  - `TRADEMUN_LIVE_SEMI_AUTO_ENABLED`
- لاگ‌های ۵ دقیقه اخیر API/Scheduler فقط یک WARNING از transport کتابخانه `pysignalr` نشان دادند؛ خطای بحرانی/Traceback در خروجی بررسی‌شده دیده نشد.
- بکاپ PostgreSQL پیش از تغییرات در `backups/pre-deploy-20270102-015116/database.sql` ساخته شد؛ فایل non-empty و SHA256 آن تأیید شد. SHA نسخه قبلی در `previous-commit.txt` نگهداری شده است.
- فایل untracked سرور `.env.backup-20261215-082922` حفظ شد؛ هیچ reset/clean یا حذف volume انجام نشد.

## مرزهای ربات

### حساب آزمایشی

- مدیریت موقعیت‌های باز و ورود خودکار دمو توسط Scheduler فعال‌اند.
- اسکن فرصت پس‌زمینه فعال است.
- فعال بودن Worker به‌تنهایی مجوز ورود نیست؛ وضعیت نشست، انتخاب حساب آزمایشی، اشتراک، تنظیمات کاربر، تازگی داده، Kill Switch و کنترل‌های ریسک همچنان اعمال می‌شوند.
- موقعیت‌ها و Fillهای دمو شبیه‌سازی‌شده‌اند و سفارش صرافی نیستند.

### حساب اصلی نوبیتکس

- مسیر نیمه‌خودکار با فلگ Production فعال شده است.
- هر سفارش واقعی نیازمند تأیید صریح و جداگانه کاربر پیش از ارسال است؛ فعال بودن فلگ به معنی مجاز بودن اجرای خودکار بدون تأیید نیست.
- مجوز API Key باید حداقل READ و TRADE باشد؛ WITHDRAW و انتقال داخلی وجه نباید درخواست یا فعال شوند.
- قابلیت ارسال سفارش واقعی از نظر کد و پیکربندی فعال شده، اما این انتشار به‌تنهایی اثبات‌کننده اجرای موفق یک سفارش واقعی نیست. هیچ سفارش واقعی برای smoke test یا CI اجرا نشود.
- کنترل‌های preflight، ریسک، audit، idempotency، reconciliation و حفاظت سفارش‌های OCO باید پیش از هر تأیید کاربر اجرا شوند. هیچ تأییدی را دور نزنید.
- چون policy انتشار `allow_all_subscribers=true` و `allow_all_settings_symbols=true` دارد، دسترسی مسیر نیمه‌خودکار بر اساس entitlement و تنظیمات در کد محدود به یک allowlist ثابت نیست؛ کنترل‌های حساب، ریسک و تأیید هر سفارش همچنان لازم‌اند.

## پایگاه داده و زیرساخت

- تغییرات این نسخه شامل مدل‌های ledger/event سفارش اصلی و cache/lease تحلیل مشترک و آمار روزانه ترافیک است.
- `init_db()` از `SQLModel.metadata.create_all(engine)` برای ایجاد جدول‌های جدید استفاده می‌کند و migrationهای موجود برای ستون‌های افزوده‌شده اجرا می‌شوند.
- تغییر Caddy شامل forwarding headerهای IP و log rotation فایل‌های دسترسی API/Frontend است.
- تنظیم logging در Compose برای Caddy محدودیت چرخش 10 MB و نگهداری 3 فایل دارد.
- بکاپ و داده‌های Production حفظ شده‌اند. این سند هیچ دستور حذف یا پاک‌سازی را مجاز نمی‌کند.

## برنامه همگام‌سازی GitHub و main

1. همه اسناد، راهنماها، READMEها، handoffها و توضیحات PR/Issue باید با همین snapshot هماهنگ شوند.
2. تغییرات مستندات فقط روی شاخه `fix/paper-quote-exit-local-worker` ثبت شوند.
3. پس از پایان مستندسازی، CI لازم برای SHA نهایی مستندات بررسی شود.
4. PR مربوطه باید به `main` اشاره کند و Draft باقی بماند تا بازبینی نهایی انجام شود.
5. Merge به `main` فقط پس از بازبینی diff، بررسی تعارض‌ها و تأیید صریح مالک انجام شود.
6. هیچ Deploy دیگری صرفاً به دلیل Merge مستندات انجام نشود؛ Production اکنون روی SHA کد `c64e0f6e49aab0ad656e1ea80648a407298738e3` است.

## مواردی که هنوز ادعا نمی‌شوند

- اجرای واقعی و موفق چرخه سفارش در حساب اصلی با تأیید کاربر.
- عملکرد runtime و صحت کامل SL/TP در تمام سناریوهای بازار پس از انتشار.
- crash/restart recovery در شرایط خرابی ناگهانی Production.
- سودآوری، کیفیت قطعی سیگنال یا تضمین اجرای سفارش در قیمت مورد انتظار.

برای وضعیت کد/تست به [AI_HANDOFF_CURRENT_FA.md](AI_HANDOFF_CURRENT_FA.md)، برای ساختار به [نقشه معماری ربات](TRADING_BOT_ARCHITECTURE_MAP_FA.md)، و برای رویه انتشار به [راهنمای Production](PRODUCTION_DEPLOYMENT_FA.md) مراجعه کنید.
