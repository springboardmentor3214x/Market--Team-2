# System Architecture

Market Research AI is a full-stack, multi-agent stock research platform built with **React (Vite)**, **FastAPI**, **LangGraph**, **SQLAlchemy 2.0**, and **PostgreSQL** (with SQLite fallback for local development).

---

## 1. High-Level Deployment Architecture

```mermaid
flowchart LR
    User["Browser User"] -->|"HTTPS"| FE["React + Vite Frontend (Vercel / Nginx)"]
    FE -->|"REST + Bearer JWT (VITE_API_URL)"| API["FastAPI Backend (Render / Docker)"]
    API -->|"SQLAlchemy + pool_pre_ping"| DB[("PostgreSQL 16 (Prod) / SQLite (Local)")]
    API -->|"Market Data & Financials"| YF["Yahoo Finance (yfinance)"]
    API -->|"US OHLCV & Quotes (Optional Key)"| AV["Alpha Vantage API"]
    API -->|"News & Official Filings"| NEWS["Google News RSS & yfinance News"]
    API -->|"Optional Grounded Polish (Key Required)"| LLM["Gemini / OpenAI API"]
```

---

## 2. Backend Layer Structure

| Layer | Path | Responsibility |
| --- | --- | --- |
| Entry point & middleware | `backend/main.py` | Router mounting (`/`, `/api/*`, `/api/v1/*`), CORS, structured request logging, security headers, `/health` & `/health/ready` |
| Configuration & security | `backend/app/core/` | Env config (`config.py`), `postgres://` normalization, bcrypt hashing & HS256 JWT (`security.py`), auth dependency (`deps.py`) |
| Routers | `backend/app/routers/` | `auth`, `preferences`, `watchlist`, `research`, `stocks`, `analysis`, `technical_analysis`, `supervisor`, `reports` |
| Specialized agents | `backend/app/services/`, `backend/app/agents/technical_analysis/` | Fundamental, Technical (with `yfinance` fallback), News & Sentiment, and Risk agents |
| Validators | `backend/app/validators/` | OHLCV/financial statement validators + semantic agent output & handoff validators |
| LangGraph Supervisor | `backend/app/supervisor/` | `state.py` (`SupervisorState`), `nodes.py` (StateGraph workflow), `validators.py` (routing & completeness checks) |
| Report generation & export | `backend/app/services/report_{generator,exporter}.py` | Sections A–G assembly, optional grounded LLM narrative hook, ReportLab PDF + 4 in-memory Matplotlib charts, Markdown export |
| Persistence & CRUD | `backend/app/models/`, `backend/app/crud/` | Platform-independent `GUID` and `JSONType` (Postgres `UUID`/`JSONB`, SQLite `CHAR(36)`/`JSON`) |

---

## 3. LangGraph Supervisor Orchestration Flow

The Supervisor (`backend/app/supervisor/nodes.py`) fetches market data **once** into shared state (`SharedMarketContext`), executes only requested agents in a deterministic order (`fundamental` → `technical` → `news` → `risk` so Risk cross-checks the first three), semantically validates every output, applies bounded retries only for transient errors, preserves conflicting signals, and writes the consolidated `module8_report` into `research_reports`.

```mermaid
flowchart TD
    S["START"] --> L["load_market_data (Single Shared Fetch)"]
    L --> P["supervisor_plan (Queue & DB Agent Init)"]
    P -->|"next_agent"| F["run_fundamental"]
    P -->|"next_agent"| T["run_technical"]
    P -->|"next_agent"| N["run_news"]
    P -->|"next_agent"| R["run_risk"]
    P -->|"empty / done"| Z["supervisor_finalize"]

    F --> V["supervisor_validate_and_route"]
    T --> V
    N --> V
    R --> V

    V -->|"Transient error & retries left"| F
    V -->|"Transient error & retries left"| T
    V -->|"Transient error & retries left"| N
    V -->|"Transient error & retries left"| R
    V -->|"All requested handled"| Z
    Z -->|"Persist ResearchReport + module8_report"| E["END"]
```

### Key Reliability Mechanisms
- **Exchange consistency:** rejects conflicting suffix + market pairs (e.g., `INFY.NS` with `BSE`) and avoids cross-exchange mixing between NSE/BSE and US tickers.
- **Period & staleness filtering:** filters historical bars strictly to `[cutoff, today]`, excludes future-dated bars, and surfaces staleness warnings when live refresh fails.
- **Transient vs. permanent error classification:** `is_retryable_error()` retries timeouts/connection/429/5xx errors with bounded exponential backoff (capped at `1.5 s`), while `PermanentAgentError`, `ValueError`, `TypeError`, and `KeyError` fail fast on attempt 1.
- **No fabricated data:** failed, skipped, empty, or `NaN`-containing outputs are marked `failed`/`skipped` and explicitly listed in `missing_sections` and `data_limitations`.
- **Conflict preservation:** `_detect_cross_agent_conflicts()` checks Technical vs. Fundamental, Technical vs. News, Fundamental vs. News, and News-internal divergent/unconfirmed reports and forwards all conflicts into Risk and Section F.

---

## 4. End-to-End Request Lifecycle (Example: `INFY`)

