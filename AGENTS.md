# مالک پروژه — محدودیت‌های غیرقابل مذاکره

> **وضعیت معتبر انتشار — 2027-01-02:** نسخه Production روی شاخه `fix/paper-quote-exit-local-worker` و SHA `c64e0f6e49aab0ad656e1ea80648a407298738e3` منتشر شده است. API و سایت HTTP 200، API و PostgreSQL Healthy و Scheduler/Frontend/Caddy در حال اجرا هستند. چهار فلگ Paper Position، Paper Auto Entry، Opportunity Scan و Live Semi-Auto در Production فعال‌اند. حساب اصلی فقط به‌صورت نیمه‌خودکار و با تأیید جداگانه هر سفارش مجاز است؛ برداشت و انتقال وجه غیرفعال‌اند. اجرای واقعی سفارش یا صحت کامل runtime صرفاً با این Deploy اثبات نشده است. جزئیات و مرزهای دقیق در [گزارش انتشار 2027-01-02](docs/RELEASE_STATUS_2027-01-02_FA.md) است. وضعیت‌های قدیمی‌تر پایین این سند، snapshot تاریخی‌اند و نباید بر این وضعیت مقدم شوند.

**قبل از هر کار، `docs/AI_HANDOFF_MASTER_FA.md` را بخوانید.** این فایل مرجع وضعیت جاری تحویل است و بر snapshotهای قدیمی شاخه‌ای در اسناد دیگر مقدم است.

- ممنوع: ساخت/اجرای هر ابزار آزمایشی محلی، نسخه دوم، دیتابیس دوم، QA DB، فایل/پوشه موقت یا تستی. وجود اسکریپت آزمایشی در مخزن مجوز اجرای آن نیست.
- تمام بررسی‌ها و تغییرات فقط در GitHub و روی شاخه کاری فعال مورد تأیید مالک انجام شوند. لوکال موجود فقط برای مشاهده تغییرات است؛ هیچ فایل یا پوشه جدیدی در آن ایجاد نکنید.
- هیچ Worker، Scheduler، API، سرویس یا پردازش موجود را اجرا، متوقف یا restart نکنید مگر با دستور صریح مالک.
- تغییرات محلی و فایل‌های untracked را reset، stash، overwrite، حذف یا جابه‌جا نکنید.
- در محدوده «مجوز اجرای مستقل مرحله بعد» که در 2026-12-28 توسط مالک اعطا شده، پس از بررسی شواهد و تعیین اصلاح لازم، تغییر کد/تست/مستندات را بدون درخواست تأیید مرحله‌ای انجام دهید؛ کارهای مستقل را متوقف نکنید و نتایج را در GitHub ثبت کنید. برای هر تغییر خارج از این دامنه یا هر اقدام ممنوع در قواعد زیر، مجوز جداگانه لازم است.
- هیچ checkout به شاخه تاریخی، branch creation/deletion، reset، rebase، force-push، merge، تغییر `main` یا deploy بدون مجوز صریح مجزا انجام نشود.
- توسعه مسیر حساب اصلی نیمه‌خودکار با مجوزهای API Key برابر `READ` و `TRADE` در دامنه کار است؛ `WITHDRAW` و انتقال وجه هرگز درخواست یا فعال نشوند. مسیر نیمه‌خودکار Production با تأیید مالک فعال شده است؛ هر سفارش واقعی باید تأیید صریح و جداگانه کاربر داشته باشد و تمام preflight، risk، audit، idempotency، Fill/Position reconciliation و OCO guards باید اجرا شوند. هیچ برداشت یا انتقال وجهی مجاز نیست. هیچ سفارش واقعی برای تست/CI ارسال نشود.
- سرور، Production DB، env و سرویس‌های Production خارج از دامنه‌اند.

## وضعیت زنده شاخه — snapshot تاریخی 2026-12-30 (منسوخ؛ به گزارش انتشار 2027-01-02 مراجعه شود)

