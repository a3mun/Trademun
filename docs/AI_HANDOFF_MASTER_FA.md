# پرونده جامع تحویل به عامل هوش مصنوعی — Trademun
آخرین بازبینی: 2026-12-28 | مخزن: https://github.com/a3mun/Trademun

این سند نقطه شروع عامل بعدی است: هدف، محدودیت‌ها، تاریخچه تصمیم‌ها، مسیر فایل‌ها و چک‌لیست‌های باز را یکجا نگه می‌دارد. وضعیت زنده را همیشه از GitHub بخوانید؛ این سند جایگزین بررسی کد و CI همان SHA نیست.
## Current Branch Snapshot (`a1cee77`, 2026-12-28)

- **Branch / PR**: `fix/paper-quote-exit-local-worker`, PR #18 **OPEN** & **DRAFT** against `feature/trading-bot-nobitex-v1` (base merge conflicts intentionally untouched).
- **Latest green CI code SHA**: `a1cee77`.
- **Hard locks**: `execution_authorized=False`, `live_orders_enabled=False`, `mode="semi_auto"`, `manual_approval_required=True`, `withdrawals_enabled=False` (**NO** live orders, **NO** withdrawals, **NO** internal transfers).
- **Completed on this branch**:
  - PyJWT (`>=2.9.0`) migration from `python-jose` (`51fda06`, `02d6e0e`) + `Pillow>=11.0.0`.
  - Backup schedule `03:00 Asia/Tehran` BEFORE `nightly_cache_maintenance` `04:00 Asia/Tehran` (`f8e1b65`), `.sha256` sidecar (`7778004`), sidecar pruning & fail-closed maintenance skip when `_last_backup_status.get("ok") is False` (`88ecd70`).
  - Isolated CI PostgreSQL 16 dump/SHA-256/restore verification (`29/29` tables; `ea5da54` fixed `pg_dump` 17 `SET transaction_timeout = 0;`).
  - 24h `price_alert` in-place tombstone (`dedupe_key` preserved, `NotificationRead` deleted) + 7d `paper_auto_entry_scan` / 30d `paper_auto_entry_disabled` cleanup (`8ef6276`, test `e0f8c56`).
  - Zibal verify/cleanup transient vs `needs_review` guards (`7c72824`, `00ebf36`) + 10 mocked unit tests (`94e8cad`, `tests/test_payment_zibal_guards.py`).
  - Admin-only `DELETE /admin/notifications/broadcasts/{notification_id}` (`7e4398c`) + 403/200 tests (`02d22a9`, `tests/test_notifications_api.py`).
  - `scheduler_status.json` exposes `last_backup` and `last_maintenance` (`12b631a`).
  - `SignalLog` batched max-1000 retention (never deleting pending `result is None` rows) inside `run_nightly_cache_maintenance()` (`2373c47`) + unit test (`691ec41`).
  - `require_active_subscription` in `api/deps.py` switched to single short-lived detached DB session via `Depends(_bearer)` (`a1cee77`, replacing `ec90df1` forward ref).
  - Read-only verification: `services/nobitex_api_key_client.py` (`DEFAULT_TIMEOUT_SECONDS = 8`, `allow_redirects=False`, zero retries, zero logging/print calls); `frontend/src/app/layout.tsx` (`robots: { index: true, follow: true }`) & `frontend/src/app/robots.ts` (allows public marketing routes, disallows `/api/`).
