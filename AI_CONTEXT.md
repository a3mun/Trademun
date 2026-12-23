> **Current handoff override (2026-12-23):** The authorized working branch is `fix/paper-quote-exit-local-worker`. Always read `AGENTS.md` and `docs/AI_HANDOFF_CURRENT_FA.md`, then verify the live branch HEAD and CI from GitHub. Do not rely on a SHA copied into an old document. The last known server deployment commit is exactly `d6dec8f2e849dd35810f039cff6a2db5fd2de208`; this is a commit reference, not an instruction to use the repository's `main` branch. Compare code against this exact SHA when resolving differences. Do not edit `main`, merge, deploy, run local tools, create a second database/project, or start/stop local services. All work and validation belong in GitHub; local workspace is view-only. No live Nobitex orders, withdrawals, or transfers.


# Trademun — AI Project Context (Quick Start)

> Canonical handoff snapshot: 2026-12-16. For live state, verify GitHub refs, CI, and source files at the current SHA; this document is a navigation map, not a substitute for source review.

## Repository and entry points

- Repository: https://github.com/a3mun/Trademun
- Website: https://trademun.ir/
- Public API: https://api.trademun.ir/
- Stable branch: `main`
- Production commit recorded on 2026-12-15: `ff97d66b57cd58441d7644c7b08392cd08b42ff6`
- Windows workspace: `C:\Users\asemu\Desktop\TradeYar Asemun`
- Production path: `/opt/trademun`; SSH alias: `ssh trademun`
- Read `AGENTS.md` first. Bot architecture: `docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md`; roadmap: `docs/TRADING_BOT_ROADMAP_FA.md`; paper contract: `docs/TRADING_BOT_PAPER_TRADING_SPEC_FA.md`; release operations: `docs/DEPLOYMENT_OPERATIONS_FA.md`.
- Persian handoff: `docs/AI_HANDOFF_CONTEXT_FA.md`.

## Architecture

- Backend: Python, FastAPI, SQLModel/SQLAlchemy, PostgreSQL.
- Frontend: Next.js 16, React, TypeScript, Persian RTL.
- Docker Compose services: `api`, `scheduler`, `frontend`, `postgres`, `caddy`.
- API and Scheduler must use the exact same backend image ID after every rollout.
- Data providers: Nobitex, Bitpin, Wallex, Tabdeal, TSETMC, Biquote.
- The trading-bot scanner must reuse Trademun's canonical analysis engine; do not invent a parallel signal engine.
- Grafana k6 is the separate load-testing tool in `C:\Users\asemu\trademun-loadtest` (`smoke.js`, `stage1.js`, `stage2.js`, `ws-test.js`). Historical run: 172/172 checks, zero HTTP failures; rerun against changed versions.

## Production snapshot (2026-12-15)

- Last known server code commit: `d6dec8f2e849dd35810f039cff6a2db5fd2de208`. Do not infer the deployed branch name from this SHA.
- Backup: `/opt/trademun/backups/20261215-150733`.
- Log: `/var/log/trademun-deploy-20261215-150730.log`.
- API and Scheduler were Running/Healthy with the same image ID: `sha256:a0188f4f8c53380c012be1bbb6f2dfa19ca332bbf752dee96772fe739599ff93`.
- Frontend Running; PostgreSQL/API healthy; Caddy, Scheduler and Frontend active.
- Public API health, website and local frontend returned HTTP 200; Compose and Caddy validation passed.
- Final audit: 30 PASS, 0 FAIL, 2 WARN. The maintenance flag was absent on final recheck. The old `.env.backup-20261215-082922` was intentionally preserved; do not remove without validating the newer backup.
- Last observed server flags: `TRADING_BOT_PAPER_POSITION_WORKER_ENABLED=true`, `TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED=true`. These are historical observations; never change server env.
- Technical deployment was successful; owner-led manual UI/bot acceptance testing remains to be recorded.

## Trading-bot safety invariants

- Paper Trading only. Nobitex credential scope observed: `READ`.
- Never enable or request `TRADE`, `WITHDRAW`, or `WALLET_TRANSFER`; no live orders, withdrawals, or fund transfers.
- Worker flags being enabled do not authorize automatic entry for every user. AutoEntry still requires explicit per-user opt-in and all risk guards.
- Real Nobitex positions are read-only and separate from internal Paper positions.
- Never clear/rebuild production data, signals, positions, or volumes to fix an issue.
- Paper PnL is simulated and is not evidence of live execution or future returns.

## Current bot status and next work

- The bot dashboard, encrypted READ credential flow, wallet snapshots, opportunity scanner, event ledger, Paper engine and workers are part of the production code line.
- Owner acceptance is still pending: verify 15m/1h signal discovery, market-data freshness, event history, Paper position lifecycle, fees, resource usage and user-visible errors.
- Do not change the bot or redeploy until the owner shares manual-test findings. Then group the findings, implement regressions, and validate in a fresh feature branch.
- After branch cleanup, the next development branch must be created from fresh `main` as `feature/trading-bot-nobitex-v1`; do not reuse stale branch history.

