# Trademun | تریدمون

<p align="center">
  <img src="frontend/public/icon-512.png" alt="Trademun logo" width="112">
</p>

<h3 align="center">AI-Powered Financial Market Intelligence Platform</h3>
<p align="center"><strong>From Market Data to Intelligent Trading Insights.</strong></p>
<p align="center">
  <a href="https://trademun.ir/">Website</a> ·
  <a href="https://github.com/a3mun/trademun">GitHub Repository</a> ·
  <a href="https://www.linkedin.com/in/mohammadmahdi-mazinani/">Product Builder</a> ·
  <a href="README.fa.md">نسخه فارسی</a>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-Backend-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-React%20Framework-black?logo=next.js">
  <img alt="React" src="https://img.shields.io/badge/React-UI-61DAFB?logo=react&logoColor=black">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white">
</p>

Trademun is a publicly available, AI-assisted financial market analysis platform designed to monitor market data, analyze trading conditions, and help users evaluate opportunities across **cryptocurrency, Iranian stocks, and selected Forex-related markets**.

It brings together market-data integrations, technical analysis, strategy and risk profiles, signal tracking, backtesting, market scanning, real-time product updates, and an AI-powered market assistant.

> Trademun is a decision-support tool. It does not guarantee returns and should not be treated as personalized financial advice.

## Contents

