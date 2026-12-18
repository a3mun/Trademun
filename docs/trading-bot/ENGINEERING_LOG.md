# Trading Bot Engineering Log

Last updated: 2026-12-18
Branch: `feature/trading-bot-nobitex-v1`

This file is the durable handoff and decision log for the Nobitex paper-trading work. Update it when a meaningful architecture, safety, exchange-compatibility, or validation decision changes. Git commits remain the source of truth for individual code changes.

## Product and safety boundaries

- The bot is a Nobitex-focused paper-trading system built on Trademun signals.
- No live order submission, withdrawal, or wallet transfer is part of this phase.
- Paper fills must be explainable from observed prices, executable bid/ask, visible order-book depth, fees, and persisted events.
- Unknown market data, stale timestamps, ambiguous intrabar ordering, missing leverage metadata, or insufficient depth must fail closed rather than invent a fill.
- Current cost defaults must remain explicit and consistent with the configured paper session. Do not silently substitute fee assumptions from public repositories.

## Current implementation state

### Market data and WebSocket

- Nobitex public order-book and trade channels are consumed separately.
- Internal IRT price convention in Trademun is Toman: IRT WebSocket order-book and trade prices are normalized by dividing Rial values by 10. USDT markets are unchanged.
- Order-book and last-trade timestamps are stored independently. Quote exit evaluation requires fresh exchange timestamps, not receipt-time guesses.
- The scheduler is a separate process and therefore runs its own process-local Nobitex WebSocket feed.
- The feed now supports dynamically subscribing to order-book and trade channels for active paper positions, rather than relying only on the small static site-price symbol list.
- The scheduler first selects the exact bounded position batch per active session, then publishes one union of those symbols. It does not overwrite one user's symbols with another user's list, and every position processed in that cycle has its matching feed subscription requested.
- Internal `*-USD` symbols are mapped back to Nobitex `*USDT` channel names; this mapping has a regression test.
- Dynamic subscription is bounded to 200 symbols (400 channels); together with the existing static subscriptions this remains below the 450-channel safety ceiling used in the reviewed public client design.
- Runtime subscription is reconciled every 2 seconds; closed-market channels are unsubscribed and removed from the SDK registry, preventing symbol churn from exhausting the channel budget. Reconnects rebuild the static plus current dynamic subscription set.
- The quote manager is scheduled every 2 seconds and only manages existing paper positions. It does not open positions or submit exchange orders.

### Paper execution and accounting

- Entry simulation walks the opposing side of the order book and uses depth-weighted VWAP.
- REST entry-book observation time is captured before the network request, not after the response, so request latency counts against the freshness limit.
- Quote exits use Bid for LONG and Ask for SHORT, with depth walking and target-price constraints.
- Take-profit fills require the complete planned target quantity at target-or-better. Partial stop fills are persisted and the stop obligation remains latched across rebounds and restarts.
- If stop and target conditions are simultaneously ambiguous, no speculative fill is recorded.
- When a take-profit price is touched but visible depth is insufficient for the complete target quantity, no partial TP is booked; the blocked event now records target price, requested quantity, visible executable quantity, and residual quantity. User history displays this evidence.
- Quote and candle watermarks are independent. Quote replay is idempotent.
- Realized PnL uses the observed fill price once; depth impact is not charged a second time as an extra slippage haircut.
- Remaining-position valuation uses the executable exit side rather than midpoint.
- Funding is not yet time-modelled; any report must continue to disclose that limitation.

### Market-specific leverage

- Margin market capability is sourced from Nobitex market metadata, including per-symbol `maxLeverage` and side flags.
- User-level leverage policy and market-level maximum are separate checks.
- Never infer that every market supports 5x or 10x. Unknown metadata blocks a paper entry until refreshed.
- Continue testing asymmetric buy/sell capabilities and per-symbol limits, especially symbols with a 10x cap.

### Exit amount precision and partial-fill accounting