- **Latest CI on `a1cee77` (7/7 checks passed on PR #18)**:
  - `Trading bot foundation validation #6326` (Run ID `52279583701`, Success): `signal-analytics-tests` `734 passed, 0 failed, 0 skipped, 3 warnings` + paper cost ledger `8 passed, 0 failed, 0 skipped`; `full-backend-tests (ubuntu-latest)` `1499 passed, 0 failed, 5 skipped, 14 warnings`; `full-backend-tests (windows-latest)` `1499 passed, 0 failed, 5 skipped, 14 warnings`; `shared-cache-postgres-integration` `5 passed, 0 failed, 0 skipped` + dump/SHA-256/restore `29/29` tables (`OK`); `frontend-build` Success; `deployment-audit-script` Success (`11/0/0` safe deployment guard checks).
  - `Graphify project knowledge map #2639` (Run ID `52279583638`, Success).
  - 5 skipped tests in `full-backend-tests`: PostgreSQL integration URL not configured in those jobs (`tests/test_trading_bot_paper_worker_postgres.py:29` [1], `:295` [2], `tests/test_trading_bot_shared_analysis_cache_postgres.py:23` [1], `:100` [1]); all 5 pass in `shared-cache-postgres-integration`.
- **Remaining live-server / human-approval items**: `Issue #17` (OPEN: live runtime end-to-end Stop Loss proof `trigger -> close -> fill -> event/persistence`), live `pg_stat_activity` check on the server, per-user Main/Live semi-auto admin-approval DB schema & workflow (deferred as separate schema task), PR #18 base merge conflicts with `feature/trading-bot-nobitex-v1` (untouched; requires separate approval).

---



## 1. وضعیت جاری
- آخرین بررسی زنده GitHub در 2026-12-28: HEAD شاخه مجاز 3037f4b47be195a91a0684fffe3ba72fe35ecffc؛ Commit «Capture informational OHLCV filter diagnostics in test».
- GitHub Actions برای همین HEAD: [Trading bot foundation validation](https://github.com/a3mun/Trademun/actions/runs/52189537213) و Graphify project knowledge map هر دو موفق‌اند. این موفقیت فقط کد/تست CI را تأیید می‌کند، نه Runtime.
- PR #18: Open و Draft؛ head همان شاخه مجاز، base برابر feature/trading-bot-nobitex-v1؛ mergeable=false.
- مقایسه زنده head/base: شاخه کاری ۵۳۷ commit جلو و ۵۸ commit عقب است (diverged). هیچ rebase، merge، retarget یا تغییر base انجام ندهید؛ این تعارض باید جداگانه تحلیل شود.
- Branch protection شاخه کاری خاموش است؛ عامل حق تغییر تنظیمات مخزن را ندارد. مالک باید بعداً در GitHub Settings قواعد محافظت را فعال کند.
- آخرین کامیت شناخته‌شده کد سرور برای مقایسه: d6dec8f2e849dd35810f039cff6a2db5fd2de208؛ این SHA نام شاخه سرور را مشخص نمی‌کند.
- در api/config.py و .env.example، فلگ سراسری Paper AutoEntry پیش‌فرض true است؛ ورود هر نشست همچنان به opt-in صریح کاربر و تمام guardهای ریسک/اشتراک/هزینه/Kill Switch نیاز دارد. یادداشت قدیمی AI_HANDOFF_CURRENT_FA.md درباره پیش‌فرض false تاریخی و منسوخ است.
- Issue #17 همچنان Open است: crash/restart واقعی، recovery زنده WebSocket و اثبات end-to-end Stop Loss در Runtime هنوز اثبات نشده‌اند.
- مسیر حساب اصلی فقط در سطح preparation/review/reconciliation خواندنی است؛ execution_authorized=false و live_orders_enabled=false حفظ شوند.

### 1.1 مجوز اجرای مستقل مرحله بعد — 2026-12-28
مالک اجازه داده است عامل هوش مصنوعی تمام موارد زیر را روی شاخه مجاز، بدون تأیید گام‌به‌گام، بررسی، اصلاح، تست، مستندسازی و Commit کند:
1. رفتار تکراری دکمه خودکار و هماهنگی کامل UI تنظیمات دمو/اصلی.
2. سلامت Worker، Scheduler، اسکن، ورود و خروج دمو، Quote Exit و اثبات کدی Stop Loss.
3. گزارش وضعیت واقعی Worker و خطاهای اجرایی.
4. مسیر حساب اصلی فقط در سطح کد و تست مستقل؛ ارسال سفارش واقعی همچنان ممنوع.
5. Cloud cleanup: signals_log، اعلان‌های price_alert، اعلان مدیر و رویدادهای Paper با سیاست retention بخش 6-H.
6. پرداخت: تطبیق مبلغ، پردازش اتمیک و idempotent، وضعیت نیازمند بررسی برای نتیجه مبهم، اعلان مدیر و عدم رد قطعی در خطای موقت درگاه.
7. وابستگی‌ها: مهاجرت python-jose به PyJWT، بررسی/به‌روزرسانی Pillow و es-toolkit پس از تأیید مسیر مصرف و سازگاری.
8. بک‌آپ، اعتبارسنجی آرشیو و تست Restore کنترل‌شده.

عامل مجاز است کد، تست، migration و Workflow لازم را در شاخه بسازد/اصلاح کند و Commitهای منطقی ثبت کند. این مجوز شامل حذف داده زنده، اجرای migration روی Production، تراکنش واقعی، سفارش واقعی، برداشت/انتقال وجه، اجرای یا restart سرویس، Deploy، Merge، rebase، force-push، تغییر base/وضعیت PR یا تغییر main نیست. تست/Build فقط در GitHub Actions اجرا شود. برای موارد مستقل، در صورت مانع یک بخش، بقیه ادامه یابند.

### 1.2 یافته‌های ممیزی اولیه Cloud روی HEAD فعلی
- signals_log: در api/models.py مدل وجود دارد؛ در Scheduler فعلی retention سقف ۱۰۰۰ رکوردی مشاهده نشد. api/scheduler.py فقط تا ۳۰۰ سیگنال را در هر چرخه راستی‌آزمایی می‌کند.
- price_alert: اعلان‌های فعال‌شده در notifications ثبت می‌شوند، اما مسیر ثبت فعلی expires_at را تنظیم نمی‌کند و پاک‌سازی شبانه ۲۴ ساعته برای آن دیده نشد.
- اعلان مدیر: API فعلی لیست/ایجاد/فعال‌سازی/غیرفعال‌سازی پیام عمومی را دارد؛ مسیر حذف اختصاصی مدیر با تأیید در API/UI مشاهده نشد.
- رویدادهای Paper: پاک‌سازی شبانه فعلی فقط cacheهای موقت و opportunity_shared_cache قدیمی‌تر از ۶ ساعت را حذف می‌کند؛ retention هفت‌روزه اسکن و ۳۰روزه خطاهای تکراری هنوز مشاهده نشد.
- پرداخت زیبال: در api/routers/subscription.py خطای ساخت درخواست، خطای verify و مبلغ مفقود/مغایر در مسیرهایی به rejected می‌روند؛ در services/payment_cleanup.py نیز pendingهای بیش از ۱۵ دقیقه ممکن است بدون تطبیق مبلغ رد یا صرفاً بر اساس result.ok تأیید شوند. مسیر callback از قفل ردیف و state review مشخص استفاده نمی‌کند. تست مستقل جامع پرداخت در tree فعلی پیدا نشد.
- وابستگی‌ها: requirements.txt هنوز python-jose را دارد و Pillow فقط با حداقل نسخه باز است؛ es-toolkit در frontend/package.json وابستگی مستقیم نیست و باید پیش از تغییر مشخص شود کجا و با چه نسخه‌ای مصرف می‌شود.
- بک‌آپ: بک‌آپ دیتابیس روزانه ۰۴:۳۰ تهران با نگهداری ۶۰ روز وجود دارد؛ پاک‌سازی شبانه ۰۳:۲۰ اجرا می‌شود، پس تقدم بک‌آپ بر حذف در وضعیت فعلی برقرار نیست. تست Restore موجود فقط SQLite را پوشش می‌دهد؛ تست Restore مستقل PostgreSQL مشاهده نشد.

- شاخه کاری مجاز: `fix/paper-quote-exit-local-worker`
- آخرین SHA کد/تست دارای CI کامل سبز: `e74ac2bd5202e898f39ca80dfac820fe96ac1f65`. [Run 52152297036](https://github.com/a3mun/Trademun/actions/runs/52152297036) با ۶/۶ Job موفق؛ Backend در Ubuntu و Windows هرکدام ۱۴۷۱ passed، ۵ skipped و ۱۴ warnings. Job مستقل PostgreSQL پنج تست را در ۳٫۲۳ ثانیه اجرا کرد؛ شامل دو سناریوی رقابت دو process مستقل (duplicate-event و stale-write). Frontend، Signal Analytics و Deployment Audit نیز موفق‌اند.
- مرجع آخرین CI سبز، Run `52152297036` روی SHA بالا است؛ Graphify آخرین نقشه مرتبط [Run 52152297028](https://github.com/a3mun/Trademun/actions/runs/52152297028) نیز موفق است. CI سبز اثبات Runtime نیست.
- آخرین کامیت شناخته‌شده کد سرور برای مقایسه: `d6dec8f2e849dd35810f039cff6a2db5fd2de208`. این SHA نام شاخه سرور را مشخص نمی‌کند.
- SHA زنده شاخه و آخرین HEAD مستندات را پیش از هر اقدام از GitHub fetch کنید؛ آخرین SHA کد دارای CI سبز در خط بالا ثبت شده است.
- PR #18: باز و Draft؛ base برابر `feature/trading-bot-nobitex-v1`. head را از GitHub بخوانید؛ هرگز بدون اجازه مستقل retarget، merge، close یا Ready نشود.
- Issue #17: باز؛ رقابت چندپردازه‌ای PostgreSQL با CI سبز پوشش داده شد، اما crash/restart واقعی و اثبات Runtime هنوز بازند.
- در این مرحله مسیر `POST /trading-bot/main/orders/{order_id}/reconcile-oco` فقط‌خواندنی اضافه شده است: شش سفارش OCO با شناسه‌های ذخیره‌شده از `GET /market/orders/list` و Position با `GET /positions/{id}/status` خوانده می‌شوند. وضعیت `protection_active` فقط پس از تطبیق هر سه جفت و تأیید دقیق `liability` و `liabilityInOrder` از Position ثبت می‌شود.
- کلاینت سفارش برای جست‌وجوی شناسه از `fromId=order_id-1` و `order=id` استفاده می‌کند؛ مطابق قرارداد رسمی `page` هم‌زمان با `fromId` ارسال نمی‌شود. تست این قرارداد افزوده شده است.
- هیچ route ارسال سفارش اصلی به کلاینت TRADE متصل نشده؛ routeهای موجود فقط آماده‌سازی/مرور و تطبیق READ-only هستند. `execution_authorized=false` و `live_orders_enabled=false` حفظ شده‌اند.
- CI موفق، اجرای Runtime روی سرور یا تأیید عملکرد واقعی Nobitex را اثبات نمی‌کند؛ هیچ درخواست واقعی در حساب کاربر برای این مرحله اجرا نشده است.
- وضعیت در ممیزی مجدد: Branch protection شاخه کاری خاموش است و ابزار اتصال فعلی امکان تغییر تنظیمات مدیریتی را ندارد. مخزن عمومی و فاقد LICENSE در ریشه است؛ افزودن License نیازمند انتخاب مالک. اسکن جامع تاریخچه Git برای Secret هنوز انجام نشده. سناریوهای Browser/E2E رابط نیز باید در GitHub Actions پوشش داده شوند.
- وضعیت PR در آخرین fetch: `mergeable=false` و شاخه‌ها diverged گزارش شده‌اند؛ base فعلی `feature/trading-bot-nobitex-v1` است. شمار commitها و فایل‌های PR با تغییرات مستنداتی تغییر می‌کند؛ برای اعداد جاری، PR #18 را مستقیم fetch کنید. هیچ merge/rebase/retarget انجام نشود.

## 2. محدودیت‌های قطعی مالک
1. تمام کار فقط از طریق GitHub و GitHub Actions؛ محیط محلی فقط برای مشاهده.
2. ساخت/اجرای ابزار آزمایشی محلی، پروژه دوم، دیتابیس دوم/QA، فایل/پوشه موقت یا تستی، runner محلی و Graphify محلی ممنوع.
3. هیچ API، Worker، Scheduler یا سرویس محلی/سرور اجرا، متوقف یا restart نشود.
4. فایل‌های محلی و untracked را reset، stash، overwrite، حذف یا جابه‌جا نکنید.
5. هیچ تغییر در `main`، Production، سرور `/opt/trademun`، DB واقعی، env یا سرویس‌های Production انجام نشود.
6. merge/deploy، تغییر base یا وضعیت PR، branch create/delete/rename، reset، rebase، force-push یا بازنویسی تاریخچه بدون مجوز جداگانه ممنوع.
7. اتصال حساب اصلی با scopeهای `READ` و `TRADE` در دامنه توسعه است؛ `WITHDRAW` و انتقال وجه درخواست یا فعال نشوند. تا تکمیل و آزمون چرخه سفارش و حفاظت OCO، هیچ سفارش واقعی ارسال نشود و `execution_authorized=false` / `live_orders_enabled=false` حفظ شوند.
8. شماره کارت داخل `api/config.py` بنا بر تأیید مالک عمدی است؛ تغییرش ندهید و در مستندات تکرار نکنید.
9. پیش از تغییر کد، audit فقط‌خواندنی، تعیین فایل/تابع و کوچک‌ترین اصلاح لازم؛ برای موارد خارج از مجوز صریح تأیید بگیرید.
10. Secret، رمز، env و داده شخصی در Issue/PR یا اسناد عمومی درج نشود.

### پاک‌سازی ابزارهای قدیمی در شاخه مجاز
- ابزار تشخیصی قدیمی `tools/test_full_system.py` که endpointهای `localhost:8000` را فراخوانی می‌کرد، خروجی تاریخی `tools/test_report.json` و watcher محلی Graphify از شاخه مجاز حذف شدند تا با سیاست GitHub-only تعارض نداشته باشند.
- فایل trigger مربوط به اجرای Graphify در GitHub Actions حفظ شده است؛ Graphify فقط از Workflow مربوط اجرا می‌شود.

## 3. هدف محصول و معماری
Trademun «دستیار هوشمند تحلیل و پایش بازارهای مالی» است. ربات باید از موتور رسمی تحلیل Trademun استفاده کند؛ موتور سیگنال موازی نسازید.
- Backend: Python / FastAPI / SQLModel / PostgreSQL
- Frontend: Next.js 16 / React / TypeScript / فارسی RTL
- Compose services: api, scheduler, frontend, postgres, caddy
- حساب آزمایشی با داده واقعی بازار و دفتر حسابداری داخلی مستقل است.
- مسیر حساب اصلی نیمه‌خودکار در حال آماده‌سازی است؛ credential با READ+TRADE و بدون WITHDRAW متصل می‌شود، اما ارسال سفارش هنوز به route اجرایی کامل نیاز دارد.
- حساب/موقعیت واقعی از موقعیت آزمایشی داخلی جداست؛ وضعیت اجرای سفارش از روی اتصال حساب نتیجه‌گیری نشود.
- دامنه محاسبات اجرایی Paper عمدتاً USDT است؛ اجرای IRT/تومان بدون مدل کامل تبدیل، هزینه، مارجین و PnL ممنوع.

## 4. تاریخچه فشرده چت‌های 1 تا 37
این خلاصه موضوعی از سوابق در دسترس گفتگوها و handoffهای پروژه است، نه transcript کلمه‌به‌کلمه تمام پیام‌ها. برای جزئیات، اسناد تخصصی را بخوانید.

### شکل‌گیری محصول و معماری
- محصول از تحلیل بازار/سیگنال به دستیار یکپارچه پایش بازار و ربات گسترش یافت.
- اصل ثابت: استفاده از موتور رسمی Trademun؛ عدم ساخت موتور سیگنال موازی.
- مرزهای داده بازار عمومی، داده خصوصی کاربر، حساب واقعی و دفتر داخلی Paper باید جدا بمانند.
- زیرساخت API، Scheduler، Frontend، PostgreSQL و WebSocket باید پایدار و قابل مشاهده باشد؛ خطاها قابل ردیابی و بدون افشای داده حساس باشند.
- انتشار Production فقط با مجوز مستقل، SHA دقیق، بکاپ معتبر، CI و بررسی سلامت سرویس‌ها مجاز است.

### حساب آزمایشی، ریسک و حسابداری
- حساب آزمایشی از حساب اصلی جدا، قابل توقف امن و دارای تاریخچه رویداد/Fill است.
- سرمایه اولیه نشست immutable است؛ برای سرمایه جدید، نشست جدید ساخته شود.
- ورود باید مالکیت نشست، سقف موقعیت، سقف ورود روزانه، سرمایه/مارجین، ریسک، تازگی بازار و شرایط بازار را کنترل کند.
- SL برای ورود الزامی است؛ TP/SL فقط در موتور داخلی Paper اجرا می‌شود و سفارش واقعی Nobitex نیست.
- PnL باید از Fill شبیه‌سازی‌شده، قیمت اجرایی، عمق دفتر سفارش، fee و slippage محاسبه شود؛ سود نمایشی غیرواقعی پذیرفته نیست.
- نرخ مرجع کارمزد مورد بحث 0.13% برای هر سمت است، مگر snapshot معتبر معامله مقدار دیگری ثبت کند.
- USDT در UI معمولاً دو رقم اعشار (حداکثر سه)؛ notional و collateral/margin جدا نمایش داده شوند.
- مشاهده مالک در UI نوبیتکس: حداقل Margin notional حدود 0.5 USDT؛ این مقدار تجربی برای مدل Paper است، نه تضمین رسمی API. حد 11 USDT در options مرجع Spot است و نباید به‌عنوان قانون Margin اعمال شود.
- اهرم باید با محدودیت نماد/سمت و metadata حساب سازگار باشد؛ فرض نکنید همه بازارها سقف 5x یا 10x دارند. پشتیبانی اهرم نیم‌پله‌ای مانند 1.5x خواسته شده و باید در API، preview، persistence و sizing دوباره بررسی شود.
- Kill Switch یا خاموشی AutoEntry باید ورود جدید را متوقف کند، نه مدیریت/خروج موقعیت باز را.
- Funding هنوز مدل زمانی کامل ندارد و باید محدودیت گزارش باقی بماند.

### Nobitex و داده بازار
- اتصال حساب اصلی با مجوزهای `READ` و `TRADE` آماده‌سازی می‌شود؛ `WITHDRAW` و انتقال وجه درخواست نمی‌شوند. وجود مجوز TRADE به‌تنهایی به معنی فعال بودن route ارسال سفارش نیست.
- WebSocket order book و last trade دو feed مستقل‌اند؛ timestamp سمت صرافی حفظ و جداگانه freshness-check شود.
- نرمال‌سازی IRT در لایه داده به معنی مجاز بودن اجرای IRT در دفتر ربات نیست.
- قابلیت بازار و سمت خرید/فروش باید از metadata واقعی بررسی شود؛ metadata نامعلوم باید fail-closed باشد.
- XAUT فقط با تعطیلی بازارهای مرجع جهانی/خود بازار محدود شود؛ تعطیلات تهران دلیل تعطیلی کریپتو نیست.

### ورود، خروج و Stop Loss
- ورود Paper با depth-weighted VWAP و precision نماد؛ مقدار رو به پایین گرد و با همان snapshot دوباره محاسبه شود.
- قیمت مرجع سیگنال، quote نمایشی و Fill سه مفهوم جدا هستند؛ ورود دیرهنگام با drift به واحد R محدود شود.
- Quote Exit: Bid برای LONG و Ask برای SHORT، همراه عمق قابل اجرا و محدودیت قیمت هدف.
- TP فقط با عمق کافی برای مقدار کامل برنامه‌ریزی‌شده ثبت شود؛ Stop partial باید باقی‌مانده را حفظ و retry کند.
- ابهام هم‌زمان Stop/Target نباید fill حدسی بسازد.
- Quote و Candle watermark مستقل و replay خروج idempotent باشد.
- مشکل تاریخی Stop Loss هنوز با شواهد Runtime اثباتاً حل نشده؛ Issue #17 مرجع پیگیری است.
- Worker مستقل باید feed خودش را start کند و Quote Exit را زمان‌بندی کند. AutoEntry فقط با فلگ صریح deployment، opt-in نشست/کاربر و risk guards مجاز است.
- اصلاح اخیر: AutoEntry در Worker مستقل فقط با `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=true` زمان‌بندی می‌شود؛ نمونه env پیش‌فرض خاموش است.
- Worker مستقل باید scope نشست‌ها را صریح/محدود کند؛ در نبود scope یا allow-all صریح fail-closed باشد.

### UX و عملیات
- رابط فارسی RTL، اعداد انگلیسی، متن کوتاه و قابل فهم برای کاربر عادی.
- سبک جمع‌وجور، مینیمال و نرم/neumorphic؛ بدون گرادیان بنفش، نئون، glow یا کلیشه بصری AI.
- تنظیمات ربات در یک نمای منسجم؛ انتخاب حساب/روش ورود و اتصال Nobitex در ردیف نخست؛ کارت‌های بعدی فشرده.
- تب وضعیت کنترل ربات را روشن نشان دهد؛ کیف پول Spot/Margin/Total سه کارت هم‌اندازه؛ در معاملات اصلی فقط موجودی Margin.
- انتقال داخلی وجه از UI/محصول حذف؛ کاربر در پنل Nobitex دستی جابه‌جا می‌کند.
- موقعیت‌ها فشرده با تایم‌فریم، وجه تضمین، قیمت خروج و TP خالص؛ ستون‌های جدول هم‌پوشانی نداشته باشند.
- هشدارها کوتاه و قابل اقدام؛ به‌جای Paper در متن کاربرپسند «حساب آزمایشی».
- تغییر موتور تحلیل، وزن، فرمول یا خروجی سیگنال به بهانه UI/کش ممنوع مگر درخواست مستقل مالک.

### تمرکز چت‌های 21 تا 37
- تمرکز اخیر بر پایداری Worker، Quote Exit/SL، رفتار Paper، lifecycle Scheduler، freshness feed، connection pool و هم‌راستایی CI/تحویل بوده است.
- گزارش‌های قدیمی از تفاوت لوکال/سرور، ورودهای Paper، trade_too_old با book تازه، خطاهای feed، timeout و اشباع Pool فقط سرنخ تاریخی‌اند؛ وضعیت Runtime فعلی را اثبات نمی‌کنند.
- checkpoint قدیمی `6944f0792859ef1c2d023312e72cfe882b7a9d07` و شاخه recovery در یک مرحله موقت مطرح بود؛ بعداً شاخه کاری مجاز فعلی به `fix/paper-quote-exit-local-worker` تغییر کرد. به checkpoint قدیمی checkout نکنید.
- تغییرات اخیر PR #18 شامل بهبودهای pool/limiter/single-flight، guard ورود خودکار Worker مستقل، حذف runnerهای محلی/QA و انتقال اعتبارسنجی به GitHub Actions بوده است. جزئیات را از commit history و PR #18 بخوانید.

## 5. نقشه سریع فایل‌ها

### راهبری و handoff
- `AGENTS.md`: محدودیت‌های مالک، قواعد عامل و انتشار.
- `AI_CONTEXT.md`: خلاصه سریع و لینک به این سند.
- `docs/AI_HANDOFF_MASTER_FA.md`: همین پرونده جامع.
- `docs/AI_HANDOFF_CURRENT_FA.md`: وضعیت جاری کوتاه.
- `docs/AI_HANDOFF_CONTEXT_FA.md`: handoff تکمیلی/تاریخی؛ تاریخ‌های قدیمی را با وضعیت جاری تطبیق دهید.
- `docs/trading-bot/ENGINEERING_LOG.md`: تصمیم‌ها و یادداشت‌های مهندسی؛ snapshot تاریخی ممکن است قدیمی باشد.

### نقشه/قرارداد محصول
- `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`: مسیر UI/API/services/workers/tests.
- `docs/TRADING_BOT_ROADMAP_FA.md`: فازها و موارد باز.
- `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`: قرارداد موتور آزمایشی و ریسک.
- `docs/TRADING_BOT_ACCOUNTING_FA.md`: Fill، fee، PnL و ارزش‌گذاری.
- `docs/TRADING_BOT_MAIN_EXECUTION_PLAN_FA.md`: طرح حساب اصلی؛ سند طراحی است نه مجوز اجرای واقعی.
- `docs/TRADING_BOT_NOBITEX_PLAN_FA.md`, `docs/TRADING_BOT_SPOT_FOUNDATION_FA.md`: اتصال و بازار.
- `docs/production-readiness-checklist.md`: آمادگی انتشار؛ به معنی مجوز deploy نیست.
- `docs/PRODUCTION_DEPLOYMENT_FA.md`, `docs/DEPLOYMENT_OPERATIONS_FA.md`: عملیات انتشار؛ فعلاً فقط مطالعه.
- `docs/UI_UX_DESIGN_SYSTEM.md`: منبع حقیقت طراحی.

### Backend
- `api/routers/trading_bot.py`: قرارداد API و orchestration.
- `api/paper_worker.py`: Worker مستقل، preflight DB، scope نشست، feed و job scheduling.
- `api/scheduler_worker.py`: Scheduler عمومی؛ تغییرات چندفرآیندی را بررسی کنید.
- `api/database.py`, `api/main.py`: engine/session/lifecycle DB؛ migration/create_all را بدون برنامه تغییر ندهید.
- `api/deps.py`: auth/session/access.
- `services/trading_bot_paper_persistence.py`: persistence نشست/موقعیت/رویداد.
- `services/trading_bot_paper_entry.py`: ورود و Fill اولیه.
- `services/trading_bot_paper_entry_guard.py`: gateهای ورود.
- `services/trading_bot_paper_market_data.py`: داده بازار Paper.
- `services/trading_bot_paper_orderbook.py`: عمق، VWAP و Quote execution.
- `services/trading_bot_paper_worker.py`: مدیریت موقعیت و Quote exits.
- `services/trading_bot_paper_engine.py`: قواعد موتور، Fill و تغییر موقعیت.
- `services/trading_bot_paper_close.py`: close دستی/نهایی.
- `services/trading_bot_paper_auto_worker.py`: انتخاب/ورود خودکار.
- `services/trading_bot_paper_risk.py`, `services/trading_bot_paper_daily_risk.py`: ریسک موقعیت/روز.
- `services/trading_bot_paper_costs.py`, `services/trading_bot_paper_cost_ledger.py`: هزینه‌ها و دفتر هزینه.
- `services/trading_bot_paper_analytics.py`: گزارش عملکرد.
- `services/trading_bot_profit_targets.py`: هدف‌های سود.
- `services/trading_bot_shared_analysis_cache.py`: کش مشترک تحلیل.
- `services/trading_bot_opportunity_selector.py`: انتخاب فرصت؛ canonical analyzer حفظ شود.
- `services/trading_bot_market_calendar.py`: تقویم تعطیلی بازار، به‌ویژه XAUT.
- `services/nobitex_api_key_client.py`, `services/trading_bot_credentials.py`, `services/nobitex_market_rules.py`: credentialهای READ+TRADE با allowlist محدود و metadata بازار.
- `core/nobitex_ws.py`: WebSocket، timestampهای exchange و subscriptions پویا.
- `core/nobitex_fetcher.py`, `core/orderbook.py`: دریافت/نرمال‌سازی بازار.

### Frontend و تست‌ها
- `frontend/src/components/trading-bot/TradingBotPanel.tsx`: پنل اصلی ربات.
- `frontend/src/app/trading-bot/page.tsx`: صفحه ربات.
- `frontend/src/components/admin/TradingBotDiagnosticsPanel.tsx`: diagnostics.
- تست‌های Paper: `tests/test_trading_bot_paper_*.py`
- Worker مستقل: `tests/test_trading_bot_paper_worker_process.py`
- API/auth: `tests/test_trading_bot_api.py`, `tests/access_control_enforcement_test.py`
- WebSocket freshness: `tests/test_nobitex_ws_quote_freshness.py`
- CI اصلی: `.github/workflows/trading-bot-validation.yml`
- Graphify فقط در `.github/workflows/graphify-project-setup.yml` و فقط GitHub Actions.

## 6. چک‌لیست‌های باز

### A) Stop Loss / Quote Exit — اولویت اول، Issue #17
- [x] ثبت jobهای position manager و quote exit در Scheduler با تست `test_scheduler_main_registers_paper_jobs_and_cleans_up_resources_on_exit`؛ منطق پردازش Candle/Quote نیز در تست‌های worker پوشش دارد. هیچ سرویس زنده‌ای اجرا نشده است.
- [x] subscription چرخشی همه نمادهای موقعیت باز در صفحات حداکثر ۲۰۰تایی و بازاشتراک صفحه فعال پس از reconnect نهایی؛ تست‌های `test_dynamic_ws_symbol_universe_rotates_fairly_across_bounded_pages`، `test_dynamic_ws_symbol_rotation_resets_when_universe_fits_capacity` و `test_dynamic_paper_symbols_are_resubscribed_after_terminal_ws_reconnect` پوشش دارند. این اثبات Runtime یا subscription هم‌زمان همه نمادها نیست.
- [x] timestamp سمت exchange و freshness مستقل Order Book و Trade؛ تست‌های `test_execution_snapshot_requires_fresh_independent_book_and_trade_times`، `test_fresh_orderbook_does_not_make_old_last_trade_look_fresh` و تست‌های timestamp در `tests/test_nobitex_ws_quote_freshness.py`.
- [x] مسیر trigger SL/TP تا latch، عمق، partial fill، retry و وضعیت نهایی در Paper با تست‌های `test_quote_worker_latches_stop_when_initial_orderbook_has_no_valid_fill`، `test_quote_worker_retries_partial_stop_after_rebound_and_persists_latch`، `test_quote_worker_persists_partial_tp_depth_and_retries_only_the_residual` و سناریوهای Long/Short پوشش دارد؛ Runtime همچنان باز است.
- [x] کنترل stale-write در مسیر persistence: قفل ردیف موقعیت، `expected_updated_at` و ردکردن quote قدیمی؛ تست `test_quote_exit_cannot_overwrite_position_changed_by_concurrent_close` سناریوی برنده‌شدن close و رد quote stale را پوشش می‌دهد.
- [x] تست PostgreSQL با دو Session مستقل: Candle حد ضرر را commit می‌کند و Quote مبتنی بر نسخه stale رد می‌شود؛ replay رویداد از Session تازه بدون Fill/Event تکراری no-op است (`tests/test_trading_bot_paper_worker_postgres.py::test_postgres_quote_update_rejects_stale_candle_race_and_replay`). مسیر manual close نیز تست stale-update مستقل دارد (`test_manual_close_rejects_position_changed_during_orderbook_request`).
- [ ] رقابت واقعی چند process هم‌زمان و crash/restart کامل process هنوز شبیه‌سازی نشده است.
- [x] persistence رویدادهای blocked/worker_error و جلوگیری از تکرار بی‌رویه با تست‌های `test_worker_persists_safe_error_event_when_market_data_loader_fails`، `test_worker_persists_cost_profile_block_event` و `test_worker_error_audit_event_returns_false_when_repeated_within_five_minutes`.
- [x] بازسازی Fill، fee/slippage و PnL دمو با تست‌های `tests/test_trading_bot_paper_analytics.py`، `tests/test_trading_bot_paper_cost_ledger.py` و `tests/test_trading_bot_paper_close.py`. تطبیق با Fill واقعی صرافی و هزینه Funding/renewal کامل نیست و جداگانه باز می‌ماند.
- [x] استقلال مدیریت موقعیت باز از Kill Switch/AutoEntry-off با تست `test_worker_keeps_managing_open_positions_when_auto_entry_is_disabled_and_kill_switch_is_active`.
- [x] مسیر فایل/تابع، تست و CI همان SHA برای یافته‌های بررسی‌شده در Issue #17 ثبت شد؛ موارد باز نیز صریحاً از موارد تکمیل‌شده جدا شده‌اند.
- وضعیت: پوشش کد/تست برای freshness مستقل، subscription چرخشی و reconnect، latch/partial fill/retry، رویدادهای blocked/error، حسابداری Paper، استقلال خروج از Kill Switch و stale-write بین دو Session مستقل تکمیل است؛ گزارش مدیر نیز چرخه Quote Exit را نمایش می‌دهد. crash/restart واقعی، علت رخداد تاریخی و عملکرد Runtime هنوز اثبات نشده‌اند؛ هیچ مورد Runtime را تیک نزنید.

### B) Worker مستقل
- [x] Scheduler ورود خودکار دمو به‌صورت پیش‌فرض زمان‌بندی می‌شود؛ opt-in هر نشست و guardهای اشتراک/ریسک/هزینه/Kill Switch حفظ شده‌اند. مقدار صریح deployment برابر false همچنان خاموشی سراسری را پشتیبانی می‌کند؛ Worker مستقل `api/paper_worker.py` همچنان جدا و opt-in باقی می‌ماند. تست‌های Scheduler حالت unset/false/true و ثبت Job پیش‌فرض را پوشش می‌دهند.
- [x] scope نشست‌های Worker مستقل fail-closed باشد؛ تست‌های `test_paper_worker_refuses_unrestricted_sessions_by_default`، `test_configured_paper_worker_session_scope` و `test_configured_paper_worker_rejects_invalid_session_scope` پوشش دارند.
- [x] شکست startup فید در Worker مستقل، مدیریت کندلی موقعیت‌های باز را متوقف نمی‌کند؛ تست `test_standalone_worker_keeps_candle_manager_if_quote_feed_startup_fails`.
- [x] Scheduler و Paper Worker در خروج graceful، jobها را drain می‌کنند، thread اختصاصی WebSocket را cancel/join می‌کنند و Engine را dispose می‌کنند؛ SIGTERM کانتینر به مسیر cleanup هدایت و handler قبلی restore می‌شود. تست‌ها: `test_scheduler_main_registers_paper_jobs_and_cleans_up_resources_on_exit` و `test_standalone_worker_does_not_schedule_auto_entry_when_flag_is_false`.
- وضعیت: تست‌های مربوطه در HEAD و CI سبز؛ هیچ Scheduler/Worker واقعی start نشده و رفتار Runtime جداگانه اثبات نشده.

### C) API و DB pool
- [ ] عمر Session احراز هویت و آزادسازی connection قبل از پردازش طولانی.
- [ ] limiter مشترک تحلیل، single-flight قیمت ایران، رفتار اشباع pool.
- [ ] timeout/retry بدون retry storm و logging کم‌حجم.
- [ ] تغییر schema/migration فقط وقتی لازم و با دلیل مستند انجام شود؛ migration، تست upgrade/downgrade و سازگاری SQLite/PostgreSQL در GitHub Actions الزامی است. اجرای migration روی Production در این مجوز نیست.

### D) تحلیل و کش
- [x] کارت سیگنال و جدول تایم‌فریم از مسیر داده/کش canonical مشترک استفاده می‌کنند.
- [x] hook `useDataLoop` در صفحه اصلی فعال است و مسیر داده ناقص/درخواست هم‌زمان کنترل شده است.
- [x] درخواست مستقل دوره‌ای کارت برای تایم‌فریم حذف و fallback محدود به نبود داده stream شده است.
- [x] TTL، invalidation، single-flight و جداسازی cache keyها برای منبع/نماد/تایم‌فریم/استراتژی بررسی و پیاده‌سازی شده‌اند.
- هیچ تغییری در فرمول، وزن یا خروجی موتور تحلیل بدون درخواست مستقل مالک.
- وضعیت: تکمیل در کد و تست‌های CI؛ رفتار Production پس از deploy جداگانه نیازمند مشاهده است.

### E) بازار و حسابداری
- [x] اهرم نیم‌پله‌ای از API تا UI، preview، persistence و sizing.
- [x] سقف بازار و delegation برای نماد/جهت بررسی می‌شود؛ metadata نامعلوم fail-closed است.
- [x] notional، collateral، fee، spread و slippage در مسیر محاسبه/نمایش از هم تفکیک شده‌اند.
- [x] حد تعهدی `0.5 USDT` از مرجع Spot یعنی `11 USDT` جداست؛ این مقدار در preview و gate نهایی اعمال می‌شود.
- [x] اجرای IRT/تومان در دفتر ربات اضافه نشده است.
- [ ] مدل زمان‌محور Funding/renewal fee و reconciliation هزینه واقعی هنوز کامل نیست؛ مقادیر نامعلوم نباید صفر فرض شوند.

### F) UI
- [x] رابط فارسی RTL و اعداد انگلیسی؛ انتخاب استراتژی/تایم‌فریم هنگام جابه‌جایی Crypto/Global حفظ می‌شود.
- [x] انتقال داخلی وجه از UI حذف شده؛ کاربر انتقال را فقط در پنل Nobitex انجام می‌دهد.
- [x] موقعیت‌ها شامل تایم‌فریم، وجه تضمین، TP خالص و قیمت خروج هستند.
- [x] هشدار XAUT به تعطیلی بازار مرجع/خود بازار محدود شده است.
- [x] design system حفظ شده؛ از نئون/بنفش/glow و تغییر موتور تحلیل پرهیز شده است.
- [x] فرم اتصال حساب اصلی مجوزهای READ+TRADE را ارسال می‌کند و IP مجازسازی سرور را به کاربر نشان می‌دهد؛ WITHDRAW درخواست نمی‌شود.
- [ ] بازبینی بصری واقعی موبایل/دسکتاپ و Browser E2E هنوز انجام نشده؛ Gemini redesign نیز مرحله بعدی مستقل است.

### G) مخزن و انتشار
- [ ] مالک Branch protection را در GitHub Settings فعال کند: PR review، required status checks، جلوگیری از force push و deletion.
- [ ] انتخاب LICENSE با مالک.
- [ ] اسکن کامل Secret در تاریخچه Git در ابزار/زمان مجاز.
- [ ] PR #18 Draft و base فعلی حفظ شود؛ هیچ merge/retarget.
- [ ] حذف branch/history فقط با اجازه.
- [x] اسکریپت Guarded Deploy نسخه‌بندی‌شده `scripts/safe_production_deploy.sh` دارای SHA کامل، `--check` فقط‌خواندنی، `--apply` با CI marker دقیق، `flock`، allowlist، image consistency، Compose/schema gate، backup/checksum، rollout هماهنگ و audit پس از انتشار است؛ تست‌های ایزوله و ShellCheck در CI اجرا می‌شوند.
- [x] runbook detached `nohup` و توقف/rollback دستی با شرط سازگاری Schema در `docs/PRODUCTION_DEPLOYMENT_FA.md` ثبت شده؛ rollback خودکار عمداً وجود ندارد.
- [ ] اجرای اولین `--check` روی سرور و هرگونه `--apply`/Deploy نیازمند مجوز مستقل مالک است و در این مرحله انجام نشده است.
- [ ] هر release نیازمند مجوز جداگانه، SHA دقیق، CI سبز، طرح backup/rollback و بررسی API/Scheduler image ID مشترک است.

### H) Cloud cleanup / payments / dependencies / backup — اولویت مرحله جدید

#### پاک‌سازی داده‌ها
- [ ] signals_log: پس از backup معتبر، فقط ۱۰۰۰ سیگنال آخر نگهداری شوند؛ سیگنال‌های pending/در انتظار راستی‌آزمایی هرگز حذف نشوند. حداقل ۵۰۰ سیگنال آخر باید برای راستی‌آزمایی/تحلیل قابل دسترس بمانند؛ سقف فعلی ۳۰۰ بررسی در backtest_all بررسی و در صورت سازگاری به ۵۰۰ افزایش یابد.
- [ ] اعلان‌های price_alert پس از ۲۴ ساعت پاک شوند؛ ردیف‌های NotificationRead مربوط نیز پاک شوند. هشدارهای فعال‌نشده و سایر اعلان‌ها تحت تأثیر قرار نگیرند.
- [ ] پاک‌سازی اعلان نباید باعث تولید مجدد اعلان تکراری شود؛ برای dedupe_key یک راهکار پایدار/tombstone یا معادل امن طراحی و تست شود.
- [ ] پیام‌های عمومی مدیر قابلیت حذف با تأیید صریح در UI و کنترل دسترسی require_admin در Backend داشته باشند.
- [ ] رویدادهای اسکن Paper پس از ۷ روز و خطاهای تکراری پس از ۳۰ روز پاک شوند؛ رویدادهای ورود/خروج، سود و زیان و دفتر مالی حفظ شوند.
- [ ] پاک‌سازی شبانه، batch، idempotent و دارای گزارش تعداد رکوردهای مشمول/حذف‌شده باشد. قبل از هر حذف، backup معتبر باید با موفقیت ایجاد و اعتبارسنجی شده باشد؛ در صورت شکست backup، حذف انجام نشود.

#### پرداخت
- [ ] مبلغ سمت سرور در مسیر مشترک پرداخت و درگاه تطبیق داده شود؛ مبلغ ارسالی کاربر مرجع نباشد.
- [ ] تغییر وضعیت پرداخت و فعال‌سازی اشتراک اتمیک و idempotent باشد؛ callback تکراری یا درخواست هم‌زمان نباید دوباره فعال‌سازی کند.
- [ ] نتیجه مبهم، amount مفقود/مغایر و خطای موقت verify به وضعیت «نیازمند بررسی» برود و مدیر مطلع شود؛ نباید خودکار rejected شود.
- [ ] خطای موقت ساخت/تأیید درگاه نباید به‌تنهایی پرداخت را رد قطعی کند؛ وضعیت pending/review و امکان reconcile امن حفظ شود.
- [ ] cleanup پرداخت‌های stale باید قبل از رد/تأیید، وضعیت درگاه، مبلغ و قفل/وضعیت جاری را دوباره بررسی کند.
- [ ] تست‌های مستقل برای amount match/mismatch/missing، timeout، verify error، callback duplicate، race، activation failure و admin review اضافه شوند.
- [ ] هیچ تراکنش واقعی برای تست اجرا نشود.

#### وابستگی‌ها
- [ ] python-jose به PyJWT مهاجرت کند؛ تمام importها، الگوریتم، claim validation، expiry و تست‌های JWT بررسی شوند.
- [ ] Pillow به نسخه امن و سازگار ارتقا یابد و تست‌های پردازش تصویر اجرا شوند.
- [ ] es-toolkit فقط پس از اثبات وجود مصرف مستقیم/ترانزیتی و تعیین نسخه سازگار به‌روزرسانی شود؛ dependency بی‌استفاده اضافه نشود.
- [ ] lockfile و CI هماهنگ شوند؛ تست امنیت/سازگاری اجرا شود.

#### پشتیبان
- [ ] بک‌آپ روزانه دیتابیس و نگهداری ۶۰ روز بررسی شود.
- [ ] backup باید قبل از retention deletion اجرا و اعتبارسنجی شود؛ زمان‌بندی ۰۳:۲۰ پاک‌سازی و ۰۴:۳۰ backup فعلی با این الزام سازگار نیست.
- [ ] تست Restore واقعیِ کنترل‌شده برای PostgreSQL در GitHub Actions یا محیط ایزوله CI اضافه شود؛ دیتابیس Production هرگز هدف Restore نباشد.
- [ ] فایل‌های حساس، .env و runtime data فقط با سیاست امن، مجوز محدود و بدون انتشار secret پشتیبان‌گیری شوند.
- [ ] آخرین backup موفق، checksum، حجم، زمان و نتیجه Restore قابل گزارش باشد.

**معیار تکمیل H:** کد و تست هر سیاست، migration در صورت نیاز، CI سبز روی SHA نهایی و گزارش صریح مواردی که به Runtime/دسترسی بیرونی نیاز دارند. هیچ حذف زنده یا پرداخت واقعی در این فاز انجام نشود.

## 7. قوانین فنی غیرقابل نقض
- signal reference، display quote، mark و fill یکی نیستند.
- LONG exit از Bid و SHORT exit از Ask؛ عمق و VWAP لازم‌اند.
- timestamp دریافت را جای timestamp صرافی ننشانید؛ داده ناقص/آینده/قدیمی باید fail-closed شود.
- TP کامل و Stop partial رفتار متفاوت دارند؛ Stop obligation با برگشت قیمت پاک نشود.
- realized PnL از Fill؛ impact عمق دوبار به‌عنوان slippage کسر نشود.
- notional و collateral/margin جدا.
- خاموشی AutoEntry/Kill Switch نباید خروج موقعیت باز را متوقف کند.
- اطلاعات خصوصی کاربر وارد shared analysis cache نشود.
- تمام routeها ownership نشست/موقعیت را از هویت احراز‌شده enforce کنند.
- Python datetime باید timezone-aware UTC باشد.
- UI فارسی RTL و متن مالی واضح باشد.
- تست محلی اجرا نشود؛ GitHub Actions تنها مرجع تست است.

## 8. شروع استاندارد هر جلسه
1. `AGENTS.md` و این سند را بخوانید.
2. `docs/AI_HANDOFF_CURRENT_FA.md` را بخوانید.
3. branch، HEAD، PR #18، Issue #17 و CI همان SHA را از GitHub fetch کنید.
4. فقط روی شاخه مجاز کار کنید؛ وضعیت زنده را از روی SHA ثابت یا سند قدیمی حدس نزنید.
5. برای موضوع، Architecture Map، Spec، Accounting و Engineering Log را در همان ref بخوانید.
6. با GitHub search فایل/تابع و call siteها و تست‌ها را پیدا کنید.
7. ابتدا audit read-only؛ سپس کوچک‌ترین اصلاح در محدوده مجاز؛ CI همان commit را تا نتیجه نهایی دنبال کنید.
8. handoff، نقشه معماری/roadmap و Issue را با تغییر واقعی همگام کنید.
9. به مالک تفکیک کنید: چه چیزی با تست اثبات شده، چه چیزی فقط در کد دیده شده، چه چیزی Runtime/تأیید مالک می‌خواهد.

## 9. تعریف آمادگی تحویل
نقطه شروع و قوانین واضح؛ وضعیت branch/PR/Issue/CI قابل تأیید؛ نقشه فایل و چک‌لیست‌ها حاضر؛ هیچ دستور محلی آزمایشی؛ موارد حل‌نشده صادقانه ثبت‌شده؛ Stop Loss Runtime حل‌شده اعلام نشده؛ PR Draft و Production دست‌نخورده.


### H) حساب اصلی نیمه‌خودکار — فعال‌سازی توسعه، نه ارسال زنده فعلی
- [x] credential service و کلاینت Nobitex از scopeهای READ و TRADE پشتیبانی می‌کنند؛ allowlist متدهای نوشتنی محدود است.
- [x] فرم اتصال حساب اصلی scopeهای READ+TRADE را می‌فرستد و IP مجازسازی را به کاربر نشان می‌دهد؛ WITHDRAW درخواست نمی‌شود.
- [x] تنظیمات، پیش‌بررسی حساب، risk preview، دفتر review/idempotency و reconciliation خواندنی سفارش/موقعیت در شاخه موجودند.
- [ ] تبدیل review-only به pending قابل‌تأیید با توکن یک‌بارمصرف و انقضای کوتاه.
- [ ] route تأیید نهایی: تکرار preflight و market/depth/risk checks، claim اتمیک، ارسال بدون retry کورکورانه و ثبت پاسخ مبهم.
- [ ] تطبیق سفارش ورود با partial fill و Position ID؛ سفارش باقیمانده و وضعیت نامعلوم باید fail-closed مدیریت شوند.
- [ ] نصب سه جفت OCO واقعی، ثبت شناسه‌ها، تطبیق مجدد Position و مسیر جبرانی امن در صورت شکست جزئی.
- [ ] مدیریت fill/cancel و TP1، جابه‌جایی Stop و بازیابی پس از restart.
- [ ] Mock/Contract tests برای تمام پاسخ‌های خطا/timeout و اجرای کامل CI روی آخرین SHA.
- وضعیت: دسترسی API Key و آماده‌سازی حساب اصلی اصلاح شده؛ مسیر ارسال سفارش واقعی هنوز پیاده‌سازی نشده است. هیچ سفارش واقعی اجرا نشده است.


## ثبت پیشرفت جدید — 2026-12-27

- پیش‌نمایش ریسک حساب اصلی اکنون عمق ورود و عمق خروج Stop Loss را روی یک snapshot با timestamp صرافی حداکثر ۸ ثانیه بررسی می‌کند. خروج Long از Bid (فروش) و خروج Short از Ask (خرید) شبیه‌سازی می‌شود.
- برای هر سمت، حداکثر ۲۰٪ عمق قابل مشاهده مبنای اندازه‌گذاری است؛ خروج با سقف لغزش تنظیم‌شده محدود می‌شود. عمق ناکافی باعث کاهش حجم و پیمایش مجدد هر دو سمت است؛ نبود عمق قابل اجرا در سمت خروج، پیش‌نمایش را fail-closed می‌کند.
- پس از موفقیت، `exit_depth_checked=true` و جزئیات عمق/VWAP خروج در پاسخ موجود است؛ `final_risk_checked=false`، `ready_for_manual_review=false`، `execution_authorized=false` و `live_order_submitted=false` دست‌نخورده می‌مانند.
- تست API برای Long، Short، عمق خروج ناکافی و snapshot کهنه اضافه شده است. CI روی SHA `15c47a94c94b18739dafde86cef0e350afe0a688` سبز است (۶/۶ Job؛ ۱۴۳۷ passed، ۲ skipped در هر دو سیستم‌عامل). هیچ تست محلی یا سفارش واقعی اجرا نشده است.


## تکمیل مرحله دقت و ریسک حساب اصلی — 2026-12-27

- مقدار محاسبه‌شده با \`amountPrecisions\` نماد رو به پایین گرد می‌شود؛ اگر گام مقدار یا گام قیمت منتشرشده موجود نباشد، پیش‌نمایش fail-closed است.
- قیمت مرجع ورود، حد ضرر و اهداف با \`pricePrecisions\` و در جهت محافظه‌کارانه گرد می‌شوند. حداقل notional تعهدی مستقل و برابر قاعده مشاهده‌شده 0.5 USDT باقی می‌ماند؛ حداقل 11 USDT اسپات اعمال نمی‌شود.
- \`final_risk_checked=true\` و \`ready_for_manual_review=true\` فقط بعد از عبور از چک‌های حساب، زیان روزانه، عمق ورود/خروج، دقت مقدار/قیمت، حداقل سفارش، سقف وجه تضمین و استفاده حداکثر 20٪ از عمق ثبت می‌شوند. هزینه تمدید/فاندینگ در این برآورد نیست و جداگانه اعلام می‌شود.
- \`POST /trading-bot/main/orders/prepare\` اکنون توکن تصادفی یک‌بارمصرف با مهلت سه دقیقه ایجاد می‌کند؛ فقط hash توکن ذخیره می‌شود. \`POST /trading-bot/main/orders/{id}/confirm\` snapshot ریسک را دوباره می‌سنجد و فقط تأیید کاربر را ثبت می‌کند؛ این endpoint سفارش نمی‌فرستد و \`execution_authorized=false\` می‌ماند.
- Ledger تابع جداگانه برای claim سفارش تأییدشده دارد که به هر سه شرط manual approval، live orders و execution authorization نیاز دارد؛ مسیر API ارسال سفارش و حفاظت خودکار OCO هنوز متصل نشده‌اند.
- CI روی SHA کد \`99526df393e5350c661aa1f86b1f55d84025fdd4\` سبز است: 6/6 Job؛ Backend Ubuntu و Windows هر دو 1444 passed، 2 skipped و 11 warnings؛ Frontend، Signal Analytics، PostgreSQL Integration، Deployment Audit و Graphify موفق.
- وضعیت نهایی: مرحله precision/final-risk/manual-confirm در کد و تست تکمیل؛ ارسال سفارش، نصب خودکار OCO، supervisor/worker حساب اصلی و اثبات Runtime واقعی باز هستند. هیچ سفارش واقعی، merge یا deploy انجام نشده است.

## آخرین تغییرات شاخه کاری — 2026-12-27
- انتخاب حالت ورود دمو در رابط به‌صورت idempotent و با قفل درخواست پیاده‌سازی شد؛ API نیز وضعیت تکراری را بدون تغییر timestamp و audit event تازه می‌پذیرد.
- سطح و هندسه کارت‌های تنظیمات دمو و اصلی با توکن‌های مشترک هماهنگ شد؛ محدودیت حساب اصلی و تفاوت فیلدهای ریسک/سرمایه حفظ شد.
- Scheduler آخرین تکمیل و نتیجه چرخه‌های Paper را در status file مشترک ثبت می‌کند؛ گزارش مدیر از روی heartbeat و completion timestamp، سلامت چرخه را محاسبه می‌کند.
- تست‌های API idempotency، نوشتن heartbeat و محاسبه وضعیت Worker در CI اضافه/گسترش یافتند. هیچ Worker محلی یا Production اجرا نشده است.
- تست CI فقط رفتار کد را اثبات می‌کند؛ Stop Loss زنده و بازیابی WebSocket در Runtime همچنان در Issue #17 باز می‌ماند.


## 2026-12-27 — تکمیل telemetry چرخه Quote Exit
- `api/scheduler_worker.py`: چرخه Quote Exit شمارنده‌های غیرحساس را با `write_worker_cycle_stats` در status file مشترک ثبت می‌کند؛ در خطای پیش از تولید آمار نیز وضعیت خطا ثبت می‌شود.
- `api/routers/admin.py`: فهرست مجاز شمارنده‌های Quote Exit به گزارش مدیر اضافه شد و مقادیر به بازه ۰ تا ۱٬۰۰۰٬۰۰۰ محدود می‌شوند.
- `frontend/src/components/admin/TradingBotDiagnosticsPanel.tsx`: کارت مستقل Quote Exit نتایج پایش لحظه‌ای و وضعیت پوشش نمادها را نمایش می‌دهد.
- تست‌های `tests/test_scheduler_worker_logging.py` و `tests/test_admin_trading_bot_diagnostics.py` برای ذخیره امن و ارائه آمار افزوده شدند.
- این تغییر مشاهده‌پذیری را کامل می‌کند، نه اثبات عملکرد Runtime. چک‌لیست‌های subscription/reconnect، fairness بیش از ۲۰۰ نماد، race و Stop Loss زنده همچنان باز هستند.
