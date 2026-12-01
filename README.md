# Trademun | تریدمون

<p align="center">
  <img src="frontend/public/icon-512.png" alt="Trademun logo" width="112">
</p>

<h3 align="center">AI-Powered Financial Market Intelligence Platform</h3>
<p align="center"><strong>From Market Data to Intelligent Trading Insights.</strong></p>
<p align="center">
  <a href="https://trademun.ir/">Website</a> ·
  <a href="https://github.com/a3mun/tradeyar">GitHub Repository</a> ·
  <a href="https://www.linkedin.com/in/mohammadmahdi-mazinani/">Product Builder</a> ·
  <a href="README.fa.md">نسخه فارسی</a>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-Backend-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white">
  <img alt="Next.js" src="https://img.shields.io/badge/Next.js-16-black?logo=next.js">
  <img alt="React" src="https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black">
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-Database-4169E1?logo=postgresql&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-Deployment-2496ED?logo=docker&logoColor=white">
</p>

Trademun is an AI-assisted financial market analysis platform built to monitor market data, analyze trading conditions, and help users evaluate opportunities across **cryptocurrency, Iranian stocks, and Forex-related markets**.

It brings together market-data integrations, technical analysis, strategy and risk profiles, signal tracking, backtesting, real-time updates, scanning tools, and an AI-powered market assistant in one product.

> Trademun is a decision-support tool. It does not guarantee returns and should not be treated as personalized financial advice.

## Contents