- [Product vision](#product-vision)
- [Core capabilities](#core-capabilities)
- [Markets and data coverage](#markets-and-data-coverage)
- [AI-assisted market assistant](#ai-assisted-market-assistant)
- [Technology overview](#technology-overview)
- [Product development](#product-development)
- [Product builder](#product-builder)
- [Limitations and disclaimer](#limitations-and-disclaimer)

## Product vision

Financial markets generate large volumes of fragmented information. Trademun aims to make that information easier to monitor and interpret by bringing supported data sources and analytical tools into a unified experience.

The product focuses on:

- Bringing supported market data sources into one interface.
- Evaluating market conditions through technical indicators and grouped analysis.
- Presenting strategy-aware analysis for different trading horizons.
- Making signal history and backtest statistics available for evaluation.
- Providing timely product updates.
- Helping users understand analytical output through an AI assistant.

The goal is **better-structured information for more informed decisions**—not automated promises of profit.

## Core capabilities

### Technical analysis and strategy tools

- Multi-indicator technical analysis covering areas such as momentum, trend, volume, volatility, and market structure.
- Three strategy profiles:
  - **Scalp** — short-horizon trading.
  - **Swing** — medium-horizon trading.
  - **Position** — longer-horizon trading.
- Risk profiles and strategy-specific confidence thresholds.
- Signal direction, confidence, and entry/exit context, including stop-loss and take-profit levels where available.
- Signal history and outcome tracking.
- Backtest execution and performance statistics.

Analysis output depends on the selected market, available data, symbol, timeframe, strategy, and risk profile.

### Market scanner

- Scans supported symbol categories and data sources.
- Applies quality filters to reduce neutral, low-confidence, or otherwise unsuitable results.
- Uses workload-management techniques to support scanning.
- Presents ranked results in the application interface.

### Real-time experience

Trademun provides timely updates for supported market and signal-related information. Availability and update frequency depend on the relevant data source and product functionality.

### Account and product features

The product includes user-facing account and subscription features, support workflows, and additional application capabilities. Feature availability may depend on the user's account or subscription.

### Browser extension

Trademun also includes a companion browser extension. Availability may depend on the user's account and subscription.

## Markets and data coverage

Trademun currently integrates with selected providers and sources across the following areas:

| Market | Data sources |
|---|---|
| Cryptocurrency | Nobitex, Bitpin, Wallex, Tabdeal |
| Iranian stocks | TSETMC |
| Forex, metals, and selected indices | Biquote integration |

Data coverage and supported operations vary by provider. Symbol availability, historical data, and update capabilities depend on each provider and its service conditions.

## AI-assisted market assistant

Trademun includes an AI-powered assistant designed to explain market context and analytical scenarios in accessible language.

The assistant uses available market context to support user understanding. Its responses may be incomplete or incorrect and should always be checked against the underlying data and the user's own risk rules.

## Technology overview

Trademun is built with a modern application stack, including:

- **Backend:** Python and FastAPI.
- **Frontend:** Next.js, React, and TypeScript.
- **Data processing and analysis:** Python data tools and technical-analysis libraries.
- **Database:** PostgreSQL.
- **Visualization:** financial charting and data-visualization libraries.
- **Development and delivery:** Git, GitHub, and container-based deployment.

This is a product-level technology overview. Internal deployment topology, private configuration, operational endpoints, environment variables, credentials, and infrastructure instructions are intentionally not published.

## Product development

Trademun has been independently designed and developed by **Mohammad Mahdi Mazinani**, with AI tools used as part of the engineering workflow. The initial idea took shape in **August 2026**; focused product development began on **September 25, 2026** and continues through iterative releases.

### Phase 1 — Public access and user experience

- Introduced a guest experience and removed the forced redirect to the login page following the eNamad review.
- Made the homepage publicly accessible without exposing account- or subscription-gated features.
- Refined the visual identity, page atmosphere, and interface presentation.
- Improved the layout of alerts and popular symbols.
- Continued responsive refinements across mobile and desktop layouts.

### Phase 2 — Nobitex trading bot (Paper-only rollout)

- The dedicated bot dashboard, encrypted user-scoped READ credential flow, wallet snapshots, opportunity scanning, event ledger, Paper engine, risk controls, and background workers are included in the `main` production code line (release commit `ff97d66`, 2026-12-15).
- The current boundary is read-only Nobitex account access plus **Paper Trading**: opportunity screening, risk-based sizing, depth-aware simulated fills, stop-loss and staged take-profits, manual/partial simulated closes, daily-loss controls, and explicitly opted-in automatic simulated entries.
- Production Paper worker flags were observed enabled; per-user automatic entry remains opt-in and guarded. Worker flags alone do not authorize entry for every user.
- Owner-led manual acceptance testing of live market data, 15m/1h signal discovery, event history, Paper position lifecycle, costs, and resource usage is still in progress.

**Trading bot status:** The Paper-only implementation has been deployed as part of the production code line; final product acceptance and broader release remain pending. No live trading orders, withdrawals, or user-facing fund transfers are enabled. The observed Nobitex credential scope is READ. Paper results are simulations and do not predict live execution or returns.

The development approach combines product thinking and human technical ownership with AI-assisted research, implementation, review, testing, debugging, and iteration. AI tools support the workflow; product decisions, validation, and responsibility for delivery remain human-led.

## Engineering map and AI handoff

For contributors and AI coding agents, start with the repository instructions in [AGENTS.md](AGENTS.md) and the [English AI context map](AI_CONTEXT.md). The detailed Persian handoff is available in [docs/AI_HANDOFF_CONTEXT_FA.md](docs/AI_HANDOFF_CONTEXT_FA.md). For the bot, use the [architecture map](docs/TRADING_BOT_ARCHITECTURE_MAP_FA.md) and [living roadmap](docs/TRADING_BOT_ROADMAP_FA.md).

## Product builder

**Mohammad Mahdi Mazinani — AI Product Builder & Product Architect**

Trademun is an independently developed product shaped by my product vision and end-to-end development direction. My work focuses on turning product ideas and user needs into working software through product thinking, system design, AI-assisted engineering, technical validation, and iterative delivery.

Areas of responsibility:

- **Product discovery:** translating user needs and product ideas into clear scope and requirements.
- **Product and system design:** shaping the application experience and high-level technical structure.
- **AI-assisted engineering:** using AI tools to accelerate research, implementation, and problem-solving while maintaining human review and technical ownership.
- **Validation and quality:** reviewing implementation, testing behavior, debugging issues, and improving reliability.
- **End-to-end delivery:** guiding the product from concept through development, public release, and continued improvement.

**Role:** Independent AI Product Builder · Product Architect  
**Development start:** August 2026  
**Product status:** Publicly available

- **Website:** [trademun.ir](https://trademun.ir/)
- **GitHub:** [a3mun/trademun](https://github.com/a3mun/trademun)
- **LinkedIn:** [Mohammad Mahdi Mazinani](https://www.linkedin.com/in/mohammadmahdi-mazinani/)

## Limitations and disclaimer

- Market data may be delayed, unavailable, incomplete, or inconsistent across providers.
- Technical indicators and generated signals can be wrong.
- Backtest results do not guarantee future performance.
- Fees, liquidity, slippage, volatility, and execution conditions can materially change trading outcomes.
- AI-generated explanations may contain errors.
- Trademun is an analysis and decision-support product, not a broker and not a guarantee of order execution or investment returns.
- Users remain responsible for their own trading decisions and risk management.

---

<p align="center"><strong>Trademun — Clearer analysis. More informed decisions.</strong></p>
