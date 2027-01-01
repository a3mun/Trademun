> **وضعیت معتبر انتشار — 2027-01-02:** نسخه Production روی شاخه `fix/paper-quote-exit-local-worker` و SHA `c64e0f6e49aab0ad656e1ea80648a407298738e3` منتشر شده است. API و سایت HTTP 200، API و PostgreSQL Healthy و Scheduler/Frontend/Caddy در حال اجرا هستند. چهار فلگ Paper Position، Paper Auto Entry، Opportunity Scan و Live Semi-Auto در Production فعال‌اند. حساب اصلی فقط به‌صورت نیمه‌خودکار و با تأیید جداگانه هر سفارش مجاز است؛ برداشت و انتقال وجه غیرفعال‌اند. اجرای واقعی سفارش یا صحت کامل runtime صرفاً با این Deploy اثبات نشده است. جزئیات و مرزهای دقیق در [گزارش انتشار 2027-01-02](RELEASE_STATUS_2027-01-02_FA.md) است. وضعیت‌های قدیمی‌تر پایین این سند، snapshot تاریخی‌اند و نباید بر این وضعیت مقدم شوند.

# وضعیت معتبر جاری — 2027-01-02

> این بخش بر یادداشت‌های تاریخی پایین فایل اولویت دارد. HEAD زنده GitHub و CI همان SHA معیار وضعیت کد هستند.

- شاخه مجاز: `fix/paper-quote-exit-local-worker`
- HEAD کد/تست تأییدشده: `698124ea35f55c19776da67f1ff78f99a2e4e975`؛ پس از آن فقط مستندات تغییر کرده‌اند. HEAD زنده را پیش از هر اقدام مستقیماً از GitHub بخوانید.
- CI run `53051308512` روی SHA کد `698124ea`: هر ۷ Job موفق؛ Backend در Ubuntu، Windows و Python 3.14، تست‌های اختصاصی Signal Analytics، PostgreSQL integration، Deployment Audit و Frontend Build/Lint/Lighthouse همگی موفق. پس از آن فقط دو commit مستنداتی ثبت شده و کد اجرایی تغییر نکرده است.
- Graphify run `53051308452`: موفق.
- Lighthouse: صفحه اصلی Performance 96، `/about` برابر 99، `/subscription` برابر 99، `/trading-bot` برابر 75 و `/extension/guide` برابر 99؛ Accessibility همه 89 تا 96. تنها نقطه قابل بررسی بعدی Performance صفحه ربات است؛ در این مرحله redesign انجام نشده.
- وضعیت زنده PR #18: Open و Draft با base برابر `main`؛ آخرین HEAD مستندات `11954a05582ae7becf500fdf9542275e8a9cbd40`؛ GitHub در آخرین بررسی `mergeable=true / clean` گزارش کرد. CIهای اصلی روی همین SHA سبز هستند. PR هنوز Draft است و Merge نیازمند بازبینی نهایی و تأیید مالک است. Production روی SHA کد `c64e0f6e49aab0ad656e1ea80648a407298738e3` اجرا می‌شود؛ commitهای بعدی فقط مستندات را تغییر داده‌اند.
- دسترسی نیمه‌خودکار در کد برای همه کاربران دارای افزونه فعال ربات (`bot add-on`) باز است؛ `allow_all_subscribers=true` و `allow_all_settings_symbols=true`. اشتراک پایه سایت به‌تنهایی جایگزین افزونه ربات نیست. تأیید دستی هر سفارش، کنترل موجودی، preflight، سقف‌های ریسک و ممنوعیت برداشت همچنان برقرارند.
- کاربر فعال بودن چهار متغیر `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED`، `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED`، `TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED` و `TRADEMUN_LIVE_SEMI_AUTO_ENABLED` را گزارش کرده است؛ مقدار Runtime سرور هنوز مستقلاً تأیید نشده. در این بررسی هیچ env، سرویس یا Production تغییر نکرده و هیچ سفارش واقعی ارسال نشده است.
- موتور تحلیل به `ANALYZER_VERSION=12.2.7` رسیده تا cache نسخه‌های قبلی استفاده نشود. امتیاز پایه در `trade_quality_score_base` نگهداری می‌شود و `confidence` و `trade_quality_score` پس از هم‌راستاسازی یک مقدار مشترک دارند.
- هم‌راستایی Swing پس از دریافت نتایج تایم‌فریم‌ها محاسبه می‌شود؛ فقط تایم‌فریم‌های واقعاً بالاتر وارد مقایسه می‌شوند، هر سیگنال بالاتر با تایم‌فریم خودش جفت می‌شود و snapshot سیگنال‌های پایه مانع وابستگی نتیجه به ترتیب نتایج می‌شود. چک‌لیست تایم‌فریم اصلی نیز پس از محاسبه دوباره ساخته می‌شود.
- `services/trading_bot_signal_provider.py` همان `trade_quality_score` را با آستانه `get_min_confidence` برای گیت ورود مصرف می‌کند؛ امتیاز جداگانه‌ای برای ربات ساخته نشده است. مقدار این امتیاز احتمال آماری کالیبره‌شده نیست.
- برای کاهش payload، `api/routers/analyze.py` پس از نتیجه کامل فقط patchهای کوچک MTF را می‌فرستد؛ `useDataLoop` آن‌ها را روی نتیجه کامل cacheشده merge می‌کند، نه اینکه payload کامل تحلیل دوباره ارسال شود.
- Timeout سیگنال Swing در ۳۰ دقیقه و ۱ ساعت حداکثر ۱۰ کندل است. در پایان Timeout اولیه، ساختار سالم همراه مومنتوم هم‌جهت فقط یک‌بار تا سقف ۱۰ کندل تمدید می‌شود؛ دو بسته‌شدن متوالی بیرون پیوت تأییدشده همراه مومنتوم مخالف، سیگنال را با `structure_invalidated` منقضی می‌کند. این منطق چرخه سیگنال/بک‌تست است، نه بستن پوزیشن باز ربات.
- `/backtest/history` مقدار `timeout_planned_min` را برمی‌گرداند و شمارش معکوس تاریخچه از همین مقدار ذخیره‌شده استفاده می‌کند. Scalp، ضرایب ATR/SL/TP، محدودیت‌های ریسک، قفل سفارش خودکار اصلی و مسیر برداشت تغییر نکرده‌اند.

- پس از مشاهده Position واقعی، برنامه سه جفت OCO با `liability` واقعی، `liabilityInOrder`، قیمت آخرین معامله نوبیتکس و Tick/amount step دوباره ساخته می‌شود. هر leg با Position ID معتبر ارسال می‌شود؛ پس از سه جفت، شش سفارش و Position دوباره از API خوانده می‌شوند. فقط پس از تطبیق کامل، state به `protection_active` می‌رسد.
- پاسخ ناقص/نامعتبر OCO در ledger ثبت می‌شود و شناسه‌های جفت‌های قبلی حفظ می‌شوند. چرخه نامشخص، ورود جدید همان کاربر را تا reconcile مسدود می‌کند؛ این گارد سقف تعداد نماد یا معامله نیست.
- API فقط‌خواندنی `GET /trading-bot/main/orders` برای فهرست صفحه‌بندی‌شده سفارش‌های ربات اضافه شده است. payload خام صرافی و داده حساس برگردانده نمی‌شود. UI عمداً تغییر نکرده است.
- مسیر TP1→Breakeven همچنان fail-closed است؛ تا زمانی که Fill واقعی، Position، لغو سفارش قبلی و جایگزینی امن OCOها سمت سرور کامل و قابل اثبات نشوند، اجرا مجاز نیست.
- موانع باقیمانده Main: reconciler/worker پایدار برای delayed/partial fill و وضعیت سفارش‌ها؛ سیاست امن لغو remainder؛ لغو OCOهای متعلق به ربات و بستن موقعیت حفاظت‌شده با idempotency؛ انتقال Stop پس از TP1؛ تطبیق کارمزد و Funding/renewal fee با گزارش مستقل صرافی.
- فایل‌های Forex/XAUS نسبت به baseline مورد تأیید `94a65eda` تطبیق داده شدند: `core/forex_fetcher.py`، `core/forex_symbols.py` و `core/forex_ws.py` به همان baseline برگشتند؛ تست performance اضافه‌شده پس از baseline حذف شد؛ اعتبارسنجی Forex در `services/data_service.py` نیز به مبنای قبلی بازگشت. هیچ فایل Forex/XAUS نسبت به `94a65eda` تغییر ندارد.
- Issue #17 برای اثبات Runtime دمو باز می‌ماند؛ CI اثبات اجرای واقعی Worker یا Stop Loss نیست.
- در آن مرحله تاریخی هیچ سفارش واقعی، لغو سفارش واقعی، برداشت/انتقال وجه، اجرای Worker روی سرور یا تغییر DB/env انجام نشده بود. وضعیت فعلی انتشار در ابتدای سند و گزارش انتشار 2027-01-02 ثبت شده است.

## مرحله 28 — آماده‌سازی Main بدون تغییر UI

- قرارداد callback ارسال OCO با Orchestrator یکسان شد: هر leg به‌صورت یک payload واحد و همراه Position ID اعتبارسنجی‌شده ارسال می‌شود؛ metadata داخلی به endpoint صرافی نشت نمی‌کند.
- مقدار OCO از Position تازه و قیمت `lastTradePrice` ساخته می‌شود، نه از مقدار تخمینی قبل از ورود یا midpoint دفتر سفارش.
- پس از نصب سه جفت، تطبیق read-back هر شش سفارش و Position الزامی است.
- ledger برای نتیجه نامشخص/شکست OCO و فهرست سفارش‌های کاربر API دارد؛ ورود جدید تا رفع وضعیت unresolved متوقف می‌شود.
- گارد live-write همچنان بسته است؛ این مرحله آماده‌سازی کد و CI است، نه مجوز فعال‌سازی حساب اصلی.
- موانع اجرایی باقیمانده در Issue #19 ثبت شده‌اند.

---

## مرحله 27 — اصلاح feed تکراری Scheduler با کمترین دامنه تغییر

- `core/nobitex_ws.py`: انتخاب کانال‌های ثابت از dynamic channels جدا شد و امکان اجرای Scheduler بدون 39 کانال عمومی اضافه شد.
- `api/scheduler_worker.py`: feed پویا فقط بعد از مشاهده موقعیت‌های باز شروع و بعد از بسته‌شدن همه آن‌ها متوقف می‌شود.
- تست‌های regression برای حذف کانال ثابت و چرخه start/stop اضافه شدند.
- `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`: رفتار جدید و محدودیت آن ثبت شد.
- CI روی HEAD بالا سبز است؛ تست Runtime Production هنوز لازم است.

---

# تحویل جاری پروژه Trademun
## Step 26

- Base commit: `7af3b1b` (`chore(frontend): run npm audit fix for js-yaml and minimatch` — `0 vulnerabilities`).
- Step 26 commits:
  - `f7bc473`: `tests/test_trading_bot_paper_api.py` — isolated `TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED=False` via `monkeypatch` in both tests so local `.env` cannot fail them.
  - `a4dea40`: `api/routers/trading_bot.py` — added `opened_at` to `_normalize_nobitex_past_position`.
  - `fdc0f1c`: `frontend/src/components/trading-bot/RiskProfileSlider.tsx` — exported `clampRiskPerTradePct(...)` and added `maxConcurrentPositions` prop to auto-clamp risk so `risk * concurrent <= max_daily_loss <= 10%` for every `step ∈ [1..10]` and `concurrent ∈ [1..8]`.
  - `584a5c4`: `frontend/src/components/trading-bot/TradingBotPanel.tsx` — Jalali (`fa-IR-u-ca-persian`, `Asia/Tehran`) `تاریخ بازشدن`, `مدت`, `تاریخ بسته‌شدن` columns; wired `clampRiskPerTradePct` in both Main & Demo sliders; upgraded `> 5x` high-leverage warning checkbox to rose dark card (`border-rose-500/40 bg-rose-500/10`); added compact Top Save Bar (`main-settings-top-save`) in Main Settings header.
  - `7409c5b`: `tests/test_main_step26_leverage_shamsi_ux.py` — Step 26 regression tests.

## Step 25

- Step 25 (Category 2 bandwidth optimizations — NO Redis, NO second DB, NO Forex edits, NO Rust):
  - `08eb6c4`: `services/data_service.py` — added `get_fresh_nobitex_ws_orderbook_quote(ticker, max_age_seconds=15.0)` returning explicit `orderbook_mid` (`best_bid`/`best_ask`/`mid`) for calm symbols while keeping `fetch_quote()`'s strict `last_trade` safety contract 100% untouched (preserving `test_fresh_orderbook_does_not_make_old_last_trade_look_fresh`).
  - `14083d6`: `core/nobitex_ws.py` — added atomic cross-process shared orderbook snapshot (`data/nobitex_orderbook_shared_snapshot.json`, `NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_MAX_AGE_SECONDS = 15.0`, atomic `.tmp` + `os.replace`) so `api/main.py` and `api/scheduler_worker.py` reuse fresh `/v3/orderbook/all` payloads without duplicate HTTP calls (immediate fail-safe fallback to live REST if missing/stale/corrupt).
  - `3a27086`: `tests/test_step25_bandwidth_cat2_shared_cache.py` — regression tests for calm-symbol WS orderbook helper, stale fallback, shared snapshot dedup, and stale/corrupt fallback.
- وضعیت تاریخی این مرحله: هشدارهای audit وابستگی‌های `js-yaml` و `minimatch` در مراحل بعدی با به‌روزرسانی lockfile برطرف شدند؛ برای وضعیت فعلی CI فقط اجرای ثبت‌شده روی HEAD جاری ملاک است.

## Step 24

- Step 24 (Category 1 low-risk bandwidth quick wins — no Redis, no second DB, no Forex/protected-path edits):
  - `dde852a`: `core/nobitex_ws.py` — added `NOBITEX_REST_ORDERBOOK_STALE_SECONDS = 15.0` for already-bootstrapped `exchange_last_update` books (keeps `5.0s` immediate bootstrap for missing books) and explicit `"Accept-Encoding": "gzip, deflate"` on bulk `/v3/orderbook/all` requests.
  - `57cd3ac`: `core/nobitex_fetcher.py` — added `"Accept-Encoding": "gzip, deflate"` to `HEADERS`.
  - `ff8339e`: `frontend/src/lib/hooks/useDataLoop.ts` — paused background `POST /analyze/multi-stream` interval polling while `document.visibilityState === "hidden"` (resumes immediately on `visibilitychange`).
  - `7657ef9`: `tests/test_step24_bandwidth_quick_wins.py` — regression tests for all 3 Category 1 optimizations.
- وضعیت تاریخی Category 2: بخشی از تکرار feed در 2026-12-31 اصلاح شد؛ Scheduler دیگر 39 کانال ثابت را تکرار نمی‌کند و فقط هنگام وجود موقعیت Paper باز کانال‌های OrderBook/Trades نمادهای فعال را می‌گیرد. feed عمومی API همچنان مستقل و فعال است؛ حذف کامل همه اتصال‌های تکراری/اندازه‌گیری صرفه‌جویی واقعی پهنای باند هنوز انجام نشده است.

##  مرحله 23

- `b751d25`: `frontend/src/app/globals.css` — added explicit CSS Grid rules for `[data-trading-bot="true"] [data-bot-section="dashboard-svg-strip"]` (2x2 mobile, 4 equal columns side-by-side at `min-width: 1024px`) so the 4 Status tab inline SVG cards render horizontally instead of stacking vertically.
- `129c11c`: `tests/test_main_step23_svg_grid_css.py` — regression test asserting the explicit CSS grid rule and `dashboard-svg-strip` section marker.
- Verified Main-vs-Demo isolation in `TradingBotPanel.tsx` (line 3261): on Main, `-2.44` / `10.0%` / `0 / 5` come from Main's own `mainTradeHistory` and `mainSettings`, not Demo state.
- 
## مرحله 16: قالب‌بندی فارسی سفارشات باز و نشانگر منبع (ربات · OCO / دستی)

- `7c78f1e` (`frontend/src/components/trading-bot/TradingBotPanel.tsx`): قالب‌بندی فارسی گام 16 (`BTC/USDT`، `خرید`/`فروش`، `محدود`/`بازار`، `فعال`/`انجام‌شده`/`لغوشده`، قیمت با جداکننده هزارگان) و نشانگر منبع `ربات · OCO` / `دستی` در «سفارشات باز نوبیتکس».
 ## مرحله 22

- `9f21a7c`: `api/routers/trading_bot.py` — relaxed read-only GET rate limits (`wallets`: `30/120s`, `positions`: `30/120s`, `main/opportunities`: `12/60s` user / `60/3600s` IP, `margin-markets`: `12/60s` user / `60/3600s` IP) to eliminate 429 on normal tab switching; write/order/mutation limits untouched.
- `86f15b9`: `frontend/src/components/trading-bot/TradingBotOverview.tsx` — switched from non-existent `/account/balances` to real **`/trading-bot/account/wallets`** reading `wallet_totals_usdt`, and filtered open positions strictly to bot-managed positions (`is_bot` / `bot_managed` / `source` / `trademun`).
- `d446f3a`: `frontend/src/components/trading-bot/TradingBotDashboardCard.tsx` — simplified to ultra-minimal height-matched card matching sibling cards (`ربات معامله‌گر`, `فعال`/`غیرفعال`, remaining days / `نامحدود`), removing extra rows & wasted dashboard fetches.
- `6c01ea4`, `8dc78c7`, `bfef8f2`, `feca068`, `2e76d3a`: added `tests/test_main_step22_minimal_card_wallets_ratelimit.py` and aligned Steps 17–20 assertions.

 ## مرحله 21
- `22f4c4b`: `frontend/src/components/trading-bot/TradingBotOverview.tsx` — wired live `/trading-bot/main/gate-status`, `/trading-bot/account/balances`, and `/trading-bot/account/positions` fallbacks so `ارزش کل دارایی` and `موقعیت تعهدی باز` show real numbers when connected, and `وضعیت اجرا` dynamically switches between **نیمه‌خودکار · تأیید دستی** and **فقط‌خواندنی**.
- `0c5f54f`: `frontend/src/components/trading-bot/TradingBotPanel.tsx` — aligned `dashboard-svg-strip` to `mt-1 grid w-full min-w-0 grid-cols-2 gap-3 lg:grid-cols-4` matching `TradingBotOverview.tsx`, and localized visible `allowlist:` to `لیست مجاز:`.
- `006e8c1`, `778fa34`, `93ee7e8`: `tests/test_main_step21_overview_sync.py` and updated `lg:grid-cols-4` assertions in Steps 19/20.
- 
## مرحله 20

- `86e8169`: `services/trading_bot_main_settings.py` — optional `auto_leverage: bool` (default `False`) persisted in `normalize_main_trading_settings`.
- `ae04425`: `api/routers/trading_bot.py` — added `totalGain`/`volume`/`orderAmount` keys and `collateral * leverage / entry_price` estimated PnL fallback when Nobitex omits `amount` and `pnl`.
- `4825fdc`: `frontend/src/components/trading-bot/TradingBotDashboardCard.tsx` — compact read-only real Nobitex free wallet balance line (`موجودی نوبیتکس:` from `/trading-bot/account/balances`).
- `ef3d93c`: `frontend/src/components/trading-bot/TradingBotPanel.tsx` — removed duplicate wallet strip from Bot Status, fixed Demo-data leak on Main SVG cards (`روند سرمایه`، `مصرف حد زیان روزانه`، `اسلات‌های فعال`), switched to `md:grid-cols-4` (4-col desktop / 2×2 mobile), added `تاریخ بسته‌شدن` column + subtle zebra row contrast (`odd:bg-white/[0.015]`).
- `d592978`, `2516e63`: `tests/test_main_step20_polish_data_integrity.py` and aligned Step 19 assertions.

## مرحله19  

- `32e77af`: `api/routers/trading_bot.py` — Admin Emergency Global Pause kill switch (`GET/POST /admin/emergency-pause` with `require_admin`, `status_code=423` fail-closed on `main_manual_entry`, open positions untouched) + extended Nobitex margin keys (`averagePrice`, `settlementPrice`, `markPrice`, `totalVolume`, `gain`).
- `694491b`: `frontend/src/components/admin/TradingBotDiagnosticsPanel.tsx` — sleek high-level kill switch button (**توقف اضطراری ورودی‌های جدید** / **از سرگیری ورودی‌های جدید**).
- `4bb5ab2`: `frontend/src/components/trading-bot/TradingBotDashboardCard.tsx` — compacted height to match sibling dashboard cards (brief Demo & Main status row only).
- `27233c7`: `frontend/src/components/trading-bot/TradingBotPanel.tsx` — fixed false-positive Demo dirty alert (`demoDirty` / `mainDirty`), hid Save Settings bars inside Demo Reports (`activeBotView === "settings"`), 4-col/2×2 inline SVG grid (`grid-cols-2 lg:grid-cols-4`), added `30 روز اخیر` filter, and added prominent real Nobitex wallet balance bar (`موجودی واقعی کیف پول نوبیتکس`, `جدا از موجودی دمو`).
- `92d6883`, `7dccdd5`, `3274804`: `tests/test_main_step19_qa_killswitch_layout.py` and aligned compact dashboard card assertions in Steps 17 & 18.
- Deferred optional items: physical Settings JSX card reordering and migrating `auto_leverage` from `localStorage` to a backend DB column.
## مرحله 18

