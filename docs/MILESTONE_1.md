# Milestone 1 — Authentication, Workspace & Market Data (Modules 1–2)

**Status:** ✅ Completed and verified on `main`.

## Scope & Deliverables
- **Module 1 — User Authentication & Research Workspace**
  - User registration with `bcrypt` hashing (12 salt rounds) and password strength rules (`backend/app/routers/auth.py`, `backend/app/core/security.py`).
  - HS256 JWT login (`POST /login`), session profile (`GET /me`), and React `<ProtectedRoute>` guarding workspace pages.
  - Per-user **Preferences** (`GET/PUT /preferences`), **Watchlist** (`GET/POST/DELETE /watchlist`), and **Research History** (`GET/POST/DELETE /research-history`).
- **Module 2 — Stock Search & Market Data Collection**
  - Company search (`GET /stocks/search`) covering NSE/BSE and US benchmarks plus Alpha Vantage `SYMBOL_SEARCH`.
  - Historical OHLCV & quote retrieval (`GET /stocks/{ticker}`, `/historical`, `/quote`) with Pandas cleaning (deduplication, non-positive drop, chronological sort, High/Low consistency checks) and 15-minute DB caching.
  - Database schemas in `backend/app/models/{user,watchlist,research_history,market_data}.py` and root `models.py` (`companies`, `stock_prices`, `financial_statements`).
  - Frontend workspaces: `Register.jsx`, `Login.jsx`, `Preferences.jsx`, `Watchlist.jsx`, `StockResearch.jsx`.

## Key Commits
- `019c07d`, `fa6dc45`, `817e64f` — Database schemas, CRUD, Module 2 OHLCV validator & `yfinance` collector (Nisheeth)
- `ec41f7f`, `14c7732`, `ccee560`, `f272ad0`, `b35b43e`, `c6a8a80` — FastAPI auth, workspace APIs, Alpha Vantage integration & auto-history (Prem)
- `5462aaf`, `a07cf5a`, `5044892` — React setup and Module 1–2 frontend pages (Mahveen)
