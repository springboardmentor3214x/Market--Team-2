# Performance, Reliability & Verification Report (Module 10)

Evaluated on local `main` (`2026-12-29`) using Python 3.10, `pytest`, `numpy`/`pandas`, ReportLab 4.4.9, Matplotlib 3.8.2, and Vite 8.3.8.

---

## 1. Automated Test Summary

| Test Area | Scope | Result |
| --- | --- | --- |
| News & Sentiment (`test_news_agent.py`) | Relevance, official vs. third-party classification, VADER sentiment, deduplication, event tagging, conflicts, API handlers | 7 / 7 passed |
| Risk & Fundamental (`test_risk_agent.py`) | Empty DB handling, volatility math, drawdown math, risk levels, conflicts, route registration | 5 / 5 passed |
| Phase B Fixes (`test_phase_b_fixes.py`) | Password strength, OHLCV cleaning, negative equity, `Operating Revenue`, multi-period peers, custom indicator periods, official domain check | 8 / 8 passed |
| Output Validators (`test_agent_output_validator.py`, `test_validator_combined.py`) | Schema enforcement, empty/invalid/NaN/wrong-ticker rejection, all 4 agents | All passed |
| Supervisor Orchestration (`test_supervisor_agent.py`, `test_supervisor_team_package.py`, `test_supervisor_integration.py`) | Full 4-agent workflow, bounded retries, permanent fast-fail, conflict preservation, selective runs, DB persistence, ownership isolation, `TestClient` API routes | All passed |
| Module 8 Reports (`test_module8_reports.py`) | Sections A–G assembly, DB persistence, 4-chart PDF + Markdown export, XML/pipe escaping, URL sanitization, missing-section honesty, LLM grounding guardrail, legacy hydration, `TestClient` CRUD/download/403 | 6 / 6 passed |
| Module 10 Integration & Deployment (`test_module10_integration_deployment.py`) | `/health` & `/health/ready`, Postgres URL normalization, production `SECRET_KEY` enforcement, CORS preflight, zero hardcoded localhost URLs outside `api.js`, deployment artifacts, full E2E flow | 6 / 6 passed |
| Frontend Build & Lint | `npm run build` (`vite build`) and `npm run lint` (`oxlint`) | Build passed; 0 lint errors |

---

## 2. Evaluation Metrics (Module 10 Part C)

### 2.1 Calculation Accuracy
Validated deterministic agent outputs against independent `pandas` / `numpy` / pure-Python reference formulas on a 60-day `INFY` OHLCV series and sample financial statements (`revenue=180000`, `net_income=28000`, `total_assets=200000`, `total_debt=20000`, `shareholders_equity=130000`):

| Metric | Reference Match | Absolute Difference |
| --- | --- | --- |
| Net Profit Margin (%) | Exact | `0.00` |
| Return on Equity (%) | Exact | `0.00` |
| Debt / Assets | Exact | `0.0000` |
| Debt / Equity | Exact | `0.0000` |
| Asset Turnover | Exact | `0.0000` |
| SMA(20), SMA(50), EMA(12) | Exact | `0.0` |
| MACD(12,26), Signal(9) | Exact | `0.0` |
| 20-Day Annualized Log-Return Volatility (%) | Exact | `0.0` |
| Maximum Drawdown | Exact | `0.0` |

### 2.2 Citation Coverage & Correctness
- In validated report runs (`INFY` controlled test fixture), **2 / 2 (100%)** news articles carried valid `http`/`https` source URLs and publication dates, and Section G listed **6** deduplicated source entries (market data feeds, financial statements, technical indicator engine, and cited news).
- Unsafe URLs (e.g. `javascript:`) are stripped during report assembly and export (`_safe_http_url` / `_safe_url`).
- Source domain verification prevents untrusted blogs from being labeled `official_announcement` even if headlines claim official status.
- Limitation: live external feed links depend on third-party availability and cannot be guaranteed permanently reachable.

### 2.3 Agent Completion Rate & Error Recovery
Verified across `test_supervisor_integration.py` Scenarios 1–7:
- **Full 4-agent run (valid feeds):** 4 / 4 agents completed (`workflow_status=completed`, `report_completeness=complete_full`).
- **Transient failure (timeout/connection error):** bounded retry recovered on attempt 2 and finalized as `COMPLETED`.
- **Repeated failure / exhausted retries:** failing agent marked `failed` / unavailable without fabricating output; remaining agents completed (`PARTIAL`).
- **Permanent error (`PermanentAgentError`):** skipped retries (attempt count = 1); remaining agents completed (`PARTIAL`).
- **Empty (`{}`/`None`) or invalid (`NaN`/wrong ticker) output:** rejected by semantic validator, never persisted as valid output.

### 2.4 Response Time (Local Pipeline, Excluding External Network Latency)
Measured with `time.perf_counter()` on an in-memory SQLite DB with mocked live feeds for `INFY` (60 trading days, 2 news items):