- مخزن: `a3mun/Trademun`؛ شاخه کاری مجاز: `fix/paper-quote-exit-local-worker`.
- آخرین SHA کد/تست دارای CI سبز در این بازبینی: `459ed5ea204bec70fa0f7e0cfb501844a41e2411`. پس از این SHA، فقط همگام‌سازی مستندات روی همین شاخه انجام شده است؛ HEAD زنده را پیش از هر اقدام مستقیماً از GitHub بخوانید.
- وضعیت قدیمی PR #18 و base قبلی در snapshotهای تاریخی ثبت شده‌اند؛ وضعیت زنده PR را از GitHub بخوانید. مقصد همگام‌سازی فعلی `main` است، اما Merge هنوز مجاز نیست.
- اعتبارسنجی همین HEAD: [Trading bot foundation validation — Run 52734562734](https://github.com/a3mun/Trademun/actions/runs/52734562734)، هر ۷ Job موفق؛ [Graphify — Run 52734562712](https://github.com/a3mun/Trademun/actions/runs/52734562712)، موفق.
- آخرین تغییر کد در این HEAD: اصلاح پارامتر `Request` در ذخیره تنظیمات حساب اصلی و کم‌کردن لاگ روتین بک‌آپ؛ خطای بک‌آپ یک لاگ کوتاه بدون traceback می‌دهد و موفقیت عادی بک‌آپ لاگ پرتکرار ندارد.
- مسیر نیمه‌خودکار حساب اصلی در کد شامل `POST /main/manual-entry` و `POST /main/close-position` است؛ هر دو به فلگ `TRADEMUN_LIVE_SEMI_AUTO_ENABLED` و تأیید دستی وابسته‌اند. فلگ در نبود مقدار صریح فعال، پیش‌فرض خاموش است. فلگ در Production فعال شده است؛ این وضعیت هیچ مجوزی برای دور زدن تأیید جداگانه هر سفارش ایجاد نمی‌کند.
- قفل‌های پایه: `mode="semi_auto"`، `manual_approval_required=true`، `withdrawals_enabled=false`. برداشت و انتقال وجه ممنوع است. پیش از هر سفارش واقعی، مجوز صریح مالک و تأیید جداگانه کاربر لازم است؛ تست CI سفارش واقعی اجرا نمی‌کند.
- Issue #17 همچنان باز است. تست‌های کد و PostgreSQL در CI، اجرای Runtime واقعی Stop Loss، crash/restart ناگهانی و بازیابی واقعی Worker/WebSocket را اثبات نمی‌کنند.
- وضعیت این خط تاریخی است؛ برای وضعیت فعلی سرور و انتشار فقط `docs/RELEASE_STATUS_2027-01-02_FA.md` را مبنا قرار دهید. هیچ Merge به `main` بدون تأیید صریح انجام نشود.
- اعداد تست، جزئیات jobها و هر وضعیت پویا را پیش از استفاده مجدد از GitHub همان SHA بخوانید؛ این snapshot با تغییر HEAD منقضی می‌شود.

## مجوز اجرای مستقل مرحله بعد — 2026-12-28

مالک صریحاً به عامل هوش مصنوعی اجازه داده است که موارد زیر را روی شاخه کاری مجاز، از ابتدا تا انتها بررسی، اصلاح، تست، مستندسازی و Commit کند؛ برای هر فایل یا هر گام کوچک تأیید جداگانه نخواهد.

دامنه مجاز:
1. اصلاح رفتار idempotent دکمه ورود خودکار و تکمیل هماهنگی UI تنظیمات دمو/اصلی.
2. تکمیل بررسی و اصلاح Worker، Scheduler، اسکن، ورود/خروج دمو، Quote Exit و Stop Loss؛ به‌همراه telemetry و تست‌های CI.
3. تکمیل گزارش واقعی وضعیت Worker و خطاهای اجرایی.
4. نگهداری مسیر حساب اصلی در حالت نیمه‌خودکارِ تأییدشده؛ هر سفارش واقعی نیازمند تأیید جداگانه کاربر است. برای تست/CI سفارش واقعی ارسال نشود و هیچ برداشت یا انتقال وجهی مجاز نیست.
5. پاک‌سازی داده‌ها با سیاست دقیق ثبت‌شده در docs/AI_HANDOFF_MASTER_FA.md؛ فقط پیاده‌سازی و تست در کد، نه اجرای حذف روی دیتابیس زنده.
6. اصلاح مسیر پرداخت، وضعیت‌های مبهم، تطبیق مبلغ، idempotency، قفل تراکنش و اعلان مدیر؛ فقط با Mock/Contract tests و بدون تراکنش واقعی.
7. بررسی و به‌روزرسانی وابستگی‌های مصرح در handoff، با تست سازگاری و lockfile.
8. تکمیل بک‌آپ، اعتبارسنجی و تست Restore کنترل‌شده؛ هیچ Restore روی دیتابیس Production انجام نشود.

اختیار اجرایی در این دامنه شامل تغییر فایل‌های Backend/Frontend، تست‌ها، migrationها، GitHub Actions، مستندات و افزودن تست‌های لازم است. Migration فقط روی شاخه و در CI بررسی می‌شود؛ هیچ migration روی Production اجرا نمی‌شود.

الزامات ادامه کار:
- فقط fix/paper-quote-exit-local-worker؛ PR #18 باید Open و Draft بماند؛ برای همگام‌سازی نهایی به `main` آماده شود و بدون تأیید صریح Merge نشود.
- اصلاحات مستقل را می‌توان در چند Commit منطقی ثبت کرد؛ از force-push و بازنویسی تاریخچه استفاده نشود.
- تست و Build فقط در GitHub Actions اجرا شوند؛ موفقیت CI باید برای SHA نهایی تأیید شود.
- اگر یک بخش به مانع برخورد کرد، آن را با شواهد و دلیل ثبت کن و بخش‌های مستقل را ادامه بده.
- سیاست‌های عددی و حذف داده فقط مطابق handoff اجرا شوند؛ هیچ دامنه حذف یا retention جدیدی اختراع نشود.
- هیچ حذف واقعی، پرداخت واقعی، اتصال نوشتنی به حساب اصلی، سفارش واقعی، برداشت، انتقال وجه، اجرای Worker، restart سرویس، Deploy یا تغییر Production انجام نشود.
- هر ادعای تکمیل باید به کد، تست و نتیجه CI همان SHA متکی باشد؛ Runtime فقط با شواهد Runtime اعلام شود.

---

## Mandatory project context and source of truth

Before any repository task, read `docs/AI_HANDOFF_MASTER_FA.md` first, then this `AGENTS.md` and `docs/AI_HANDOFF_CURRENT_FA.md`. For bot work, continue with `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`, `docs/TRADING_BOT_ROADMAP_FA.md`, `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`, and `docs/TRADING_BOT_ACCOUNTING_FA.md`. Verify live GitHub branch/HEAD/PR/Issue/CI before acting. The master handoff is the consolidated navigation and history source; older snapshots are subordinate.

## Knowledge map and automated repository analysis

- Graphify, if used, runs only in GitHub Actions. Never install, invoke, or update Graphify in the owner's local workspace or on Production. The generated `.codex/skills/graphify/SKILL.md` is subordinate to this rule; do not run its local CLI instructions in this repository.
- The `.github/workflows/graphify-project-setup.yml` workflow may build and upload a repository map in CI. Treat its artifact as an optional navigation aid, not a required local step.
- Do not create generated graph files, temporary files, or test artifacts in the owner's local checkout.

## UI/UX design system

- For visual design, accessibility, typography, and responsive work, read the existing Trademun design-system documentation. Do not install or initialize local CLI tools in the owner's workspace.
- Read `docs/UI_UX_DESIGN_SYSTEM.md` before changing UI. That document is the Trademun-specific brand override and source of truth for colors, surfaces, Persian typography, motion limits, RTL, and mobile behavior.
- Preserve the existing component architecture and business logic. Do not introduce a second design system, new animation dependency, decorative blur/glow, or unapproved brand colors.
- For signal cards and financial data, prioritize crisp price/signal legibility over decorative effects; honor `prefers-reduced-motion` and keep scroll/pointer work passive and frame-scheduled.

## Deployment and release safety

- Read `docs/PRODUCTION_DEPLOYMENT_FA.md` before preparing or executing a production release.
- Never infer the deployment branch from the repository default branch. Use only the branch and exact commit explicitly approved for that release.
- Do not deploy, merge a Draft PR, reset the production checkout, or modify production data without explicit user authorization.
- Do not use `docker compose down --rmi all`, remove persistent volumes, or run destructive cleanup commands.
- Before every production deployment, inspect and confirm with the user that the currently running API and Scheduler containers have the same image ID; stop if they differ. `deploy.sh` enforces this preflight before pulling changes.
- Backend changes must rebuild and update `api` and `scheduler` together because they share one Docker image. Verify both containers use the same image ID after updating.
- Frontend changes require a production build and a frontend service update.
- Changes to `api/models.py`, `api/database.py`, migration files, or `docker-compose.yml` require manual review and a verified backup/deployment plan before production pull or deployment.
- Never stage secrets, `.env`, production backups, runtime data, logs, or local test artifacts.
- A successful CI run is not a substitute for production health checks and browser smoke tests. Record the exact commit, test results, service/image status, and remaining risks for every release.

## Runtime, identity, and implementation conventions

- Use timezone-aware UTC timestamps in Python: `datetime.now(timezone.utc)`; do not introduce `datetime.utcnow()`.
- In Next.js 16, use the supported `proxy.ts` convention; do not reintroduce `middleware.ts`.
- Do not add `build-essential` back to the root Dockerfile without a demonstrated need and a reviewed compatibility test; it was removed to avoid the known libc6 package conflict.
- Keep user-facing product UI Persian and RTL, with English digits. Preserve the existing mobile-first responsive behavior and product design system.
- Do not hardcode private phone numbers, server IPs, passwords, tokens, or login instructions in source code or admin guides. Exception: the owner-approved public Nobitex API allowlist IP `185.128.139.24` may appear only in the authenticated user-facing connection instructions so customers can allowlist it; never repeat it in admin guides, logs, or unrelated code.
- Do not add Claude, DeepSeek, ChatGPT, or another AI provider as a source-code author signature. When an explicit maintainer/product attribution is needed, use the project identity `Asemun`; preserve genuine provider names where they identify a real integration or user-selectable external service.
- After source-code changes, use GitHub Actions for relevant tests/build and optional Graphify generation. Never run local tests, builds, workers, or Graphify in the owner's workspace.

## Branch lifecycle and release policy

- The currently authorized work branch is `fix/paper-quote-exit-local-worker`; continue on it unless the owner explicitly authorizes a different branch.
- The Production deployment is recorded at `c64e0f6e49aab0ad656e1ea80648a407298738e3`; see `docs/RELEASE_STATUS_2027-01-02_FA.md`. Do not infer deployment state from `main`.
- Keep PR #18 open and Draft. Its intended integration target is `main`; do not merge it without explicit owner approval.
- Do not create, delete, rename, reset, rebase, or force-update branches. Preserve unique commits and existing history.
- Do not change `main`, production checkout, server data, or deployment configuration.
- Any future release requires a separate explicit approval, exact target SHA, green GitHub Actions, and a reviewed production plan.

## Trading bot code map

Before changing the Nobitex paper-trading feature, read docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md as the entry point. It maps the UI, API routes, risk/entry/close/persistence services, workers, tests, safety invariants, and production deployment checks. Keep that map and the roadmap/spec in sync with every cross-layer change.


## Trading bot and subscription changes

- Before modifying the bot, subscription entitlement, pricing, demo/live position views, or their UI copy, read `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`, `docs/TRADING_BOT_ROADMAP_FA.md`, `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`, and `docs/UI_UX_DESIGN_SYSTEM.md`.
- Treat `trading_bot_1_month` as a separate add-on entitlement, never as a base professional subscription. Keep the entitlement checks server-side.
- Preserve zero prices: zero means direct audited activation without payment gateway; it must not fall back to a default non-zero price.
- The bot add-on remains active until its own expiry if the base plan expires; renewing it requires an active base plan.
- User-facing copy should say «حساب آزمایشی», not «Paper». Keep real Nobitex positions read-only and separate from internal demo positions.
- UI/subscription changes may prepare the main-account connection with `READ` + `TRADE` and show the approved IP allowlist instruction. The semi-automatic main-order path is enabled in Production, but every order must remain manually confirmed by the account owner. Do not claim live-order runtime success without evidence. Never enable withdrawal or internal wallet transfer.
