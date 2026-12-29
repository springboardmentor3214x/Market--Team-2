# Milestone 2 — Specialized Analysis Agents & Validation (Modules 3–6)

**Status:** ✅ Completed and verified on `main`.

## Scope & Deliverables
- **Module 3 — Fundamental & Risk Analysis Agents**
  - `backend/app/services/fundamental_agent.py`: deterministic calculations for Net Profit Margin, ROE, Debt-to-Assets, Debt-to-Equity, Asset Turnover, P/E, P/B, YoY revenue/earnings growth (incl. `Operating Revenue` key for Indian stocks like `TCS.NS`), negative-equity guards, peer comparison, and rule-based signal (`STRONG` / `MODERATE` / `MIXED` / `WEAK` / `INSUFFICIENT_DATA`).
  - `backend/app/services/risk_agent.py`: annualized 20-day log-return volatility (`sqrt(252) * 100`), maximum peak-to-trough drawdown (`[0.0, 1.0]`), financial & sector risks, cross-agent conflict checks, alternative scenarios, and scoring basis.
- **Module 4 — Technical Analysis Agent**
  - `backend/app/agents/technical_analysis/` + `backend/app/services/technical_agent.py`: SMA(5, 20, 50), EMA(12, 26), Wilder RSI(14), MACD(12, 26, 9) + Histogram, custom periods, 20-day annualized volatility, and condition evaluation.
  - Automatic **Yahoo Finance (`yfinance`) fallback** in `data_fetcher.py` when `ALPHA_VANTAGE_API_KEY` is missing, rate-limited, or for Indian `.NS`/`.BO` tickers.
- **Module 5 — News & Sentiment Analysis Agent**
  - `backend/app/services/news_agent.py`: live Google News RSS & `yfinance` retrieval, company relevance filtering, VADER + financial-lexicon sentiment, verified official-domain checks, deduplication, corporate event categorization (incl. `Quarterly Financial Results`, `Dividend Announcements`, `Mergers & Acquisitions`, `Partnerships & Contracts`, `Major Project Announcements`, `Regulatory & Legal`, `Leadership Changes`), and internal conflict/rumor detection.
- **Module 6 — Data & Agent Output Validation**
  - `backend/app/validators/financial_validators.py` and `backend/app/validators/agent_output_validator.py`: OHLCV & statement checks, Pydantic schema validation, ticker/exchange-suffix matching, `NaN`/`Inf` rejection, numeric range guards, citation URL/date checks, and semantic completeness verification.
  - Persistence models in `backend/app/models/research_models.py` (`research_tasks`, `agent_results`, `source_documents`, `research_reports`).

## Verification & Key Commits
- Tests: `test_news_agent.py`, `test_risk_agent.py`, `test_phase_b_fixes.py`, `test_agent_output_validator.py`, `test_validator_combined.py` — all passing.
- Commits: `7111186` / `9b825d5` (Mohan, PR #2 & #3), `9e6b0ea` (Nisheeth), `fb9563f` / `f3d3fee` / `e62786b` / `f35c441` / `85b6283` / `8bb99b2` / `25e073a` (Prem), `b71f7af` (Mahveen).
