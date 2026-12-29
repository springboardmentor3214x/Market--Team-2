# API Documentation

Interactive OpenAPI / Swagger UI is available on both environments:
- **Live (Render):** https://market-research-backend-2a07.onrender.com/docs
- **Local:** http://127.0.0.1:8000/docs

Most routers are mounted at root (`/`) and also under `/api/v1/*`. Supervisor and Report endpoints additionally provide `/api/research*` and `/api/reports*` aliases. Auth endpoints also support `/api/auth/*`.

---

## Authentication

Protected endpoints expect a Bearer JWT returned by `POST /login`:

```http
Authorization: Bearer <access_token>
```

Standard error codes across endpoints: `400` bad input/conflict, `401` missing/invalid/expired token, `403` cross-user access denied, `404` resource not found, `409` concurrent task conflict, `422` validation error, `502` upstream data error, `503` database unavailable (`/health/ready`).

---

## 1. Health & Service Info

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/` | Public | Service status, active module list (Modules 1–10), docs URL |
| `GET` | `/health` | Public | Liveness probe (`status`, `database`, `environment`) |
| `GET` | `/health/ready` | Public | Readiness probe (`SELECT 1`); returns `503` if DB is down |

---

## 2. Authentication & Profile

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/register` | Public | Register a new user (`bcrypt` password hash) |
| `POST` | `/login` | Public | Authenticate and return HS256 JWT + user object |
| `GET` | `/me` | Bearer | Return authenticated user profile and preferences |

Aliases: `/api/auth/register`, `/api/auth/login`, `/api/auth/me`.

```bash
curl -X POST https://market-research-backend-2a07.onrender.com/login \
  -H "Content-Type: application/json" \
  -d '{"email":"user@example.com","password":"YourStrongPassword1!"}'
```

---

## 3. Preferences, Watchlist & Research History

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/preferences` | Bearer | Get user's preferred market and analysis period |
| `PUT` | `/preferences` | Bearer | Update user preferences |
| `GET` | `/watchlist` | Bearer | List authenticated user's saved stocks |
| `POST` | `/watchlist` | Bearer | Add a stock (`symbol` or `ticker_symbol`, `company_name`, `exchange`) |
| `DELETE` | `/watchlist/{item_id}` | Bearer | Remove a watchlist item (UUID or ticker) owned by user |
| `GET` | `/research-history` | Bearer | List user's search/research activity (newest first) |
| `POST` | `/research-history` | Bearer | Record a research activity item |
| `DELETE` | `/research-history/{history_id}` | Bearer | Delete one history entry owned by user |
| `DELETE` | `/research-history` | Bearer | Clear all history entries for the authenticated user |

---

## 4. Stock Market Data (Module 2)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/stocks/search?query=INFY` | Public | Search tickers (Alpha Vantage + known NSE/US presets) |
| `GET` | `/stocks/{ticker}?period=3mo` | Public | Profile metadata, validated OHLCV series, DB cache (logs history if Bearer token supplied) |
| `GET` | `/stocks/{ticker}/historical?period=3mo` | Public | Validated OHLCV price array |
| `GET` | `/stocks/{ticker}/quote` | Public | Latest quote & metadata snapshot |

---

## 5. Individual Analysis Agents (Modules 3–5)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `POST` | `/analysis/fundamental` | Bearer | Calculate ratios & signal from supplied financial statement fields |
| `GET` | `/analysis/fundamental/{ticker}` | Bearer | Automatic DB/yfinance fundamental analysis with YoY growth & peers |
| `POST` | `/analysis/technical` | Bearer | Fetch Module 2 historical prices and run Technical Agent |
| `POST` | `/technical-analysis/analyze` | Bearer | Module 4 Technical Analysis (supplied OHLCV, Alpha Vantage, or `yfinance` fallback) |
| `POST` | `/analysis/news` | Bearer | Analyze supplied articles or auto-fetch live news (checks `task_id` ownership if given) |
| `GET` | `/analysis/news/{ticker}?company_name=&max_articles=12` | Bearer | Live news & official filings retrieval + sentiment & events |
| `POST` | `/analysis/risk` | Bearer | Compute risk assessment from supplied metrics & flags |
| `GET` | `/analysis/risk/{ticker}?period=1y` | Bearer | Automatic DB/multi-agent volatility, drawdown, sector risk & conflict check |

---

## 6. LangGraph Supervisor Orchestration (Module 7)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/supervisor/graph` | Public | Inspect compiled LangGraph nodes, edges, and conditional routes |
| `POST` | `/supervisor/research` | Bearer | Run full/selective multi-agent research synchronously & persist task + report |
| `POST` | `/supervisor/research/async` | Bearer | Return `202 Accepted` with `task_id` and run workflow in background |
| `GET` | `/supervisor/research/{ticker}` | Bearer | Convenience GET wrapper for supervised research |
| `GET` | `/supervisor/status/{task_id}` | Bearer | Poll task status & per-agent execution status (`403` if wrong user) |
| `GET` | `/supervisor/tasks?limit=20` | Bearer | List authenticated user's research tasks (newest first) |

Aliases: `POST /api/research`, `POST /api/research/async`, `GET /api/research/{task_id}/status`.

```bash
curl -X POST https://market-research-backend-2a07.onrender.com/supervisor/research \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"ticker":"INFY","market":"NSE","period":"6mo","agents":["fundamental","technical","news","risk"],"max_retries":1}'
```

---

## 7. AI-Powered Research Reports (Module 8)

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/reports?ticker=&limit=50` | Bearer | List saved research reports owned by the authenticated user |
| `POST` | `/reports/generate` | Bearer | Build & persist Sections A–G report from existing `task_id` OR run Supervisor for `ticker` |
| `GET` | `/reports/{identifier}` | Bearer | Fetch full structured report JSON by `report_id` or `task_id` (`403` if wrong user) |
| `GET` | `/reports/{identifier}/download?format=pdf\|markdown` | Bearer | Download report as `application/pdf` (with 4 charts) or `text/markdown` (`md` alias accepted) |
| `DELETE` | `/reports/{identifier}` | Bearer | Delete a saved report owned by the authenticated user |

Aliases: `/api/reports`, `/api/reports/generate`, `/api/reports/{identifier}`, `/api/reports/{identifier}/download`.

```bash
curl -L "https://market-research-backend-2a07.onrender.com/reports/$REPORT_ID/download?format=pdf" \
  -H "Authorization: Bearer $TOKEN" \
  -o INFY_research_report.pdf
```

### Key Response Payload Sections (`ResearchReportDocument`)
- `company_overview` (Section A)
- `fundamental_analysis` (Section B)
- `technical_analysis` (Section C — includes `trend_summary` & chart `series`)
- `news_and_sentiment` (Section D — articles, corporate events, conflict details)
- `risk_assessment` (Section E)
- `conflicting_findings` (Section F — `signal_matrix`, cross-agent & news conflicts)
- `sources_and_limitations` (Section G — timestamps, cited `sources`, `missing_sections`, `data_limitations`, `warnings`, `uncertainty_notes`, `disclaimer`)