- Entry uses the market's `amountPrecisions[symbol]` step. Margin position settlement is a different API route: the official close-position documentation specifies liability precision up to 10 decimal places. Exits therefore use a separate `close_amount_step=0.0000000001` rather than reusing spot amount precision.
- Partial depth is rounded down to the applicable close precision and the book is re-walked at that exact quantity so VWAP, filled amount, and unfilled residual stay internally consistent.
- TP legs are rounded down; a final TP leg absorbs residual precision dust when the ladder allocates the full original quantity. A TP leg below one close-precision step is blocked and audited rather than marked executed. Intermediate partial TP notional below the current exchange minimum is blocked; the worker can continue to a later touched target, and final full settlement is exempt. Stop partials retain the remainder for retry.
- Legacy positions without a stored amount step retain their historical behavior; new positions carry the rule snapshot. This is a compatibility fallback, not proof of current exchange precision.
- Added regression coverage for partial depth rounding, fractional TP sizing, final-leg dust closure, and precision-blocked TP. CI is required before this work is considered validated.

### Quote-worker integration and SDK compatibility

- The Scheduler starts its own process-local public Nobitex WebSocket feed and registers `trading_bot_paper_quote_exit_manager` every 2 seconds when the paper position worker is enabled.
- Quote exits are evaluated from fresh exchange trade timestamps and executable order-book depth. The worker does not use REST fallback, credentials, entry logic, or exchange order submission.
- Dynamic channel cleanup calls Centrifuge Python's `remove_subscription()` after unsubscribe. The dependency floor is therefore raised from `centrifuge-python>=0.2.0` to `centrifuge-python>=0.7.0`, the release whose documented lifecycle API includes subscription removal. CI must still verify the installed runtime and lifecycle tests.
- The worker currently bounds each cycle to 20 active sessions and 10 open positions per session (at most 200 symbols). Session/position selection is ordered by oldest update; a future multi-user scale-out should add a persisted fair-rotation cursor so inactive-but-open positions cannot be starved when the limits are exceeded.

### Notional versus collateral observability

- Entry responses now return `notional_usdt` and `min_order_notional_usdt` separately from `margin_usdt`. This prevents a leveraged trade's collateral from being confused with its exchange order notional.
- The symbol-specific risk preview now fetches the same dynamic `/v2/options` market rule and reports whether its calculated notional meets the current minimum, including the shortfall. If the options endpoint is unavailable, the preview labels the minimum as unverified; final entry remains fail-closed. The opportunity confirmation dialog and risk-settings preview both display the result before the user confirms a demo entry.
- Position API now returns `initial_notional_usdt` and `remaining_notional_usdt`. Initial notional uses the actual entry fill price × original quantity; remaining notional uses the latest executable-side mark when available, otherwise the stored entry fill as a reference fallback.
- The open-position detail card and closed-trade XLSX export expose both notional values. Regression tests assert API and export arithmetic, and risk-preview tests verify the minimum is compared to notional rather than margin.
- IRT margin execution remains unsupported. Although Trademun's shared market data layer maps and converts IRT quotes, the paper ledger, fee/PnL currency basis, market minimums, and buy-side delegation capacity are currently USDT-centric. Supporting IRT requires a complete quote-currency normalization and USDT conversion model across entry, risk, PnL, costs, and reporting; adding an IRT ticker alone would create unit errors.

### Signal-price execution parity

- The signal engine's `signal_entry_price` is the reference from which its SL/TP geometry was calculated; the refreshed display quote is not interchangeable with that reference.
- Paper entry now compares the live order-book midpoint and then the final depth-weighted VWAP against the signal reference. Entry is blocked if the actual fill would be outside the stop-to-TP1 range or has drifted more than 0.25R from the signal reference (R = original signal-entry-to-stop distance).
- The accepted signal reference, actual execution reference, drift in R, and drift percentage are persisted with the immutable entry snapshot and returned for audit. This prevents a stale 15m/1h signal from being entered materially late while retaining the canonical Trademun analyzer.
- The entry service's market-rules imports were restored explicitly; the service references `fetch_public_market_rules`, `round_quantity_down`, and `NobitexMarketRulesError`, so a missing import would otherwise break every new paper entry before sizing.

### Entry market rules and exchange timestamp integrity

