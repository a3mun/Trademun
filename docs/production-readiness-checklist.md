> **وضعیت معتبر انتشار — 2027-01-02:** نسخه Production روی شاخه `fix/paper-quote-exit-local-worker` و SHA `c64e0f6e49aab0ad656e1ea80648a407298738e3` منتشر شده است. چهار فلگ Paper Position، Paper Auto Entry، Opportunity Scan و Live Semi-Auto در Production فعال‌اند. حساب اصلی فقط با تأیید جداگانه هر سفارش مجاز است؛ برداشت و انتقال وجه غیرفعال‌اند. اجرای واقعی سفارش یا صحت کامل runtime صرفاً با این Deploy اثبات نشده است. مرجع کامل: [گزارش انتشار](RELEASE_STATUS_2027-01-02_FA.md). وضعیت‌های قدیمی‌تر تاریخی‌اند.

# Production Readiness Checklist

**Historical checklist snapshot:** این چک‌لیست ابتدا برای شاخه `feature/trading-bot-nobitex-v1` نوشته شده بود. نسخه Production فعلی در 2027-01-02 روی `fix/paper-quote-exit-local-worker` مستقر شده است. موارد تیک‌نخورده پایین همچنان نیازمند شواهد و بررسی‌اند؛ این فایل به‌تنهایی وضعیت زنده را نشان نمی‌دهد. Merge به `main` هنوز انجام نشده است. مرجع: [گزارش انتشار](RELEASE_STATUS_2027-01-02_FA.md).

## Application and resource pressure

- [x] Throttle authenticated-user `last_seen_at` writes to at most once per user per 60 seconds per API process; keep the database timestamp predicate as a cross-process guard.
- [x] Bound the in-memory last-seen throttle cache to 10,000 entries.
- [x] Bound in-memory rate-limit buckets to 10,000 keys so arbitrary client IPs cannot grow the dictionary without limit.
- [x] Log API RSS and cache sizes every 5 minutes; log database initialization/migration and cache-prewarm durations at startup.
- [x] Reduce `/analyze/multi` rate limit from 500 to 30 requests/minute per client IP.
- [x] Cap concurrent `/analyze/multi` computations at 2 per API process.
- [x] Add a 12 requests/minute limit to `/analyze/multi-stream`.
- [x] Bound aggregate multi-stream analysis concurrency to 6 tasks per API process and cancel queued timeframe tasks when the client disconnects.
- [x] Bound PostgreSQL SQLAlchemy pools per process: pool size 5, overflow 5, 10-second checkout timeout, 30-minute recycle, pre-ping enabled.
- [x] Default API `DEBUG` to false; a weak/default JWT secret now fails startup unless explicitly running with debug enabled.
- [ ] Compare API/Scheduler RSS, CPU, thread count, request latency, and event-loop lag over a sustained observation window. A single CPU/RAM sample is not proof of a leak.
- [ ] Verify production `.env` explicitly sets a strong JWT secret, `DEBUG=false`, and the expected worker flags without displaying secret values.

## Cache architecture and repeated analysis

- [x] Make process-local TTL caches thread-safe, bounded, and LRU-evicted; keep quote/order-book snapshots local and short-lived because their freshness is process/feed-specific.
- [x] Share expensive multi-timeframe, market-only analysis results across API and Scheduler processes through PostgreSQL with advisory-lock single-flight coordination.
- [x] Keep the shared analysis TTL at 10 seconds and key it by analyzer version, source, market, ticker, timeframe set, risk profile, and strategy.
- [x] Rank opportunities by the 50/30/20 volume-weighted TP ladder, not only by the final target; validate each TP tranche against the user's actual two-sided fees and slippage before paper entry.
- [x] Cache core single-timeframe analysis even when optional extras are disabled; keep extras and core results in separate cache namespaces so lightweight bot analysis does not recompute indicators.
- [x] Normalize timeframe-set keys and remove expired multi-timeframe L1 entries on access.
- [ ] Measure PostgreSQL shared-cache hit rate, payload size, lock wait, and query overhead under concurrent API/Scheduler load.
- [ ] Decide whether OHLCV snapshots should also be shared after measuring duplicate exchange requests; do not move live quotes/order-book snapshots into a slow persistent cache.

## Trading workers and market data

