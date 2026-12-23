# مالک پروژه — محدودیت‌های غیرقابل مذاکره (2026-12-23)

**قبل از هر کار، `docs/AI_HANDOFF_CURRENT_FA.md` را بخوانید.** این فایل مرجع وضعیت جاری تحویل است و بر snapshotهای قدیمی شاخه‌ای در اسناد دیگر مقدم است.

- ممنوع: ساخت/اجرای هر ابزار آزمایشی محلی، نسخه دوم، دیتابیس دوم، QA DB، فایل/پوشه موقت یا تستی. وجود اسکریپت آزمایشی در مخزن مجوز اجرای آن نیست.
- تمام بررسی‌ها و تغییرات فقط در GitHub و روی شاخه کاری فعال مورد تأیید مالک انجام شوند. لوکال موجود فقط برای مشاهده تغییرات است؛ هیچ فایل یا پوشه جدیدی در آن ایجاد نکنید.
- هیچ Worker، Scheduler، API، سرویس یا پردازش موجود را اجرا، متوقف یا restart نکنید مگر با دستور صریح مالک.
- تغییرات محلی و فایل‌های untracked را reset، stash، overwrite، حذف یا جابه‌جا نکنید.
- قبل از تغییر کد، بررسی read-only انجام دهید، شواهد را به زبان ساده گزارش کنید و تأیید صریح مالک را بگیرید. در هر نوبت فقط یک گام.
- هیچ checkout به شاخه تاریخی، branch creation/deletion، reset، rebase، force-push، merge، تغییر `main` یا deploy بدون مجوز صریح مجزا انجام نشود.
- هیچ سفارش واقعی، برداشت یا انتقال وجه نوبیتکس اجرا نشود؛ `execution_authorized=false` حفظ شود. موقعیت واقعی فقط خواندنی است.
- سرور، Production DB، env و سرویس‌های Production خارج از دامنه‌اند.

---

## Mandatory project context and source of truth

Before any repository task, read `docs/AI_HANDOFF_CONTEXT_FA.md` (Persian canonical handoff) and `AI_CONTEXT.md` (English quick map). For trading-bot work, continue with `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`, `docs/TRADING_BOT_ROADMAP_FA.md`, and `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`. Verify current GitHub SHA/CI; historical branch names in older notes are not authoritative.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.

## UI/UX design system

- For visual design, accessibility, typography, and responsive work, use the UI/UX Pro Max skill when installed for Codex: `npx ui-ux-pro-max-cli init --ai codex`.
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
- Do not hardcode private phone numbers, server IPs, passwords, tokens, or login instructions in source code or admin guides. Use approved SSH aliases such as `ssh trademun` and role-based wording.
- Do not add Claude, DeepSeek, ChatGPT, or another AI provider as a source-code author signature. When an explicit maintainer/product attribution is needed, use the project identity `Asemun`; preserve genuine provider names where they identify a real integration or user-selectable external service.
- After source-code changes, run the relevant tests/build and update the Graphify project map when the local development environment is available.

## Branch lifecycle and release policy

- `main` is the only stable integration and production source branch.
- Start new work from the latest `origin/main`; use one focused feature branch and a PR back to `main`.
- The next Nobitex bot development branch, after legacy branch cleanup, is `feature/trading-bot-nobitex-v1`. Create it from the fresh `main`; never reuse stale branch history.
- Do not delete a branch until every unique commit/change is either merged into `main` or explicitly approved for discard. Review open PRs and compare file-level changes first; squash-merged history can make naive branch comparisons misleading.
- Keep production checked out on `main`; never use a development branch as a production deploy target.
- After merge, verify `main` SHA and CI before any separately approved production release.

## Trading bot code map

Before changing the Nobitex paper-trading feature, read docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md as the entry point. It maps the UI, API routes, risk/entry/close/persistence services, workers, tests, safety invariants, and production deployment checks. Keep that map and the roadmap/spec in sync with every cross-layer change.


## Trading bot and subscription changes

- Before modifying the bot, subscription entitlement, pricing, demo/live position views, or their UI copy, read `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`, `docs/TRADING_BOT_ROADMAP_FA.md`, `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`, and `docs/UI_UX_DESIGN_SYSTEM.md`.
- Treat `trading_bot_1_month` as a separate add-on entitlement, never as a base professional subscription. Keep the entitlement checks server-side.
- Preserve zero prices: zero means direct audited activation without payment gateway; it must not fall back to a default non-zero price.
- The bot add-on remains active until its own expiry if the base plan expires; renewing it requires an active base plan.
- User-facing copy should say «حساب آزمایشی», not «Paper». Keep real Nobitex positions read-only and separate from internal demo positions.
- No live order, withdrawal, automatic entry, or internal transfer is to be enabled by these UI/subscription changes.