- Official Nobitex `/v2/options` exposes `minOrders`, `amountPrecisions`, and `pricePrecisions`. Paper entry requires the per-symbol amount precision, rounds quantity down (never up), re-walks the same order-book snapshot at the rounded quantity, and stores the rule snapshot with the entry for audit. The generic `minOrders.usdt` field is retained as reference metadata only.
- Evidence review: official spot docs explicitly state an 11 USDT minimum total notional for `POST /market/orders/add`. Official margin docs list `SmallOrder` for `POST /margin/orders/add` as “similar to spot”, but do not state a separate numeric USDT threshold in the margin endpoint section. The generic `/v2/options` sample shows `minOrders.usdt = 11`; it is not labelled as a margin-specific parameter. Thus 11 USDT is a plausible API-side restriction, but the reviewed public material does not independently establish that it is the numeric minimum for a USDT margin position or whether the UI amount users report is collateral or total notional.
- Official margin close docs say an intermediate partial settlement must not be a small order, while the final settlement of all remaining liability may be below the minimum. The example is expressed in RLS and does not provide a separate USDT threshold. A third-party SDK documents the margin endpoints and ordinary margin-order payloads but does not define or locally enforce a numeric margin minimum. Unofficial comparison articles disagree on whether margin collateral minimum is 1 USDT; these are not authoritative evidence.
- Decision for this paper-only engine: do not reject an entry or partial TP solely because the generic `minOrders.usdt` reference is 11. Keep it as `options_min_order_reference_usdt`, set `margin_min_notional_enforced=false`, and label the margin-specific numeric minimum as unverified. Worker quote/candle exits only enforce a numeric minimum if a future verified margin-specific rule is explicitly stored with `margin_min_notional_enforced=true`. Legacy snapshots without that explicit flag are not blocked by the generic value.
- This is a deliberate simulation policy, not a claim that Nobitex will accept every small live margin order. The live API can still reject with `SmallOrder`; the bot remains paper-only and sends no order. The simulator continues to enforce symbol precision, executable order-book depth, actual per-side delegation capacity, collateral/margin, risk limits, fees, and slippage.
- Scope remains USDT-quoted margin markets only. No IRT/toman market execution is planned. The API/UI expose initial and remaining notional separately from collateral so sub-1-USDT margin can be distinguished from sub-1-USDT total notional.
- When a user has an active READ-only Nobitex API key, paper entry now refreshes that user's authenticated margin-market metadata and reads the current per-market delegation limits. It validates the requested leverage against the account-specific market cap, risk profile, correct buy/sell side, and remaining delegation capacity (buy limit in quote currency; sell limit in base currency). No TRADE permission is required and no exchange order is submitted.
- The configured leverage is treated as a ceiling. For each paper entry, the engine selects the highest whole-number leverage not exceeding the user's ceiling, that market's cap, and (when available) the account's positive delegation levels. Thus a 10x setting can open a 10x-cap market at 10x and a 5x-cap market at 5x, rather than rejecting every 5x market or falsely assuming all symbols support 10x. The requested and effective leverage are both returned and persisted.
- The paper risk-preview API now accepts the market symbol and applies the same per-market/account leverage selection before calculating margin and risk. The confirmation dialog shows both requested and effective leverage and states whether personal READ limits were checked; it no longer previews 10x and then silently opens at 5x.
- If no active account key exists, paper mode can still use public market metadata; the saved entry snapshot explicitly labels that personal limits were not checked. If an active key exists but its READ constraints cannot be retrieved, entry fails closed rather than silently falling back to public limits.
- Nobitex raw order-book `lastUpdate` and `lastTradePrice` now survive the fetcher and shared normalizer. Paper entry uses the exchange's `lastUpdate` (Unix milliseconds) as the observation time and rejects missing, malformed, or future timestamps. Request-start time is no longer misrepresented as exchange observation time; network latency naturally makes the snapshot older.
- The public margin order documentation identifies `SmallOrder` as a margin-order failure similar to spot, but does not publish a margin-specific numeric threshold in the endpoint section. The generic options minimum is audit-only in paper mode; no real order endpoint is called.

## Public GitHub research and reusable findings

These repositories were reviewed as references, not dependencies to import wholesale:

