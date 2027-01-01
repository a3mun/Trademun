# Trademun — AI quick context

**Read first:** `AGENTS.md`, `docs/RELEASE_STATUS_2027-01-02_FA.md`, then `docs/AI_HANDOFF_MASTER_FA.md` and `docs/AI_HANDOFF_CURRENT_FA.md`.

- Repository: https://github.com/a3mun/Trademun
- Current production/work branch: `fix/paper-quote-exit-local-worker`
- Deployed production SHA: `c64e0f6e49aab0ad656e1ea80648a407298738e3`.
- The same SHA has a successful Trading bot foundation validation workflow: https://github.com/a3mun/Trademun/actions/runs/53207411061.
- Production checks after deployment: API healthy; API health endpoint HTTP 200; website HTTP 200; PostgreSQL healthy; Scheduler, Frontend and Caddy running.
- Production flags enabled in both API and Scheduler: `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED`, `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED`, `TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED`, `TRADEMUN_LIVE_SEMI_AUTO_ENABLED`.
- Main-account live path is semi-automatic: every order requires explicit per-order user confirmation. Withdrawals and internal transfers are disabled. Do not bypass preflight, risk, audit, idempotency, reconciliation or OCO protections. Do not claim a live order was runtime-verified; no live smoke order was sent.
- Demo workers remain subject to session, entitlement, user settings, market freshness, kill switch and risk guards.
- GitHub PR #18 remains Draft/open and is being aligned to `main`; do not merge it or modify `main` without explicit owner approval.
- Issue #17 remains open for runtime Stop Loss/recovery evidence; CI does not prove Production runtime behavior.
- Never expose .env values, credentials, tokens, private endpoints or production backups. Never run local tests/builds, create a second DB/QA project, reset/clean files, delete volumes/backups, or execute real orders, withdrawals or transfers.
- Never run `docker compose down --rmi all` or destructive Docker cleanup.
- Full release facts and known limitations: `docs/RELEASE_STATUS_2027-01-02_FA.md`.
- Architecture and feature references: `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`, `docs/TRADING_BOT_ROADMAP_FA.md`, `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`, `docs/TRADING_BOT_ACCOUNTING_FA.md`.
- Verify live GitHub branch/HEAD/PR/Issue/CI before each new task. CI success is not a substitute for runtime evidence.