- `931c592`: `api/routers/trading_bot.py` — `_normalize_nobitex_past_position` computes `is_estimated_pnl` only when `entry_price`, `exit_price`, and `amount` are all present and positive (never guesses when `amount` is missing).
- `d4e2b3a`: `frontend/src/components/trading-bot/TradingBotDashboardCard.tsx` — shows both **دمو** and **اصلی (نوبیتکس)** compactly; plain spaces fixing exact `5× پیش‌فرض · سقف 10×` test assertion.
- `00fd924`: `frontend/src/components/trading-bot/TradingBotPanel.tsx` — unsaved-changes tab guard (`pendingTabSwitch`, `requestBotTabSwitch`, 3-button modal: **ذخیره و ادامه** / **نادیده گرفتن تغییرات** / **انصراف**), selectable trade history rows + Day/Week filter (**همه** / **امروز** / **7 روز اخیر**) + sum bar (**تعداد انتخاب‌شده** / **جمع سود/زیان انتخابی**), and 4-card inline SVG monitoring strip inside `وضعیت ربات` tab.
- `e5d6e55`: `tests/test_main_step18_polish_guards.py` — regression tests covering `is_estimated_pnl`, both-account dashboard card, tab guard, and trade history summary.
- Honest note: `TradingBotPanel.tsx` Main/Demo JSX physical card reordering and backend-persisted `auto_leverage` column (beyond `localStorage`) remain optional future enhancements if needed.
## مرحله 17

- `d3a76bc`: `api/routers/trading_bot.py` — expanded `_normalize_nobitex_past_position` with `_first_non_empty` to map volume (`filledAmount`, `matchedAmount`, `size`, `quantity`, `totalAmount`, `liability`, `amount`) and PnL (`realizedPnl`, `realized_pnl`, `netProfit`, `net_profit`, `profit`, `totalProfit`, `pnl`).
- `0010a19`: `frontend/src/components/trading-bot/RiskProfileSlider.tsx` — added explicit **«تأیید و ذخیره تنظیمات پیشرفته»** button (`onSaveAdvanced`) decoupled from the 10-step slider curve.
- `4c27d23`: `frontend/src/components/trading-bot/TradingBotPanel.tsx` — polished «همه معاملات نوبیتکس» table (`BTC/USDT`, `XAUT/USDT`, pill badges `خرید`/`فروش`, `بسته‌شده`/`لیکوییدشده`, comma-formatted prices, colored PnL), removed redundant `LockedFloatingLeverageOption` (kept single primary `اهرم خودکار`), and wired `onSaveAdvanced`.
- `311d017`: `frontend/src/components/trading-bot/TradingBotOverview.tsx` — added lightweight zero-dependency inline SVG monitoring strip (win-rate gauge, equity sparkline, `5.5%` daily loss bar, 4-slot indicator, `15m / 1h`).
- `6d7d207`: `frontend/src/components/trading-bot/TradingBotDashboardCard.tsx` — refreshed User Dashboard Bot tab with muted gold `#d6ad60` palette, updated label `نیمه‌خودکار با تأیید دستی`, and compact defaults strip (`5× پیش‌فرض · سقف 10×`, `4/8 هم‌زمان`, `8/15 روزانه`, `15m / 1h`).
- `2bfe717`: `frontend/src/components/admin/TradingBotDiagnosticsPanel.tsx` — added read-only safety invariants & current defaults summary card (`semi_auto`, `withdrawals_enabled=False`, `10×`, `TRADEMUN_LIVE_SEMI_AUTO_ENABLED`, `15m / 1h`).
- `b23410f`: `frontend/src/components/trading-bot/TradingBotPanel.tsx` — fixed «اهرم خودکار» dirty state (`mainAutoLeverageDirty`, `paperAutoLeverageDirty`) so toggling immediately enables Save and persists across reloads via `localStorage` (`trademun_main_auto_leverage`, `trademun_paper_auto_leverage`).
- `94df172`: `tests/test_main_step17_reports_svg_admin.py` — regression tests for trade-history mapping, deduped auto-leverage & dirty state, inline SVG overview, dashboard card, and admin refresh.


## مرحله 15 (نهایی‌شده): اسلایدر 10 پله‌ای (1x تا 10x، پیش‌فرض 5x)

- `fc12cb7` (`frontend/src/components/trading-bot/RiskProfileSlider.tsx`): نهایی‌سازی محور 10 پله‌ای (`1–3` محتاط، `4–5` متعادل [پیش‌فرض `5x`]، `6–10` جسور)، سقف اهرم ربات قفل‌شده روی `10x`، نشانگر `سقف این نماد X×`.
- `4de8495` (`services/trading_bot_main_settings.py`): هم‌راستاسازی پیش‌فرض‌ها با پله `5` (`max_leverage=5`، `risk_per_trade_pct="1.25"`، `max_daily_loss_pct="5.5"`، `max_concurrent_positions=4`/حداکثر `8`، `max_daily_trades=8`/حداکثر `15`).
- `2631620` (`tests/test_trading_bot_main_settings.py`): به‌روزرسانی `test_account_limits_are_uniform_for_all_roles` با مقادیر معتبر `risk_per_trade_pct="1.0"`، `max_daily_loss_pct="10"`.
- `c96e539` (`frontend/src/components/trading-bot/TradingBotPanel.tsx`): اتصال `leverageStep` روی هر دو نمونه `<RiskProfileSlider>` دمو و اصلی.
- `6e7d7d8` (`tests/test_main_step15_unified_risk_slider.py`): رفع `ImportError`، تست هر 10 پله اسلایدر (`1..10`)، سقف سخت `10x` (رد `20x`) و تست رگرسیون کمبود مارجین `2.8` در برابر `3.0` USDT.

 
## مرحله 15: اسلایدر یکپارچه پروفایل ریسک و رفع خطای کمبود مارجین

- `716950a` (`services/trading_bot_main_settings.py`): به‌روزرسانی مقادیر پیش‌فرض و سقف‌ها (`risk_per_trade_pct` پیش‌فرض `1.5%` / حداکثر `2.5%`، `max_daily_loss_pct` پیش‌فرض `6%`، `max_concurrent_positions` پیش‌فرض `4` / حداکثر `8`، `max_daily_trades` پیش‌فرض `8` / حداکثر `15`، `max_leverage` پیش‌فرض `4` / حداکثر `10`).
- `9b66933` (`frontend/src/components/trading-bot/RiskProfileSlider.tsx`): ایجاد اسلایدر سه‌پله‌ای تیره/طلایی (محتاط `3x` / متعادل `4x` / جسورتر `10x`) با بخش «تنظیمات پیشرفته» بسته به‌صورت پیش‌فرض.
- `5bf42f2` (`frontend/src/components/trading-bot/MainOrderDryRunModal.tsx`): نمایش مقادیر دقیق `availableMarginUsdt` / `minNotionalUsdt`، بنر هشدار کمبود مارجین و غیرفعال‌سازی دکمه ثبت هنگام کمبود مارجین.
- `a8df498` (`api/routers/trading_bot.py`): بازگرداندن مقادیر دقیق `available_margin_usdt`، `min_notional_usdt`، `insufficient_margin` و `margin_shortfall_usdt` در `main_dry_run_preview` بدون گرد کردن به بالا.
- `81db207` (`frontend/src/components/trading-bot/TradingBotPanel.tsx`): اتصال یکسان `RiskProfileSlider` به تنظیمات دمو و اصلی و ارسال پراپ‌های کمبود مارجین به `MainOrderDryRunModal`.
- `c2f1273` (`tests/test_trading_bot_main_settings.py`): به‌روزرسانی assertionهای قدیمی سقف‌ها (`8`/`15`/`2.5`).
- `f116251` (`tests/test_main_step15_unified_risk_slider.py`): افزودن تست‌های مربوطه شامل بررسی رگرسیون کمبود مارجین `2.8` در برابر `3.0` USDT.
- **قفل‌های امنیتی (Hard-locks):** تمام قفل‌های سخت بدون تغییر و فعال باقی مانده‌اند (`TRADEMUN_LIVE_SEMI_AUTO_ENABLED` پیش‌فرض `false`، `mode="semi_auto"`، `manual_approval_required=True`، `withdrawals_enabled=False`).

## مرحله 14: نمای جدولی پیش‌فرض، ثبت دستی از فرصت‌ها، سفارشات باز و تفکیک گزارش‌ها

- `ad8e48b`: افزودن اندپوینت‌های خواندنی `/trading-bot/main/open-orders` و `/trading-bot/main/trade-history` با خروجی ایمن و بدون دسترسی نوشتن روی نوبیتکس.
- `d6963ec`: نمای جدولی پیش‌فرض (`table`) برای معاملات اصلی و کاغذی، دکمه «بررسی و ثبت دستی»، بخش «سفارشات باز نوبیتکس» و تفکیک گزارش‌ها به «معاملات رباتی» و «همه معاملات نوبیتکس».
- `f546a12` (`tests/test_main_step14_table_orders_reports.py`): افزودن تست‌های zero-network برای نمای جدولی پیش‌فرض، احراز هویت، مدیریت خطای اتصال‌نداشتن و نگاشت فیلدهای ایمن بدون فراخوانی متدهای نوشتن.

## مرحله 13: صیقل بصری مودال Dry-Run و گارد دقت محاسبه سربه‌سر

- `332271b` (`frontend/src/components/trading-bot/MainOrderDryRunModal.tsx`): حذف برچسب خام `(Step 2 Preflight)` و انتقال کلیدهای snake_case به `data-preflight-key` و `data-guard="liabilityInOrder == 0"`؛ بهبود گریدهای واکنش‌گرا در موبایل (`grid-cols-1 sm:grid-cols-3` و `min-w-0`) همراه با حفظ کامل تمام رشته‌های قراردادی و اسکرول فلکس مرحله 10.
- `a5a3730` (`services/trading_bot_main_supervisor.py`): افزودن گارد fail-closed برای رد نرخ کارمزد شدید (`fee_rate >= Decimal("0.5")`) با `MainSupervisorError("invalid_fee_rate_per_side")` و جلوگیری از حد ضرر سربه‌سر غیرمثبت در جهت `short` با `MainSupervisorError("invalid_breakeven_stop")`.
- `fd23758` (`tests/test_main_step13_polish_regressions.py`): افزودن تست‌های رگرسیون zero-network برای گارد نرخ کارمزد، گارد گام قیمت صفر/منفی و حذف برچسب خام `(Step 2 Preflight)` از مودال.




## مرحله 12: اندپوینت `POST /main/supervise-breakeven` و آشتی کارمزد Funding/Rollover

- `93def0b` (`services/trading_bot_main_funding.py`): افزودن helper خالص و دقیق `Decimal` برای آشتی کارمزد funding/rollover (`reconcile_funding_rollover`) بدون تماس شبکه یا دیتابیس؛ ورودی‌های نامعتبر/غیرمتناهی با `funding_invalid_input` و `blocker="invalid_amount"` fail-closed می‌شوند.
- `a5d89a2` (`api/routers/trading_bot.py`): افزودن `POST /trading-bot/main/supervise-breakeven` با گاردهای fail-closed (`TRADEMUN_LIVE_SEMI_AUTO_ENABLED`، `manual_approval_confirmed`، کلید `TRADE`-only بدون `WITHDRAW`) و بدون تغییر در اندپوینت‌های قبلی.
- `5eee370` (`tests/test_main_step12_supervisor_endpoint_funding.py`): افزودن تست‌های zero-network برای تطبیق دقیق، تلرانس، عدم تطابق، ورودی نامعتبر، احراز هویت، حالت plan-only پیش‌فرض، رد اجرا بدون مجوز/تایید دستی، خطای ۴۰۹ کلید ناموجود و اجرای mocked با callback فقط-`TRADE`.
- تغییر‌ناپذیری‌ها (`mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`) حفظ شده‌اند.


## مرحله 11: سرپرست خالص پوزیشن اصلی و انتقال حد ضرر به سربه‌سر بعد از TP1 (`trading_bot_main_supervisor.py`)

- `481857b` (`services/trading_bot_main_supervisor.py`): افزودن ماژول خالص و تزریق‌پذیر برای محاسبه حد ضرر سربه‌سر با احتساب کارمزد رفت‌وبرگشت و انتقال محافظتی پس از TP1 بدون تماس شبکه و بدون retry خودکار در خطاهای مبهم.
- `45dc3cf` (`tests/test_main_step11_supervisor_breakeven.py`): افزودن تست‌های واحد بدون شبکه برای گرد کردن کارمزد، عدم شل‌کردن حد ضرر، idempotency، توقف روی snapshot نامعتبر/مفقود، توقف روی timeout مبهم و حالت plan-only.
- هر سه این‌ورینت ایمنی (`mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`) مستقیماً در کد پایتون روی `fa13554` بررسی و در خروجی ماژول حفظ شده‌اند.


آخرین همگام‌سازی: 2026-12-30

## وضعیت زنده شاخه — 2026-12-30

