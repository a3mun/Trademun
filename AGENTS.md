# مالک پروژه — محدودیت‌های غیرقابل مذاکره (2026-12-23)

**قبل از هر کار، `docs/AI_HANDOFF_MASTER_FA.md` را بخوانید.** این فایل مرجع وضعیت جاری تحویل است و بر snapshotهای قدیمی شاخه‌ای در اسناد دیگر مقدم است.

- ممنوع: ساخت/اجرای هر ابزار آزمایشی محلی، نسخه دوم، دیتابیس دوم، QA DB، فایل/پوشه موقت یا تستی. وجود اسکریپت آزمایشی در مخزن مجوز اجرای آن نیست.
- تمام بررسی‌ها و تغییرات فقط در GitHub و روی شاخه کاری فعال مورد تأیید مالک انجام شوند. لوکال موجود فقط برای مشاهده تغییرات است؛ هیچ فایل یا پوشه جدیدی در آن ایجاد نکنید.
- هیچ Worker، Scheduler، API، سرویس یا پردازش موجود را اجرا، متوقف یا restart نکنید مگر با دستور صریح مالک.
- تغییرات محلی و فایل‌های untracked را reset، stash، overwrite، حذف یا جابه‌جا نکنید.
- قبل از تغییر کد، بررسی read-only انجام دهید، شواهد را به زبان ساده گزارش کنید و تأیید صریح مالک را بگیرید. در هر نوبت فقط یک گام.
- هیچ checkout به شاخه تاریخی، branch creation/deletion، reset، rebase، force-push، merge، تغییر `main` یا deploy بدون مجوز صریح مجزا انجام نشود.
- توسعه مسیر حساب اصلی نیمه‌خودکار با مجوزهای API Key برابر `READ` و `TRADE` در دامنه کار است؛ `WITHDRAW` و انتقال وجه هرگز درخواست یا فعال نشوند. تا وقتی چرخه ارسال سفارش، تأیید صریح کاربر، preflight، audit، Fill/Position reconciliation و حفاظت OCO کامل و آزموده نشده‌اند، هیچ سفارش واقعی اجرا نشود و `execution_authorized=false` / `live_orders_enabled=false` حفظ شوند.
- سرور، Production DB، env و سرویس‌های Production خارج از دامنه‌اند.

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
- The last known server code commit is `d6dec8f2e849dd35810f039cff6a2db5fd2de208`. Compare against this exact SHA; do not infer the server branch name or assume repository `main` is deployed.
- Keep PR #18 Draft, open, and on its existing base. Do not retarget, merge, or close it without separate owner approval.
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
- UI/subscription changes may prepare the main-account connection with `READ` + `TRADE` and show the approved IP allowlist instruction. They must not claim live order execution is active until the complete, tested main-order lifecycle is implemented. Never enable withdrawal or internal wallet transfer; main orders remain manually confirmed by the account owner.
