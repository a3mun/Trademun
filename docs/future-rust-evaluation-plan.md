# Trademun: Future Rust Evaluation Plan

**Status:** Deferred — planning only. No Rust runtime, dependency, service, or production code is introduced by this document.

**Entry gate:** Start only after the current trading-bot branch is merged through the approved review process, the demo bot has completed a stable observation period, and server CPU/RAM/DB/network baselines are available.

## Principles

- Keep FastAPI, Python orchestration, SQLModel/PostgreSQL, and Next.js as the current production architecture.
- Rust is an optional accelerator for measured CPU-bound hot paths, not a rewrite target.
- Preserve the Python implementation as the reference/fallback until parity and operational safety are demonstrated.
- Do not move live market-data freshness, risk decisions, TP/SL rules, or execution semantics without independent equivalence tests and explicit review.
- No production rollout or live trading path changes without explicit approval.

## Phase 0 — establish the Python baseline

Collect representative low/normal/peak-load traces before choosing a module:

- CPU time and utilization by process and worker.
- RSS and peak RSS, allocation/GC pressure where observable.
- p50/p95/p99 processing latency and queue/wait time.
- messages, candles, order books, positions, and symbols processed per second.
- WebSocket message age, reconnects, dropped/duplicate/out-of-order messages.
- PostgreSQL query count, pool checkout wait, lock wait, rows read/written, and cache hit/miss rate.
- Network bytes and serialization/deserialization time.
- Error rate and correctness counters over a sustained run.

Use the same anonymized, deterministic fixtures and workload for every Python/Rust comparison. Do not infer a bottleneck from a single CPU or memory snapshot.

## Phase 1 — choose the smallest isolated candidate

Rank candidates by measured CPU cost and isolation, not by how prominent they sound:

1. Pure order-book depth-walk / executable-fill calculation, if profiling shows it is CPU-bound.
2. Candle validation, deduplication, and watermark-adjacent normalization, if profiling shows meaningful CPU cost.
3. WebSocket message parsing and normalization, only if parsing is a measured bottleneck; keep connection lifecycle and reconnect policy in Python initially.
4. Indicator calculations or multi-symbol analysis only if profiling proves Python computation dominates exchange/network/database wait.
5. Chart payload preparation and API endpoints only if their own profiles justify native acceleration.

Do not start by rewriting the asynchronous WebSocket client or entire QuoteWorker: network I/O, scheduling, and exchange latency may dominate, while those paths have high correctness and operational risk.

## Phase 2 — isolated prototype

- Use a small Python extension boundary (for example PyO3/maturin) with version-pinned, reproducible builds.
- Keep the function stateless where possible: typed inputs, typed outputs, no direct database/network access, and no hidden global cache.
- Validate finite numeric inputs, decimal precision, symbol/side semantics, and invalid/empty market data.
- Preserve Decimal/rounding and exchange quantity/price-step behavior; never silently substitute binary floating-point where it changes financial results.
- Avoid holding the Python GIL during genuinely CPU-heavy Rust work, but do not introduce threads unless the measured workload benefits.
- Retain the Python path behind an explicit feature flag for fallback and A/B comparison.

## Phase 3 — correctness and performance gates

For identical inputs, require:

- Exact match for discrete decisions, fill quantities, trigger reasons, and validity/error classifications.
- Financial outputs within a predeclared Decimal tolerance derived from exchange tick/step precision; no unexplained drift.
- Tests for LONG/SHORT symmetry, partial depth, spread, fees (0.13% per side), slippage, minimum quantity/notional, stale/future/out-of-order data, and missing levels.
- Property-based and boundary tests plus replay of captured, sanitized market-data fixtures.
- Benchmarks for throughput, p50/p95/p99 latency, CPU, RSS, allocations, and end-to-end worker impact.
- A meaningful improvement under representative load without increased error rate, database load, memory use, or operational complexity.

A microbenchmark win alone is insufficient. If end-to-end improvement is not material, keep Python.

## Phase 4 — controlled rollout

- Start in offline replay and local tests.
- Run shadow comparison in demo without letting Rust results control trades.
- Compare Python/Rust decisions and persist only compact mismatch diagnostics.
- Enable a small, reversible demo cohort only after parity is clean.
- Keep automatic fallback to Python on extension load/runtime failure.
- Roll back immediately on any mismatch affecting validity, risk, fills, or position state.
- Production consideration requires separate explicit approval.

## Out of scope until separately approved

- Rewriting the full analyzer or trading engine.
- Replacing FastAPI, Next.js, PostgreSQL, or the scheduler.
- Replacing the current WebSocket reconnect/subscription architecture.
- Changing strategy thresholds, TP/SL, fees, slippage, position sizing, or entry filters as part of a language migration.
- Adding a permanent Rust service/container before a prototype proves that in-process extension is insufficient.