- مخزن: `a3mun/Trademun`؛ شاخه کاری مجاز: `fix/paper-quote-exit-local-worker`.
- آخرین SHA کد/تست دارای CI سبز در این بازبینی: `459ed5ea204bec70fa0f7e0cfb501844a41e2411`. پس از این SHA، فقط همگام‌سازی مستندات روی همین شاخه انجام شده است؛ HEAD زنده را پیش از هر اقدام مستقیماً از GitHub بخوانید.
- [Snapshot تاریخی 2026-12-30] PR #18 در آن زمان روی `feature/trading-bot-nobitex-v1` بود و GitHub تعارض گزارش می‌کرد. وضعیت فعلی PR را از ابتدای سند و GitHub بخوانید.
- اعتبارسنجی همین HEAD: [Trading bot foundation validation — Run 52734562734](https://github.com/a3mun/Trademun/actions/runs/52734562734)، هر ۷ Job موفق؛ [Graphify — Run 52734562712](https://github.com/a3mun/Trademun/actions/runs/52734562712)، موفق.
- آخرین تغییر کد در این HEAD: اصلاح پارامتر `Request` در ذخیره تنظیمات حساب اصلی و کم‌کردن لاگ روتین بک‌آپ؛ خطای بک‌آپ یک لاگ کوتاه بدون traceback می‌دهد و موفقیت عادی بک‌آپ لاگ پرتکرار ندارد.
- مسیر نیمه‌خودکار حساب اصلی در کد شامل `POST /main/manual-entry` و `POST /main/close-position` است؛ هر دو به فلگ `TRADEMUN_LIVE_SEMI_AUTO_ENABLED` و تأیید دستی وابسته‌اند. فلگ در نبود مقدار صریح فعال، پیش‌فرض خاموش است. این مستندات هیچ مجوزی برای فعال‌کردن آن یا ارسال سفارش واقعی ایجاد نمی‌کنند.
- قفل‌های پایه: `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`. برداشت و انتقال وجه ممنوع است. پیش از هر سفارش واقعی، مجوز صریح مالک و تأیید جداگانه کاربر لازم است؛ تست CI سفارش واقعی اجرا نمی‌کند.
- Issue #17 همچنان باز است. تست‌های کد و PostgreSQL در CI، اجرای Runtime واقعی Stop Loss، crash/restart ناگهانی و بازیابی واقعی Worker/WebSocket را اثبات نمی‌کنند.
- [Snapshot تاریخی] در آن مرحله هیچ تغییری در `main` یا Production انجام نشده بود. انتشار واقعی در 2027-01-02 بعداً انجام شد؛ جزئیات در گزارش انتشار است.
- اعداد تست، جزئیات jobها و هر وضعیت پویا را پیش از استفاده مجدد از GitHub همان SHA بخوانید؛ این snapshot با تغییر HEAD منقضی می‌شود.


## سابقه مراحل اجرایی

## مرحله 10: رفع بریدگی اسکرول مودال Dry-Run و پیام واضح وضعیت نیمه‌خودکار

- **کامیت‌ها:**
  - `a19e07a` (`frontend/src/components/trading-bot/MainOrderDryRunModal.tsx`): اصلاح چیدمان اسکرول/کلیپینگ مودال (`overflow-hidden` روی backdrop، افزودن `shrink-0` روی هدر و فوتر، و `min-h-0 flex-1 space-y-4 overflow-y-auto p-4 sm:p-5` روی بدنه) برای نمایش کامل ردیف اول و کارت `liabilityInOrder` بدون بریدگی، همراه با پیام واضح وضعیت نیمه‌خودکار در فوتر با حفظ کامل عبارت‌های الزامی تست‌های قراردادی (`disabled`، `aria-disabled="true"` و «اجرای واقعی قفل است تا تأیید نهایی مالک — فقط پیش‌نمایش») و بدون هیچ فراخوانی API.
- **Invariant‌های حفظ‌شده:** بدون تغییر در `main`، PR #18، فایل‌های Forex یا `.env`/سرور واقعی.

## مرحله 9: همگام‌سازی `GET /main/settings`، اندپوینت بستن دستی پوزیشن و toggle اسنپ‌شات زنده

- **کامیت‌ها:**
  - `af54e08` (`api/routers/trading_bot.py`): همگام‌سازی فلگ‌های `execution_authorized` و `live_orders_enabled` در `GET /trading-bot/main/settings` بر اساس `load_main_manual_gate_policy_from_env()` و افزودن اندپوینت `POST /trading-bot/main/close-position` با کنترل fail-closed مجوزها (`WITHDRAW` -> `403`, بدون `TRADE` -> `403`, بدون کلید -> `409`)، الزام `manual_approval_confirmed=true`، بدون auto-retry و همراه با `audit_events`.
  - `33855fc`: افزودن toggle اسنپ‌شات زنده برای جریان عملیاتی.
  - `b395e43` (`tests/test_main_step9_operational_unlock.py`): افزودن 8 تست واحد pytest بدون شبکه برای پوشش همگام‌سازی `GET /main/settings` و تمام مسیرهای امنیتی و اجرای تک‌مرحله‌ای `POST /trading-bot/main/close-position`.
- **Invariantهای حفظ‌شده:** حالت پیش‌فرض `TRADEMUN_LIVE_SEMI_AUTO_ENABLED` خاموش، `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false` و بدون auto-retry.

## مرحله 8: اتصال کلید رمزنگاری‌شده نوبیتکس کاربر و پیش‌بارگذاری اسنپ‌شات فقط‌خواندنی

- **کامیت‌ها:**
  - `91df922` (`services/trading_bot_main_snapshot_adapter.py`): افزودن آداپتر `fetch_live_read_only_dry_run_snapshots` برای فراخوانی صرفاً متدهای فقط‌خواندنی نوبیتکس (`list_wallets`، `list_positions`، `get_delegation_limit`، `get_open_order_count`) بدون هیچ‌گونه متد نوشتنی.
  - `0cf52af` (`api/routers/trading_bot.py`): اتصال کلاینت ذخیره‌شده و رمزنگاری‌شده کاربر از طریق helperهای موجود مخزن (`get_nobitex_credential` و `build_exchange_client_for_user`) بدون ایجاد هیچ ذخیره‌سازی موازی برای کلیدها؛ اعمال بررسی fail-closed مجوزها (`WITHDRAW` -> `403 nobitex_api_key_withdraw_permission_forbidden`، نبود `TRADE` -> `403 nobitex_api_key_trade_permission_required`، نبود یا غیرفعال بودن کلید -> `409 nobitex_api_key_not_configured`). پارامتر `use_live_read_only_snapshot=False` به صورت پیش‌فرض سازگاری کامل با گذشته را حفظ می‌کند و در حالت `True` صرفاً پیش‌بارگذاری فقط‌خواندنی از طریق `fetch_live_read_only_dry_run_snapshots` انجام می‌شود.
  - `623604d` (`tests/test_main_step8_real_key_wiring.py`): افزودن ۶ تست pytest بدون شبکه برای پوشش نبود کلید (`409`)، رد مجوز `WITHDRAW` (`403`)، رد نبود مجوز `TRADE` (`403`)، اجرای موفق با کلید صرفاً `TRADE` و حذف اسرار از `audit_events`، و مسیر پیش‌نمایش dry-run با `use_live_read_only_snapshot=True` (موفق `dry_run_ready` و `409` در نبود کلید).
- **Invariantهای دائمی:** همه قفل‌های دائمی بدون تغییر باقی مانده‌اند (`TRADEMUN_LIVE_SEMI_AUTO_ENABLED` به صورت پیش‌فرض `false`، `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`، بدون auto-retry، و `audit_events` بدون نشت اطلاعات حساس).


## مرحله 7: اندپوینت `POST /trading-bot/main/manual-entry` و بازگشایی مشروط مودال تأیید دستی

- **کامیت‌ها:**
  - `4571df8` (`api/routers/trading_bot.py`): افزودن اندپوینت `POST /trading-bot/main/manual-entry` (گیت‌شده با `TRADEMUN_LIVE_SEMI_AUTO_ENABLED`، تأیید دستی `manual_approval_confirmed=true` و بازگشت `409 nobitex_api_key_not_configured` تا زمان تنظیم کلید واقعی).
  - `41ff4e3` (`frontend/src/components/trading-bot/MainOrderDryRunModal.tsx`): بازگشایی مشروط دکمه تأیید در مودال با چک‌باکس اجباری تأیید دستی هر سفارش (`manualConfirmed`, `canSubmitLive`, `submitEnabled`) و حفظ قفل پیش‌فرض بدون هیچ فراخوانی مستقیم API.
  - `386b576` (`frontend/src/components/trading-bot/TradingBotPanel.tsx`): اتصال هندلر تأیید دستی `manual-entry` در پنل ربات.
  - `b1e1eb9` (`tests/test_main_step7_manual_entry_wiring.py`): افزودن 6 تست بدون شبکه برای احراز هویت، قفل پیش‌فرض محیطی، اجباری بودن `manual_approval_confirmed`، پاسخ `409` در نبود کلید API، موفقیت با callbackهای mock و قرارداد قفل/بازگشایی مشروط مودال.
- **پیش‌فرض قفل‌شده در کد و CI:** متغیر محیطی `TRADEMUN_LIVE_SEMI_AUTO_ENABLED` به‌صورت پیش‌فرض در کد و CI روی `false` باقی می‌ماند.
- **نحوه تست انتها-به-انتها توسط مالک:** در محیط محلی/ایزوله با تنظیم `$env:TRADEMUN_LIVE_SEMI_AUTO_ENABLED = "true"` و استفاده از کلید API نوبیتکس فقط با دسترسی `TRADE` (خاموش بودن `WITHDRAW` و روشن بودن `IP whitelist`).
- **3 invariant دائمی:** `mode="semi_auto"`، `manual_approval_required=true` و `withdrawals_enabled=false` به‌علاوه چک‌باکس اجباری `manual_approval_confirmed=true` برای هر سفارش.

## مرحله 6: بازگشایی کنترل‌شده حالت نیمه‌خودکار با فلگ محیطی `TRADEMUN_LIVE_SEMI_AUTO_ENABLED`

- **کامیت‌ها:**
  - `d63972d` (`services/trading_bot_main_orchestrator.py`): افزودن `LIVE_SEMI_AUTO_ENV_VAR = "TRADEMUN_LIVE_SEMI_AUTO_ENABLED"`، `is_live_semi_auto_env_enabled()`، `load_main_manual_gate_policy_from_env()` و فیلدهای پیش‌فرض قفل‌شده `allow_all_subscribers` / `allow_all_settings_symbols` (بدون تغییر در پیش‌فرض fail-closed سازنده `MainManualGatePolicy()`).
  - `270a965` (`services/nobitex_api_key_client.py`): گیت کردن `_TRADE_ALLOWLIST` و `/positions/<id>/close` پشت `self._allow_live_trade()` (فقط وقتی `TRADEMUN_LIVE_SEMI_AUTO_ENABLED=true`، مجوز `TRADE` حاضر و `WITHDRAW` غایب باشد) با حفظ کامل host lock، `allow_redirects=False`، تایم‌اوت، صفر auto-retry و خطای `nobitex_ambiguous_http_response`.
  - `e9ccbe4` (`api/routers/trading_bot.py`): به‌روزرسانی `GET /trading-bot/main/gate-status` با `load_main_manual_gate_policy_from_env()` و افزودن `allow_all_subscribers`، `allow_all_settings_symbols`، `trade_allowlist_locked` و `owner_activation_required`؛ اندپوینت `POST /trading-bot/main/dry-run-preview` همچنان کاملاً `dry_run=True` باقی ماند.
  - `dd20e4d` (`tests/test_main_step6_semi_auto_unlock.py`): افزودن 5 تست واحد برای حالت پیش‌فرض قفل‌شده، بازگشایی نیمه‌خودکار با فلگ محیطی، الزام `manual_approval_confirmed=True`، عدم retry روی `408`/`429`/`302` و انعکاس واقعی در `gate-status`.
- **حالت پیش‌فرض در کد و CI:** `TRADEMUN_LIVE_SEMI_AUTO_ENABLED` به‌صورت پیش‌فرض `false` است و هیچ سفارش واقعی در تست/CI فعال نمی‌شود.
- **نحوه فعال‌سازی محلی/سرور توسط مالک:** فقط با کلید API نوبیتکس دارای دسترسی `TRADE` (بدون `WITHDRAW` و با `IP whitelist` فعال) مقدار `TRADEMUN_LIVE_SEMI_AUTO_ENABLED=true` را در محیط اجرا تنظیم کنید.
- **3 اصل ایمنی دائماً قفل‌شده:** `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`.
- **محدوده:** PR #18 همچنان **Open & Draft** است و هیچ تغییری در `main`، Production، `.env` واقعی، دیتابیس واقعی، سرور یا فایل‌های فارکس داده نشده است.
## خلاصه وضعیت فعلی (مراحل 2 تا 5F)

- **کامیت‌های مرحله 5F (روی `fix/paper-quote-exit-local-worker`):**
  - ارکستراتور: `0b6ee7b` (`services/trading_bot_main_orchestrator.py`) — اتصال `build_main_audit_event` و افزودن کلید افزایشی `audit_events` به تمام خروجی‌های `run_manual_entry_cycle` و `recover_position_after_restart` (بدون اثر جانبی DB/IO/logging و بدون افشای راز).
  - API: `cf562a7` (`api/routers/trading_bot.py`) — افزودن فیلد `audit_events` به پاسخ `POST /trading-bot/main/dry-run-preview` با حفظ کامل قفل‌های ایمنی.
  - تست‌ها: `82dfca6` (`tests/test_main_step5f_audit_wiring.py`) — تست‌های رگرسیون بدون شبکه/دیتابیس برای تمام مسیرهای `audit_events`، عدم نشت رازها و قرارداد endpoint.
- **ماژول‌های اضافه‌شده/به‌روزرسانی‌شده (مراحل 2 تا 5F):** `services/trading_bot_main_reconciliation.py`، `services/trading_bot_main_preflight.py`، `frontend/src/components/trading-bot/MainOrderDryRunModal.tsx`، `frontend/src/components/trading-bot/TradingBotPanel.tsx`، `services/trading_bot_main_orchestrator.py`، `services/trading_bot_main_snapshot_adapter.py`، `services/trading_bot_main_audit_log.py`.
- **اندپوینت‌های فقط‌خواندنی:** `POST /trading-bot/main/dry-run-preview` (فقط‌خواندنی + `audit_events`) و `GET /trading-bot/main/gate-status` (فقط‌خواندنی).
- **مجموعه تست‌ها (مراحل 2 تا 5F):** `test_main_step2_preflight_reconciliation.py`، `test_main_dry_run_modal_contract.py`، `test_main_step4_order_cycle_recovery.py`، `test_main_step5a_orchestrator.py`، `test_main_step5b_dry_run_endpoint.py`، `test_main_step5c_snapshot_adapter.py`، `test_main_step5d_audit_gate_status.py`، `test_main_step5e_gate_status_ui.py`، `test_main_step5f_audit_wiring.py`.
- **قفل‌های سخت ایمنی (بدون تغییر):** `execution_authorized=false`، `live_orders_enabled=false`، `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false` و `_TRADE_ALLOWLIST` دست‌نخورده.
- **وضعیت PR #18:** همچنان **Open & Draft** (هم‌پوشانی قبلی: 2 فایل ربات + 8 فایل غیرربات — بدون تغییر).
- **چک‌لیست فعال‌سازی تک‌نماد توسط مالک:** بررسی دستی نتیجه تست‌های مراحل 2–5F، تأیید کلیدهای ایمنی و سیاست تک‌کاربر/تک‌نماد با سقف مارجین، و تأیید صریح مالک پیش از هرگونه فعال‌سازی واقعی.

## مرحله 5E: نمایش زنده وضعیت فقط‌خواندنی Gate Status در UI حساب اصلی (2026-12-29)

- **کامیت UI:** `34b185b` (`frontend/src/components/trading-bot/TradingBotPanel.tsx`) — افزودن `mainGateStatus` state، فراخوانی فقط‌خواندنی `api.get("/trading-bot/main/gate-status")` در `useEffect` (هنگام `activeAccountMode === "main"` با cleanup `cancelled` و fallback بی‌صدا)، و نوار فشرده ۵ بج وضعیت گیت زیر باکس فقط‌خواندنی حساب اصلی (بدون تغییر در `MainOrderDryRunModal.tsx`، `frontend/src/lib/api.ts` یا حالت دمو).
- **کامیت تست‌ها:** `583aae8` (`tests/test_main_step5e_gate_status_ui.py`) — تست‌های قراردادی بررسی فراخوانی فقط‌خواندنی `gate-status`، وجود برچسب‌های صادقانه وضعیت گیت، و عدم وجود فراخوانی مستقیم نوشتن نوبیتکس در `TradingBotPanel.tsx`.
- **قفل‌های سخت ایمنی (بدون تغییر):** `execution_authorized=false`، `live_orders_enabled=false`، `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`.
- **تغییرناپذیر:** `_TRADE_ALLOWLIST` بدون هیچ تغییری باقی مانده است.

## مرحله 5D: لاگ ممیزی فقط‌خواندنی و اندپوینت وضعیت گیت (2026-12-29)

- **کامیت سازنده لاگ ممیزی:** `d9338f7` (`services/trading_bot_main_audit_log.py`) — سازنده رویداد ممیزی خالص، ساختاریافته و بدون اثر جانبی با حذف بازگشتی کلیدهای حساس (بدون کلید خام، توکن، امضا، هدر احراز هویت یا فراخوانی شبکه/دیتابیس).
- **کامیت اندپوینت وضعیت گیت:** `ae923e9` (`api/routers/trading_bot.py`) — افزودن اندپوینت فقط‌خواندنی `GET /trading-bot/main/gate-status` برای بازگرداندن پیش‌فرض‌های قفل‌شده گیت دستی Main/Live.
- **کامیت تست‌ها:** `d0b2700` (`tests/test_main_step5d_audit_gate_status.py`) — پوشش کامل تست‌های واحد pytest برای redaction تو در تو، سقف طول رشته، اعتبارسنجی ورودی، احراز هویت، پیش‌فرض‌های قفل‌شده و عدم فراخوانی متدهای نوشتن نوبیتکس.
- **قفل‌های سخت ایمنی (بدون تغییر):** `execution_authorized=false`، `live_orders_enabled=false`، `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`.
- **تغییرناپذیر:** `_TRADE_ALLOWLIST` و `NobitexApiKeyClient._send()` بدون هیچ تغییری باقی مانده‌اند.

## مرحله 5C: آداپتور فقط‌خواندنی اسنپ‌شات نوبیتکس برای Dry-Run Preflight (2026-12-29)

- **کامیت آداپتور:** `de5b8a8` (`services/trading_bot_main_snapshot_adapter.py`) — آداپتور خالص، بدون اثر جانبی و بدون تماس شبکه برای نرمال‌سازی `orderbook` و اسنپ‌شات حساب نوبیتکس و محاسبه `build_dry_run_risk_estimate` با کارمزد رفت‌وبرگشت.
- **کامیت تست:** `dc4b7e5` (`tests/test_main_step5c_snapshot_adapter.py`) — پوشش کامل مسیر انتها-به-انتهای `dry_run=True` و حالت‌های fail-closed (دفتر سفارش خالی/crossed، `lastUpdate` نامعتبر، سفارش باز، کیف پول نامعتبر/مفقود، مقادیر غیرمتناهی و جهت نامعتبر SL).
- **قفل‌های سخت ایمنی (بدون تغییر):** `execution_authorized=false`، `live_orders_enabled=false`، `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`.
- **تغییرناپذیر:** `_TRADE_ALLOWLIST` و `NobitexApiKeyClient._send()` بدون هیچ تغییری باقی مانده‌اند.

## مرحله 5B: اندپوینت فقط‌خواندنی Dry-Run Preview و اتصال مودال (2026-12-29)

- **کامیت اندپوینت:** `fc320b9` (`api/routers/trading_bot.py`) — افزودن `POST /trading-bot/main/dry-run-preview` فقط‌خواندنی با بررسی preflight، تازگی دفتر سفارش و طرح OCO.
- **کامیت مودال:** `09b0f06` (`frontend/src/components/trading-bot/MainOrderDryRunModal.tsx`) — نمایش پیش‌نمایش بدون ارسال سفارش واقعی و قفل نگه‌داشتن دکمه ارسال زنده.
- **کامیت اتصال پنل:** `39c355a` (`frontend/src/components/trading-bot/TradingBotPanel.tsx`) — اتصال مودال Dry-Run در پنل ربات معامله‌گر.
- **کامیت تست‌ها:** `b894a21` (`tests/test_main_step5b_dry_run_endpoint.py`) — تست احراز هویت، پاسخ معتبر `dry_run_ready`، بلوک شدن دفتر سفارش قدیمی (`preflight_blocked`)، رد جهت نامعتبر استاپ‌لاس، عدم فراخوانی متدهای نوشتن Nobitex و قفل بودن دکمه ارسال زنده در مودال.
- **قفل‌های ایمنی سخت (همگی قفل):** `execution_authorized=false`، `live_orders_enabled=false`، `mode="semi_auto"`، `manual_approval_required=true` و `withdrawals_enabled=false`.
- **وضعیت لیست مجاز:** `_TRADE_ALLOWLIST` در `NobitexApiKeyClient._send()` دست‌نخورده باقی مانده است.
## مرحله 5A (PR 2E-prep): ارکستراتور ورود دستی و سیاست دروازه با تأیید مالک (29-12-2026)

- **کامیت ارکستراتور:** `b9bdf04` (`services/trading_bot_main_orchestrator.py`)
- **کامیت تست:** `2857746` (`tests/test_main_step5a_orchestrator.py`)
- **خلاصه:** پیاده‌سازی `MainManualGatePolicy` (پیش‌فرض کاملاً fail-closed)، `evaluate_manual_gate`، `run_manual_entry_cycle` با تزریق وابستگی (صفر فراخوانی شبکه هاردکدشده) و `recover_position_after_restart`، همراه با تست‌های واحد برای مسیر Dry-Run، چرخه کامل ماک‌شده، خطاهای مبهم بدون تلاش مجدد، توقف میان‌دنباله OCO و تطبیق پس از ری‌استارت.
- **وضعیت قفل‌های ایمنی (همگی قفل‌شده):** `execution_authorized=false`، `live_orders_enabled=false`، `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`.
- **نکته:** `_TRADE_ALLOWLIST` در `NobitexApiKeyClient._send()` دست‌نخورده باقی مانده است.

## مرحله 4 (PR 2D): مجموعه تست چرخه سفارش، خطاهای مبهم و بازیابی پس از ری‌استارت (29-12-2026)

- **کامیت تست:** `79ccc23` (`tests/test_main_step4_order_cycle_recovery.py`)
- **پوشش تست‌ها (بدون هیچ تماس شبکه واقعی):**
  - خطاهای مبهم HTTP (`408`، `429`، `302` با `allow_redirects=False`) و `requests.Timeout` با سیاست صفر-تلاش مجدد (`call_count == 1`) و مسدود بودن متدهای ارسال/لغو/بستن سفارش (`add_margin_order`، `cancel_order`، `close_position`) با `call_count == 0` حتی با مجوز `TRADE`.
  - آمادگی پیش‌بررسی Dry-Run (`build_main_account_preflight`) با اسنپ‌شات تازه دفتر سفارش و برآورد ریسک با کارمزد `0.13%` هر سمت؛ مسدود شدن در صورت stale بودن دفتر سفارش.
  - گذار وضعیت تطبیق ورود (`reconcile_margin_entry_position`): `awaiting_fill`، `entry_canceled_unfilled`، `entry_order_remainder_open`، `order_status_unresolved` و `position_open_unprotected`.
  - برنامه‌ریزی ۳پله‌ای OCO (`50%`/`30%`/`20%`)، گردکردن گام مقدار، معافیت باقی‌مانده TP3 و گارد `liabilityInOrder != 0`.
  - تطبیق اسنپ‌شات پس از کرش/ری‌استارت (`verify_main_oco_position_snapshot`) و شکست بسته در صورت مغایرت `side`، پله مفقود (`TP3`)، `liability` یا `position_id`.

## چک‌لیست فعال‌سازی مرحله 5 با تأیید مالک (Owner-Gated)

- **الزامات دقیق کلید API نوبیتکس:**
  - دسترسی `TRADE` فقط فعال باشد.
  - دسترسی `WITHDRAW` کاملاً خاموش باشد.
  - `IP whitelist` فعال و محدود به سرور اجرایی باشد.
- **چک‌لیست تست دستی تک‌نمادی:**
  1. انتخاب دقیقاً `1` نماد با مارجین حداقلی.
  2. حفظ `mode="semi_auto"` و `manual_approval_required=true`.
  3. بررسی کامل مسیر: Dry-Run ← ارسال سفارش ← fill ← ۳ پله OCO ← تطبیق وضعیت بعد از ری‌استارت.
- **نکته محدودیت‌ها و اصول ایمنی سخت:** پس از باز کردن صریح توسط مالک، سقف‌های مصنوعی مانع تست مالک نخواهند شد، اما اصول ایمنی سخت همچنان الزامی هستند: ممنوعیت کامل برداشت (`WITHDRAW`)، ممنوعیت ورود خودکار بدون تأیید دستی و صفر-تلاش مجدد کورکورانه در پاسخ‌های مبهم HTTP.
- **وضعیت قفل‌های ایمنی (هنوز کاملاً قفل‌شده):** `execution_authorized=false`، `live_orders_enabled=false`، `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`.

## مرحله ۳ (PR 2C): دیالوگ پیش‌نمایش تأیید دستی (Dry-Run) در UI حساب اصلی (فقط‌خواندنی)

- **کامیت‌ها:**
  - `683a56e` (`frontend/src/components/trading-bot/MainOrderDryRunModal.tsx`): ایجاد مودال پیش‌نمایش تأیید دستی `MainOrderDryRunModal` با نشان «بدون ارسال سفارش واقعی»، نمایش کارمزد `0.13%` هر سمت (`0.26%` کل)، تقسیم‌بندی `TP1 50%` / `TP2 30%` / `TP3 20%`، گارد `liabilityInOrder == 0`، وضعیت کلیدهای پیش‌بررسی مرحله ۲ (`account_preflight_passed`، `order_book_checked`، `final_risk_checked`، `ready_for_manual_review`) و دکمه کاملاً قفل‌شده «تأیید و ارسال سفارش واقعی» (`disabled` و `aria-disabled="true"`).
  - `33c3584` (`frontend/src/components/trading-bot/TradingBotPanel.tsx`): اتصال دکمه `پیش‌نمایش تأیید دستی (Dry-Run)` در بخش حساب اصلی (`dashboard-activity`) و رندر `MainOrderDryRunModal` فقط با مقادیر واقعی موجود (`symbol`, `leverage`, `feeRatePerSidePct={0.13}`, `preflight={null}`) بدون تغییر در APIها یا رفتار دمو.
  - `8206f10` (`tests/test_main_dry_run_modal_contract.py`): افزودن ۴ تست قرارداد برای قفل بودن دکمه ارسال واقعی، نمایش کارمزد/TP/کلیدهای پیش‌بررسی، نبود هرگونه فراخوانی ارسال سفارش و اتصال صحیح در `TradingBotPanel.tsx`.
- **قفل‌های ایمنی اصلی (بدون تغییر):** `execution_authorized=false`, `live_orders_enabled=false`, `mode="semi_auto"`, `manual_approval_required=true`, `withdrawals_enabled=false`.
- **محدوده:** بدون تغییر در `main`، Production، `.env`، دیتابیس واقعی، سرور، فایل‌های فارکس، موتور تحلیل یا وضعیت Draft/تداخل‌های PR #18.

## فاز 2 — گام 2 (PR 2B): تفکیک `entry_canceled_unfilled` و پیش‌بررسی read-only دفتر سفارش/ریسک (2026-12-29)

- **کامیت‌ها:**
  1. `e726d51` — `services/trading_bot_main_reconciliation.py`: تفکیک سفارش `canceled` با `matchedAmount == 0` به حالت ترمینال `entry_canceled_unfilled` (`terminal: True`, `place_protective_oco: False`) بدون گیر کردن در `awaiting_fill`؛ `new`/`active` با fill صفر همچنان `awaiting_fill` می‌مانند.
  2. `ceac294` — `services/trading_bot_main_preflight.py`: افزودن بررسی‌های اختیاری و read-only برای `order_book_snapshot` (تازگی زمان، عدم تلاقی `best_ask > best_bid`، عمق نقدشوندگی) و `risk_estimate` (کارمزد رفت‌وبرگشت مرجع `0.13%/side`، جهت حد ضرر، حاشیه تضمین، حد ریسک هر معامله و حد زیان روزانه). مقدار `ready_for_manual_review` تنها وقتی `True` است که تمام کنترل‌های حساب، دفتر سفارش و ریسک نهایی پاس شوند؛ مقادیر `execution_authorized`, `live_orders_enabled`, `live_order_submitted`, `funds_reserved` همیشه `False` باقی می‌مانند.
  3. `ab8af54` — `tests/test_main_step2_preflight_reconciliation.py`: پوشش تست‌های رگرسیون برای `entry_canceled_unfilled`، `awaiting_fill`، حالت پیش‌فرض fail-closed هنگام نبود اسنپ‌شات دفتر سفارش یا برآورد ریسک، خطاهای stale/crossed/shallow/excess-risk، و حفظ قفل‌های سخت هنگام `ready_for_manual_review=True`.
- **وضعیت قفل‌های امنیتی Main/Live:** `execution_authorized=false`, `live_orders_enabled=false`, `mode="semi_auto"`, `manual_approval_required=true`, `withdrawals_enabled=false`. هیچ فایل Forex یا هسته تحلیل تغییر نکرد.

## جمع‌بندی نهایی پولیش Demo: برچسب «حد ضرر TP1/TP2» و هم‌ترازی کارت‌های تنظیمات (2026-12-29)

- **کامیت‌ها:**
  1. `8716c74` — `frontend/src/components/trading-bot/TradingBotPanel.tsx`:
       - افزودن تابع مشترک `formatClosedPositionReason(item)` بر اساس `take_profit_progress` (1-based) و `breakeven_activated`؛ نمایش «حد ضرر TP1» / «حد ضرر TP2» برای معاملاتی که پس از برخورد به حد سود با حد ضرر جابه‌جاشده بسته می‌شوند، در حالی که خروج واقعی با حد ضرر بدون برخورد به TP همچنان «حد ضرر» می‌ماند. بدون تغییر `close_reason` در بکند یا دیتابیس.
       - جایگزینی هر دو نمایش کارت و جدول موقعیت‌های بسته با `{formatClosedPositionReason(item)}`.
       - هم‌ترازی کارت‌های بخش `main-settings` با دمو (`sm:grid-cols-2` در باکس ارتباط محدودیت‌های ریسک، قرار دادن `حداکثر ورود در روز` داخل کارت استاندارد `rounded-xl border-white/[0.06] bg-[#101d2a] p-3`، و `items-start gap-3` در کارت برآورد هزینه‌های اصلی).
  2. `1efb35d` — `tests/test_paper_close_reason_labels.py`: تست رگرسیون برای `حد ضرر`، `حد ضرر TP1` (complete/partial/legacy breakeven)، `حد ضرر TP2`، سایر دلایل خروج و حضور چیدمان‌های جدید در `TradingBotPanel.tsx`.
- **وضعیت قفل‌های امنیتی Main/Live:** `execution_authorized=false`, `live_orders_enabled=false`, `mode="semi_auto"`, `manual_approval_required=true`, `withdrawals_enabled=false`. هیچ فایل Forex یا هسته تحلیل تغییر نکرد.

## ارتقای طراحی مدرن و سلسله‌مراتب بصری ربات (2026-12-29)

- **کامیت:** `234e08b` — `frontend/src/components/trading-bot/TradingBotPanel.tsx` (`+24 -24` خط، بدون تغییر منطق یا قفل‌های امنیتی).
- **تغییرات بصری (همسو با پالت تیره/طلایی تریدمون، بدون بنفش/نئون):**
  1. **هدر ربات:** گرادیانت بسیار ملایم طلایی-تیره، سایه‌روشن داخلی روی باکس آیکون، و نقطه‌وضعیت (`status dot`) داخل بج‌های حساب و وضعیت اجرا.
  2. **نوار 5 تب:** پس‌زمینه نیمه‌شفاف `backdrop-blur-sm`، رنگ طلایی فعال `#d6ad60` با highlight داخلی ظریف و کنتراست خواناتر.
  3. **سوییچر دمو/اصلی و وضعیت اتصال:** پس‌زمینه تیره یکدست، حاشیه رنگی ظریف روی حالت فعال، افکت hover آرام روی دکمه تنظیمات، و نقطه‌وضعیت داخل بج اتصال حساب اصلی.
  4. **کارت‌های KPI و موجودی:** ارتفاع هم‌تراز `min-h-[96px]`، تایپوگرافی عددی قوی‌تر (`text-base sm:text-lg font-extrabold tracking-tight tabular-nums` با `dir="ltr"`)، نقطه‌وضعیت روی بج `Paper Trading · دمو` / `Nobitex · فقط‌خواندنی` و hover border ظریف روی کارت‌ها.
- **قفل‌های امنیتی حفظ‌شده:** `execution_authorized=false`, `live_orders_enabled=false`, `mode="semi_auto"`, `manual_approval_required=true`, `withdrawals_enabled=false`.

## یکسان‌سازی ساختار و ظاهر UI دمو و اصلی (2026-12-29)

- **کامیت:** `c3e1c8f` — `frontend/src/components/trading-bot/TradingBotPanel.tsx`
- **اصلاحات هم‌ترازی بصری (بدون جعل داده واقعی و بدون باز کردن قفل‌های Main):**
  1. `dashboard-monitoring` (حالت اصلی): افزودن بج‌های وضعیت هم‌شکل با دمو (`فقط‌خواندنی` و `اجرای واقعی قفل است`) و `min-w-0` به هر دو کارت.
  2. `dashboard-positions` (حالت اصلی): یکسان‌سازی گرید (`grid-cols-1 gap-1.5 sm:grid-cols-2 xl:grid-cols-3`)، پس‌زمینه کارت گرادیانتی تیره، بج جهت خرید/فروش، و چیدمان دو‌ستونه اطلاعات/سود و زیان با `dir="ltr"` هم‌شکل با دمو.
  3. زیرتب `guide` (`راهنما`): اصلاح `grid-cols-3` به `grid-cols-2` تا دو دکمه نمایش‌داده‌شده در هر دو حالت دمو و اصلی بدون ستون خالی هم‌تراز شوند.
  4. `reports` (حالت اصلی): یکسان‌سازی کارت بیرونی (`border-white/[0.08] bg-[#101d2a] p-3 sm:p-4`)، گرید شاخص‌ها (`grid-cols-1 min-[420px]:grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4`) و ارتفاع حداقلی (`min-h-[96px]`) با بخش گزارش دمو؛ با حفظ بج `در انتظار فعال‌سازی ایمن` و مقادیر واقعی `—`.
- **قفل‌های امنیتی حفظ‌شده:** `execution_authorized=false`, `live_orders_enabled=false`, `mode="semi_auto"`, `manual_approval_required=true`, `withdrawals_enabled=false`. هیچ فایل Forex یا هسته تحلیل تغییر نکرد.
## رفع ریشه‌ای `latest_closed_candle_stale` در `trading_bot_paper_position_manager` (2026-12-29)

- **کشف زنده روی `7ec2281d`:** در `data/scheduler_status.json`، دقیقاً مقدار `last_cycle_error: "latest_closed_candle_stale"` ثبت شد (`sessions_seen=2`, `positions_seen=7`, `skipped=5`, `skip_no_new_closed_candles=5`, `errors=2`, `daily_baseline_errors=0`).
- **علت دقیق:** در `services/trading_bot_paper_worker.py`، بررسی خط 1067 (`current - validated[-1].closed_at > timedelta(seconds=interval * 2)`) خطای `PaperWorkerError("latest_closed_candle_stale")` را پرتاب می‌کرد، اما بلوک `except PaperWorkerError` در خط 1194 فقط `"invalid_or_stale_closed_candle"` را به‌عنوان skip امن رد می‌کرد. در نتیجه کندل‌های قدیمی/فیلترشده (مانند حذف کندل‌های بدون حجم در نوبیتکس یا نمادهای کم‌حجم) به‌جای skip ایمن باعث `errors += 1` و `RuntimeError("paper_position_cycle_reported_errors")` و قرمز شدن کارت `مدیریت معاملات باز` می‌شدند.
- **کامیت‌های اصلاحی:**
  - `f491123` — `services/trading_bot_paper_worker.py`: افزودن شمارنده `skip_stale_closed_candles` به `stats` و قرار دادن `"latest_closed_candle_stale"` در همان مسیر skip ایمنِ `"invalid_or_stale_closed_candle"`. محافظ fail-closed خط 1067 کاملاً دست‌نخورده باقی ماند (روی کندل قدیمی هیچ تصمیم معاملاتی اجرا نمی‌شود).
  - `07536a5` — `api/scheduler_worker.py`: افزودن `"skip_stale_closed_candles"` به `allowed_keys` در `write_worker_cycle_stats()` تا در `data/scheduler_status.json` ثبت و قابل مشاهده باشد.
  - `e683d3f` — `tests/test_paper_stale_candle_skip.py`: تست رگرسیون برای تایید fail-closed ماندن `latest_closed_candle_stale`، انتقال به مسیر skip قابل مشاهده و حضور `skip_stale_closed_candles` در `allowed_keys`.


## کشف زنده روی `1dc5eec1` و شفاف‌سازی `RuntimeError` در `trading_bot_paper_position_manager` (2026-12-29)

- **نتیجه تایید محلی کاربر روی `1dc5eec1`:** `69 passed in 7.28s`؛ بدون تکرار درخواست‌های GET؛ لاگ `reason=missing_price` و `reason=stale_trade` با rate-limit صحیح کار می‌کند؛ `git diff -- frontend/AGENTS.md` فقط تغییر خودکار یک کلمه توسط Next.js dev (`the` → `this`) و بی‌خطر است.
- **وضعیت زنده 4 جاب در `data/scheduler_status.json`:**
  - `trading_bot_paper_auto_entry`: **success** (`last_error: null`, `ورود خودکار سرور: در حال اجرا`)
  - `trading_bot_opportunity_scanner`: **success** (`last_error: null` — وضعیت خالی قبلاً رفع شد)
  - `trading_bot_paper_quote_exit_manager`: **success** (`last_error: null`, `positions_seen=7`, `active_symbols=6`, `subscribed_symbols=6`)
  - `trading_bot_paper_position_manager`: **error** (`sessions_seen=2`, `positions_seen=7`, `skipped=5`, `skip_no_new_closed_candles=5`, `errors=2`, `daily_baseline_errors=0`)
- **ریشه‌یابی دقیق `last_error: "RuntimeError"`:**
  - مقدار `last_error: "RuntimeError"` مربوط به `EVENT_JOB_ERROR` در `write_scheduler_status` بود که از `raise RuntimeError("paper_position_cycle_reported_errors")` در `api/scheduler_worker.py` (خط 704) ایجاد می‌شود، **نه** یک `RuntimeError` کنترل‌نشده داخل موتور.
  - دو پوزیشن از 7 پوزیشن باز در مسیر پس از تشخیص کندل بسته جدید با خطای `PaperWorkerError` / `PaperPersistenceError` / `ValueError` یا استثنای دیگر برخورد کرده و `errors=2` را افزایش می‌دهند (5 پوزیشن دیگر به‌دلیل نبود کندل بسته جدید skip شدند).
- **کامیت‌های این دور برای افشای دقیق کد خطای ایمن در `scheduler_status.json`:**
  - `7a5ffde` — `services/trading_bot_paper_worker.py`: افزودن `last_error_code` به `stats` در `process_open_paper_positions()` و مقداردهی آن در هر 4 بلوک `except` (بدون تغییر رفتار rollback/ایزوله‌سازی).
  - `7ffb5d3` — `api/scheduler_worker.py`: پاک‌سازی `last_error_code` به کاراکترهای مجاز `[A-Za-z0-9_:-]` (حداکثر 80 کاراکتر) و ارسال آن به `write_worker_cycle_stats(..., last_error=cycle_error)` به‌جای متن عمومی `"position_cycle_errors"`.

## به‌روزرسانی هم‌ترازی worker مستقل و تست fallback کاندیدها (2026-12-29) — HEAD قبلی `a2c8401`

- **تایید قبلی کاربر روی `98a5f9d3`:** اجرای محلی pytest با نتیجه `65 passed in 7.69s` (`tests/test_frontend_api_dedup.py`, `tests/test_scheduler_worker_logging.py`, `tests/test_trading_bot_paper_worker.py`) و سبز شدن کامل CI روی `98a5f9d` (`52513164987` — 7/7 + Graphify `52513165047` — 1/1 = 8/8 سبز).
- **کامیت‌های جدید:**
  - `e5dec7d` — `api/paper_worker.py`: هم‌ترازی `max_positions_per_session=10` به `50` در `run_paper_quote_exit_cycle()` تا worker مستقل Paper با `api/scheduler_worker.py` هم‌سطح شود. (عدم import کردن `api.database` و محدودیت `configured_session_ids()` بدون تغییر حفظ شدند.)
  - `a2c8401` — `tests/test_paper_auto_worker_candidate_fallback.py`: تست رگرسیون مستقل برای تایید حذف `candidates[:3]`، بررسی عبور به کاندید شماره 4 هنگام بلاک شدن کاندیدهای 1 تا 3 با `candidate_specific_blocks`، توقف فوری روی `duplicate` یا خطای جلسه‌ای، و هم‌ترازی `max_positions_per_session=50` بین `api/paper_worker.py` و `api/scheduler_worker.py`.
- **موارد باقی‌مانده شفاف:**
  - `api/paper_worker.py` عمداً `write_worker_cycle_stats` را فراخوانی نمی‌کند (worker مستقل بدون وابستگی به `api.database`)؛ ثبت `data/scheduler_status.json` متعلق به `api/scheduler_worker.py` است.
  - بازبینی مستقیم `services/nobitex_api_key_client.py` و فایل‌های systemd/deploy روی سرور به‌دلیل محدودیت دسترسی مستقیم در نشست مرورگر انجام نشد.
  - پس از `git pull` و ری‌استارت `api.scheduler_worker`، بررسی `last_cycle_error` واقعی برای `trading_bot_paper_position_manager` (`errors=2`) در `data/scheduler_status.json` همچنان برای بستن اثبات اجرای زنده دمو لازم است.

## چک‌لیست آمادگی ارائه به سرور و جمع‌بندی نهایی (2026-12-29) — HEAD قبلی `a12fbc9`

### کامیت‌های تکمیلی این دور (علاوه بر `86c5bbf`, `12db4b0`, `f72983b`, `5805e29`)
- `a12fbc9` — `services/trading_bot_paper_auto_worker.py`: حذف گلوگاه مصنوعی `candidates[:3]` و اتصال حلقه بررسی کاندیدها به سقف واقعی منابع (`_MAX_ANALYSIS_ATTEMPTS_PER_CYCLE = 60`). تمام محافظ‌های `candidate_specific_blocks`، `break` روی ایجاد/تکراری/خطای جلسه‌ای، `idempotency_key` و سقف‌های `len(symbols) * len(timeframes) <= 30` بدون تغییر حفظ شدند.
- هیچ فایل Forex در این دور لمس نشد.

### چک‌لیست صادقانه آمادگی سرور
**✅ تکمیل‌شده در کد و تاییدشده در CI:**
- رفع باگ امنیتی `tokenTag` در `frontend/src/lib/api.ts` با اثرانگشت قطعی و غیرقابل بازگشت (`86c5bbf`) + تست رگرسیون `tests/test_frontend_api_dedup.py` (`12db4b0`).
- یکسان‌سازی گزارش‌دهی ایمن `last_cycle_status` و `last_cycle_error` برای هر 4 جاب ربات در `api/scheduler_worker.py` (شامل افزودن `write_worker_cycle_stats` به `trading_bot_opportunity_scanner`) و رفع سقف‌های مصنوعی `max_positions_per_session=10` به `50` و `max_sessions=5` به `20` (`f72983b`).
- حذف سقف مصنوعی `candidates[:3]` در `services/trading_bot_paper_auto_worker.py` (`a12fbc9`).
- ایزوله‌سازی خطا در `services/trading_bot_paper_worker.py`: تمام خطاهای هر پوزیشن با `db.rollback()` ایزوله می‌شوند و جلوی مدیریت سایر پوزیشن‌های باز را نمی‌گیرند.
- تایید قفل‌های سخت فاز Main در کد (`services/trading_bot_main_settings.py` و `services/trading_bot_main_preflight.py`):
  - `mode="semi_auto"`، `manual_approval_required=True` (اجباری)، `live_orders_enabled=False`، `withdrawals_enabled=False`، `execution_authorized=False`.
  - در `build_main_account_preflight`: `ready_for_manual_review=False`، `order_book_checked=False`، `final_risk_checked=False`، `live_order_submitted=False`، `funds_reserved=False` — این مسیر صرفاً read-only است و اجازه ثبت سفارش واقعی نمی‌دهد.

**⏳ نیازمند اثبات اجرای زنده (Live Runtime Proof) پیش از اعلام پایان Demo:**
- ثبت مقدار دقیق `last_cycle_error` برای `trading_bot_paper_position_manager` پس از `git pull` و ری‌استارت `api.scheduler_worker` جهت بستن ریشه‌ای `errors=2` مشاهده‌شده روی کد قبلی.
- تایید ثبت چرخه و وضعیت `trading_bot_opportunity_scanner` در `data/scheduler_status.json` (در صورت فعال بودن `TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED`).
- تست عملی جابه‌جایی حساب / خروج و ورود در مرورگر بدون نشت پاسخ در درخواست‌های هم‌زمان GET.
- تست عملی خروج لحظه‌ای روی بیش از 10 پوزیشن باز در صورت نیاز به تست بار دمو.
- تایید عملی عبور به کاندید شماره 4 وقتی کاندیدهای 1 تا 3 با خطاهای `candidate_specific_blocks` رد می‌شوند.
- بررسی مستقیم `services/nobitex_api_key_client.py` و فایل‌های systemd/deploy روی سرور (در این نشست مرورگر دسترسی مستقیم به blob آن فایل محدود شد).

**🔒 نیازمند تایید صریح مالک:**
- حل تعارض‌های از پیش موجود PR #18 با شاخه پایه `feature/trading-bot-nobitex-v1`.
- خارج کردن PR #18 از حالت Draft و انجام merge.
- هرگونه deploy روی سرور، تغییر `.env` واقعی، یا ری‌استارت سرویس‌های Production.
- هرگونه تغییر قفل‌های سخت فاز Main (`execution_authorized`، `live_orders_enabled`، سفارش واقعی و OCO).


## به‌روزرسانی نهایی ماموریت ربات ترید (2026-12-29) — `fix/paper-quote-exit-local-worker`

- **وضعیت PR #18:** باز (Open) و پیش‌نویس (Draft)، شاخه پایه `feature/trading-bot-nobitex-v1` (تعارض‌های از پیش موجود دست‌نخورده).
- **بخش Forex در این دور:** طبق دستور صریح مالک، بازبینی عمیق Forex (بخش 4) در این دور انجام نشد و هیچ فایل Forex تغییر نکرد.
- **کامیت‌های این دور:**
  1. `86c5bbf` — `frontend/src/lib/api.ts`: رفع باگ امنیتی `tokenTag = getToken() ? "auth" : "anon"` در `inFlightGets`. جایگزینی با اثرانگشت قطعی و غیرقابل بازگشت (`tokenFingerprint` دوگانه 32-بیتی با طول توکن بدون درج توکن خام در کلید/لاگ/خطا)، افزودن `method`، `baseURL`، `url`، `params` مرتب‌شده و هدرهای غیر-Auth به `buildGetDedupKey`، پشتیبانی از override صریح هدر `Authorization` و محافظ `inFlightGets.get(key) === promise` در `.finally()`.
  2. `12db4b0` — `tests/test_frontend_api_dedup.py`: تست رگرسیون برای جداسازی حساب A/B، چرخش توکن، خروج/ورود (auth vs anon)، عدم حضور توکن خام در کلید، تفاوت `baseURL`/هدر و تطابق دقیق پیاده‌سازی JS با Python در صورت وجود Node.js.
  3. `f72983b` — `api/scheduler_worker.py`:
     - هم‌ترازی ثبت `last_cycle_status` و `last_cycle_error` ایمن در `scheduler_status.json` برای هر 4 جاب ربات معاملاتی (افزودن `write_worker_cycle_stats` به `trading_bot_opportunity_scanner` که قبلاً وضعیت خالی داشت، افزودن ثبت خطای پیش از `stats` در `trading_bot_paper_position_manager`، و افزودن `last_error` به `trading_bot_paper_quote_exit_manager`).
     - رفع محدودیت‌های مصنوعی Demo: افزایش `max_positions_per_session` در `trading_bot_paper_quote_exit_manager` از `10` به `50` (در محدوده مجاز `1..200`) و افزایش `max_sessions` در `trading_bot_opportunity_scanner` از `5` به `20` (هم‌سطح `trading_bot_paper_auto_entry`).
- **محافظ‌های امنیتی/ریسک/منابع که کاملاً حفظ شدند:**
  - `execution_authorized=false`, `live_orders_enabled=false`, `mode="semi_auto"`, `manual_approval_required=true`, `withdrawals_enabled=false`.
  - بررسی‌های `fee_trap`، `min_notional`، تعطیلی بازار `XAUT/USDT`، تازگی داده و کندل بسته، dedup، `with_for_update`، `db.rollback()` ایزوله روی هر پوزیشن/جلسه، سقف‌های منابع (`max_sessions=50` در `position_manager`، `max_positions_per_session=100`، `max_instances=1`، `coalesce=True`).
- **آمادگی فاز Main (فقط مستندسازی و بدون تغییر اجرایی):**
  - قفل‌های سخت همچنان فعال هستند. پیش از ورود به فاز Main، لازم است اثبات اجرای زنده (Runtime Proof) دمو روی نسخه جدید ثبت شود، علت دقیق `errors=2` در `trading_bot_paper_position_manager` پس از ری‌استارت worker از روی `last_cycle_error` و رویدادهای `worker_error` بررسی شود، و هم‌ترازی کامل سفارش‌های محافظتی/OCO، ماشین وضعیت سفارش و تطبیق fillها در حساب واقعی تایید گردد.
- **نیازمند Runtime Proof محلی (پس از pull و ری‌استارت worker):**
  1. مشاهده `last_cycle_error` دقیق در `data/scheduler_status.json` برای `trading_bot_paper_position_manager` (و تایید اینکه خطا روی یک پوزیشن جلوی مدیریت بقیه را نمی‌گیرد).
  2. تایید ثبت چرخه و وضعیت `trading_bot_opportunity_scanner` (در صورت فعال بودن `TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED`).
  3. تایید عملی خروج لحظه‌ای روی بیش از 10 پوزیشن باز در صورت تست بار دمو.
  4. تایید جابه‌جایی حساب/خروج و ورود در مرورگر بدون نشت پاسخ در درخواست‌های هم‌زمان GET.


## آخرین وضعیت سبز CI و کامیت‌های جدید (2026-12-28)
### Forex Performance & Local Runtime Audit Batch (`94a65ed` -> `657cdbb`, 2026-12-28)

- Starting live HEAD: `94a65eda2586075ec5f39d02a2ae4401840cdb14` (`94a65ed`)
- Latest green CI code SHA: `657cdbb` (PR #18 remains **OPEN** & **DRAFT** against `feature/trading-bot-nobitex-v1`, base merge conflicts untouched)
- Commits in this batch:
  - `4886f02` + `59e59fa` (`services/data_service.py`): fixed double sequential Forex REST fallback in `fetch_quote`, added `key_lock` single-flight and 10s negative cache (`if get_negative(cache_key):` boolean truthiness fix in `59e59fa` after `6bbdef2` caught `is not None` bug).
  - `ab7e5cb` (`core/forex_symbols.py`): added `_CACHE_OK` flag so `_FALLBACK_SHARED` uses 10m failure TTL instead of 6h success TTL.
  - `3a8fd1b` (`core/forex_ws.py`): cached reverse symbol map (`_REVERSE_MAP_TTL_SECONDS = 60.0`) so WS ticks do not rebuild map / acquire `_CACHE_LOCK` per tick.
  - `e477e05` (`api/routers/symbols.py`): ran `get_global_market_symbols()` via `await run_in_threadpool(...)` in `GET /symbols/forex` to stop blocking asyncio event loop.
  - `9845219` + `abcb846` (`core/forex_fetcher.py`): reused thread-local `Biquote()` client keyed by class identity (`(Biquote, client)` in `_biquote_local.entry`) and fast-pathed numeric OHLC parsing.
  - `8d2b648` + `6bbdef2` + `657cdbb` (`tests/test_forex_performance_guards.py`): 4 mocked unit tests covering REST single-flight + negative cache, failure TTL, WS reverse map cache, and thread-local client reuse.
- Frontend symbol-switch stale price inspection (`useAppStore.ts`, `frontend/src/lib/hooks/useDataLoop.ts`, `SignalCard.tsx`, `StickyMiniHeader.tsx`):
  - `useAppStore.ts` clears `wsSignal: null` on every switch and keys `tfDataCache` by full active parameter tuple with `explicitKey !== currentKey` write guard.
  - `SignalCard.tsx` and `StickyMiniHeader.tsx` already key `polledQuoteState`, `lastKnownPriceState`, and `lastKnownQuote` by `quoteKey` (`[source, ticker]` / `${source}:${ticker}`) and check `quote.ticker === ticker && quote.source === source`.
- Exact CI on `657cdbb` (**8 / 8 passed** on PR #18):
  - `Trading bot foundation validation #6409` (Run ID `52329203225`, Success, `4m 27s`):
    - `signal-analytics-tests`: `744 passed / 0 failed / 0 skipped` (`736` + `8`).
    - `full-backend-tests (ubuntu-latest)`: `1535 passed / 0 failed / 6 skipped`.
    - `full-backend-tests (windows-latest)`: `1535 passed / 0 failed / 6 skipped`.
    - `full-backend-tests-python314`: `1535 passed / 0 failed / 6 skipped`.
    - `shared-cache-postgres-integration`: `6 passed / 0 failed / 0 skipped` (`5` + `1`).
    - `frontend-build`: Success (incl. Lighthouse public-page audit).
    - `deployment-audit-script`: `11 passed / 0 failed / 0 skipped`.
  - `Graphify project knowledge map #2718` (Run ID `52329203239`, Success, `47s`).
  - Exact 6 skipped tests in `full-backend-tests` (Ubuntu/Windows/Py3.14): PostgreSQL integration URL not configured (`tests/test_payment_zibal_postgres.py:15` [1], `tests/test_trading_bot_paper_worker_postgres.py:29` [1], `:295` [2], `tests/test_trading_bot_shared_analysis_cache_postgres.py:23` [1], `:100` [1]); all 6 pass in `shared-cache-postgres-integration`.
- Remaining live-server / human-approval items: `Issue #17` SL runtime proof, live Forex upstream latency on server (Biquote), live `pg_stat_activity` check, per-user Main admin-approval schema task, and PR #18 base merge conflicts.

---

### Current Branch HEAD (`276c081`, docs-only) / Latest verified implementation (`a971941`)

- Branch: `fix/paper-quote-exit-local-worker`; PR #18 remains **OPEN** & **DRAFT** against `feature/trading-bot-nobitex-v1`; no merge/rebase/base change.
- Latest verified implementation SHA: `a97194159eddd31c173d53a9e33dc478a00b9605`.
- Safety locks remain `execution_authorized=False`, `live_orders_enabled=False`, `mode="semi_auto"`, `manual_approval_required=True`, `withdrawals_enabled=False`.
- Payment cleanup uses `PaymentRequest.amount` and exact Rial conversion; callback row-lock/idempotency and transient-pending/needs_review paths are tested. OTP is invalidated after five incorrect attempts. Admin payment review is visible; broadcast deletion requires browser confirmation.
- Paper Quote Exit now attempts a shared-rate-limited bulk REST refresh when WS orderbook data is stale/missing; it accepts only exchange timestamps. Last valid quote time is persisted and shown in the trading-bot panel.
- Axios is `1.23.0`; vulnerable transitive packages were updated; `npm audit --audit-level=high` reports **0 vulnerabilities**. No direct `es-toolkit` import exists, so it remains transitive only.
- **Latest CI #6341** (Run ID `52289537119`, docs-only HEAD); implementation CI #6340 (Run ID `52288887059`): 6/6 checks passed. Backend Ubuntu and Windows each `1508 passed, 5 skipped, 14 warnings`; Signal Analytics `735 passed` and cost ledger `8 passed`; PostgreSQL integration `5 passed`, restore `29/29` tables; Frontend Lint/Build and npm audit passed; Deployment Audit passed. Graphify #2653 (Run ID `52288886978`) passed.
- The 5 skipped Backend tests require a dedicated PostgreSQL URL; all 5 pass in `shared-cache-postgres-integration`.
- **Not proven**: Issue #17 Runtime Stop Loss end-to-end, actual WebSocket outage/reconnect and crash/restart recovery. `uvicorn api.main` does not start Scheduler; `api.scheduler_worker` is separate. Local API/Worker/Scheduler execution remains prohibited by the current `AGENTS.md`.
- UI redesign and real manual-trade plan remain subject to owner approval. No live order, production change, merge or deploy has occurred.

---



### Current HEAD / Batch Update (`6d214db` -> `12b631a`, 2026-12-28)

- Latest green CI code SHA: `12b631a` (branch `fix/paper-quote-exit-local-worker`; PR #18 remains **OPEN** & **DRAFT** against `feature/trading-bot-nobitex-v1`).
- No changes made to `main`, PR #18 base, Production, live server, real DB, or `.env`.

#### New commits in this batch (`6d214db` -> `12b631a`)
- `94e8cad`: `tests/test_payment_zibal_guards.py` — 10 mocked unit tests covering `verify_payment` (valid 100, duplicate 201, non-transient 202, timeout transient) and `cleanup_stale_zibal_payments` (transient keeps `pending`, non-transient rejects, missing/mismatched amount and activation failure set `needs_review`, valid matching sets `approved`).
- `e0f8c56`: `tests/test_scheduler_worker_logging.py` — added `test_nightly_cache_maintenance_tombstones_alerts_and_prunes_disposable_events` verifying in-place 24h `price_alert` tombstone (`is_active=False`, `dedupe_key` preserved, `NotificationRead` deleted), fresh `price_alert`/`broadcast` untouched, old `paper_auto_entry_scan` (>7d) and `paper_auto_entry_disabled` (>30d) deleted, and entry/exit/fill/PnL/ledger events untouched.
- `12b631a`: `api/scheduler_worker.py` — added `_last_maintenance_status` (`timestamp`, `alerts_expired`, `alert_reads_removed`, `paper_scan_removed`, `paper_disabled_removed`) and exposed `last_backup` and `last_maintenance` safely in `scheduler_status.json` via `write_scheduler_status(...)`.

#### Exact GitHub Actions CI runs on `12b631a` (7/7 checks passed on PR #18)
- `Trading bot foundation validation #6321` — Run ID `52268419338` (**Success**):
  - `signal-analytics-tests`: analytics `733 passed, 0 failed, 0 skipped, 3 warnings (12.78s)`; paper cost ledger `8 passed, 0 failed, 0 skipped (0.46s)`.
  - `full-backend-tests (ubuntu-latest)`: `1498 passed, 0 failed, 5 skipped, 14 warnings (58.03s)`.
  - `full-backend-tests (windows-latest)`: `1498 passed, 0 failed, 5 skipped, 14 warnings (57.88s)`.
  - `shared-cache-postgres-integration`: `5 passed, 0 failed, 0 skipped (4.48s)` (plus prior isolated pg16 dump/SHA-256/restore verification `29/29` tables in Run ID `52259785528`).
  - `frontend-build`: **Success**.
  - `deployment-audit-script`: **Success**.
- `Graphify project knowledge map #2634` — Run ID `52268419298` (**Success**, `29s`).
- Exact reason for the 5 skipped tests in `full-backend-tests` (Ubuntu & Windows): PostgreSQL integration URL is not configured in those jobs (`tests/test_trading_bot_paper_worker_postgres.py:29` [1], `:295` [2], `tests/test_trading_bot_shared_analysis_cache_postgres.py:23` [1], `:100` [1]); all 5 run and pass in `shared-cache-postgres-integration`.

#### Main/Live Semi-Auto Admin Approval foundation note (honest deferral)
- Deferred as a separate backend schema design task rather than rushing an untested schema migration. `execution_authorized=False`, `live_orders_enabled=False`, `mode="semi_auto"`, `manual_approval_required=True`, and `withdrawals_enabled=False` remain strictly hard-locked; no live orders, withdrawals, or internal transfers exist.

#### Remaining live-server / human-approval items
- Issue #17 (**OPEN**): live runtime end-to-end Stop Loss proof (`trigger -> close -> fill -> event/persistence`) cannot be claimed from unit tests alone.
- Live `pg_stat_activity` check on the server.
- PR #18 base merge conflicts with `feature/trading-bot-nobitex-v1` (intentionally untouched; requires separate approval).

---
#### Previous historical snapshot (`02d22a9`)

- آخرین SHA کد با CI سبز: `02d22a9`
- شاخه کاری مجاز: `fix/paper-quote-exit-local-worker`
- `Trading bot foundation validation #6317` (Run ID `52264867643`): **Success** (6/6 jobs passed)
  - `signal-analytics-tests`: `732 passed, 0 failed, 0 skipped` + `8 passed` (paper cost ledger)
  - `full-backend-tests (ubuntu-latest)`: `1487 passed, 0 failed, 5 skipped` (`46.48s`)
  - `full-backend-tests (windows-latest)`: `1487 passed, 0 failed, 5 skipped` (`59.09s`)
  - `shared-cache-postgres-integration`: `5 passed` (`4.60s`) + isolated `pg_dump` / `sha256sum -c` / `pg_restore` verified (`29/29` tables)
  - `frontend-build`: **Success**
  - `deployment-audit-script`: **Success**
- `Graphify project knowledge map #2630` (Run ID `52264867400`): **Success** (`33s`)
- PR #18 checks: `7/7` passed
- وضعیت قفل‌ها و محدودیت‌های مالک (بدون تغییر):
  - `execution_authorized=false` و `live_orders_enabled=false`
  - PR #18: **OPEN** و **DRAFT**، base: `feature/trading-bot-nobitex-v1`
  - هیچ تغییری روی `main`، Production، سرور، دیتابیس واقعی یا `.env` اعمال نشده است.

### کامیت‌های جدید این دور
- `8ef6276` — `feat(scheduler): expire 24h price_alerts with dedupe tombstone and prune disposable paper events`
- `02d22a9` — `test(notifications): verify admin-only DELETE broadcast and NotificationRead cleanup`

### موارد باز باقی‌مانده
- `Issue #17`: اثبات زنده runtime زنجیره کامل Stop Loss روی سرور/لوکال
- بررسی واقعی `pg_stat_activity` پس از استقرار روی سرور ضعیف
- تست‌های واحد تکمیلی برای callback همزمان/مبلغ نامطابق زیبال و پایه جدول تأیید ادمین Main (بدون اجرای live)
- حل تعارض ادغام PR #18 با `feature/trading-bot-nobitex-v1` (فقط با تأیید جداگانه)


> مرجع اصلی وضعیت و مجوز اجرا docs/AI_HANDOFF_MASTER_FA.md است. بخش‌های بعدی این فایل تاریخچه commitها و گزارش‌های تاریخی‌اند؛ در صورت اختلاف، وضعیت زنده GitHub و بخش جاری Master مقدم است.
## آخرین وضعیت سبز CI و کامیت‌های جدید (2026-12-27)

- آخرین SHA کد با CI سبز: `7e4398c`
- شاخه کاری مجاز: `fix/paper-quote-exit-local-worker`
- نتایج دقیق CI برای SHA `7e4398c`:
  - `Trading bot foundation validation #6309` (Run ID `52197420028`): **Success** (6/6 jobs passed, `2m 43s`)
  - `Graphify project knowledge map #2624` (Run ID `52197420048`): **Success** (`37s`)
  - PR #18 checks: `7/7` passed
- وضعیت قفل‌ها و محدودیت‌های مالک (بدون تغییر):
  - `execution_authorized=false` و `live_orders_enabled=false`
  - PR #18: **OPEN** و **DRAFT**، base: `feature/trading-bot-nobitex-v1`
  - هیچ تغییری روی `main`، Production، سرور، دیتابیس واقعی یا `.env` اعمال نشده است.

### چک‌لیست 8 کامیت جدید (`51fda06` تا `7e4398c`)
- [x] `51fda06` — `chore(deps): migrate python-jose to PyJWT and bump Pillow floor to 11.0.0`
- [x] `02d6e0e` — `refactor(auth): switch JWT encoding/decoding from python-jose to PyJWT`
- [x] `f8e1b65` — `fix(scheduler): run auto_backup (03:00 Tehran) before nightly cleanup (04:00 Tehran)`
- [x] `f68a392` — `fix(backtest): raise backtest_all cap to 500 and avoid leaking raw exception text`
- [x] `7778004` — `feat(backup): write SHA-256 checksum file alongside verified compressed backup`
- [x] `7c72824` — `fix(payment-zibal): distinguish transient verify errors and duplicate result 201`
- [x] `00ebf36` — `fix(payment-cleanup): preserve pending on transient errors and flag mismatches as needs_review`
- [x] `7e4398c` — `feat(notifications): add admin-only DELETE endpoint for broadcast announcements`

## آخرین وضعیت زنده GitHub — 2026-12-28

- مخزن: https://github.com/a3mun/Trademun
- شاخه کاری مجاز: fix/paper-quote-exit-local-worker
- HEAD زنده: 3037f4b47be195a91a0684fffe3ba72fe35ecffc (Capture informational OHLCV filter diagnostics in test).
- [Trading bot foundation validation](https://github.com/a3mun/Trademun/actions/runs/52189537213): موفق؛ [Graphify project knowledge map](https://github.com/a3mun/Trademun/actions/runs/52189537211): موفق.
- PR #18: Open و Draft؛ base=feature/trading-bot-nobitex-v1؛ mergeable=false. مقایسه زنده: ۵۳۷ commit جلو و ۵۸ commit عقب (diverged). هیچ rebase/merge/retarget انجام نشود.
- Branch protection شاخه کاری خاموش است. عامل اجازه تغییر تنظیمات محافظت مخزن را ندارد.
- آخرین commit شناخته‌شده سرور برای مقایسه: d6dec8f2e849dd35810f039cff6a2db5fd2de208؛ شاخه سرور از این SHA قابل استنتاج نیست.
- TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED در api/config.py و .env.example پیش‌فرض true است؛ ورود خودکار هر نشست همچنان به opt-in صریح کاربر و guardهای ریسک/اشتراک/هزینه/Kill Switch وابسته است. یادداشت قدیمی false در تاریخچه پایین‌تر، snapshot جاری نیست.
- Issue #17 باز است: crash/restart واقعی، recovery زنده WebSocket و اثبات end-to-end Stop Loss در Runtime هنوز انجام نشده‌اند.
- مسیر حساب اصلی فقط preparation/review و reconciliation خواندنی دارد؛ execution_authorized=false و live_orders_enabled=false باقی بمانند.

## مجوز اجرای مستقل — 2026-12-28

مالک اجازه داده است عامل هوش مصنوعی موارد مرحله بعد را روی شاخه مجاز بدون تأیید گام‌به‌گام اجرا، تست، مستندسازی و Commit کند: رفتار دکمه خودکار، parity تنظیمات دمو/اصلی، Worker و Stop Loss دمو، telemetry، مسیر آماده‌سازی حساب اصلی بدون سفارش واقعی، Cloud cleanup، اصلاح پرداخت، وابستگی‌ها و بک‌آپ.

این اختیار شامل تغییر کد، تست، migration و GitHub Actions در همین شاخه است؛ اما شامل حذف داده زنده، اجرای migration روی Production، پرداخت/سفارش واقعی، برداشت/انتقال وجه، اجرای یا restart سرویس، Deploy، Merge، تغییر base/وضعیت PR، rebase، force-push، تغییر main یا branch protection نیست. تست/Build فقط در GitHub Actions اجرا شود. اگر یک بخش مسدود شد، بخش‌های مستقل ادامه یابند.

## اولویت اجرا
1. رفتار idempotent دکمه خودکار.
2. هماهنگی کامل UI تنظیمات دمو و اصلی.
3. سلامت Worker، اسکن، ورود و خروج دمو و اثبات کدی Stop Loss.
4. گزارش واقعی وضعیت Worker و خطاهای اجرایی.
5. تکمیل مستقل مسیرهای حساب اصلی با قفل کامل سفارش واقعی.
6. Cloud: پاک‌سازی داده‌ها، پرداخت، کتابخانه‌ها و پشتیبان؛ هر مورد با شواهد کد، تست و CI.

## یافته‌های اولیه Cloud در HEAD فعلی
- signals_log: retention ۱۰۰۰ رکوردی مشاهده نشد؛ چرخه راستی‌آزمایی max_checks=300 دارد.
- price_alert: expires_at برای اعلان‌های فعال‌شده تنظیم نمی‌شود و پاک‌سازی زمان‌بندی‌شده ۲۴ ساعته مشاهده نشد.
- پیام مدیر: مسیر حذف با تأیید در API/UI مشاهده نشد؛ فقط فعال/غیرفعال‌سازی وجود دارد.
- Paper events: پاک‌سازی فعلی فقط cacheهای موقت و opportunity_shared_cache شش‌ساعته است؛ retention هفت‌روزه اسکن و ۳۰روزه خطاهای تکراری مشاهده نشد.
- پرداخت زیبال: برخی خطاهای verify و مبلغ مفقود/مغایر به rejected می‌روند؛ cleanup stale نیز نیازمند بازبینی مبلغ و قفل اتمیک است. تست جامع مستقل پرداخت در tree فعلی پیدا نشد.
- وابستگی‌ها: python-jose هنوز در requirements است؛ Pillow حداقل نسخه دارد؛ es-toolkit dependency مستقیم package.json نیست و باید مسیر مصرف بررسی شود.
- Backup: روزانه ۰۴:۳۰ و retention ۶۰ روز وجود دارد، اما cleanup در ۰۳:۲۰ پیش از backup اجرا می‌شود. تست Restore موجود SQLite است و PostgreSQL Restore test مشاهده نشد.

## قواعد اعتبارسنجی
- هیچ قابلیت را صرفاً به‌دلیل وجود کد تکمیل اعلام نکن؛ تست و CI همان SHA لازم است.
- CI سبز اثبات Runtime نیست؛ Issue #17 و هر مورد نیازمند Runtime باز بمانند.
- سیاست retention فقط مطابق Master اجرا شود؛ pending signals، ورود/خروج، PnL و ledger حذف نشوند.
- قبل از هر پاک‌سازی کدی، backup معتبر لازم است؛ در صورت شکست backup حذف انجام نشود.

---

## تاریخچه اصلاحات و شواهد قبلی (برای زمینه؛ وضعیت زنده محسوب نشود)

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

## کامیت‌های دور قبلی (`5d99928` تا `0262dba` — 6 کامیت)
- [x] `5d99928` — `fix(paper-analytics): stop falling back to unrealized_pnl and expose breakeven_trades`
- [x] `ce36dd3` — `test(paper-analytics): verify no silent fallback for open_equity_contribution`
- [x] `1efc416` — `fix(paper-costs): export shared MAX_PAPER_FEE_RATE and MAX_PAPER_SLIPPAGE_RATE constants`
- [x] `fc9b9e0` — `fix(paper-engine): enforce shared fee and slippage rate caps`
- [x] `e1acf6c` — `fix(paper-risk): align fee/slippage caps and expose slippage breakdown`
- [x] `0262dba` — `test(paper-risk): verify shared fee and slippage cap rejections`

## کامیت‌های UI (`eb1f943` تا `c709de0` — 3 کامیت)
- [x] `eb1f943` — `fix(ui): use maxSelectableSymbols in counter and add explicit dir=rtl in NobitexOpportunityPreferences`
- [x] `4b7df67` — `fix(ui): add explicit dir=rtl on TradingBotDashboardCard root`
- [x] `c709de0` — `fix(ui): add explicit dir=rtl on TradingBotPageExperience section`

## کامیت‌های دور قبلی (`fe08aae` تا `2f181b2` — 6 کامیت)
- [x] `fe08aae` — `fix(paper-persistence): validate restored take_profits via _decimal for finite bounds`
- [x] `8d80cf1` — `fix(useDataLoop): guard cancelled SSE dispatch, cancel reader on exit, simplify finally`
- [x] `ec9666c` — `test(paper-persistence): guard finite _decimal checks for restored take_profits`
- [x] `53f74b1` — `test(shared-cache): verify advisory lock timeout bound and 5s transient error TTL`
- [x] `030846e` — `test(paper-persistence): pass candle_timestamp to persist_paper_update in NaN TP test`
- [x] `2f181b2` — `test(paper-persistence): mutate take_profits[0][0] list element in NaN test`

## بخش 6: رفع ریشه‌ای `idle in transaction`، اشباع `QueuePool` و توقف 92s مسیر `/symbols/iran-prices`
- [x] `4d25263` — `fix(database): set Postgres idle_in_transaction, statement, and lock timeouts` (`30s`, `30s`, `10s` در `connect_args` فقط برای PostgreSQL)
- [x] `f23b629` — `fix(iran-prices): bound upstream connect/read timeout and retries to prevent 92s hangs`
- [x] `acafd36` — `fix(data-service): briefly cache failed iran_prices lookup (10s) to prevent outage stampede`
- [x] `e032d21` — `fix(analyze): share /quotes concurrency semaphore on app.state`
- [x] `cf2d8dd` — `fix(useDataLoop): debounce initial SSE fetch by 180ms on rapid switches`
- [x] `1643e60` — `fix(analyze): fix indentation of return semaphore in _get_quotes_semaphore`
- [x] `13d188d` — `fix(data-fetcher): apply (3, 4) timeout and retries=1 as defaults to preserve fetch_html call contract`
- [x] `1cb2790` — `fix(analyze): handle request stubs without .app in _get_quotes_semaphore`

## کامیت‌های این دور (`b0b78af` تا `7e8e165` — 3 کامیت)
- [x] `b0b78af` — `feat(scheduler): enable Demo Paper AutoEntry worker by default (user opt-in still required)` (`api/scheduler_worker.py` پیش‌فرض `"true"`؛ نگهبان‌های `paper_auto_entry_enabled` به ازای هر کاربر + `paper_kill_switch_active` + `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED` دست‌نخورده؛ `api/paper_worker.py` مستقل همچنان opt-in صریح `"false"`؛ Main روی `execution_authorized=false` و فقط دستی باقی می‌ماند)
- [x] `5f533c4` — `feat(ui): default trades/reports to table view, fix mobile 5-tab strip, declutter notes` (پیش‌فرض `paperPositionDisplayMode` برابر `"table"`، نوار تب 5تایی موبایل تک‌ردیفه و قابل اسکرول، کوتاه‌سازی 3 یادداشت طولانی با ارجاع به `راهنما`)
- [x] `7e8e165` — `docs(spec): align scheduler_worker AutoEntry default (true) with per-user opt-in`

## کامیت‌های بهبود UI/UX موبایل و آرامش بصری (`9f26db6` تا `22f8c28` — 4 کامیت)
- [x] `9f26db6` — `style(ui): polish TradingBotOverview mobile grid, mode badges, and tap target`
- [x] `ef5b4a8` — `style(ui): improve TradingBotDashboardCard mobile wrapping, contrast, and mode parity`
- [x] `fb79e3c` — `style(ui): improve mobile tap targets and calm feedback banners in NobitexOpportunityPreferences`
- [x] `22f8c28` — `style(ui): improve mobile tap targets on mode switch, tabs, and error dismiss in TradingBotPanel`

### ایده‌های UI ذخیره‌شده برای آینده
- تفکیک state سراسری `error` به ازای هر بخش در `TradingBotPanel.tsx`.
- نمایش یکپارچه badge کهنگی داده (`fetchedAt`) روی همه کارت‌ها و جدول‌های تحلیلی.
- در صورت نیاز، افزودن چیدمان `col-span-2 sm:col-span-1` یا اسکرول فشرده برای 5 تب در صفحه‌های موبایل باریک.

### وضعیت فازهای 2A/2B/2C/2D
- `services/trading_bot_credentials.py`: `revoke_nobitex_credential` فقط ردیف کلید را `revoked` می‌کند و هیچ اثری روی موقعیت‌های باز یا مدیریت خروج ندارد.
- `api/deps.py`: `require_access` / `require_access_detached` / `get_current_user_detached` از session کوتاه‌عمر استفاده می‌کنند (اما `require_active_subscription` هنوز `Depends(get_session)` دارد و در فاز بعدی در صورت نیاز بازبینی شود).
- `execution_authorized=False`، `mode="semi_auto"`، `manual_approval_required=True` و `withdrawals_enabled=False` سخت‌کد باقی مانده‌اند. در نیمه‌خودکار Main، تأیید هر سفارش باید مستقیماً توسط خود کاربر انجام شود؛ تأیید مدیر برای هر سفارش جزو مدل موردنظر نیست.
- فعلاً فقط کاربر فعلی از ربات استفاده می‌کند و هیچ دسترسی عمومی تازه‌ای باز نمی‌شود.
- موارد نیازمند سرور زنده یا تأیید جداگانه: `Issue #17` (اثبات runtime Stop Loss)، بررسی واقعی `pg_stat_activity` پس از استقرار، جداسازی خطای بخشی در `TradingBotPanel.tsx`، بررسی داخلی `core/*_fetcher.py` و حل تعارض ادغام PR #18 با `feature/trading-bot-nobitex-v1`.

## یافته‌های ممیزی پایداری Nobitex REST/API و SSE
- `core/nobitex_fetcher.py`: timeout صریح `NOBITEX_TIMEOUT = 3s` دارد و بدون حلقه retry نامحدود fail-fast عمل می‌کند.
- `core/nobitex_auth.py`: timeout صریح `TIMEOUT = 15s` دارد و بدون حلقه retry نامحدود است.
- `frontend/src/lib/hooks/useDataLoop.ts`: تایمرها و listenerها پاکسازی می‌شوند؛ باگ‌های `cancelled` داخل حلقه SSE و `reader.cancel()` و شرط تو در توی `finally` در `8d80cf1` رفع شدند.
- پیشنهاد بعدی: افزودن debounce کوتاه روی تغییر سریع نماد/تایم‌فریم و بررسی جداگانه `services/nobitex_api_key_client.py` در صورت نیاز.
- موارد همچنان نیازمند سرور زنده یا تأیید جداگانه: **Issue #17** (اثبات runtime پایان-به-پایان Stop Loss)، مشاهده بازیابی واقعی WS در قطع طولانی، پایش واقعی `504` و `lock_timeout` Postgres، و حل تعارض ادغام PR #18 با `feature/trading-bot-nobitex-v1`.

## یافته‌های ممیزی تکمیلی UI و workflowها
- **زیرکامپوننت‌های ربات معامله‌گر (5 فایل):** `NobitexOpportunityPreferences.tsx`، `TradingBotAccessGate.tsx`، `TradingBotDashboardCard.tsx`، `TradingBotOverview.tsx` و `TradingBotPageExperience.tsx` بررسی شدند؛ هیچ HTML ناامن/XSS و هیچ UI انتقال داخلی مشاهده نشد و تفکیک/توازن Demo/Live تأیید شد.
- **`TradingBotPanel.tsx`:** تگ `<section id="bot-center-panel">` از قبل `dir="rtl"` صریح دارد. مقادیر `value` با ارقام فارسی در `TIMEFRAMES` (`۵ دقیقه`...) عمداً حفظ شدند چون قرارداد API بک‌اند هستند، در حالی که برچسب‌های نمایشی (`5m`, `15m`, `30m`, `1h`) از قبل ارقام انگلیسی دارند. عبارت `وقفه روزانه` (خط 2586) مربوط به `daily_maintenance` نماد `XAUTUSDT` است و نه cooldown ضرر روزانه؛ `PaperDailyRiskStatus` فیلد `cooldown_until` ندارد، بنابراین تایمر شمارش معکوس نیازمند افزودن فیلد به اسکیمای بک‌اند در آینده است.
- **Workflowها:** هشدارهای منسوخ‌شدن Node.js 20 ناشی از اکشن‌های `actions/checkout@v4`، `actions/setup-python@v5`، `actions/setup-node@v4`، `actions/upload-artifact@v4` و `astral-sh/setup-uv@v6` است؛ برای حفظ ثبات CI سبز بدون تغییر رها شدند.

## مرور چهارگانه تخصصی
- **مهندسی و امنیت:** قفل‌های همزمانی، بازیابی WS، تایم‌اوت advisory lock و مهاجرت Postgres، نبود `dangerouslySetInnerHTML`/`innerHTML`/`eval` در `TradingBotPanel.tsx` و 5 زیرکامپوننت ربات معامله‌گر. پیشنهاد بعدی: ارتقای هماهنگ اکشن‌های Node.js 20 در workflowها در دور مجزا و تست بار واقعی 504 روی سرور ضعیف.
- **اقتصاد کریپتو و ریسک کمی:** حذف fallback خاموش `open_equity_contribution` به `unrealized_pnl`، نمایش `breakeven_trades`، یکپارچه‌سازی سقف `fee_rate` (`0.1`) و `slippage_rate` (`0.05`) بین `costs`/`engine`/`risk` و افزودن تفکیک `estimated_entry_slippage_usdt`/`estimated_exit_slippage_usdt`. نکته باقی‌مانده: `quantity`/`min_notional` هنوز بر پایه `entry` سیگنال (پیش از slippage) محاسبه می‌شود و روی اهرم هر معامله `min_lev` اجباری نشده تا کاربر نتواند اهرم محافظه‌کارانه‌تر از کف پروفایل انتخاب کند.
- **روان‌شناسی معامله‌گری:** جداسازی شفاف kill-switch و auto-entry با مودال تأیید و مسدود کردن ورود دستی حین فعال بودن auto-entry (در حالی که مدیریت خروج باز فعال می‌ماند). پیشنهاد بعدی: افزودن `cooldown_until` به `PaperDailyRiskStatus` در بک‌اند برای نمایش شمارش معکوس دقیق cooldown ضرر روزانه در UI.
- **UI/UX:** تفکیک Demo/Live، نبود UI انتقال داخلی (ارجاع به پنل نوبیتکس)، نمایش واضح مارجین/قیمت خروج/تایم‌فریم/TP خالص، نبود کلیشه‌های بصری بنفش/نئون/درخشش، استفاده از `fa-IR-u-nu-latn` برای اعداد انگلیسی در تاریخ‌ها و اعمال `dir="rtl"` صریح روی `TradingBotPanel.tsx` و زیرکامپوننت‌های اصلی (`NobitexOpportunityPreferences`، `TradingBotDashboardCard`، `TradingBotPageExperience`).

## کارهای باز و راستی‌آزمایی‌های باقی‌مانده سرور/Runtime
1. Issue #17: اثبات زنده end-to-end مسیر Stop Loss در Runtime از feed و freshness تا trigger/latch، close، partial fill، retry و persistence؛ Runtime هنوز اثبات نشده.
2. مشاهده زنده بازیابی ترد WS در Runtime پس از قطع طولانی (supervision و recovery).
3. بررسی scoping در AutoEntry و Worker مستقل: AutoEntry فقط با فلگ صریح و scope نشست مجاز؛ خروج موقعیت باز مستقل از AutoEntry/Kill Switch ادامه یابد.
4. پایش رفتار `lock_timeout` مایگریشن Postgres و خطای 504 در سرور ضعیف در محیط Production.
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


## اصلاحات و اعتبارسنجی 2026-12-27 — ادامه کار روی شاخه کاری

**آخرین SHA کد دارای CI سبز در این مرحله:** `bac58ed3b524c4fbbbacda894ebb042ce9c92990`

### تحلیل و مصرف منابع
- `api/routers/analyze.py`: مسیر `/analyze/multi-stream` فقط تایم‌فریم‌های تعریف‌شده برای استراتژی فعال را درخواست می‌کند و تایم‌فریم انتخابیِ معتبر را در اولویت قرار می‌دهد؛ اسکالپ `۱/۵ دقیقه`، پوزیشن `۳۰ دقیقه/۱ ساعت/روزانه` و سوئینگ همه تایم‌فریم‌های canonical را دارد.
- برای هر SSE stream حداکثر 2 تحلیل فرعی هم‌زمان اجرا می‌شود؛ محدودیت کلی `analysis_limiter` همچنان حداکثر 3 پردازش هم‌زمان را در API اعمال می‌کند.
- `services/analyzer_service.py`: فیلتر `recommended_tfs` در حالت پیش‌فرض بازگردانده شد؛ درخواست‌های صریح فقط با `TF_NAMES` canonical اعتبارسنجی می‌شوند. تعداد Workerهای داخلی هر تحلیل چندتایم‌فریمی 2 باقی مانده است.
- Endpointهای checklist، fear/greed و sparkline نیز از admission control مشترک تحلیل استفاده می‌کنند؛ دریافت quote با Semaphore مشترک و ظرفیت محدود انجام می‌شود.
- `frontend/src/lib/hooks/useDataLoop.ts` فقط یک بار از `WebSocketProvider` و فقط در مسیر اصلی `/` فعال می‌شود؛ Poll جدید هنگام اجرای درخواست قبلی آن را Abort نمی‌کند.
- `SignalCard.tsx` دیگر تحلیل را به‌صورت دوره‌ای و مستقل از stream درخواست نمی‌کند؛ fallback تک‌تایم‌فریمی فقط در نبود داده از stream و پس از تأخیر اجرا می‌شود و با رسیدن داده مشترک لغو می‌شود.
- `TFTable.tsx` فقط تایم‌فریم‌های مجاز استراتژی فعال را نشان می‌دهد؛ محدودیت خام هر منبع در `is_ohlcv_supported` حفظ شده است. محدودیت خام هر منبع در `is_ohlcv_supported` حفظ شده و مسیر دریافت داده می‌تواند از fallback استفاده کند؛ در نتیجه «منبع جایگزین» نباید به‌عنوان داده بومی صرافی اشتباه نمایش داده شود.
- Tabdeal همچنان فقط قیمت و عمق بازار دارد و به دلیل نداشتن OHLCV، تحلیل تکنیکال مستقل برای آن ساخته نمی‌شود.

### رفع ریشه‌ای تراکنش‌های باز هنگام تحلیل
- هر دو کش مشترک `services/shared_analysis_cache.py` و `services/trading_bot_shared_analysis_cache.py` از قفل تراکنشی advisory به lease مشترک PostgreSQL منتقل شدند.
- جدول `shared_analysis_lease_locks` قفل را با تراکنش کوتاه acquire/release نگه می‌دارد؛ قبل از اجرای محاسبه بازار، تراکنش cache commit می‌شود تا Session هنگام I/O و محاسبه، اتصال دیتابیس را در وضعیت `idle in transaction` نگه ندارد.
- Lease پس از 600 ثانیه منقضی می‌شود؛ انتظار برای قفل حداکثر 15 ثانیه است. خطای release نیز باعث باقی‌ماندن دائمی قفل نمی‌شود و lease در نهایت منقضی خواهد شد.
- TTL کش مشترک از زمان پایان محاسبه شروع می‌شود، نه از ابتدای محاسبه؛ این کار مانع منقضی‌شدن فوری نتیجه تحلیل‌های کند می‌شود.
- تست PostgreSQL چنداتصالی، اجرای compute بدون تراکنش فعال را برای هر دو کش بررسی می‌کند.

### GitHub Actions
- برای SHA `22c054d5bc2f66464390e3095f6928e56e800af9`، Workflow اعتبارسنجی `52019846709` با موفقیت کامل شد: 6/6 Job، شامل Backend Ubuntu، Backend Windows، PostgreSQL shared-cache integration، signal analytics، Frontend lint/build و deployment audit.
- Graphify run `52019846775` نیز موفق شد.
- این نتایج فقط تست CI هستند؛ مشاهده `pg_stat_activity`، عدم بازگشت 504 و رفتار واقعی سرور پس از استقرار هنوز اثبات نشده‌اند.

### محدودیت Main / نیمه‌خودکار
- مسیرهای فعلی Main فقط settings، opportunities، preflight و risk preview هستند؛ endpoint ارسال سفارش Main در این شاخه وجود ندارد.
- مقادیر ایمنی همچنان `mode="semi_auto"`، `manual_approval_required=True`، `live_orders_enabled=False` و `execution_authorized=False` هستند.
- در مدل نهایی نیمه‌خودکار، هر سفارش باید پس از نمایش جزئیات با تأیید صریح خود کاربر ارسال شود؛ تأیید مدیر برای هر سفارش لازم نیست. فعلاً دسترسی عمومی کاربران دیگر باز نمی‌شود و هیچ سفارش واقعی مجاز نیست.
- [تصمیم تاریخی] PR #18 در این snapshot روی base قدیمی باقی مانده بود؛ این تصمیم با retarget انجام‌شده در 2027-01-02 جایگزین شده است.


## اصلاحات تکمیلی 2026-12-27
- استراتژی‌ها دوباره محدوده تایم‌فریم مستقل دارند: اسکالپ فقط ۱ و ۵ دقیقه؛ پوزیشن ۳۰ دقیقه، ۱ ساعت و روزانه؛ سوئینگ همه ۶ تایم‌فریم موتور. این محدودیت هم در stream بک‌اند، هم تحلیل چندتایم‌فریمی پیش‌فرض و هم جدول UI اعمال شده است.
- حضور کاربر از مسیر `/auth/me` حداکثر یک بار در هر روز تقویمی تهران ثبت می‌شود. فرانت‌اند برای هر حساب فقط یک درخواست روزانه می‌فرستد؛ درخواست‌های تکراری همان روز بدون UPDATE دیتابیس پاسخ می‌گیرند. فیلد `users.last_seen_at` و migrationهای SQLite/PostgreSQL اضافه شده‌اند؛ پنل ادمین «آخرین حضور» و وضعیت حضور امروز را نشان می‌دهد.
- همه مبالغ USDT در رابط ربات با سه رقم اعشار ثابت نمایش داده می‌شوند؛ دقت محاسبات داخلی و دقت قیمت‌های بازار/مقدار دارایی تغییر نکرده است.
- اعلان‌های عمومی پس از ۱۰ ثانیه بسته می‌شوند و اعلان اطلاعاتی علاوه بر بستن خودکار، دکمه بستن دستی دارد.
- تأیید نیمه‌خودکار Main متعلق به خود کاربر است؛ endpoint ارسال سفارش واقعی هنوز وجود ندارد و `live_orders_enabled=False` و `execution_authorized=False` حفظ شده‌اند.
- اعتبارسنجی GitHub Actions برای SHA `bac58ed3b524c4fbbbacda894ebb042ce9c92990` موفق شد: Workflow `52022772650` با هر ۶ Job سبز (Backend Ubuntu/Windows، PostgreSQL integration، signal analytics، Frontend lint/build و deployment audit)؛ Graphify run `52022772656` نیز موفق شد.
- PR #18 همچنان Open و Draft با base `feature/trading-bot-nobitex-v1` است؛ هیچ Merge، retarget، deploy، تغییر `main` یا تغییر سرور انجام نشده است.


## یکپارچه‌سازی تب بازار و کاهش درخواست تکراری — 2026-12-27
- در `frontend/src/store/useAppStore.ts` تغییر منبع بین بازار کریپتو و جهانی (Forex) دیگر استراتژی، تایم‌فریم یا پروفایل ریسک را به پیش‌فرض منبع بازنشانی نمی‌کند؛ فقط منبع داده و الزام بازار (Forex = futures) تغییر می‌کند. خروج از بورس تهران همچنان تنظیمات سازگار پیش‌فرض خودش را دارد.
- انتخاب دوباره منبع فعال در `SettingsPanel` no-op است و باعث پاک‌شدن وضعیت/درخواست اضافه نمی‌شود.
- کش تحلیل فرانت‌اند با کلید مرکب شامل نماد، منبع، تایم‌فریم خروجی، نوع بازار، ریسک، استراتژی و تایم‌فریم اولویت‌دار نگهداری می‌شود؛ حداکثر ۹۶ ورودی و TTL برابر ۵ دقیقه. نتیجهٔ یک تب یا اولویت تایم‌فریم به تب/اولویت دیگر نشت نمی‌کند.
- تغییر تب، کش منبع قبلی را پاک نمی‌کند. در بازگشت به بازاری که تمام تایم‌فریم‌های استراتژی آن در ۹ ثانیه اخیر کش شده‌اند، درخواست فوری تکراری ارسال نمی‌شود؛ polling عادی بعدی طبق فاصله فعلی ادامه دارد.
- WebSocket با تغییر تنظیمات اتصال مجدد نمی‌سازد؛ فقط پیام subscribe جدید روی اتصال فعلی می‌فرستد. حلقه تحلیل نیز همچنان فقط در داشبورد اصلی فعال است و درخواست‌های هم‌زمان را رد می‌کند.
- هیچ تغییر بک‌اند، main، سرور یا Production انجام نشده است. اعتبارسنجی نهایی GitHub Actions برای HEAD جدید لازم است.

## اتصال فقط‌خواندنی تطبیق OCO — 2026-12-27
- مسیر جدید `POST /trading-bot/main/orders/{order_id}/reconcile-oco` در `api/routers/trading_bot.py` اضافه شد.
- این مسیر فقط شش شناسه OCO ذخیره‌شده را با متد READ `get_order_by_id` و Position متناظر را با `get_position_status` می‌خواند؛ هیچ متد TRADE یا لغو سفارش فراخوانی نمی‌شود.
- `get_order_by_id` اکنون `fromId=order_id-1` و `order=id` را بدون `page` هم‌زمان می‌فرستد؛ مستندات Nobitex استفاده هم‌زمان page/fromId را ممنوع کرده‌اند.
- `verify_main_oco_position_snapshot` تطبیق Position ID، بازار، سمت، وضعیت Open، مجموع `liability` و `liabilityInOrder` را کنترل می‌کند. اختلاف یا داده ناقص، والد را در `reconciliation_required` نگه می‌دارد.
- ثبت پاسخ اولیه هر سه جفت OCO به‌تنهایی دیگر `protection_active` نمی‌سازد؛ ابتدا snapshot خواندنی Position لازم است.
- تست‌های جدید شامل موفقیت مسیر شش سفارش، اختلاف رزرو تعهد، شناسه‌های ناقص، اعتبارسنجی Position و انحصار page/fromId هستند.
- [Snapshot تاریخی] PR #18 در آن زمان روی base قدیمی بود و هنوز Deploy انجام نشده بود. وضعیت فعلی در ابتدای سند آمده است.
- وضعیت اجرای واقعی هنوز تأیید نشده؛ route جدید فقط با Mock/Contract در GitHub Actions آزموده شده است.


## اصلاح وضعیت و ادامه کار — 2026-12-27

### وضعیت جاری GitHub
- HEAD شاخه هنگام آخرین بررسی پیش از این به‌روزرسانی مستندات: `573d252cae8e1ff1e72d40700bb563e00731d0df`؛ برای HEAD زنده، GitHub را دوباره fetch کنید.
- PR #18 همچنان Open و Draft با base برابر `feature/trading-bot-nobitex-v1` است؛ mergeable=false. هیچ merge، retarget یا deploy انجام نشده است.
- آخرین CI کامل سبز روی SHA کد `12ac2803c832d85a24cf2d402dc42cc2625afaed` است: Run `52099820639` با ۶/۶ Job موفق، شامل 1434 تست Backend در هر دو سیستم‌عامل، 2 skipped و 9 warning.
- سابقه CI: Run `52098627476` روی SHA `552f0a6` به‌علت assertion ناسازگار با env صریحاً خاموش شکست خورد؛ در commit `872b04a` انتظار تست اصلاح شد و در `12ac280` هر دو حالت env برابر true/false به‌صورت مستقل پوشش داده شدند. Run کامل بعدی `52099820639` سبز شد.
- تغییر UI بعدی در `2f4a0a6`، scopeهای `READ` و `TRADE` را برای اتصال حساب اصلی ارسال می‌کند، مجوز برداشت را درخواست نمی‌کند و IP عمومی سرور `185.128.139.24` را برای allowlist نوبیتکس نشان می‌دهد.

### حساب اصلی و اتصال نوبیتکس
- تصمیم مالک: حساب اصلی برای مسیر نیمه‌خودکار آماده می‌شود؛ کلید API باید `READ` و `TRADE` داشته باشد. `WITHDRAW` و انتقال داخلی وجه لازم نیستند و نباید فعال شوند.
- IP مجازسازی کاربر: `185.128.139.24`؛ این مقدار فقط در راهنمای اتصال کاربر نمایش داده شود.
- وضعیت فنی واقعی HEAD: routeهای تنظیمات، preflight، risk preview، prepare/review و reconcile وجود دارند؛ اما route ارسال سفارش هنوز به کلاینت TRADE متصل نیست. `execution_authorized=false` و `live_orders_enabled=false` را تا تکمیل چرخه سفارش حفظ کنید. اتصال کلید یا وجود مجوز TRADE به معنی اجرای سفارش نیست.
- مسیر لازم برای بازکردن سفارش واقعی: تأیید صریح هر سفارش توسط خود کاربر، preflight نهایی، ثبت idempotent، تشخیص پاسخ مبهم، تطبیق Fill/Position، نصب و بازیابی OCO، مدیریت partial fill و تست قرارداد/امنیت. تا تکمیل آن، UI نباید وضعیت ارسال سفارش را موفق/فعال نشان دهد.

### اصلاحات مستنداتی انجام‌شده
- `TRADING_BOT_PAPER_TRADING_SPEC_FA.md`: حداقل notional تعهدی `0.5 USDT`؛ `11 USDT` فقط مرجع Spot و غیرقابل تعمیم به Margin.
- `TRADING_BOT_ROADMAP_FA.md` و `TRADING_BOT_MAIN_EXECUTION_PLAN_FA.md`: راهنمای حساب اصلی با READ+TRADE و مرز واقعی route ارسال سفارش همسو شدند.
- `AGENTS.md`: مجوز توسعه اتصال اصلی READ+TRADE و استثنای نمایش IP در راهنمای کاربر ثبت شد؛ WITHDRAW/انتقال وجه ممنوع باقی ماند.
- `AI_HANDOFF_MASTER_FA.md`: چک‌لیست‌های تحلیل/کش، بازار/حسابداری و UI با شواهد کد به‌روز شدند؛ موارد Runtime و Browser E2E باز ماندند.

### چک‌لیست‌های باقی‌مانده
- [ ] Issue #17: اثبات end-to-end Quote Exit/Stop Loss در Runtime؛ Issue باز بماند.
- [ ] WebSocket: fairness/rotation برای بیش از سقف ۲۰۰ نماد dynamic subscription؛ همه موقعیت‌ها هنوز تضمین subscription ندارند.
- [ ] Race هم‌زمان خروج دستی با Quote/Candle و persistence نهایی به تست صریح نیاز دارد.
- [ ] مدل زمان‌محور funding/renewal fee و reconciliation هزینه واقعی کامل نیست.
- [ ] اشباع API/DB pool، retry/429 و 504 در Runtime Production هنوز اثبات نشده‌اند.
- [ ] Browser E2E و screenshot واقعی در viewportهای موبایل/دسکتاپ موجود نیست؛ build فرانت‌اند جایگزین این تست‌ها نیست.
- [ ] Main order execution هنوز پیاده‌سازی نشده و مسیر OCO فعلی فقط snapshot/reconciliation است.
- [ ] Branch protection خاموش است؛ انتخاب LICENSE و اسکن کامل Secret در تاریخچه Git باز هستند.
- [ ] بازبینی بصری واقعی UI، اندازه فونت‌ها، حداقل ارتفاع کنترل‌ها و عرض 360px پیش از واگذاری redesign به Gemini انجام شود.

### مواردی که کد/تست دارند اما Runtime ندارند
- تحلیل و کش مشترک `useDataLoop`، SignalCard، TFTable و shared cache: تکمیل در کد و تست.
- محاسبات Decimal، اهرم نیم‌پله‌ای، جداسازی notional/margin، fee/slippage و gate حداقل 0.5 USDT: پوشش کد/تست.
- Worker config و guardهای Paper: کد و تست دارند؛ اجرای واقعی Scheduler/Worker در Production اثبات نشده است.
- هیچ merge، deploy، restart سرور، تغییر env/DB یا سفارش واقعی انجام نشده است.


## پیشرفت مرحله‌ای حساب اصلی — 2026-12-27

- `POST /trading-bot/main/risk-preview` عمق خروج Stop Loss را هم بررسی می‌کند: Long با Bid/فروش و Short با Ask/خرید.
- اندازه سفارش به ۲۰٪ عمق قابل مشاهده هر دو سمت محدود است؛ سقف لغزش خروج اعمال می‌شود و در صورت عمق ناقص، حجم کاهش یافته و هر دو سمت دوباره بررسی می‌شوند. نبود عمق خروج کافی باعث رد پیش‌نمایش می‌شود.
- خروجی موفق شامل VWAP، مقدار پرشدنی، تعداد سطوح و قیمت محدود خروج است. `exit_depth_checked=true`؛ اما `final_risk_checked=false` و `ready_for_manual_review=false` باقی مانده‌اند.
- تست‌های API برای Long، Short و عمق خروج ناکافی اضافه شده‌اند. snapshot دفتر سفارش با timestamp صرافی حداکثر ۸ ثانیه پذیرفته می‌شود؛ snapshot قدیمی‌تر پیش‌نمایش را متوقف می‌کند. CI روی SHA `15c47a94c94b18739dafde86cef0e350afe0a688` با ۶/۶ Job سبز شد؛ Backend Ubuntu/Windows هر دو ۱۴۳۷ passed و ۲ skipped داشتند. سفارش واقعی، merge و deploy انجام نشده‌اند.


## اصلاح وضعیت حساب اصلی — 2026-12-27

- SHA کد: \`99526df393e5350c661aa1f86b1f55d84025fdd4\`؛ CI کامل سبز: Run \`52105974456\` و Graphify \`52105974446\`، هر دو موفق.
- Backend Ubuntu و Windows: هرکدام 1444 passed، 2 skipped، 11 warnings. سایر چهار Job نیز موفق‌اند.
- دقت مقدار/قیمت صرافی، کنترل حداقل تعهدی 0.5 USDT، عمق ورود/خروج و چک‌های نهایی ریسک اضافه شده‌اند؛ در پیش‌نمایش موفق، \`final_risk_checked=true\` و \`ready_for_manual_review=true\` است.
- آماده‌سازی سفارش توکن تأیید یک‌بارمصرف سه‌دقیقه‌ای می‌سازد. مسیر تأیید، snapshot را دوباره بررسی و state را به \`confirmed\` تغییر می‌دهد؛ تأیید به‌تنهایی مجوز اجرا نیست.
- مسیر ارسال سفارش و نصب خودکار OCO هنوز به API/worker متصل نشده‌اند. تست‌های Worker/Stop Loss موجود در CI موفق‌اند، اما اجرای واقعی Scheduler/Worker روی سرور اثبات نشده است.
- PR #18 همچنان Open و Draft با base \`feature/trading-bot-nobitex-v1\` است؛ Issue #17 باز است. هیچ merge/deploy، تغییر سرور یا سفارش واقعی انجام نشده است.

## 2026-12-27 — اجرای چهار مرحله اول پایداری ربات
- انتخاب روش ورود در UI اکنون یک انتخاب وضعیت‌دار است: گزینه فعال `aria-pressed` دارد و غیرفعال می‌شود؛ قفل درخواست درون‌پرواسه از ارسال دوباره جلوگیری می‌کند.
- API ورود خودکار در درخواست تکراریِ هم‌وضعیت، بدون تغییر `updated_at` و بدون رویداد audit تازه پاسخ می‌دهد؛ تغییر واقعی همچنان ثبت و ممیزی می‌شود.
- کارت‌های تنظیمات دمو و اصلی از توکن‌های مشترک سطح، حاشیه و شعاع استفاده می‌کنند؛ تفاوت فیلدها و قفل اجرای اصلی حفظ می‌شود.
- Scheduler در فایل وضعیت مشترک، زمان آخرین تکمیل هر چرخه مدیریت موقعیت، خروج Quote، AutoEntry و اسکن فرصت را ثبت می‌کند. گزارش مدیر وضعیت سالم/غیرفعال/در انتظار/قدیمی/خطا را از heartbeat و زمان واقعی آخرین تکمیل محاسبه می‌کند؛ فلگ env به‌تنهایی سلامت Worker محسوب نمی‌شود.
- تست‌های موجود موتور ورود خودکار و مسیرهای کندلی/Quote Stop Loss حفظ شده‌اند؛ تست‌های جدید idempotency و گزارش سلامت Worker به CI افزوده شده‌اند.
- اثبات Runtime روی Production، بازیابی واقعی WebSocket و اجرای زنده Stop Loss همچنان نیازمند مجوز و بررسی مستقل سرور است؛ این تغییرات به‌تنهایی چنین اثباتی نیستند.

- گزارش مدیر اکنون نتیجه آخرین چرخه مدیریت موقعیت‌های Paper را نیز نمایش می‌دهد: زمان چرخه، نشست‌ها و موقعیت‌های دیده‌شده، تعداد کندل‌های پردازش‌شده، چرخه‌های بدون کندل تازه، موقعیت‌های بسته‌شده و خطاها. شمارنده‌ها فقط از فهرست مجاز و بدون اطلاعات محرمانه در status file ذخیره می‌شوند؛ این گزارش وضعیت Runtime را پس از اجرای واقعی نشان می‌دهد و CI به‌تنهایی اجرای Worker را اثبات نمی‌کند.


## 2026-12-27 — پایش چرخه Quote Exit
- چرخه `trading_bot_paper_quote_exit_manager` پس از پردازش، آمار محدود و غیرحساس را با همان writer اتمیک status file ذخیره می‌کند؛ خطای پیش از دریافت آمار نیز با شمارنده خطای چرخه ثبت می‌شود.
- پنل مدیر اکنون نتیجه آخرین پایش لحظه‌ای حد سود و ضرر را جدا از مدیریت کندلی نشان می‌دهد: نشست/موقعیت، نماد فعال و متصل، overflow، Fill و خروج، partial stop/TP، quote/trade قدیمی، عمق ناکافی، stop latch، ابهام، تکراری و خطا.
- تست‌های persistence و API exposure برای Quote Worker اضافه شده‌اند. آمار تا اجرای واقعی چرخه در Runtime خالی می‌ماند؛ هیچ ادعای تأیید Stop Loss زنده یا recovery واقعی WebSocket مطرح نیست.


## شواهد fairness اشتراک WebSocket — 2026-12-27
- بررسی HEAD نشان داد `core/nobitex_ws.py::set_nobitex_ws_symbols` از cursor چرخشی برای انتخاب صفحات حداکثر ۲۰۰ نمادی استفاده می‌کند؛ صفحه کوتاه انتهایی حفظ و cursor پس از رسیدن به انتها wrap می‌شود.
- تست‌های `test_dynamic_ws_symbol_universe_rotates_fairly_across_bounded_pages` و `test_dynamic_ws_symbol_rotation_resets_when_universe_fits_capacity` در `tests/test_nobitex_ws_quote_freshness.py` این رفتار را پوشش می‌دهند.
- این نتیجه فقط fairness انتخاب subscription در کد را اثبات می‌کند؛ همه نمادها هم‌زمان subscribe نمی‌شوند و recovery واقعی پس از reconnect هنوز نیازمند اثبات Runtime است.


## 2026-12-27 — ایمنی AutoEntry و جلوگیری از overwrite هم‌زمان
- مقدار پیش‌فرض `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED` در Scheduler و `.env.example` به `false` اصلاح شد؛ job ورود خودکار فقط با opt-in صریح deployment زمان‌بندی می‌شود. مدیریت موقعیت‌های باز مستقل و فعال باقی می‌ماند.
- تست `test_paper_auto_entry_worker_requires_explicit_environment_opt_in` حالت متغیر unset، false و true را پوشش می‌دهد.
- مسیر persistence پیش از نوشتن، `expected_updated_at` را زیر قفل ردیف کنترل می‌کند. تست `test_quote_exit_cannot_overwrite_position_changed_by_concurrent_close` اثبات می‌کند Quote stale پس از تغییر موقعیت توسط close نمی‌تواند state جدیدتر را overwrite کند.
- تست `test_dynamic_paper_symbols_are_resubscribed_after_terminal_ws_reconnect` بازسازی subscription نماد فعال پس از reconnect نهایی را در یک سناریوی کنترل‌شده بررسی می‌کند؛ این تست جایگزین مشاهده Runtime واقعی نیست.


## اعتبارسنجی نهایی GitHub Actions — 2026-12-27
- آخرین SHA کد: `44973ec0b40c490f737ca829e9f8382d19d6d276`.
- Trading bot foundation validation: [Run 52120446161](https://github.com/a3mun/Trademun/actions/runs/52120446161) موفق، ۶/۶ Job سبز.
- Backend در Ubuntu و Windows: هرکدام ۱۴۷۰ passed، ۲ skipped و ۱۴ warning. دو تست PostgreSQL در مجموعه کامل Backend به‌علت نبودن URL اختصاصی skip شدند؛ Job مستقل Shared-cache PostgreSQL Integration موفق شد.
- Frontend build، Signal Analytics، Deployment Audit و Shared-cache PostgreSQL Integration موفق شدند.
- Graphify: [Run 52120446244](https://github.com/a3mun/Trademun/actions/runs/52120446244) موفق.
- PR #18 همچنان Open و Draft با base `feature/trading-bot-nobitex-v1` و head برابر همین SHA کد است؛ هیچ merge/deploy انجام نشده است.


## اصلاح مسیر Quote Exit نوبیتکس — 2026-12-28
- دریافت اولیه و بازیابی دفتر سفارش موقعیت‌های باز از `GET /v3/orderbook/all` اضافه شد؛ یک درخواست تجمیعی با حداقل فاصله پنج‌ثانیه‌ای و timeout محدود برای همه نمادهای فعال.
- زمان `lastUpdate` صرافی حفظ می‌شود؛ timestamp محلی جایگزین زمان صرافی نمی‌شود و شرط تازگی پنج‌ثانیه‌ای تغییر نکرده است.
- داده REST و WebSocket با timestamp صرافی مقایسه می‌شوند؛ داده قدیمی رد می‌شود و در timestamp برابر WebSocket اولویت دارد.
- پیام ناقص/نامعتبر/متقاطع کش آخرین دفتر سفارش معتبر را پاک نمی‌کند.
- ack واقعی کانال‌های OrderBook و Trades، اولین انتشار OrderBook و منبع انتقال REST/WS ثبت می‌شوند.
- علت نبود Quote در رویداد و scheduler_status تفکیک می‌شود. هیچ سفارش واقعی، برداشت، انتقال وجه، Merge یا Deploy انجام نشده است.
## Demo SL/TP Exit Audit Batch (`e5a05c0` -> `bd053a0`)
- Starting HEAD: `e5a05c0`; latest green CI code SHA: `bd053a0` (PR #18 OPEN & DRAFT against `feature/trading-bot-nobitex-v1`).
- Confirmed & fixed bugs:
  1. `services/trading_bot_paper_orderbook.py` (`e18a8e1`, `1b5e4c5`): in `evaluate_nobitex_quote_exit()` TP loop, when an earlier touched TP leg has `depth.filled_quantity <= ZERO` at `limit_price=target`, it now records `blocked_decision` and continues checking higher-index TPs that may already be hit with executable depth (instead of returning immediately as blocked).
  2. `services/trading_bot_paper_worker.py` (`7694e8f`, `d45eac5`): in `_select_quote_worker_sessions()`, scoped calls (`session_ids is not None`) no longer mutate the process-global `_quote_worker_session_cursor`, preventing round-robin skipping/starvation of other open Demo sessions.
  3. `tests/test_trading_bot_paper_exit_fixes.py` (`9e7c0eb`, `bd053a0`): 4 regression tests verifying TP1 empty-depth fallback to TP2, Long/Short SL execution, scoped cursor isolation, and the deliberate `_can_final_tp_settle_remaining` contract.
- Deliberate fail-closed design findings (documented, NOT weakened — verified by existing contract tests in CI `#6413`):
  - `paper_market_data_gap_detected` in `process_open_paper_positions()` (`test_worker_fails_closed_on_gap_in_catchup_batch`).
  - `len(pending) < 2` in `_can_final_tp_settle_remaining()` (`test_margin_partial_tp_respects_minimum_but_final_settlement_is_exempt`).
  - `book_age < 0` / future exchange timestamp rejection (`test_rest_orderbook_fails_closed_on_future_exchange_timestamp`, `test_nobitex_quote_rejects_future_websocket_timestamp_and_uses_rest`).
  - Simultaneous SL+TP `ambiguous=True` skip (no close/no latch) and `position.stop_triggered` pausing candle OHLC until depth fill or expiry.
- Priority 2 finding (`services/trading_bot_paper_auto_worker.py`): does not itself compute net R:R after fees (`0.13% * 2 = 0.26%`), slippage, or wide-spread blocks; delegates execution/validation to `create_confirmed_paper_entry()` in `services/trading_bot_paper_entry.py` and only checks `paper_execution_costs` confirmation.
- Exact CI on `bd053a0` (**8 / 8 passed**):
  - `Trading bot foundation validation #6416` (Run ID `52382594159`, Success, `4m 32s`): `signal-analytics-tests` `744/0/0`, `full-backend-tests` (Ubuntu/Windows/Py3.14) `1540/0/6`, `shared-cache-postgres-integration` `6/0/0` (`29/29` tables restored), `frontend-build` Success, `deployment-audit-script` `11/0/0`.
  - `Graphify project knowledge map #2725` (Run ID `52382594066`, Success, `41s`).
  - Exact 6 skipped tests in `full-backend-tests`: PostgreSQL integration URL not configured (`test_payment_zibal_postgres.py:15` [1], `test_trading_bot_paper_worker_postgres.py:29` [1], `:295` [2], `test_trading_bot_shared_analysis_cache_postgres.py:23` [1], `:100` [1]).
- `Issue #17` remains honestly marked **`نیازمند Runtime`** until confirmed on live Demo.
## Local Startup, Fee-Trap Guard & Main/Live Readiness Batch (`7089489` -> `508a571`)

- Starting HEAD: `7089489`; latest green CI code SHA: `508a571` (PR #18 OPEN & DRAFT against `feature/trading-bot-nobitex-v1`).
- Commits in this batch:
  - `84dc8a5` (`services/trading_bot_paper_auto_worker.py`): added `"paper_tp_ladder_net_reward_not_positive"` to `candidate_specific_blocks` so fee-trapped candidates are skipped cleanly instead of aborting the entire scan loop.
  - `53e2618` (`scripts/dev/start-local.ps1`): switched `Start-ConsoleWindow` to `-EncodedCommand` (UTF-16LE Base64) for safe handling of Windows paths with spaces (e.g. `C:\Users\asemu\Desktop\TradeYar Asemun`) and set `$env:NEXT_PUBLIC_API_URL='http://127.0.0.1:8001'` before `npm run dev` (matching the API port `8001` instead of `useDataLoop.ts` default `8000`).
  - `508a571` (`tests/test_paper_fee_trap_guard.py`): 3 unit tests verifying `weighted_net_rr()` positive vs fee-trap (`0.13%` round-trip) rejection and auto-worker `candidate_specific_blocks` inclusion.
- Local API/Worker startup note: `api/main.py` does NOT start `scheduler_worker` in `lifespan`; running only `uvicorn` leaves `paper_quote_exit_manager` and `paper_position_manager` stopped locally. Always run `scripts/dev/start-local.ps1` (or start API on `8001`, `.venv\Scripts\python.exe -m api.scheduler_worker`, and frontend with `NEXT_PUBLIC_API_URL=http://127.0.0.1:8001`).
- Main/Live hard locks verified unchanged in `services/trading_bot_main_settings.py` and `services/trading_bot_main_preflight.py`: `mode="semi_auto"`, `manual_approval_required=True`, `live_orders_enabled=False`, `withdrawals_enabled=False`, `execution_authorized=False`.
- Exact CI on `508a571` (**8 / 8 passed**):
  - `Trading bot foundation validation #6420` (Run ID `52391574922`, Success, `5m 1s`): `signal-analytics-tests` `744/0/0`, `full-backend-tests` (Ubuntu/Windows/Py3.14) `1543/0/6`, `shared-cache-postgres-integration` `6/0/0`, `frontend-build` Success, `deployment-audit-script` `11/0/0`.
  - `Graphify project knowledge map #2728` (Run ID `52391574833`, Success, `33s`).
  - Exact 6 skipped tests in `full-backend-tests`: PostgreSQL integration URL not configured (`tests/test_payment_zibal_postgres.py:15` [1], `tests/test_trading_bot_paper_worker_postgres.py:29` [1], `:295` [2], `tests/test_trading_bot_shared_analysis_cache_postgres.py:23` [1], `:100` [1]).
## Demo Observability & Main/Live Hard-Lock Tests Batch (`bfbea04` -> `673ce24`)

- Starting HEAD: `bfbea04`; latest green CI code SHA: `673ce24` (PR #18 OPEN & DRAFT against `feature/trading-bot-nobitex-v1`).
- Verified Demo exit observability (`api/scheduler_worker.py`): `write_worker_cycle_stats()` already persists structured diagnostics in `data/scheduler_status.json` under `worker_jobs["trading_bot_paper_quote_exit_manager"]["last_cycle_stats"]` (`stale_quote_missing_book`, `stale_quote_missing_timestamp`, `stale_quote_future_timestamp`, `stale_quote_stale_book`, `stale_quote_invalid_depth`, `stale_quote_invalid_book`, `ambiguous`, `ambiguous_intrabar`, `blocked`, `blocked_depth`, `stop_latches`, `rest_orderbook_refresh_updated`, `rest_orderbook_refresh_failures`) plus `last_quote_observed_at`.
- New commit `673ce24` (`tests/test_trading_bot_main_locks.py`): 4 tests (6 parametrized cases) proving `normalize_main_trading_settings()` and `build_main_account_preflight()` fail closed and cannot bypass `mode="semi_auto"`, `manual_approval_required=True`, `live_orders_enabled=False`, `withdrawals_enabled=False`, `execution_authorized=False`, `live_order_submitted=False`, or `funds_reserved=False` even with `is_admin=True`.
- Exact CI on `673ce24` (**8 / 8 passed**):
  - `Trading bot foundation validation #6422` (Run ID `52395285852`, Success, `4m 14s`): `signal-analytics-tests` `744/0/0`, `full-backend-tests` (Ubuntu/Windows/Py3.14) `1549/0/6`, `shared-cache-postgres-integration` Success, `frontend-build` Success (incl. Lighthouse audit), `deployment-audit-script` Success.
  - `Graphify project knowledge map #2730` (Run ID `52395285874`, Success, `39s`).
  - Exact 6 skipped tests in `full-backend-tests`: PostgreSQL integration URL not configured (`tests/test_payment_zibal_postgres.py:15` [1], `tests/test_trading_bot_paper_worker_postgres.py:29` [1], `:295` [2], `tests/test_trading_bot_shared_analysis_cache_postgres.py:23` [1], `:100` [1]).

## Live Log Diagnostics & Frontend GET Dedupe Batch (`8dbe0f0` -> `c148a92`)

- Starting HEAD: `8dbe0f0`; latest green CI code SHA: `c148a92` (PR #18 OPEN & DRAFT against `feature/trading-bot-nobitex-v1`).
- Confirmed live wins from user's local log on `8dbe0f02`: Forex loaded all 6 timeframes in ~0.8s (`01:49:45.346`–`01:49:46.167`), and DB pool stayed clean (`size=5 checked_in=5 checked_out=0 overflow=0`).
- Root cause #1 (`Nobitex WS quote rejected as stale/invalid (ticker=BTC-USD, age_seconds=0.096)` -> `53.956`):
  - `core/nobitex_ws.py` `get_nobitex_price_snapshot()` sets `observed_at` from `book_observed_at` when no trade arrived yet, leaving `price=None`, `price_observed_at=None`, and `timestamp_source="exchange_last_update"`.
  - `services/data_service.py` fell back to book timestamp/source so it logged the book's fresh `0.096s` age while rejecting on `price <= 0` and `price_timestamp_source != "exchange_trade_time"`.
  - Note: `services/trading_bot_paper_worker.py` uses `get_nobitex_execution_snapshot()` (orderbook timestamp), so this display-quote trade-time check does not block Demo SL/TP quote exits.
  - Fix (`4a9d019` + `c148a92`): classified exact `reason=` (`missing_price`, `missing_trade_timestamp`, `wrong_timestamp_source`, `future_timestamp`, `stale_trade`) and added 30s per-`(ticker, reason)` log rate-limiting via `_log_nobitex_ws_reject()`. Valid-quote contract untouched.
- Root cause #2 (duplicate frontend GET bursts on `/trading-bot` and home load):
  - `frontend/src/lib/api.ts` had no in-flight GET request deduplication.
  - Fix (`98e8a07`): wrapped `api.get` with an in-flight `Promise` deduplicator (`inFlightGets`, skipping calls with custom `signal` or non-JSON `responseType`), cleaning up immediately in `finally`.
- New tests (`bfb527a`, `tests/test_nobitex_ws_reject_logging.py`): 2 unit tests verifying rate-limiting per `(ticker, reason)` and `reason=missing_price` classification.
- Exact CI on `c148a92` (**8 / 8 passed**):
  - `Trading bot foundation validation #6427` (Run ID `52400579977`, Success, `4m 10s`): `signal-analytics-tests` `744/0/0`, `full-backend-tests` (Ubuntu/Windows/Py3.14) `1551/0/6`, `shared-cache-postgres-integration` Success, `frontend-build` Success (incl. lint, build & Lighthouse), `deployment-audit-script` Success.
  - `Graphify project knowledge map #2735` (Run ID `52400580037`, Success, `32s`).
- Honest open items: `Issue #17` (live runtime SL proof), live `pg_stat_activity` check, per-user Main admin-approval DB schema design, and PR #18 merge conflicts.
## Screenshot UI Fixes & Activity Log Batch (`99e3b99` -> `cc613e7`)

- Starting HEAD: `99e3b99`; latest green CI code SHA: `cc613e7` (PR #18 OPEN & DRAFT against `feature/trading-bot-nobitex-v1`).
- New commits:
  - `3428b33` (`frontend/src/components/layout/Footer.tsx`): added `onError` state fallback (`اینماد`) when `trustseal.enamad.ir` fails to load on localhost so no broken `<img>` icon appears.
  - `cc613e7` (`frontend/src/components/trading-bot/TradingBotPanel.tsx`):
    - Settings bottom grid (`lines ~4003–4079`): added `items-start` and bumped `gap-2` -> `gap-3` on both the 2-column top grid and the 3-column `costs` grid.
    - Overview `موقعیت‌های باز دمو` cards (`lines ~3000–3002`): changed `px-3 py-2` -> `p-3`, `items-end` -> `items-start`, and fixed RTL ordering by wrapping only the numeric USDT amount in `<span className="font-mono" dir="ltr">`.
    - Activity Log labels (`lines ~4582–4594`): split `quote_data_quality` by `event.payload?.issue` (`executable_orderbook_unavailable` vs `last_trade_unavailable_or_stale`) and added Persian titles for `paper_execution_costs_updated`, `paper_auto_entry_disabled`, `paper_entry_blocked`, and `paper_settings_updated`.
- Concurrent positions slider (`7`): `services/trading_bot_paper_risk.py` hard-caps `max_concurrent_positions` at `10` (default param `5`), and `TradingBotPanel.tsx` clamps the slider max to `Math.max(1, Math.min(10, Number(payload.max_allowed_concurrent_positions) || 5))`.
- Local 3-process run reminder: running only `uvicorn api.main:app --reload --port 8001` leaves `scheduler_worker` stopped (all 3 worker badges show `بدون چرخه تازه` and open positions past SL such as `XRPUSDT` do not auto-close locally). Always run `scripts/dev/start-local.ps1` or start `api`, `python -m api.scheduler_worker`, and `frontend` (`NEXT_PUBLIC_API_URL=http://127.0.0.1:8001`).
- Exact CI on `cc613e7` (**8 / 8 passed**):
  - `Trading bot foundation validation #6430` (Run ID `52405211290`, Success, `4m 52s`): `signal-analytics-tests` `744/0/0`, `full-backend-tests` (Ubuntu/Windows/Py3.14) `1551/0/6`, `shared-cache-postgres-integration` `6/0/0`, `frontend-build` Success (incl. Lighthouse), `deployment-audit-script` `11/0/0`.
  - `Graphify project knowledge map #2738` (Run ID `52405213112`, Success, `37s`).
## Local SL Closure Confirmation & Scheduler Observability Batch (`8ac0369` -> `c63f59e`)
- Starting HEAD: `8ac0369`; latest green CI code SHA: `c63f59e` (PR #18 OPEN & DRAFT against `feature/trading-bot-nobitex-v1`).
- Live local milestone confirmed by user on `8ac0369`: running `python -m api.scheduler_worker` alongside `uvicorn api.main:app --reload --port 8001` switched `خروج لحظه‌ای` to `در حال اجرا` (`13:11:55`) and **closed Stop Loss positions live locally**! (Note: `Issue #17` server/production proof remains honestly open.)
- New commits:
  - `f51360d` + `52210a1` (`api/scheduler_worker.py`):
  - - Added optional `last_error: str | None = None` to `write_worker_cycle_stats(...)`, storing safe compact `last_cycle_error` (max 120 chars, no tracebacks/secrets) on error and clearing to `None` on success.
    - Passed `daily_baseline_errors` / `position_cycle_errors` from `run_paper_position_management()` and `auto_entry_cycle_errors` / exception class name from `run_paper_auto_entry_cycle()`.
    - Configured `next_run_time=datetime.now(timezone.utc) + timedelta(seconds=15)` on `trading_bot_paper_auto_entry` so `ورود خودکار سرور` runs ~15s after startup instead of waiting 5 full minutes.
    - `00c1485` + `c63f59e` (`tests/test_scheduler_worker_logging.py`): added 2 unit tests (`test_write_worker_cycle_stats_persists_and_clears_safe_last_cycle_error` and `test_auto_entry_job_registers_initial_next_run_time`).
    - Exact CI on `c63f59e` (**8 / 8 passed**):
    - `Trading bot foundation validation #6438` (Run ID `52501348611`, Success, `4m 33s`): `signal-analytics-tests` `746/0/0` (`738` + `8`), `full-backend-tests` (Ubuntu/Windows/Py3.14) `1555/0/6`, `shared-cache-postgres-integration` `6/0/0`, `frontend-build` Success, `deployment-audit-script` `11/0/0`.
    - `Graphify project knowledge map #2746` (Run ID `52501348638`, Success, `28s`).


## UI موبایل، موقعیت‌های خارجی و بررسی اجرای حساب اصلی — 2026-12-30

- آخرین HEAD کد پیش از همگام‌سازی مستندات: `d3742a5288889c452c8634232c05c5431c4d42f5`؛ commit همگام‌سازی همین handoff: `cf556f894d0a8568af381b1029e1f6c0208e159f`؛ شاخه مجاز `fix/paper-quote-exit-local-worker`؛ PR #18 همچنان OPEN و DRAFT روی base قبلی خود است. هیچ Merge، retarget یا Deploy انجام نشده است.
- UI:
  - در `TradingBotPanel.tsx` برای موقعیت‌های خارجی نوبیتکس، انتخاب مستقل نمایش «کارت‌ها / جدول» در همه اندازه‌ها اضافه شد؛ انتخاب دیگر صرفاً با breakpoint موبایل/دسکتاپ تعیین نمی‌شود.
  - دکمه «بررسی شرایط بستن» به هر موقعیت اضافه شد. مودال جزئیات موقعیت، سود/زیان محقق‌نشده اعلامی صرافی، اهرم، وثیقه، تعهد، قیمت‌ها، لیکوییدیشن و هزینه تمدید را نشان می‌دهد.
  - مودال تأیید دوم تصریح می‌کند موقعیت خارج از تریدمون باز شده و عملیات بستن در نوبیتکس واقعی و غیرقابل برگشت است.
  - **ارسال بستن عمداً غیرفعال است**؛ هنوز endpoint پیش‌نمایش امن برای مقدار قابل تسویه و قیمت اجرایی تازه ساخته نشده است. handler ناقص ارسال مستقیم حذف شده تا UI نتواند درخواست ناقص بفرستد.
  - دلیل فنی: مستند رسمی Nobitex برای `POST /positions/{id}/close` هر دو فیلد `amount` و `price` را الزامی می‌داند. قبل از فعال‌سازی باید snapshot تازه موقعیت، `liabilityInOrder` و `assetInOrder`، مقدار آزاد، tick بازار، دفتر سفارش تازه، عمق قابل اجرا و هزینه خروج سمت سرور محاسبه و در زمان تأیید دوباره اعتبارسنجی شوند. صرفاً استفاده از `markPrice` یا PnL اعلامی برای ارسال سفارش امن نیست.
  - تنظیمات موبایل: سربرگ صفحه اصلی به چیدمان عمودی در موبایل تغییر کرد و انتخاب نوع تخصیص سرمایه در عرض کم صفحه واضح‌تر شد. این مرحله بازنگری کامل همه کنترل‌های تنظیمات نیست؛ بعد از Build باید در مرورگر موبایل بررسی شود.
  - وضعیت حساب اصلی دیگر به‌صورت ثابت «فقط‌خواندنی» نمایش داده نمی‌شود؛ متن وضعیت از `main/gate-status` و فلگ‌های واقعی پاسخ پیروی می‌کند. توضیحات قدیمی گزارش و کیف‌پول نیز اصلاح شد تا موقعیت‌های دستی/خارجی را با عملکرد ربات اشتباه نگیرد.
- Scheduler:
  - `docker-compose.yml` سرویس مستقل `scheduler` را با `restart: unless-stopped` و فرمان `python -m api.scheduler_worker` تعریف می‌کند. روی سرور پس از Deploy/بالاآمدن Compose، اجرای Worker به‌صورت خودکار است؛ کاربر نباید آن فرمان را در SSH دستی اجرا کند. این فایل به‌تنهایی اثبات نمی‌کند Scheduler فعلی Production در حال اجراست؛ وضعیت کانتینر و heartbeat سرور هنوز فقط‌خواندنی بررسی نشده است.
  - API و Scheduler از image مشترک `trademun-backend:latest` استفاده می‌کنند و طبق `AGENTS.md` در Deploy باید با هم به‌روزرسانی و image ID آن‌ها تطبیق داده شود.
- سیاست فلگ `TRADEMUN_LIVE_SEMI_AUTO_ENABLED=true` در `load_main_manual_gate_policy_from_env`:
  - `execution_authorized=true`, `live_orders_enabled=true`, `manual_approval_required=true`, `withdrawals_enabled=false`.
  - در عین حال `allow_all_subscribers=true`, `allow_all_settings_symbols=true`, و `max_margin_per_order=None` می‌شود. دسترسی API همچنان از dependency اشتراک ربات عبور می‌کند و تنظیمات ریسک هر کاربر/preflight پابرجاست؛ بااین‌حال سقف سراسری مارجین هر سفارش در این policy وجود ندارد. این دامنه باید تصمیم آگاهانه مالک باشد و نباید بی‌صدا محدودتر یا گسترده‌تر شود.
  - env لوکال کاربر هیچ تغییری در Production ایجاد نمی‌کند.
- اعتبارسنجی:
  - آخرین CI سبز شناخته‌شده روی SHA قبلی `bd4ac7c49e0fae47399f858eab5f609b74951090` است (Run IDهای `52653545384` و `52653545385`). برای commitهای این batch تا HEAD `d3742a5`، GitHub Actions run جدیدی از ابزار اتصال برنگشته است؛ بنابراین lint/build/test این تغییرات هنوز تأیید نشده‌اند. هیچ تست یا build محلی اجرا نشده است.
- گام‌های باز:
  1. بررسی علت عدم trigger شدن GitHub Actions برای HEAD جدید و اجرای validation فقط از GitHub Actions.
  2. تکمیل server-side close preview/quote برای موقعیت خارجی با مقدار آزاد و عمق واقعی، و revalidation دقیق در لحظه تأیید؛ تا آن زمان ارسال بستن خاموش بماند.
  3. بررسی responsive همه بخش‌های تنظیمات و وضعیت ربات در viewport موبایل پس از Build.
  4. بررسی فقط‌خواندنی heartbeat و image ID سرویس Scheduler در Production، فقط با دستور صریح مالک.
  5. بازبینی سیاست سقف سراسری سفارش اصلی و allowlist؛ هیچ تغییر Production یا سفارش واقعی برای تست انجام نشود.

## مرحله ۱۱: کارت‌های فشرده موقعیت خارجی و پیش‌نمایش خروج با قیمت دفتر سفارش

- **کامیت‌های پیاده‌سازی:** `58a6e4c`، `5f6c212`، `228809f`، `30cdbf2`، `f4aae34`، `01df6ce`، `79b9786`، `a73a3fd` و `6297b90`.
- کارت‌های موقعیت خارجی در تب معاملات به شبکه دو ستونه از موبایل، سه‌ستونه در عرض متوسط و چهار/پنج‌ستونه در دسکتاپ تبدیل شدند؛ padding و برچسب‌های هدر فشرده شده‌اند.
- جدول موقعیت‌های خارجی بدون ستون عملیات باقی مانده است؛ اقدام بستن فقط در کارت‌ها نمایش داده می‌شود.
- مودال بستن اکنون `GET /trading-bot/main/positions/{position_id}/close-preview` را فراخوانی می‌کند و قیمت Limit خروج را از بهترین سمت مقابل دفتر سفارش عمومی نوبیتکس می‌گیرد: برای موقعیت Long بهترین Bid و برای Short بهترین Ask.
- پیش‌نمایش فقط وقتی صادر می‌شود که Position API معتبر و کامل باشد، موقعیت هنوز باز باشد، بازار USDT پشتیبانی شود، دفتر سفارش دارای زمان صرافی و حداکثر ۸ ثانیه عمر باشد، و حجم کل در همان سطح بهترین قیمت موجود باشد.
- مقدار خروج از `liability` با دقت ۱۰ رقم اعشار محاسبه می‌شود. اگر `liabilityInOrder` یا `assetInOrder` نشان دهد سفارش دیگری بخشی از موقعیت را رزرو کرده، خروج کامل متوقف می‌شود تا سفارش‌های هم‌پوشان ساخته نشوند.
- `POST /trading-bot/main/close-position` دوباره Position و دفتر سفارش را تازه‌خوانی می‌کند و فقط وقتی همان قیمت و مقدار پیش‌نمایش هنوز معتبر باشند سفارش Limit خروج را با همان قیمت ارسال می‌کند. در صورت تغییر قیمت/مقدار، درخواست با 409 رد می‌شود و کاربر باید پیش‌نمایش تازه بگیرد.
- تأیید دوم صریح برای موقعیت خارج از تریدمون حفظ شده است. این مسیر هیچ برداشت یا انتقال وجهی انجام نمی‌دهد و auto-retry ندارد.
- **قفل اجرایی مهم:** این commitها مسیر را در کد آماده می‌کنند، اما مجوز سراسری سفارش واقعی همچنان باید در محیط مجاز فعال باشد و CI/بازبینی نهایی هنوز لازم است. عامل توسعه هیچ سفارش واقعی ارسال نکرده است.
- تست‌های Mock/Contract برای دریافت قیمت بدون سفارش، استفاده از قیمت/مقدار دقیق quote، و ردکردن quote تغییرکرده اضافه شده‌اند. نتیجه GitHub Actions باید روی HEAD نهایی بررسی شود؛ تا قبل از سبزشدن CI هیچ ادعای تکمیل نهایی نکنید.