| Stage | Time | Output Size |
| --- | --- | --- |
| LangGraph Supervisor (4 agents + validation + DB save) | `106.3 ms` | Persisted task + 4 results + report |
| Module 8 report hydration (`build_report_from_task`) | `7.0 ms` | Sections A–G JSON |
| PDF export with 4 embedded charts (`price_ma`, `rsi`, `macd`, `volume`) | `1,636.0 ms` | `174,717 bytes` |
| Markdown export (with recent 10-day snapshot table) | `0.4 ms` | `11,277 chars` |
| **Total local processing (end-to-end)** | **`1,749.6 ms` (~1.75 s)** | — |

*Note:* When calling live Yahoo Finance / Alpha Vantage / RSS feeds over the internet, total wall-clock latency is dominated by external API response times (typically several seconds, bounded by 7–15 s request timeouts and 15-minute DB price caching).

### 2.5 Operational Cost
- **Default configuration (`yfinance` + RSS + deterministic synthesis):** **$0.00 per research report** (no paid API keys required).
- **Optional Alpha Vantage key:** free tier available for US stocks (automatic `yfinance` fallback if rate-limited or missing).
- **Optional LLM narrative polishing (`GEMINI_API_KEY` or `OPENAI_API_KEY`):** disabled when unset; when enabled, sends a compact validated JSON summary (excluding the full OHLCV price array) and falls back to deterministic prose if any ungrounded number is detected.

### 2.6 Report Completeness
- Full `INFY` run outputs all 7 sections (**A. Company Overview**, **B. Fundamental Analysis**, **C. Technical Analysis**, **D. News & Sentiment**, **E. Risk Assessment**, **F. Conflicting Findings**, **G. Sources, Timestamps & Limitations**) with `workflow_status=completed` and `report_completeness=complete_full`.
- Even on a complete run, missing optional items are disclosed honestly — e.g., in the single-stock benchmark DB, `missing_sections` flagged `1` item (reliable peer benchmark data unavailable in DB).
- Selective runs (e.g., Fundamental only) mark unrequested agents as `skipped` and leave all missing metrics `null`/unavailable rather than fabricating values.

---

## 3. Security Testing Summary

| Control | Verification Method | Result |
| --- | --- | --- |
| Secret hygiene | Regex scan across `backend/` & `src/` | Pass — 0 hardcoded secrets in production code (only 2 negative-assertion strings inside `test_supervisor_agent.py`) |
| Dangerous code patterns | Scan for `eval`, `exec`, `subprocess`, `pickle`, `yaml.load`, `dangerouslySetInnerHTML`, raw SQL f-strings, wildcard CORS | Pass — 0 hits |
| Password & JWT security | Code review + unit tests (`test_supervisor_agent.py`, `test_phase_b_fixes.py`) | Pass — `bcrypt` (12 rounds), HS256 JWT (`sub`, `exp`, `iat`), `ENVIRONMENT=production` fails fast if `SECRET_KEY` missing |
| Cross-user isolation (`403`) | `TestClient` E2E tests (`test_module8_reports.py`, `test_module10_integration_deployment.py`, `test_supervisor_integration.py`) | Pass — User B blocked with `403` on User A's tasks, reports, and downloads; empty isolated lists on `/watchlist`, `/reports`, `/research-history` |
| Live CORS & auth probes | Direct HTTPS requests against Render backend (`2026-12-29`) | Pass — allows Vercel origin (`200`), blocks untrusted origin (`400`), returns `401` on unauthenticated `/reports`, `/watchlist`, `/supervisor/tasks` |
| HTTP security headers | `TestClient` response check (`backend/main.py` middleware) | Pass — `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy` |
| Export & citation safety | Special-character & `javascript:` URL test (`test_module8_reports.py`) | Pass — ReportLab XML escaping, Markdown pipe escaping, `http`/`https`-only URL allow-list, official news domain check |

---

## 4. Known Limitations & Hardening Roadmap

- **Rate limiting (future enhancement):** public read-only `/stocks/*` endpoints and `/login` / `/register` do not yet enforce per-IP rate limits (recommended before scaling beyond demo traffic).
- **Render free-tier hosting limits:** free-tier PostgreSQL expires 30 days after creation (back up with `pg_dump` or upgrade for persistent hosting), and free-tier web services sleep after inactivity (~30–60 s cold start).
- **Frontend lint warnings:** `oxlint` passes with 0 errors and 7 React hook/effect warnings (`set-state-in-effect` / `exhaustive-deps`) in pre-existing pages (`Watchlist`, `FundamentalAnalysis`, `NewsAnalysis`, `RiskAnalysis`, `ResearchHistory`, `Dashboard`).
- **Pre-existing external-data constraints:** Peer comparison depends on comparable sector tickers already cached in the database; historical technical indicators describe past market behavior and do not predict future prices.
