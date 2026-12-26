# تحویل جاری پروژه Trademun

> برای تحویل کامل، تاریخچه تصمیم‌ها، نقشه فایل‌ها و چک‌لیست‌ها ابتدا `docs/AI_HANDOFF_MASTER_FA.md` را بخوانید. این سند فقط snapshot جاری است و باید از GitHub به‌روز شود.

## وضعیت ثبت‌شده در 2026-12-26
- مخزن: https://github.com/a3mun/Trademun
- شاخه کاری مجاز: `fix/paper-quote-exit-local-worker`
- آخرین SHA کد دارای CI کامل سبز: `0262dba`
- آخرین کامیت شناخته‌شده کد سرور برای مقایسه: `d6dec8f2e849dd35810f039cff6a2db5fd2de208`. نام شاخه سرور را حدس نزنید.
- PR #18 باز (OPEN) و پیش‌نویس (DRAFT) با base فعلی `feature/trading-bot-nobitex-v1`؛ بدون مجوز مستقل تغییر نکند.
- Issue #17 پیگیری Stop Loss؛ باز و ناتمام.
- نتایج دقیق GitHub Actions روی `0262dba`:
  - `Trading bot foundation validation #5905` (Run ID `51983552661`): **Success**
    - `signal-analytics-tests`: 683 passed + 8 paper cost ledger passed
    - `full-backend-tests (ubuntu-latest)`: 1308 passed, 2 skipped
    - `full-backend-tests (windows-latest)`: 1308 passed, 2 skipped
    - `shared-cache-postgres-integration`: Success
    - `frontend-build`: Success
    - `deployment-audit-script`: Success
  - `Graphify project knowledge map #2228` (Run ID `51983552514`): **Success**
  - وضعیت چک‌های PR #18: `7/7` passed
- CI سبز، Runtime سرور یا رفع قطعی Stop Loss را اثبات نمی‌کند.

## محدودیت‌های مالک
- فقط GitHub و GitHub Actions؛ لوکال صرفاً مشاهده.
- ممنوعیت ساخت/اجرای ابزار محلی، پروژه دوم، DB دوم/QA، فایل/پوشه موقت یا تستی.
- هیچ Worker/API/Scheduler یا سرویس محلی/سرور اجرا، متوقف یا restart نشود.
- هیچ تغییر در main، Production، سرور، دیتابیس واقعی، env یا سرویس‌ها.
- هیچ merge/deploy، تغییر base/وضعیت PR، reset/rebase/force-push یا branch create/delete بدون مجوز جداگانه.
- هیچ سفارش واقعی، برداشت یا انتقال Nobitex؛ `execution_authorized=false`.
- شماره کارت `api/config.py` بنا بر تأیید مالک عمدی است؛ دست نزنید.

## چک‌لیست نهایی کامیت‌های اصلاحی پس از `c6f04db` (19 کامیت)
- [x] `87d72e9` — `fix(ws): lock quote cache, guard stale invalid books, isolate dynamic subscribes`
- [x] `98ef73d` — `test(ws): cover stale invalid book guard, clock-skew domain separation, and atomic snapshots`
- [x] `924219b` — `fix(paper-persistence): guard monotonic watermarks and finite restored decimals`
- [x] `c032a4b` — `fix(paper-worker): lock round-robin cursor, align quote boundary, audit latched blocks`
- [x] `b6a0932` — `fix(paper-orderbook): handle single unexecutable TP leg and residual TP min notional`
- [x] `2ce3ec7` — `fix(auto-worker): rollback on session error, lock config_json update, handle IntegrityError`
- [x] `7d3d5aa` — `fix(scheduler): lock atomic status file, supervise WS thread, guard payment cleanup concurrency`
- [x] `b972cfc` — `fix(paper-worker): supervise and recover WS background thread in standalone worker`
- [x] `bba6bbd` — `fix(shared-cache): bound advisory lock wait timeout and shorten transient error TTL to 5s`
- [x] `403086c` — `fix(database): log postgres migration errors and bound migration lock timeout`
- [x] `a726e47` — `fix(store): accept explicitKey in setTfData to prevent cross-symbol cache poisoning`
- [x] `202a13e` — `fix(useDataLoop): pass explicit request cache key and guard fetchingRef on abort`
- [x] `a017f82` — `fix(paper-engine): validate half-step leverage in _validate_position`
- [x] `ed3dcbc` — `fix(paper-costs): raise NobitexRenewalEvidenceError on invalid renewal rate/fee`
- [x] `cb1dbd9` — `docs(spec): align auto-entry env default (false) and clarify notional display rule`
- [x] `99ef010` — `fix(paper-worker): indent cursor access inside _quote_worker_session_cursor_lock`
- [x] `94a2141` — `fix(paper-worker): ensure cursor is initialized under lock before use`
- [x] `39c41c4` — `fix(paper-orderbook): restore _can_final_tp_settle_remaining contract for pending TP test`
- [x] `98a58bd` — `test(paper-worker): expect quote exit manager scheduled for WS supervision retry`