- [x] QuoteWorker rotates session batches without updating `updated_at` on every 2-second cycle.
- [x] QuoteWorker's WebSocket subscription universe now includes open positions across all active Nobitex sessions, not just the current 20-session processing batch.
- [x] QuoteWorker cycle metrics now report active symbols, subscribed symbols, and overflow beyond the 200-symbol dynamic subscription cap.
- [x] Evict per-symbol WebSocket quote/order-book caches after both dynamic channels are unsubscribed, preventing historical symbol churn from accumulating in memory.
- [x] CandleWorker records a throttled `worker_skip` event with symbol, timeframe, candle watermark, and `no_new_closed_candles_after_watermark` reason when no new closed candle is available.
- [x] Fresh executable order-book data can trigger stop/target processing independently of a stale last-trade stream.
- [x] Centrifuge reconnect handling uses SDK `state` values and recreates the client only after terminal `disconnected`; transient `connecting` is left to the SDK.
- [ ] Observe live quote age, book age, stale-trade reasons, reconnect count, subscribe/unsubscribe churn, and symbol-universe overflow on the host.
- [ ] Confirm CandleWorker watermark progress and distinguish normal no-new-candle skips from data gaps or stale candles.
- [ ] Confirm active symbol count remains within the 200-symbol dynamic WebSocket subscription cap. If it exceeds the cap, design a fair bounded rotation before increasing the limit.

## Tehran low-traffic maintenance window

- [x] Schedule disposable shared-cache cleanup at 03:20 Asia/Tehran; daily compressed backup remains at 04:30.
- [x] Retain expired opportunity-cache event rows for no more than 6 hours; analysis result cache TTL remains 10 seconds.
- [x] Avoid per-request DELETE queries for expired cache rows; prune them in one batch during the nightly window.
- [ ] Observe maintenance duration, rows removed, database lock waits, and backup overlap before adding heavier maintenance jobs.
- [ ] Keep live quote/position exits, risk controls, and signal-generation scans running continuously; do not defer safety-critical or market-current work to the night window.

## Request cancellation and analysis

- [x] Add explicit multi-stream rate limiting, aggregate concurrency control, and cleanup of queued tasks after client disconnect.
- [ ] Correlate `context canceled` with client disconnects, reverse-proxy timeouts, request duration, and server exceptions before classifying them as overload.
- [ ] Load-test concurrent `/analyze`, `/analyze/multi`, and `/analyze/multi-stream` requests against the production-sized environment.

## Host and edge security

- [x] API and frontend container ports remain bound to host loopback; PostgreSQL has no published host port in Compose.
- [x] Caddy access logs rotate at 10 MiB, retain 5 files, and expire after 7 days.
- [x] Caddy container stdout/stderr logs are capped at 10 MiB × 3 files.
- [x] Add `scripts/read_only_host_security_audit.sh` to inspect SSH, Fail2ban, firewall, listening sockets, published ports, and container restart/OOM state without modifying the host. Run later from `/opt/trademun` with `bash scripts/read_only_host_security_audit.sh`.
- [ ] On the host, verify SSH key-based access, disable password login only after testing a second session, restrict root login, and validate `sshd -t` before reload.
- [ ] Verify host firewall allows only required SSH, HTTP, and HTTPS access; do not lock out the active management session.
- [ ] Install/configure Fail2ban (or equivalent) for SSH and review bans/alerts.
- [ ] Test direct-IP HTTP/HTTPS behavior and unknown Host headers; verify Caddy is the only public application ingress and API/PostgreSQL remain inaccessible externally.
- [ ] Review Caddy access logs for scan patterns and confirm suspicious requests did not reach application handlers. A 308 response alone does not prove or disprove compromise.

## Database, backups, and operations

- [x] PostgreSQL is configured with `max_connections=50`; API and Scheduler pools are bounded to at most 10 connections each.
- [x] Docker log rotation is configured for PostgreSQL, API, Scheduler, frontend, and Caddy.
- [x] Automated daily compressed backups and 60-day retention are implemented.
- [x] Backup completion logs include archive size and remaining filesystem space.
- [x] Backup directories are restricted to owner-only (0700) and backup archives to owner read/write (0600) on POSIX hosts.
- [ ] Inspect active PostgreSQL connections, lock waits, long-running queries, and connection-pool checkout timeouts during peak load.
- [ ] Verify backup file freshness, size, permissions, and available disk space.
- [ ] Perform a restore test into an isolated database and verify application-level integrity before relying on backups.
- [ ] Review container restart/OOM history, filesystem usage, and scheduler heartbeat after a sustained run.

## Deployment gate

- [ ] Relevant GitHub Actions must pass on the final feature-branch commit.
- [ ] Review all changes and confirm no credentials, withdrawals, wallet transfers, or live-order execution paths were introduced.
- [x] Production deployment was approved and completed on 2027-01-02 at SHA `c64e0f6e49aab0ad656e1ea80648a407298738e3`. This does not authorize merging to `main`; PR #18 remains Draft pending final review.


## Future performance work

- [ ] Rust evaluation is deferred until this branch is approved/merged, demo stability is demonstrated, and Python resource baselines are measured.
- [ ] Follow `docs/future-rust-evaluation-plan.md`; begin with the smallest profiled CPU-bound pure function, not a broad worker or WebSocket rewrite.
- [ ] Require Python/Rust parity, demo shadow comparison, reversible fallback, and measurable end-to-end gains before any rollout.