## Branches and open PRs at handoff

The last observed repository snapshot had 8 branches (main + 7 secondary). PR #12 contains the guarded deployment workflow. PR #10, an old shared-scan/cache and demo-UX change, has been closed without merging; its code is not part of `main`.

Do not port or cherry-pick the abandoned PR #10 implementation. Its potentially useful requirements (shared cache, TTL/invalidation, single-flight, scan correctness, worker concurrency, Paper accounting and load testing) are tracked for clean redesign in [Issue #14](https://github.com/a3mun/Trademun/issues/14). The old branches still exist and are scheduled for cleanup after PR #12 is finalized. Any future implementation starts from a fresh `feature/trading-bot-nobitex-v1` created from current `main`.

Deferred for a future clean-branch review: [Issue #14](https://github.com/a3mun/Trademun/issues/14) tracks shared-cache correctness/TTL/invalidation, single-flight and provider load, 15m/1h scanner behavior, worker concurrency/idempotency, Paper cost/risk ledger, and multi-user load testing. None of the abandoned branch code is approved for direct merge/cherry-pick. Re-evaluate and redesign only after owner acceptance of the stable baseline, on a fresh `feature/trading-bot-nobitex-v1` created from current `main`. Paper-only and READ-only restrictions remain.


## Safe deployment

- Read `docs/DEPLOYMENT_OPERATIONS_FA.md` and `docs/PRODUCTION_DEPLOYMENT_FA.md`.
- Versioned script: `scripts/safe_production_deploy.sh`. Until isolated guard tests and a successful server-side `--check` are complete, do not treat it as the final production-approved tool.
- After merge and controlled server installation:
  ```bash
  cd /opt/trademun
  git fetch --no-tags origin main
  TARGET_SHA="$(git rev-parse origin/main)"
  bash scripts/safe_production_deploy.sh --check "$TARGET_SHA"
  ```
- Run `--apply` only after CI passes for that exact SHA, code review, and explicit release approval.
- Schema/migration, Compose, Dockerfile, Caddy, network and volume changes need a separate plan and verified backup.
- Never run `docker compose down --rmi all`, remove volumes, `git reset --hard` on production, purge runtime data, run parallel deploys, or roll back a database without a plan.

## Cache and bandwidth policy

- Normal deployments preserve Docker layer cache. The guarded deploy script uses `--no-cache` only when the root `Dockerfile` or `requirements.txt` changes.
- Build only changed services; API and Scheduler share one backend image.
- Never prune Docker builder/image/system caches or volumes automatically after deployment.
- Do not globally purge Arvan/CDN caches on every release. Keep hashed static assets cacheable; selectively purge only stale affected URLs. Private API responses remain `no-store`.
- The reported 34/100 GB monthly traffic needs provider-side breakdown (CDN/egress, Docker pulls, API/WebSocket, static assets) before attributing it to deployments.

## Graphify knowledge map

- The project-installed tool is **Graphify** (`graphifyy`); Grafana k6 is a separate load-testing tool.
- Skill: `.codex/skills/graphify/SKILL.md`; project instructions: `AGENTS.md`.
- If `graphify-out/graph.json` exists, query it before raw code search: `graphify query "<question>"`.
- Relationships: `graphify path "<A>" "<B>"`; focused concept: `graphify explain "<concept>"`.
- After code changes: `graphify update .`.
- Windows live watcher: `./scripts/dev/graphify-watch.ps1`.
- Optional post-commit refresh: `graphify hook install`; inspect with `graphify hook status`.
- `graphify-out/` is gitignored, so the complete graph is not automatically stored in Git. The updated Actions workflow uploads graph snapshots for 90 days; the successful PR #12 map run is [here](https://github.com/a3mun/Trademun/actions/runs/49659122011) (artifact: about 887 KB, expiry 2027-03-15). Architecture and handoff docs remain versioned in Git. Permanent graph archiving requires a separate storage decision.
- Do not install/run Graphify on the production server.

## Agent workflow

1. Read `AGENTS.md` and this file; query Graphify if its graph exists.
2. Verify current GitHub branch/SHA and CI; never assume a stale local branch is authoritative.
3. Inspect the relevant implementation and tests before editing.
4. Add regression tests for behavioral fixes; use GitHub Actions for backend/frontend CI and optional Graphify generation. Never run local tests or Graphify.
5. Update README, architecture map, roadmap and this handoff when status changes.
6. Keep work on the explicitly authorized branch and existing Draft PR. Do not retarget, merge, or deploy without separate approval.
7. Never expose secrets, credentials, personal user data, or `.env` contents.

## Next session checklist

1. Check the current authorized branch and PR #18 latest SHA/workflows; keep it Draft and unmerged.
2. PR #10 is closed without merge; use Issue #14 as the future review brief, not its old code.
3. Collect the owner's manual Production bot test results; do not deploy again yet.
4. Do not delete or rewrite branches; preserve history until the owner explicitly approves branch cleanup.
5. Do not create a branch or move the current work unless the owner explicitly authorizes it.
