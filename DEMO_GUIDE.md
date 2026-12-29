# Demo Guide

This guide walks through a complete end-to-end demonstration of **Market Research AI** on the live cloud deployment or locally.

---

## Live Deployment Links

- **Live Application (Vercel):** https://market-team2-deploy.vercel.app
- **API Documentation (Render / Swagger):** https://market-research-backend-2a07.onrender.com/docs
- **Backend Readiness Probe (Render + PostgreSQL):** https://market-research-backend-2a07.onrender.com/health/ready

Local equivalents (when running `python main.py` + `npm run dev`):
- **Frontend:** http://localhost:5173
- **Backend Docs:** http://127.0.0.1:8000/docs
- **Readiness Probe:** http://127.0.0.1:8000/health/ready

> **Tip:** Render's free-tier backend sleeps after inactivity. Open `/health/ready` ~1 minute before starting so the service is already awake.

---

## Example Workflow (`INFY`, NSE, `6mo`)

### Step 1 — Register & Sign In
1. Open the app and navigate to **Register** (`/register`).
2. Create an account using a valid email and password meeting the strength rules (minimum length with uppercase/lowercase/digit).
3. Sign in at **Login** (`/login`).

**Expected output:** Redirect to **Dashboard** (`/dashboard`) with an active JWT session stored in `sessionStorage`.

### Step 2 — Explore Stock Profile & Historical Prices
1. Open **Stock Research** (`/stock-research`).
2. Search for **`INFY`** (Infosys Limited, NSE) and load historical data.

**Expected output:** Company profile metadata, latest quote, Pandas-validated OHLCV history, and price chart.

### Step 3 — Run Multi-Agent Supervisor Research
1. Open **Full Market Research** (`/supervisor-research`).
2. Set:
   - **Stock Ticker:** `INFY`
   - **Market:** `NSE`
   - **Research Period:** `6 Months` (`6mo`)
   - **Agents:** Keep all four selected (`Fundamental`, `Technical`, `News & Sentiment`, `Risk`)
3. Click **Run Full Market Research**.

**Expected output:**
- Overall workflow badge (`completed` or `partial` if an external provider is unavailable).
- **Agent Execution Status** cards showing attempts and semantic validation status (`valid`) for each agent.
- **LangGraph Execution Trace** showing the exact node flow (`load_market_data` → `supervisor_plan` → `run_fundamental` → `run_technical` → `run_news` → `run_risk` → `supervisor_validate_and_route` → `supervisor_finalize`).
- **Conflicting Findings** section transparently surfacing any divergence across agents or news reports.
- Action bar with **Open Full Report**, **Download PDF**, and **Download Markdown**.

### Step 4 — Inspect the Consolidated Research Report
1. Click **Open Full Report** (navigates to `/reports?task_id=...`).
2. Review all seven sections:
   - **A. Company Overview** — name, ticker, exchange, sector, industry, description, dates, and period.
   - **B. Fundamental Analysis** — revenue, net income, margins, debt ratios, P/E, P/B, ROE, YoY growth, and peer note.
   - **C. Technical Analysis** — SMA, EMA, RSI, MACD, volatility, trend summary, **4 interactive charts** (Price & Moving Averages, RSI(14), MACD, Trading Volume), and historical-only caveat.
   - **D. News & Sentiment Summary** — sentiment breakdown bar, corporate events, publication dates, official vs. third-party labels, and clickable original URLs.
   - **E. Risk Assessment** — volatility, maximum drawdown, financial & sector risks, and alternative scenarios.
   - **F. Conflicting Findings** — 4-agent signal comparison matrix and conflict explanations.
   - **G. Sources, Timestamps & Limitations** — generation/retrieval timestamps, full source table, missing sections, limitations, warnings, and disclaimer.

**Expected output:** Complete structured report rendered from validated calculations with zero invented numbers.

### Step 5 — Download PDF & Markdown Reports
1. Click **Download PDF** and open the downloaded `.pdf`.
2. Click **Download Markdown** and open the downloaded `.md`.

**Expected output:**
- **PDF:** Formatted report with signal scorecard, Sections A–G, 4 embedded charts (Price/MA, RSI, MACD, Volume), clickable links, `Page X of Y` footers, and disclaimer.
- **Markdown:** Structured headings, escaped tables, recent 10-day snapshot (including Volume), source links, timestamps, and disclaimer.

### Step 6 — Watchlist, Dashboard & Research History
1. Open **My Watchlist** (`/watchlist`) and save **`INFY`**.
2. Open **Dashboard** (`/dashboard`) to verify live **Total Research Tasks**, **Completed**, **In Progress**, **Research Reports**, **Recent Research Tasks**, and **Recent Research Reports**.
3. Open **Research History** (`/research-history`), locate the **`INFY`** task, and click **Open Report →**.

**Expected output:** Saved watchlist item persists across refreshes, history merges supervisor tasks and search logs for the logged-in user only, and **Open Report →** opens the exact report.

### Step 7 — Verify API Documentation & Health (Optional)
1. Open `/health/ready` and verify `{"status":"ready","database":"connected","environment":"production"}`.
2. Open `/docs` to inspect all endpoints (auth, stocks, analysis agents, supervisor, and reports).

**Expected output:** `200 OK` on health/docs; unauthenticated requests to `/reports`, `/watchlist`, and `/supervisor/tasks` return `401 Unauthorized`.

---

## Troubleshooting

| Issue | Likely Cause | Fix |
| --- | --- | --- |
| First request hangs ~30–60 s on Render | Free-tier backend sleeping after inactivity | Open `/health/ready` once and wait for `{"status":"ready"}`, then retry in the frontend |
| `Could not validate credentials or token expired` | Token expired (24 h) or backend restarted without a fixed `SECRET_KEY` | Log in again; set a persistent `SECRET_KEY` in `.env` (local) or Render env vars |
| `Alpha Vantage API key is missing` on US stocks | Running an older checkout or no local key | Pull latest `main` — Technical Analysis automatically falls back to `yfinance` for both US and Indian (`.NS`/`.BO`) tickers |
| News section marked `unavailable` or `partial` | Third-party RSS / Yahoo Finance feed unreachable or rate-limited | Expected fault-tolerant behavior (no fake news generated); retry after a moment |
| Slow live report generation | External market/news APIs responding slowly | Check internet connectivity or retry with a shorter period (`3mo` / `6mo`); PDF export itself takes ~1.6 s locally |
| Database errors after 30 days on Render | Free-tier PostgreSQL instance expired | Provision a fresh Postgres instance (or upgrade) and restore from your `pg_dump` backup |
| CORS error in browser console | Frontend domain not listed in `CORS_ORIGINS` | Add the exact HTTPS origin (no trailing slash, no `*`) to `CORS_ORIGINS` on Render and redeploy |