- [x] Aggregate shared-cache hits/misses, lock wait, DB lookup/write time, compute time, and payload sizes in bounded process-local counters; emit at most one summary per 5-minute window without per-request cache logs.
- [x] Reduce Scheduler RSS log cadence from every 60 seconds to every 5 minutes; heartbeat status writes remain every 60 seconds.


## ممیزی تازگی داده و اعتبار تحلیل — ۲۱ دسامبر ۲۰۲۶

### انجام‌شده در شاخه feature/trading-bot-nobitex-v1
- [x] استخراج زمان واقعی آخرین معامله TSETMC و انتقال is_stale تا API و WebSocket.
- [x] جلوگیری از ورود قیمت کهنه بورس به آخرین کندل موتور تحلیل.
- [x] حذف fallback قیمت قبلی از کارت سیگنال؛ قیمت زنده منقضی‌شده در Provider مرکزی پاک می‌شود.
- [x] زمان‌گذاری کش‌های WebSocket بیت‌پین، والکس، تبدیل و فارکس و رد کردن snapshot منقضی.
- [x] اصلاح تشخیص disconnected در Centrifuge بیت‌پین و والکس با client.state.
- [x] backoff برای قطع عادی WebSocket تبدیل و SignalR فارکس.
- [x] خنثی کردن fallback نامعتبر Supertrend، Bollinger Bands و Williams %R.
- [x] حذف ضریب سشن ثابت و تأییدنشده TSETMC؛ تا اتصال تقویم معتبر ضریب ۱٫۰ اعمال می‌شود.
- [x] بک‌تست فقط کندل‌های کاملاً بسته‌شده تا زمان timeout را بررسی می‌کند.
- [x] نتیجه timeout بدون داده تازه، unknown است و از مخرج نرخ‌های موفقیت حذف می‌شود.
- [x] نمایش confidence به‌عنوان امتیاز تحلیلی، نه احتمال برد؛ وزن سناریو غیرآماری معرفی می‌شود.
- [x] پروتکل راستی‌آزمایی در docs/analysis-validation-protocol.md ثبت شد.
- [x] حذف محاسبه بازگشتی و تکراری اندیکاتورها در مسیر حجم مصنوعی فارکس/CFD.
- [x] بازنویسی اقدام‌های سناریو به شکل مشروط و حذف دستورهای فوری ورود.
- [x] افزودن گزارش تجمیعی زمان چرخه quote، تعداد fresh/stale/missing/error و overrun هر ۵ دقیقه، بدون شناسه کاربر یا نماد.

### موارد باز برای بررسی مستقل؛ فعلاً بدون تغییر استراتژی
- [ ] بررسی معنای find_swing_points؛ الگوریتم فعلی پنجره سمت چپ دارد و ممکن است بیشتر شکست سقف/کف را تشخیص دهد تا پیوت تأییدشده.
- [ ] کالیبراسیون امتیاز تحلیل و وزن سناریو با داده خارج از نمونه؛ تا آن زمان هیچ‌کدام احتمال موفقیت نیستند.
- [ ] تکمیل بک‌تست سود خالص با کارمزد، اسپرد، لغزش، عمق، حداقل سفارش و هزینه تأمین مالی.
- [ ] بررسی ضریب سشن فارکس با تقویم DST-aware؛ پنجره‌های UTC فعلی تقریبی‌اند.
- [ ] اتصال تقویم رسمی بورس تهران با ساعات معاملاتی و تعطیلات معتبر؛ از ساعت ثابت برای اعلام باز/بسته بودن استفاده نشود.
- [ ] روشن‌کردن تفاوت تحلیل زنده مبتنی بر کندل در حال تشکیل با ورود ربات مبتنی بر کندل بسته.
- [ ] تصمیم درباره بازحساب تاریخچه بک‌تست پس از تهیه نسخه پشتیبان و تأیید جداگانه؛ داده‌های بسته‌شده قبلی خودکار بازنویسی نشده‌اند.
- [ ] اجرای دوره مشاهده دمو و مقایسه quote freshness، worker lag، hit-rate کش، CPU/RAM و خطاها در بار هم‌زمان واقعی.
- [ ] بررسی quote_cycle duration/overrun در بار واقعی؛ فقط اگر چرخه ترتیبی از بازه ۱ ثانیه عبور کرد، concurrency محدود و rate-limit-aware طراحی شود.

**وضعیت این چک‌لیست:** جمله‌های محدودیت انتشار بالا/پایین که به rollout اولیه اشاره دارند، snapshot تاریخی‌اند. انتشار Production در 2027-01-02 انجام شده؛ وضعیت جاری و شواهد سرویس‌ها در `RELEASE_STATUS_2027-01-02_FA.md` ثبت شده است. هیچ Merge به `main` انجام نشده است.
