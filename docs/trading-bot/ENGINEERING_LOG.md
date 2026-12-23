# Trading Bot Engineering Log

Last updated: historical engineering notes through 2026-12-18
Branch recorded in this historical snapshot: `feature/trading-bot-nobitex-v1`

> Live branch/HEAD, owner constraints, priorities and checklist status are maintained in `docs/AI_HANDOFF_MASTER_FA.md`. This log is technical history; do not treat its branch or status lines as current.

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
- TP legs are rounded down; a final TP leg absorbs residual precision dust when the ladder allocates the full original quantity. A TP leg below one close-precision step is blocked and audited rather than marked executed. Intermediate partial TP notional below the observed 0.5 USDT margin minimum is blocked; the worker can continue to a later touched target, and final full settlement is exempt. Stop partials retain the remainder for retry.
- Legacy positions without a stored amount step retain their historical behavior; new positions carry the rule snapshot. This is a compatibility fallback, not proof of current exchange precision.
- Added regression coverage for partial depth rounding, fractional TP sizing, final-leg dust closure, and precision-blocked TP. CI is required before this work is considered validated.

### Quote-worker integration and SDK compatibility

- The Scheduler starts its own process-local public Nobitex WebSocket feed and registers `trading_bot_paper_quote_exit_manager` every 2 seconds when the paper position worker is enabled.
- Quote exits are evaluated from fresh exchange trade timestamps and executable order-book depth. The worker does not use REST fallback, credentials, entry logic, or exchange order submission.
- Dynamic channel cleanup calls Centrifuge Python's `remove_subscription()` after unsubscribe. The dependency floor is therefore raised from `centrifuge-python>=0.2.0` to `centrifuge-python>=0.7.0`, the release whose documented lifecycle API includes subscription removal. CI must still verify the installed runtime and lifecycle tests.
- The worker currently bounds each cycle to 20 active sessions and 10 open positions per session (at most 200 symbols). Session/position selection is ordered by oldest update; a future multi-user scale-out should add a persisted fair-rotation cursor so inactive-but-open positions cannot be starved when the limits are exceeded.

### Notional versus collateral observability

- Entry responses now return `notional_usdt` and `min_order_notional_usdt` separately from `margin_usdt`. This prevents a leveraged trade's collateral from being confused with its exchange order notional.
- The symbol-specific risk preview fetches `/v2/options` for market precision and retains `minOrders.usdt` as a generic spot reference only. A user manually verified on the live Nobitex margin UI on 2026-12-18 that total position notional below 0.5 USDT is rejected and 0.5 USDT is accepted; at 2x, the collateral was approximately 0.2–0.25 USDT while the position notional was 0.5 USDT. The paper engine therefore uses an observed `0.5 USDT` minimum notional independent of leverage; the model's base collateral estimate is notional / effective leverage before entry fees or any exchange-specific reserve. Nobitex's position-list API separately reports actual `collateral`; the paper estimate must not be presented as the exact exchange-locked amount. This is empirical UI evidence, not a published numeric API guarantee.
- Position API now returns `initial_notional_usdt` and `remaining_notional_usdt`. Initial notional uses the actual entry fill price × original quantity; remaining notional uses the latest executable-side mark when available, otherwise the stored entry fill as a reference fallback.
- The open-position detail card and closed-trade XLSX export expose both notional values. Regression tests assert API and export arithmetic, and risk-preview tests verify the 0.5 USDT floor is compared to notional rather than margin, including the 2x case where 0.25 USDT collateral represents 0.5 USDT notional.
- IRT margin execution remains unsupported. Although Trademun's shared market data layer maps and converts IRT quotes, the paper ledger, fee/PnL currency basis, market minimums, and buy-side delegation capacity are currently USDT-centric. Supporting IRT requires a complete quote-currency normalization and USDT conversion model across entry, risk, PnL, costs, and reporting; adding an IRT ticker alone would create unit errors.

### Signal-price execution parity