```mermaid
sequenceDiagram
    actor U as User
    participant FE as React UI (Vercel)
    participant API as FastAPI (Render)
    participant SG as LangGraph Supervisor
    participant DB as PostgreSQL

    U->>FE: Log in & run research for INFY (NSE, 6mo)
    FE->>API: POST /supervisor/research (Bearer JWT)
    API->>DB: Verify JWT & create ResearchTask (PENDING -> RUNNING)
    API->>SG: Invoke StateGraph workflow
    SG->>SG: load_market_data (DB cache -> yfinance fallback)
    SG->>SG: Run Fundamental, Technical, News, Risk + validate
    SG->>DB: Upsert AgentResult & deduplicated SourceDocument rows
    SG->>SG: Assemble Module 8 Sections A-G + conflict matrix
    SG->>DB: Save ResearchReport (module8_report JSON)
    API->>DB: Finalize ResearchTask (COMPLETED / PARTIAL / FAILED)
    API-->>FE: SupervisorResearchResponse (with task_id)
    FE->>API: GET /reports/{task_id}/download?format=pdf (Bearer JWT)
    API->>DB: Verify ResearchTask.user_id ownership
    API-->>FE: PDF bytes (ReportLab + 4 Matplotlib charts)
```

---

## 5. Database Schema (Entity-Relationship Diagram)

All user-owned records (`watchlists`, `research_history`, `research_tasks`, and transitively `agent_results`, `source_documents`, and `research_reports`) are isolated by `user_id`.

```mermaid
erDiagram
    USERS ||--o{ WATCHLISTS : "saves"
    USERS ||--o{ RESEARCH_HISTORY : "logs"
    USERS ||--o{ RESEARCH_TASKS : "owns"
    RESEARCH_TASKS ||--o{ AGENT_RESULTS : "records"
    RESEARCH_TASKS ||--o{ SOURCE_DOCUMENTS : "cites"
    RESEARCH_TASKS ||--o| RESEARCH_REPORTS : "produces"
    COMPANIES ||--o{ STOCK_PRICES : "has"
    COMPANIES ||--o{ FINANCIAL_STATEMENTS : "reports"

    USERS {
        uuid user_id PK
        string email
        string password_hash
        json preferences
        datetime created_at
    }
    WATCHLISTS {
        uuid watchlist_id PK
        uuid user_id FK
        string ticker_symbol
        string company_name
        string exchange
        datetime added_at
    }
    RESEARCH_HISTORY {
        uuid history_id PK
        uuid user_id FK
        string ticker_symbol
        string company_name
        string analysis_period
        json research_summary
        datetime searched_at
    }
    RESEARCH_TASKS {
        uuid task_id PK
        uuid user_id FK
        string ticker_symbol
        string market
        string requested_period
        enum status
        text error_message
        datetime created_at
        datetime completed_at
    }
    AGENT_RESULTS {
        uuid result_id PK
        uuid task_id FK
        enum agent_name
        enum status
        json output_json
        text error_message
    }
    SOURCE_DOCUMENTS {
        uuid source_id PK
        uuid task_id FK
        enum source_type
        text title
        text source_url
        datetime published_at
        datetime retrieved_at
        string content_hash
    }
    RESEARCH_REPORTS {
        uuid report_id PK
        uuid task_id FK
        json report_content
        text summary
        text limitations
        datetime created_at
    }
    COMPANIES {
        string ticker_symbol PK
        string company_name
        string exchange
        string currency
        string sector
        string industry
        text description
        string website
    }
    STOCK_PRICES {
        uuid price_id PK
        string ticker_symbol FK
        date trade_date
        numeric close_price
        bigint volume
    }
    FINANCIAL_STATEMENTS {
        uuid statement_id PK
        string ticker_symbol FK
        string statement_type
        date period_ending
        json statement_data
    }
```

*Note:* `stock_metadata` and `historical_prices` cache Module 2 quotes and OHLCV bars for fast repeat lookups (15-minute TTL).

---

## 6. Frontend Routes (`src/App.jsx`)

| Route | Component | Access | Purpose |
| --- | --- | --- | --- |
| `/`, `/register`, `/login` | `Register`, `Login` | Public | Account creation & JWT login |
| `/dashboard` | `Dashboard` | Protected | Recent tasks, recent reports, workspace cards |
| `/stock-research` | `StockResearch` | Protected | Stock search, profile, price history |
| `/fundamental-analysis` | `FundamentalAnalysis` | Protected | Standalone Fundamental Agent UI |
| `/technical-analysis` | `TechnicalAnalysis` | Protected | Standalone Technical Agent UI |
| `/news-analysis` | `NewsAnalysis` | Protected | Standalone News & Sentiment Agent UI |
| `/risk-analysis` | `RiskAnalysis` | Protected | Standalone Risk Agent UI |
| `/supervisor-research` | `SupervisorResearch` | Protected | LangGraph multi-agent orchestration + direct PDF/MD export |
| `/reports` | `ResearchReports` | Protected | Full Sections A–G report viewer, 4 Recharts charts, saved reports, PDF/MD downloads |
| `/research-history` | `ResearchHistory` | Protected | Combined task & search history with **Open Report →** links |
| `/watchlist` | `Watchlist` | Protected | Per-user saved stocks |
| `/preferences` | `Preferences` | Protected | Default market & analysis period |

All API calls route through `src/services/api.js` using `import.meta.env.VITE_API_URL` (default `http://127.0.0.1:8000`) and attach `Authorization: Bearer <token>` from `sessionStorage`.
