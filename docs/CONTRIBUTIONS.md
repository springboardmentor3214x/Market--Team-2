# Team Contributions

Individual contributions across **Market Research AI** (`springboardmentor3214x/Market--Team-2`), with supporting commits and pull requests. The counts below cover the history of [`main` at `4d41cb3`](https://github.com/springboardmentor3214x/Market--Team-2/commits/4d41cb34034fe9937c7d58b78a5ece92178a014c) on 29 December 2026.

---

## Summary Table

| Team Member | Git Author Alias(es) | Commits on `main` | Primary Focus |
| --- | --- | ---: | --- |
| **Prem Prakash Pandey** | `Prem Prakash Pandey` | 39 | FastAPI backend, Module 1–2 APIs, News & Sentiment Agent, LangGraph Supervisor, validation/retry/shared-context hardening, Module 8 Reports (PDF/MD + UI), technical `yfinance` fallback, integration merges, docs & live deployment verification |
| **Nisheeth Chandra** | `Nisheeth Chandra` | 8 | PostgreSQL/SQLAlchemy schemas & CRUD (Modules 1–3), Module 2 OHLCV validator & `yfinance` collector, Module 7 DB persistence & Member 4 integration tests, Module 10 Docker/Render/Vercel/CI deployment & E2E tests |
| **S M Mohan Kumar** | `S M Mohan Kumar` / `smmohan07` | 6 | Module 3 Fundamental & Risk agents/APIs & automated tests, Module 7 agent output validation, Module 9 Dashboard & Research History (`/supervisor/tasks` + React UI), PR #2, #3, #7 merges |
| **Mahveen Zaakia** | `mahveenzaakia` | 6 | React frontend setup & redesign (Modules 1–2 & all pages), Module 7 supervisor orchestration & UI base, Module 5/10 news categorization (`Dividend Announcements`) & OpenAPI route test fixes |

---

**Count method.** The 59 commits reachable from this snapshot include 14 merges. Each commit counts once under its author. The counts exclude unmerged branch work and the separate Vercel deployment copy. Some links below document work on feature branches. Commit volume alone does not measure effort.

Before evaluation, refresh the snapshot from the team repository and group aliases by contributor.

```sh
git fetch origin main
git rev-parse --short origin/main
git shortlog -sn origin/main
git rev-list --count origin/main
git rev-list --count --merges origin/main
```

## Detailed Breakdown by Contributor

### Prem Prakash Pandey
- **Backend foundation & Module 1–2 (`ec41f7f`, `14c7732`, `ccee560`, `f272ad0`, `b35b43e`, `c6a8a80`, `ef2cc4d`):** Built FastAPI skeleton, JWT auth/preferences/watchlist/research-history endpoints, stock search, Alpha Vantage + Pandas validation, auto-history logging, and `backend.app.main` proxy.
- **News & Sentiment Agent + UI (`fb9563f`, `f3d3fee`, `d7e4982`, `870f8d0`, `36f5a51`):** Implemented VADER + financial-lexicon sentiment agent, live source fetching, corporate event classification, conflict detection, and high-contrast frontend integration.
- **LangGraph Supervisor & hardening (`2c3ac3d`, `d94d551`, `e62786b`, `f35c441`, `85b6283`, `a2ae950`, `61704cd`, `8bb99b2`):** Designed the unified `StateGraph` orchestration, conditional routing, `SharedMarketContext` single-fetch pipeline, bounded transient retries vs. permanent fast-fail, exchange-suffix mismatch guards, future/stale date filtering, `Operating Revenue` mapping for Indian companies (`TCS.NS`), and team unification.
- **Module 8 Research Reports (`a403d9f` → PR #6 `2e484c8`, `b6e5dba`):** Implemented Sections A–G report generator, DB persistence in `research_reports`, optional LLM narrative polishing with numeric grounding check, ReportLab PDF with 4 embedded Matplotlib charts (`price_ma`, `rsi`, `macd`, `volume`), Markdown export, `/reports` & `/api/reports` routers with user isolation, and `ResearchReports.jsx` + `SupervisorResearch.jsx` download actions.
- **Reliability, integration & deployment docs (`25e073a`, `32fc2a4`, `2efda61`, `1a226f4`, `b6e5dba`, `1b1c4d1` → PR #8 `4278dcd`):** Added `yfinance` fallback to Module 4 `data_fetcher.py`, merged Nisheeth's & Mahveen's Module 10 branches cleanly, fixed expired news test dates, added `ResearchHistory` **Open Report →** links, verified live Vercel + Render deployments, and authored `README.md` live links, `EVALUATION.md`, `ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `CONTRIBUTIONS.md`, and `MILESTONE_1–4.md`.

### Nisheeth Chandra
- **Database schemas & data layer (`019c07d`, `fa6dc45`, `817e64f`, `9e6b0ea`, `fdcf2fa`, `b5c819b`):** Implemented Module 1 PostgreSQL/SQLAlchemy models, Module 2 market data schema/validator/`yfinance` collector, Module 3 `research_tasks`, `agent_results`, `source_documents`, `research_reports` tables, and CRUD helpers.
- **Module 7 persistence & integration (`a84a026`):** Hardened Supervisor error handling, DB task tracking, `/api/research` routes, and Member 4 integration test scenarios (Scenarios 1–7).
- **Module 10 deployment & CI (`1305f79`, `ba34f7f`):** Created `Dockerfile.backend`, `Dockerfile.frontend`, `docker-compose.yml`, `nginx.conf`, `render.yaml`, `vercel.json`, `.github/workflows/ci.yml`, `DEPLOYMENT.md`, `postgres://` URL normalization, `pool_pre_ping`, `/health/ready`, request logging middleware, frontend API-client migration (`Login.jsx`, `Register.jsx`, `TechnicalAnalysis.jsx`), and `test_module10_integration_deployment.py`.

### S M Mohan Kumar
- **Module 3 Financial Analysis & tests (`7111186` → PR #2 `e82271d`, `9b825d5` → PR #3 `980607a`):** Built Fundamental and Risk analysis agents/APIs and automated Module 3 API tests.
- **Module 7 validation (`0611ea6`):** Built `agent_output_validator.py` schema and output-integrity validation layer.
- **Module 9 Dashboard & Research History (`ca21669` → PR #7 `5acd311`):** Added `GET /supervisor/tasks` endpoint, upgraded `Dashboard.jsx`/`.css` with live task stats, recent tasks, and recent reports panels, redesigned `ResearchHistory.jsx`/`.css` merging supervisor tasks and search history, and expanded `test_supervisor_agent.py`.

### Mahveen Zaakia
- **Frontend foundation & redesign (`5462aaf`, `a07cf5a`, `5044892`, `513ab36`):** Created initial React (Vite) setup, Module 1 & 2 pages, and unified frontend UI redesign across all pages.
- **Module 7 supervisor base (`499d8f5`):** Implemented initial Module 7 supervisor workflow structure and `SupervisorResearch` UI concept.
- **Module 5/10 news & test fixes (`b71f7af`, `a453de7`):** Added `"Dividend Announcements"` category, `"Leadership Changes"`, category recalculation in `news_agent.py`, and updated route-registration tests to inspect `app.openapi()["paths"]`.