- The signal engine's `signal_entry_price` is the reference from which its SL/TP geometry was calculated; the refreshed display quote is not interchangeable with that reference.
- Paper entry now compares the live order-book midpoint and then the final depth-weighted VWAP against the signal reference. Entry is blocked if the actual fill would be outside the stop-to-TP1 range or has drifted more than 0.25R from the signal reference (R = original signal-entry-to-stop distance).
- The accepted signal reference, actual execution reference, drift in R, and drift percentage are persisted with the immutable entry snapshot and returned for audit. This prevents a stale 15m/1h signal from being entered materially late while retaining the canonical Trademun analyzer.
- The entry service's market-rules imports were restored explicitly; the service references `fetch_public_market_rules`, `round_quantity_down`, and `NobitexMarketRulesError`, so a missing import would otherwise break every new paper entry before sizing.

### Entry market rules and exchange timestamp integrity

- Official Nobitex `/v2/options` exposes `minOrders`, `amountPrecisions`, and `pricePrecisions`. Paper entry requires the per-symbol amount precision, rounds quantity down (never up), re-walks the same order-book snapshot at the rounded quantity, and stores the rule snapshot with the entry for audit. The generic `minOrders.usdt` field is retained as reference metadata only.
- Evidence review: official spot docs explicitly state an 11 USDT minimum total notional for `POST /market/orders/add`; the public options sample exposes `minOrders.usdt = 11`. Official margin docs list `SmallOrder` for `POST /margin/orders/add` as “similar to spot”, but do not state a separate numeric USDT threshold in the margin endpoint section. The generic 11 USDT setting is therefore retained for audit only and is not used as the margin rule.
- User-observed margin UI rule (2026-12-18): a margin order with total position notional below 0.5 USDT is rejected; 0.5 USDT is accepted. At 1x, collateral is approximately 0.5 USDT. At 2x, the user observed approximately 0.2 USDT collateral for a 0.5 USDT notional position. This strongly indicates the threshold is on total notional, not collateral, and is independent of leverage. The exact displayed collateral may differ slightly because of fee/rounding/reserve treatment; the paper engine must not equate collateral with notional.
- Decision for this paper-only engine: enforce `USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT = 0.5` on entry after amount-step rounding and actual depth VWAP. Store the rule and its provenance in the immutable position cost snapshot. The risk preview compares total notional to 0.5, shows the shortfall, and separately displays collateral = notional / effective leverage. The generic `minOrders.usdt = 11` remains audit-only.
- For TP exits, an intermediate partial TP must meet the observed 0.5 USDT notional floor; the final TP leg that settles the entire remaining position remains exempt, consistent with the margin settlement rule. Stop-loss and manual full-position settlement continue to prioritize closing the liability and are not blocked by the partial-TP floor. Legacy position snapshots without the explicit observed-margin rule do not inherit the 11 USDT generic spot minimum.
- This is an empirical paper-model calibration from the user's live UI observation, not a published numeric API guarantee. The actual live API may evolve or apply account/product-specific constraints; the bot remains paper-only and sends no orders. The simulator continues to enforce symbol precision, executable order-book depth, actual per-side delegation capacity, collateral/margin, risk limits, fees, and slippage.
- Scope remains USDT-quoted margin markets only. No IRT/toman market execution is planned. The API/UI expose initial and remaining notional separately from collateral so sub-1-USDT margin can be distinguished from sub-1-USDT total notional.
- Official margin API documentation allows leverage values from 1 to each market's maximum in 0.5 increments and exposes actual position `collateral` separately in `GET /positions/list`. The current paper risk settings, entry validation, and risk-preview selection still restrict leverage to whole integers. This is a confirmed parity gap and the next leverage-model task: support half-step leverage end-to-end without converting Decimal values to integers or losing account-specific delegation matching.
- When a user has an active READ-only Nobitex API key, paper entry now refreshes that user's authenticated margin-market metadata and reads the current per-market delegation limits. It validates the requested leverage against the account-specific market cap, risk profile, correct buy/sell side, and remaining delegation capacity (buy limit in quote currency; sell limit in base currency). No TRADE permission is required and no exchange order is submitted.
- The configured leverage is treated as a ceiling. For each paper entry, the engine selects the highest whole-number leverage not exceeding the user's ceiling, that market's cap, and (when available) the account's positive delegation levels. Thus a 10x setting can open a 10x-cap market at 10x and a 5x-cap market at 5x, rather than rejecting every 5x market or falsely assuming all symbols support 10x. The requested and effective leverage are both returned and persisted.
- The paper risk-preview API now accepts the market symbol and applies the same per-market/account leverage selection before calculating margin and risk. The confirmation dialog shows both requested and effective leverage and states whether personal READ limits were checked; it no longer previews 10x and then silently opens at 5x.
- If no active account key exists, paper mode can still use public market metadata; the saved entry snapshot explicitly labels that personal limits were not checked. If an active key exists but its READ constraints cannot be retrieved, entry fails closed rather than silently falling back to public limits.
- Nobitex raw order-book `lastUpdate` and `lastTradePrice` now survive the fetcher and shared normalizer. Paper entry uses the exchange's `lastUpdate` (Unix milliseconds) as the observation time and rejects missing, malformed, or future timestamps. Request-start time is no longer misrepresented as exchange observation time; network latency naturally makes the snapshot older.
- The public margin order documentation identifies `SmallOrder` as a margin-order failure similar to spot, but does not publish a margin-specific numeric threshold in the endpoint section. The paper engine uses the user's observed 0.5 USDT total-notional rule as a provisional calibration; the generic 11 USDT options minimum remains audit-only. No real order endpoint is called.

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

