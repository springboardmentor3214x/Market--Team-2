# Milestone 4 — Research Reports, Dashboard, Testing & Deployment (Modules 8–10)

**Status:** ✅ Code, testing, live deployment, and documentation completed.

## Scope & Deliverables
- **Module 8 — AI-Powered Research Report Generation**
  - `backend/app/services/report_generator.py` & `backend/app/schemas/report.py`: consolidates validated outputs from all four agents (received via the LangGraph Supervisor) into Sections **A–G** (Company Overview, Fundamental Analysis, Technical Analysis + deterministic trend stats, News & Sentiment Summary, Risk Assessment, Conflicting Findings matrix, Sources/Timestamps/Limitations).
  - Optional Gemini/OpenAI narrative polish strictly guarded by a numeric grounding check with clean fallback to deterministic synthesis ($0.00/report).
  - `backend/app/services/report_exporter.py`: ReportLab PDF with running headers/footers (`Page X of Y`), XML escaping, safe URL links, and **4 in-memory thread-safe Matplotlib charts** (`price_ma`, `rsi`, `macd`, `volume`), plus GitHub-flavored Markdown export with recent 10-day snapshot table.
  - Persisted in `research_reports` (`module8_report` JSON, backward-compatible with legacy Module 7 rows) and served via `/reports` & `/api/reports` (`backend/app/routers/reports.py`) with strict user isolation.
  - UI: `src/pages/SupervisorResearch.jsx` (action bar: **Open Full Report**, **Download PDF**, **Download Markdown**) and `src/pages/ResearchReports.jsx` (saved reports sidebar, generator, Sections A–G, interactive charts).
- **Module 9 — Research Dashboard & History**
  - `src/pages/Dashboard.jsx` (`.css`): live research statistics (Total, Completed, In Progress, Reports), recent research tasks polling (`GET /supervisor/tasks`, 30 s refresh), recent reports linked directly to `/reports?report_id=...`, searchable tool cards, and workspace sidebar.
  - `src/pages/ResearchHistory.jsx` (`.css`): merges supervisor tasks and search history per user with search/filter, status badges, and **Open Report →** buttons linking directly to `/reports?task_id=...` on `COMPLETED` and `PARTIAL` tasks.
  - `src/pages/ResearchReports.jsx`: interactive **Price/MA**, **RSI(14)**, **MACD**, and **Trading Volume** charts (Recharts), full Sections A–G report view, and authenticated PDF/Markdown downloads.
  - *Stack note:* Uses Recharts + custom CSS stylesheets instead of Plotly + Tailwind CSS.
- **Module 10 — Testing, Integration, Security & Cloud Deployment**
  - **Containerization & CI:** `Dockerfile.backend`, `Dockerfile.frontend`, `docker-compose.yml`, `nginx.conf`, `.dockerignore`, `render.yaml`, `vercel.json`, `.github/workflows/ci.yml`.
  - **Production hardening:** `postgres://` URL normalization, `pool_pre_ping=True`, `ENVIRONMENT=production` enforcement for `SECRET_KEY`, strict origin-restricted CORS, structured request logging, `/health` & `/health/ready`, and HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
  - **Frontend integration:** removed all hardcoded `localhost:8000` URLs outside `src/services/api.js`.
  - **Evaluation & docs:** `EVALUATION.md`, `DEPLOYMENT.md`, `ARCHITECTURE.md`, `API_DOCUMENTATION.md`, `CONTRIBUTIONS.md`, `MILESTONE_1–4.md`, and `DEMO_AND_VIVA.md`.

## Live Deployment Evidence
- **Frontend (Vercel):** https://market-team2-deploy.vercel.app (`200 OK`)
- **API Docs (Render):** https://market-research-backend-2a07.onrender.com/docs (`200 OK`, 76 paths)
- **Readiness Probe (Render + PostgreSQL):** https://market-research-backend-2a07.onrender.com/health/ready (`200 OK`, `database: connected`, `environment: production`)
- **CORS & Auth:** allows Vercel origin (`200`), rejects untrusted origin (`400`), returns `401` on unauthenticated `/reports`, `/watchlist`, and `/supervisor/tasks`.

> **Operational reminder:** Render's free-tier PostgreSQL database expires **30 days** after creation and sleeps after inactivity (~30–60 s cold start). Export a backup (`pg_dump`) or re-provision/upgrade before the final evaluation / SME presentation if needed.

## Verification & Key Commits / PRs
- Tests: `test_module8_reports.py` (6/6) and `test_module10_integration_deployment.py` (6/6) — all passing.
- `a403d9f` → PR #6 `2e484c8` — Module 8 report generation, PDF/Markdown export, DB persistence & UI (Prem)
- `1305f79`, `ba34f7f` — Deployment configs, CI pipeline, API client fixes & E2E tests (Nisheeth)
- `ca21669` → PR #7 `5acd311` — Module 9 Dashboard & Research History (Mohan)
- `b71f7af`, `a453de7` — News agent & OpenAPI route test fixes (Mahveen)
- `2efda61`, `1a226f4`, `b6e5dba`, `1b1c4d1` → PR #8 `4278dcd` — Merges, Volume chart, History report links, `EVALUATION.md`, live URLs & Milestone 4 docs (Prem)
