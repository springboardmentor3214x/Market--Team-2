# Final Demonstration Script & Technical Viva Q&A

Prepared for the Milestone 4 evaluation and Infosys SME presentation (~6–8 minute live demo).

---

## Pre-Demo Checklist (2 Minutes Before Presenting)
1. Open https://market-research-backend-2a07.onrender.com/health/ready to wake Render's free-tier backend (~30–60 s if sleeping) and confirm `{"status":"ready","database":"connected"}`.
2. Open https://market-team2-deploy.vercel.app in a clean browser tab.
3. Have a backup demo video or a pre-generated `INFY` PDF saved locally in case live Yahoo Finance/RSS feeds are slow during the call.
4. Keep `https://market-research-backend-2a07.onrender.com/docs` open in a second tab for quick backend/API proof.

---

## 9-Step Live Demo Script (Ticker: `INFY`, NSE, `6mo`)

1. **User Registration & Authentication (`/register` → `/login`)**
   - Register a demo account (or log in with your pre-created demo user).
   - Point out: `bcrypt` hashing (12 salt rounds), HS256 JWT stored in `sessionStorage`, and protected React routes.
2. **Stock Selection & Market Data (`/dashboard` → `/stock-research`)**
   - Search `INFY` (Infosys Limited, NSE) and mention how Module 2 validates OHLCV bars with Pandas and caches them in PostgreSQL (`15-min TTL`).
3. **Launch Multi-Agent Workflow (`/supervisor-research`)**
   - Enter `INFY`, Market `NSE`, Period `6mo`, keep all 4 agents checked, and click **Run Full Market Research**.
   - Explain the LangGraph `StateGraph` sequence: `load_market_data` (single shared fetch) → `supervisor_plan` → `fundamental` → `technical` → `news` → `risk` → `supervisor_validate_and_route` → `supervisor_finalize`.
4. **Supervisor Decision-Making & Validation**
   - Scroll to **Agent Execution Status** and **LangGraph Execution Trace**: highlight attempt counts, validation status (`valid`), bounded retry behavior on transient errors vs. fast-fail on permanent errors, and no fabricated outputs if an agent fails.
5. **Conflicting Signal Identification**
   - Show the **Conflicting Findings** section (and cross-check with Risk Assessment): explain that the Supervisor never hides negative or divergent signals (e.g., if Technical is bullish while Fundamental is weak/mixed or News is negative, all perspectives are shown side by side).
6. **Consolidated Research Report with Citations (`/reports?task_id=...`)**
   - Click **Open Full Report**. Walk quickly through Sections **A–G**:
     - Company Overview (description, sector, exchange, analysis window)
     - Fundamental KPIs (revenue, net income, margins, debt, P/E, P/B, ROE, YoY growth)
     - Technical Indicators + **4 interactive Recharts charts** (Price & MAs, RSI(14), MACD, Trading Volume) + historical caveat
     - News & Sentiment with publication dates, official vs. third-party badges, and clickable original URLs
     - Risk Assessment (volatility, max drawdown, sector/financial risks, scenarios)
     - Conflicting Findings matrix & Section G sources/timestamps/limitations
7. **PDF & Markdown Export**
   - Click **Download PDF** and open the downloaded file: highlight the branded layout, signal scorecard, clickable links, 4 embedded Matplotlib charts, `Page X of Y` footers, and disclaimer. Mention **Download Markdown** as well.
8. **Research History & Watchlist Persistence (`/research-history`, `/watchlist`, `/dashboard`)**
   - Add `INFY` to Watchlist, open `/dashboard` to show live task/report counts, then open `/research-history` and click **Open Report →** on the saved `INFY` task. Briefly note cross-user isolation (`403 Forbidden`).
9. **Live Cloud Deployment & Engineering Proof (`/docs`, GitHub)**
   - Switch to the Render `/docs` tab (`76` paths, `/health/ready` showing `database: connected`, `environment: production`), then briefly mention GitHub Actions CI, Docker Compose, and `EVALUATION.md` (`0.0` math diff across validated ratios/indicators, `1.75 s` local report pipeline, `$0.00`/report default cost).

---

## Technical Viva Q&A (Focused on Your Contributions)