1. [arh1018/trading-bot (nbtrend)](https://github.com/arh1018/trading-bot)
   - Useful ideas: explicit Rial/Toman boundary, unit-sanity cross-checks, order-book depth walking, minimum-order checks, stale-feed interlocks, per-market configuration, walk-forward testing, and keeping blocking REST/order work off an asyncio WebSocket loop.
   - Its README/source describes Nobitex IRT order-book/trade channels as Rial and chart OHLC as Toman. Trademun's current WebSocket adapter converts IRT market data to its internal Toman convention. Keep this boundary explicit and test it against official Nobitex data.
   - Its stated IRT minimum order amount is not to be hard-coded into Trademun without verifying the current official endpoint and whether the same rule applies to the specific margin product.

2. [hamedmiir/flextrading](https://github.com/hamedmiir/flextrading)
   - Useful ideas: modular strategy/risk/execution boundaries, configurable risk controls, dry-run operation, and structured logs.
   - It describes itself as experimental; treat it as architectural inspiration only.

3. [heppycat/nobitex](https://github.com/heppycat/nobitex) and [nucleardust/nobitex](https://github.com/nucleardust/nobitex)
   - Useful ideas: typed async public market-data clients, separate order-book/trade/candle channels, API error handling, and Centrifugo lifecycle patterns.
   - These clients also expose powerful account, trading, transfer, and withdrawal operations. Do not import broad privileged execution surfaces into this paper-only phase.

4. [adamvizly/nobitex-trader](https://github.com/adamvizly/nobitex-trader)
   - Small educational strategy example; its own README says it is incomplete. No production execution code should be reused.

## Validation status on 2026-12-18

- New tests cover quote exit worker behaviour, partial stop persistence, stale/missing snapshots, ambiguous stop/target cases, quote replay idempotency, dynamic symbol mapping/runtime subscription, options-based minimum/precision rules, exchange timestamp propagation, account-specific delegation limits, 10x-to-5x per-market leverage capping, and risk-preview parity with actual entry leverage.
- Windows full-backend CI run `50278928146` executed 1,015 tests: 1,015 passed and 1 failed. The sole failure was a test expectation incorrectly assuming the fixture had no pre-existing candle watermark; the test was corrected to assert that quote persistence preserves the existing candle watermark.
- The corrected candle-watermark test, dynamic-subscription reconciliation, quote-worker integration, SDK floor, options-based market rules, exchange-timestamp propagation, precision-aware margin exits, partial-vs-final settlement minimums, and signal-entry drift guard are being revalidated. Latest observed PR head is `7b0e9169185ee8abd919b34e20ff552bedbc5a20`; all current workflow jobs are still queued. A missing market-rules import in the entry service was found and restored. CI is not green yet. Do not describe the latest changes as CI-passing until all relevant jobs finish green.
- No merge to `main` and no production deployment are authorized by this log.

## Next engineering priorities

1. Confirm CI for dynamic WebSocket subscriptions, quote-exit integration, and the new amount-step exit tests; fix failures before treating the path as validated.
2. Add end-to-end scheduler tests proving active symbols from multiple users/sessions are subscribed and that reconnect restores the dynamic set.
3. Reconcile all price-unit boundaries: WebSocket, REST order book, candles, signals, paper entry/exit, wallet valuation, and UI display. Add factor-of-10 regression tests for IRT.
4. Confirm the user's reported 10-cent transaction path (new entry vs partial close vs final residual settlement; total notional vs token quantity) before changing the documented USDT minimum rule.
4. Verify the paper UI displays account-specific market caps consistently with the authenticated API response, and keep the 5x/10x regression cases in CI.
5. Review entry execution for order-book freshness, min notional, precision/step size, depth, and conservative sizing.
6. Reconcile fee, slippage, realized/unrealized PnL, and session aggregates from persisted fills. Keep funding-model limitations visible.
7. Finish the beginner-facing paper UI and admin monitoring only after backend data contracts and CI are stable.

## Operating rule

A code change is not considered complete merely because it was committed. Completion requires targeted tests, full CI where applicable, audit-log verification, and a clear statement of any remaining modelling limitations.