## کامیت‌های جدید این دور (`5d99928` تا `0262dba` — 6 کامیت)
- [x] `5d99928` — `fix(paper-analytics): stop falling back to unrealized_pnl and expose breakeven_trades`
- [x] `ce36dd3` — `test(paper-analytics): verify no silent fallback for open_equity_contribution`
- [x] `1efc416` — `fix(paper-costs): export shared MAX_PAPER_FEE_RATE and MAX_PAPER_SLIPPAGE_RATE constants`
- [x] `fc9b9e0` — `fix(paper-engine): enforce shared fee and slippage rate caps`
- [x] `e1acf6c` — `fix(paper-risk): align fee/slippage caps and expose slippage breakdown`
- [x] `0262dba` — `test(paper-risk): verify shared fee and slippage cap rejections`

## مرور چهارگانه تخصصی
- **مهندسی و امنیت:** قفل‌های همزمانی، بازیابی WS، تایم‌اوت advisory lock و مهاجرت Postgres، نبود `dangerouslySetInnerHTML`/`innerHTML`/`eval` در `TradingBotPanel.tsx`. پیشنهاد بعدی: بررسی هشدار Node.js 20 در workflow Graphify و تست بار واقعی 504 روی سرور ضعیف.
- **اقتصاد کریپتو و ریسک کمی:** حذف fallback خاموش `open_equity_contribution` به `unrealized_pnl`، نمایش `breakeven_trades`، یکپارچه‌سازی سقف `fee_rate` (`0.1`) و `slippage_rate` (`0.05`) بین `costs`/`engine`/`risk` و افزودن تفکیک `estimated_entry_slippage_usdt`/`estimated_exit_slippage_usdt`. نکته باقی‌مانده: `quantity`/`min_notional` هنوز بر پایه `entry` سیگنال (پیش از slippage) محاسبه می‌شود و روی اهرم هر معامله `min_lev` اجباری نشده تا کاربر نتواند اهرم محافظه‌کارانه‌تر از کف پروفایل انتخاب کند.
- **روان‌شناسی معامله‌گری:** جداسازی شفاف kill-switch و auto-entry با مودال تأیید و مسدود کردن ورود دستی حین فعال بودن auto-entry (در حالی که مدیریت خروج باز فعال می‌ماند). پیشنهاد بعدی: افزودن شمارش معکوس دقیق زمان باقی‌مانده cooldown (`وقفه روزانه`) در UI.
- **UI/UX:** تفکیک Demo/Live، نبود UI انتقال داخلی (ارجاع به پنل نوبیتکس)، نمایش واضح مارجین/قیمت خروج/تایم‌فریم/TP خالص، نبود کلیشه‌های بصری بنفش/نئون/درخشش و استفاده از `fa-IR-u-nu-latn` برای اعداد انگلیسی در تاریخ‌ها. پیشنهاد بعدی: یکدست‌سازی چند برچسب ثابت تایم‌فریم (`۵ دقیقه`...) با ارقام انگلیسی در صورت نیاز و تأیید صریح `dir="rtl"` روی کانتینر اصلی.

## کارهای باز و راستی‌آزمایی‌های باقی‌مانده سرور/Runtime
1. Issue #17: اثبات زنده end-to-end مسیر Stop Loss در Runtime از feed و freshness تا trigger/latch، close، partial fill، retry و persistence؛ Runtime هنوز اثبات نشده.
2. مشاهده زنده بازیابی ترد WS در Runtime (supervision و recovery).
3. بررسی scoping در AutoEntry و Worker مستقل: AutoEntry فقط با فلگ صریح و scope نشست مجاز؛ خروج موقعیت باز مستقل از AutoEntry/Kill Switch ادامه یابد.
4. بررسی رفتار timeout مایگریشن Postgres و خطای 504 در سرور ضعیف در محیط Production.
5. حل تعارض‌های ادغام (merge conflicts) PR #18 با شاخه `feature/trading-bot-nobitex-v1` فقط در صورت دریافت مجوز جداگانه.
6. Branch protection خاموش است و از اتصال فعلی قابل تغییر نیست؛ انتخاب LICENSE و اسکن جامع Secret در تاریخچه Git نیز باز هستند. سناریوهای Browser/E2E رابط باید در GitHub Actions پوشش داده شوند.

## مسیر خواندن
- `AGENTS.md`
- `docs/AI_HANDOFF_MASTER_FA.md`
- `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`
- `docs/TRADING_BOT_ROADMAP_FA.md`
- `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md` و `docs/TRADING_BOT_ACCOUNTING_FA.md`
- `docs/trading-bot/ENGINEERING_LOG.md`
- برای انتشار فقط مطالعه: `docs/PRODUCTION_DEPLOYMENT_FA.md` و `docs/DEPLOYMENT_OPERATIONS_FA.md`