**Q1. Why did you use LangGraph instead of calling four Python functions sequentially?**
> LangGraph gives us an explicit `StateGraph` with typed shared state (`SupervisorState`), conditional routing, per-agent execution traces, and a validate-and-retry loop (`supervisor_validate_and_route`) after every agent. That makes selective runs, bounded exponential-backoff retries for transient failures, permanent fast-fails, and partial-report handoffs deterministic and testable.

**Q2. How does the shared market data context help accuracy and performance?**
> `load_market_data` fetches company metadata, multi-period financials, and period-filtered OHLCV bars **once** into `SharedMarketContext` and shares that exact snapshot across Fundamental, Technical, News, and Risk. That prevents redundant external API calls, guarantees every agent evaluates the same ticker/exchange/window, enforces suffix consistency (rejecting e.g. `INFY.NS` with `BSE`), and catches future-dated or stale prices.

**Q3. How do you distinguish retryable errors from permanent errors?**
> `is_retryable_error()` retries transient failures (`TimeoutError`, `ConnectionError`, `OSError`, `requests.RequestException`, or messages with `429`/`502`/`503`/`504`/`timeout`/`rate limit`) up to `max_retries` with capped exponential backoff (`<= 1.5 s`). Input/configuration bugs (`PermanentAgentError`, `ValueError`, `TypeError`, `KeyError`) fail fast on attempt 1 so we don't waste latency or API quota.

**Q4. How do you prevent hallucinations or invented financial numbers?**
> All ratios (P/E, P/B, ROE, Net Margin, Debt/Assets, growth), technical indicators (SMA, EMA, RSI, MACD, volatility), and drawdown figures are computed deterministically in Python/Pandas/NumPy — never by an LLM. Module 8's default synthesis is deterministic (`$0.00`/report). When an optional LLM key is enabled to polish prose, `_is_text_numerically_grounded()` extracts every number from the LLM response and falls back to deterministic text if any ungrounded number appears.

**Q5. What happens when agents disagree or one agent fails?**
> If an agent fails or is skipped, its section is marked `failed`/`skipped` with `null` metrics and listed in `missing_sections` and `data_limitations`; the workflow finishes as `partial` instead of inventing output. `_detect_cross_agent_conflicts()` explicitly checks Technical vs. Fundamental, Technical vs. News, Fundamental vs. News, and News-internal conflicts and surfaces them in both Risk Assessment and Section F.

**Q6. How did you secure user data, API keys, and generated PDF/Markdown reports?**
> Passwords use `bcrypt` (12 rounds); sessions use HS256 JWTs signed with `SECRET_KEY` (required when `ENVIRONMENT=production`). Every user-owned endpoint verifies `current_user.user_id` and returns `403` on cross-user access. CORS strips wildcards and allow-lists the Vercel origin. HTTP security headers (`nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`) are attached on every response. PDFs XML-escape all dynamic text, Markdown escapes pipe characters, and links enforce an `http`/`https`-only allow-list.

**Q7. Why did you make PDF charts with Matplotlib's `Figure`/`FigureCanvasAgg` API instead of `pyplot`?**
> `pyplot` uses global mutable state, which isn't thread-safe under concurrent FastAPI requests. Rendering via `Figure` + `FigureCanvasAgg` into in-memory `BytesIO` buffers avoids race conditions, leaves no temp files on disk, and cleanly handles missing series.

**Q8. How did you handle cloud database compatibility and free-tier limitations?**
> Models use custom SQLAlchemy `GUID` and `JSONType` adapters so the same ORM works on SQLite locally and PostgreSQL (`UUID`/`JSONB`) in production. `normalize_database_url()` converts cloud `postgres://` URLs to `postgresql+psycopg2://`, and `pool_pre_ping=True` prevents stale-connection errors. Render's free Postgres expires after 30 days and sleeps after inactivity, so we probe `/health/ready` before demos and recommend `pg_dump` backups or upgrading for long-term hosting.

**Q9. What was wrong with Module 4 Technical Analysis earlier and how did you fix it?**
> After removing a hardcoded Alpha Vantage key for security, `data_fetcher.py` hard-failed when no local `.env` key was present (and Alpha Vantage doesn't reliably serve `.NS`/`.BO` symbols). I added an automatic `yfinance` fallback in `data_fetcher.py` when the key is missing, rate-limited, or for Indian tickers, keeping Alpha Vantage as primary for US stocks when a key is configured.