- New tests cover quote exit worker behaviour, partial stop persistence, stale/missing snapshots, ambiguous stop/target cases, quote replay idempotency, dynamic symbol mapping/runtime subscription, optional generic options minimum references, USDT amount precision, exchange timestamp propagation, account-specific delegation limits, 10x-to-5x per-market leverage capping, risk-preview parity, the observed 0.5 USDT margin notional floor at 1x/2x, below-floor entry rejection, partial TP minimum handling, and legacy snapshots that must not inherit the generic 11 USDT spot minimum.
- Windows full-backend CI run `50278928146` executed 1,015 tests: 1,015 passed and 1 failed. The sole failure was a test expectation incorrectly assuming the fixture had no pre-existing candle watermark; the test was corrected to assert that quote persistence preserves the existing candle watermark.
- Latest branch head for the 0.5 USDT minimum and collateral-model changes is `0ba473086b33e940a8458b7f2b11d8c780b39956`. Eighteen PR checks observed for this head were queued at the last poll; CI is not green and the new tests have not yet been verified. Do not describe the latest changes as passing until the relevant jobs finish green.
- No merge to `main` and no production deployment are authorized by this log.

## Next engineering priorities

1. Confirm CI for dynamic WebSocket subscriptions, quote-exit integration, amount-step handling, and the new small-notional paper-entry/legacy-snapshot tests; fix failures before treating the path as validated.
2. Add end-to-end scheduler tests proving active USDT margin symbols from multiple users/sessions are subscribed and that reconnect restores the dynamic set.
3. Keep the empirically observed 0.5 USDT total-notional floor under regression coverage at boundary values (below 0.5, exactly 0.5, above 0.5) and across leverage values; distinguish estimated base collateral from actual exchange collateral in all UI and API fields.
4. Implement official Nobitex 0.5-step leverage support end-to-end in risk settings, opportunity requests, account delegation selection, position sizing, persistence, and UI; add 1.5x/2.5x and market-cap clamp tests. Verify account-specific caps and keep 5x/10x regressions.
5. Review USDT entry execution for order-book freshness, amount precision/step size, depth, delegation capacity, collateral and conservative sizing. Keep generic `minOrders.usdt = 11` as spot-only audit metadata; the paper margin model uses the observed 0.5 USDT notional rule.
6. Reconcile fee, slippage, realized/unrealized PnL, and session aggregates from persisted fills. Keep renewal-fee and funding-model limitations visible.
7. Finish the beginner-facing paper UI and admin monitoring only after backend data contracts and CI are stable.

## Operating rule

A code change is not considered complete merely because it was committed. Completion requires targeted tests, full CI where applicable, audit-log verification, and a clear statement of any remaining modelling limitations.