- [Product vision](#product-vision)
- [Core capabilities](#core-capabilities)
- [Markets and data integrations](#markets-and-data-integrations)
- [AI assistant](#ai-assistant)
- [System architecture](#system-architecture)
- [Technology stack](#technology-stack)
- [Security and reliability](#security-and-reliability)
- [Run with Docker](#run-with-docker)
- [Development journey](#development-journey)
- [Product builder](#product-builder)
- [Roadmap](#roadmap)
- [Limitations and disclaimer](#limitations-and-disclaimer)

## Product vision

Financial markets generate large volumes of fragmented information. Trademun aims to make that information easier to monitor and interpret by combining multiple data sources with a consistent analysis workflow.

The product focuses on:

- Bringing supported market data sources into one interface.
- Evaluating market conditions through technical indicators and grouped analysis signals.
- Presenting strategy-aware analysis for different trading horizons.
- Making signal history and backtest statistics available for evaluation.
- Delivering timely updates through API and real-time communication.
- Helping users understand analytical output through an AI assistant.

The goal is **better-structured information for more informed decisions**—not automated promises of profit.

## Core capabilities

### Technical analysis and strategy engine

- Multi-indicator technical analysis organized around analytical groups such as momentum, trend, volume, volatility, and market structure.
- Three strategy profiles:
  - **Scalp** — short-horizon trading.
  - **Swing** — medium-horizon trading.
  - **Position** — longer-horizon trading.
- Risk profiles and strategy-specific confidence thresholds.
- Signal direction, confidence, entry/exit context, stop-loss and take-profit levels where available.
- Signal history and outcome tracking.
- Backtest execution and performance statistics.

The exact analysis output depends on the selected market, data source, symbol, timeframe, strategy, and risk profile.

### Market scanner

- Scans supported symbol categories and data sources.
- Applies quality filters to remove neutral, low-confidence, or otherwise disqualified results.
- Uses bounded concurrency and a short-lived result cache to manage scan workload.
- Returns ranked opportunities to the application interface.

### Real-time market updates

The backend exposes WebSocket-based functionality for live application updates, including market and signal-related information. The exact events available depend on the endpoint and connected service.

### User and subscription features

The repository includes backend functionality for:

- OTP/JWT-based authentication.
- User and subscription management.
- Access checks for protected services.
- Payment integration through Zibal.
- Support ticket workflows.
- Browser-extension token and download endpoints.
- Administrative API functionality.

### Browser extension

The repository includes a packaged Trademun browser extension and backend endpoints for authenticated downloads and extension-token verification. Availability can depend on the user's account and subscription.

## Markets and data integrations

The current source-selection logic identifies these active source families:

| Market / source | Integration |
|---|---|
| Cryptocurrency | Nobitex |
| Cryptocurrency | Bitpin |
| Cryptocurrency | Wallex |
| Cryptocurrency | Tabdeal |
| Iranian stocks | TSETMC |
| Forex, metals and selected indices | Biquote integration |

Data coverage and supported operations are not identical across providers. Symbol availability, candle history, order-book data, and real-time capabilities depend on each provider's API and the relevant implementation.

## AI assistant

Trademun includes a backend AI endpoint for its market assistant.

- **Inference provider:** Cloudflare Workers AI.
- **Model configured in the current backend:** Meta Llama 3.1 8B Instruct.
- The backend sends market context and a structured system prompt to the model.
- Requests are subject to access checks and rate limiting.
- The assistant is intended to explain market context and scenarios in accessible language.

The AI assistant is an explanatory aid. Its output can be incomplete or incorrect and should be checked against the underlying market data and the user's own risk rules.

## System architecture

The project separates the Python API and analysis services from the Next.js application. Market-source adapters feed the analysis layer; API and WebSocket endpoints expose selected results to the frontend and supporting product features.

~~~mermaid
flowchart TD
    A["Market data providers"] --> B["Source adapters and data fetching"]
    B --> C["Normalization and analysis services"]
    C --> D["Technical analysis and strategy engine"]
    D --> E["Risk filters and signal evaluation"]
    E --> F["Signal history and backtesting"]
    F --> G["FastAPI"]
    G <--> H["WebSocket services"]
    G --> I["Next.js application"]
    G --> J["Market scanner"]
    G --> K["AI assistant"]
    I --> L["Users and dashboard"]
~~~

This diagram is a high-level view of the repository structure, not a deployment topology or a guarantee that every provider supports every data path.

## Technology stack

### Backend and data

| Technology | Role |
|---|---|
| Python | Backend language |
| FastAPI | HTTP API |
| SQLModel | Data models and database interaction |
| PostgreSQL / psycopg | Production database integration |
| pandas / NumPy | Data processing |
| pandas-ta-classic | Technical-analysis indicators |
| APScheduler | Scheduled jobs |
| Uvicorn | ASGI server |
| WebSockets / Centrifuge client libraries | Real-time communication integrations |
| pytest / HTTPX | Testing dependencies |

### Frontend

| Technology | Role |
|---|---|
| Next.js 16 | React application framework |
| React 19 | UI library |
| TypeScript | Typed application development |
| Tailwind CSS 4 | Styling |
| Zustand | Client-side state management |
| Framer Motion | Motion and interaction |
| Lightweight Charts / Recharts | Charting and data visualization |
| Lucide React | Icons |

### Infrastructure

- Docker and Docker Compose.
- PostgreSQL 16 container in the Compose configuration.
- Caddy as reverse proxy.
- Environment-based configuration for deployment secrets and service settings.
- Git and GitHub for source control.

## Security and reliability

Security controls implemented in the repository include:

- OTP and JWT authentication flows.
- Expiration and one-time-use checks for OTP records.
- Access dependencies for protected API routes.
- Rate-limiting helpers for selected endpoints.
- Constant-time comparison for administrative API-key checks.
- Server-side validation of sensitive operations.
- Environment-based configuration for secrets.
- Generic public-facing server errors with detailed diagnostics kept in server logs, where implemented.

Security is an ongoing engineering responsibility. The effective protection of a deployed instance also depends on correct environment configuration, reverse-proxy settings, secret management, infrastructure access controls, and operational procedures. This README is not a security audit or certification.

## Run with Docker

The repository includes a Docker Compose deployment definition for PostgreSQL, the API, scheduler, frontend, and Caddy.

1. Clone the repository:

   ~~~bash
   git clone https://github.com/a3mun/tradeyar.git
   cd tradeyar
   ~~~

2. Create the environment file from the example:

   ~~~bash
   cp .env.example .env
   ~~~

3. Review .env.example and configure the required values in .env. In particular, set a strong POSTGRES_PASSWORD and provide the credentials required by the integrations you intend to enable. Never commit your real .env file or production secrets.

4. Build and start the services:

   ~~~bash
   docker compose up -d --build
   ~~~

5. Check service status and logs:

   ~~~bash
   docker compose ps
   docker compose logs -f api
   ~~~

The Compose file contains deployment-specific hostnames and public API/WebSocket URLs. Review those values, the Caddy configuration, and the environment settings before using this setup in another environment. A successful container start alone does not confirm that all external integrations are configured.

## Development journey

Trademun has evolved through iterative development phases, from the initial analysis backend to a multi-service product with a modern frontend, market integrations, scanning, backtesting, authentication, subscriptions, an extension workflow, and deployment hardening.

Major milestones represented in the repository history include:

1. Initial market-analysis foundations and signal logic.
2. Migration to a FastAPI backend and Next.js frontend.
3. Real-time communication, scanning, and backtesting capabilities.
4. UI and analytics improvements.
5. Docker-based deployment foundations.
6. AI assistant and notification-related product features.
7. Administrative, subscription, and support workflows.
8. Chrome extension integration.
9. Additional market coverage, including Forex-related instruments.
10. Security, authentication, and error-handling improvements.

The latest README-history update currently present on the default branch references phase **17.92** (commit dated 2026-11-30). Phase labels are project-specific milestones; they should not be interpreted as independently released software versions.

## Product builder

**Mohammad Mahdi Mazinani — AI Product Builder & Product Architect**

Trademun is built under my product vision and development direction. My work focuses on turning product ideas and business needs into working software through product thinking, system architecture, AI-assisted engineering, technical validation, and end-to-end delivery.

My approach treats AI as an engineering collaborator—not as an unchecked code generator. The workflow includes defining requirements, making architectural decisions, directing AI-assisted implementation, reviewing changes, testing behavior, debugging issues, and iterating toward a deployable product.

Areas of responsibility:

- **Product discovery:** translating user and business needs into product scope and requirements.
- **Product and system architecture:** defining application structure, service boundaries, data flows, and technical trade-offs.
- **AI-assisted engineering:** using AI tools to accelerate research, implementation, and problem-solving while retaining human review and technical ownership.
- **Validation and quality:** reviewing generated code, debugging, testing, and checking system behavior.
- **End-to-end delivery:** coordinating the development lifecycle from concept through implementation, deployment, and iteration.

**Role:** AI Product Builder · Product Architect

- **LinkedIn:** [Mohammad Mahdi Mazinani](https://www.linkedin.com/in/mohammadmahdi-mazinani/)
- **GitHub:** [@a3mun](https://github.com/a3mun)

## Roadmap

Potential areas for continued product development include:

- Broader automated test coverage for data adapters, analysis workflows, and API contracts.
- More transparent signal evaluation and performance reporting.
- Improved observability for background jobs, provider health, and real-time connections.
- Clearer documentation for local development and integration setup.
- Continued security reviews and operational hardening.

This is a forward-looking list, not a statement that these items are already implemented or scheduled for a specific release.

## Limitations and disclaimer

- Market data can be delayed, unavailable, incomplete, or inconsistent across providers.
- Technical indicators and generated signals can be wrong.
- Backtest results do not guarantee future performance.
- Fees, liquidity, slippage, volatility, and execution conditions can materially change trading outcomes.
- AI-generated explanations may contain errors.
- Trademun is an analysis and decision-support product, not a broker and not a guarantee of order execution or investment returns.
- Users remain responsible for their own trading decisions and risk management.

---

<p align="center"><strong>Trademun — Clearer analysis. More informed decisions.</strong></p>
