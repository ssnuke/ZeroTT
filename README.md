# Upstox ZeroHero Trading Bot

## What this project is
This repository contains an intraday options and equity trading bot for the Indian market using the Upstox API. The core strategy is **Zero Hero**, designed for expiry-day “power hour” breakouts using RSI, VWAP, candlestick patterns, and a gamma‑blast volume/volatility filter. The system is built with a modular backend, database persistence, notifications, backtesting tools, and a React dashboard.

Key goals of the bot:
- Automate expiry‑day breakout trades on indices and selected stocks
- Enforce portfolio‑level risk limits and position sizing rules
- Persist trades, positions, and signals to a database
- Provide a monitoring dashboard and performance metrics
- Support repeatable historical backtesting

## How it works (high level)
1. **Configuration loads** from YAML files (with env overrides).
2. **Strategies** (currently Zero Hero) generate signals from market data.
3. **Risk Manager** validates trades (position limits, portfolio heat, circuit breaker).
4. **Execution layer** places orders (paper or live) and updates state.
5. **Database** records trades, positions, and signals.
6. **Notifications** optionally send real‑time alerts to Telegram.
7. **Dashboard API** exposes status, positions, trades, and metrics.

## Major components
### Backend (Python)
- **Trading bot**: orchestrates data fetch, signal generation, risk checks, and execution.
- **Strategies**: `ZeroHeroStrategy` implements expiry‑day power hour breakout logic.
- **Risk management**: portfolio heat, max positions, risk‑per‑trade sizing, circuit breaker.
- **Database**: SQLAlchemy models for trades, positions, signals, and daily metrics.
- **Backtesting**: replay historical data and compute performance metrics.
- **Notifications**: Telegram alerts for trades and errors.
- **FastAPI service**: serves dashboard endpoints.

### Frontend (React + Vite)
A lightweight dashboard UI served by Nginx in Docker. It consumes the FastAPI endpoints.

## Repository layout
- backend/ — trading bot, strategies, risk, database, backtesting, FastAPI
- backend/config/ — YAML config for trading, risk, symbols
- frontend/ — React + Vite dashboard
- history/ — example historical CSV data
- docker-compose.yml — local dev stack
- docker-compose.prod.yml — production stack
- run_backtest.py — CLI backtester

## Configuration
Config is loaded from YAML in backend/config and can be overridden by env vars.

### Key files
- backend/config/trading_config.yaml
- backend/config/risk_config.yaml
- backend/config/symbols_config.yaml

### Environment variables
Required for live/paper execution and notifications:
- UPSTOX_API_KEY
- UPSTOX_API_SECRET
- UPSTOX_REDIRECT_URI
- UPSTOX_ACCESS_TOKEN

Optional (database/infra):
- TRADING_ENV (development | production)
- DB_TYPE (sqlite | postgresql)
- POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB
- POSTGRES_USER, POSTGRES_PASSWORD

Telegram notifications:
- TELEGRAM_BOT_TOKEN
- TELEGRAM_CHAT_ID

## Running locally (dev)
### 1) Install backend dependencies
Use either root requirements.txt or backend/requirements.txt.

### 2) Start backend API
- Entry point: backend/app.py
- Default port: 5000

### 3) Run the trading bot
- Entry point: backend/bot.py

### 4) Start frontend
- Frontend lives in frontend/ (Vite + React)

## Docker (recommended)
The dev stack includes Postgres, backend, and frontend:
- docker-compose.yml

Production stack:
- docker-compose.prod.yml

## Backtesting
Use the CLI runner:
- backend/run_backtest.py

Examples:
- Backtest a symbol: pass --symbol "NSE_INDEX|Nifty 50"
- Backtest all available symbols: pass --all

## Risk controls (from config)
- Risk per trade (% of capital)
- Max portfolio heat
- Max concurrent positions
- Stop‑loss settings
- Daily/weekly loss limits

## Data persistence
SQLAlchemy models exist for:
- Trades
- Positions
- Signals
- Daily metrics

## Dashboard API (FastAPI)
Default endpoints:
- GET /api/status
- GET /api/positions
- GET /api/trades
- GET /api/metrics

## Notes / safety
- Paper trading is enabled by default. Switch to live only after full testing.
- Risk config is critical; review before running live.
- API credentials must be kept out of source control.

## Next steps you might consider
- Add more strategies to StrategyManager
- Improve execution logic & slippage handling
- Add WebSocket streaming for live dashboard updates
- Extend analytics/reporting