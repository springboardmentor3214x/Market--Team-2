# Deployment & Integration Guide (Module 10)

This guide covers containerized deployment with **Docker Compose**, cloud deployment (**Render + Vercel**), database configuration (**PostgreSQL**), security/CORS settings, and end-to-end verification.

---

## 1. Architecture Overview

- **Frontend:** React + Vite (`src/`)
  - All API requests route through `src/services/api.js` using `VITE_API_URL`.
  - Served by Nginx (`Dockerfile.frontend` + `nginx.conf`) or Vercel (`vercel.json`) with SPA routing fallback.
- **Backend:** FastAPI + LangGraph (`backend/main.py`)
  - Containerized via `Dockerfile.backend` (`--proxy-headers --forwarded-allow-ips=*` for HTTPS reverse proxies).
  - Health probes: `GET /health` and `GET /health/ready` (verifies database connectivity with `SELECT 1`).
- **Database:** PostgreSQL 16 (or SQLite fallback for local development).
  - `normalize_database_url()` in `backend/app/core/config.py` converts cloud `postgres://` URLs to `postgresql+psycopg2://`.
  - `pool_pre_ping=True` in `backend/app/db/session.py` prevents stale connection errors in cloud Postgres.

---

## 2. Option A — Full Stack with Docker Compose

1. Copy `.env.example` to `.env` (or pass environment variables directly) and set a strong `SECRET_KEY`:
   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
2. Build and start PostgreSQL, FastAPI backend, and Nginx frontend:
   ```powershell
   docker compose up --build -d
   ```
3. Verify services and health:
   ```powershell
   docker compose ps
   curl http://127.0.0.1:8000/health/ready
   ```
4. Open the application:
   - **Frontend UI:** `http://localhost:5173`
   - **Backend Swagger Docs:** `http://127.0.0.1:8000/docs`
   - **Backend API via Nginx proxy:** `http://localhost:5173/backend-api/...`

---

## 3. Option B — Cloud Deployment (Render + Vercel)

### How the team publishes the demo

| Component | Source | Release check |
| --- | --- | --- |
| React on Vercel | Private deployment copy `p3rem/market-team2-deploy`, branch `main` | Check the production deployment and open the app over HTTPS. |
| FastAPI on Render | This team repository, branch `main`, via `render.yaml` | Verify [database readiness](https://market-research-backend-2a07.onrender.com/health/ready). |

A merge here does **not** update the private frontend copy. The deployment maintainer should sync the reviewed frontend changes, including dependency lockfiles and build configuration, to the private repository. Record the source commit and the resulting Vercel deployment together. Keep credentials and local environment files out of both repositories.

Before a demo, confirm that the production build uses `VITE_API_URL=https://market-research-backend-2a07.onrender.com` and Render allows `CORS_ORIGINS=https://market-team2-deploy.vercel.app`. Redeploy after changing build variables. Sign in, run **INFY / NSE / 6 Months**, open the report and refresh the dashboard to check persistence.

### Backend + PostgreSQL on Render (`render.yaml`)
1. Connect the GitHub repository in Render as a **Blueprint** (uses `render.yaml`).
2. Render provisions:
   - Managed PostgreSQL (`market-research-db`)
   - Docker web service (`market-research-backend`) with health check `/health/ready`
3. Set `CORS_ORIGINS` on Render to your deployed HTTPS frontend URL (e.g., `https://your-app.vercel.app`). Never use `*`.
4. Optionally configure `ALPHA_VANTAGE_API_KEY`, `REPORT_LLM_PROVIDER`, `REPORT_LLM_MODEL`, and `GEMINI_API_KEY` / `OPENAI_API_KEY` in Render environment variables.

### Frontend on Vercel (`vercel.json`)
1. Import the GitHub repository in Vercel (framework preset: **Vite**).
2. Set environment variable:
   - `VITE_API_URL=https://your-backend-service.onrender.com`
3. `vercel.json` rewrites client routes (`/dashboard`, `/supervisor-research`, `/reports`, etc.) to `/index.html`.
4. Vercel and Render automatically terminate TLS/HTTPS on deployed domains.

---

## 4. Security & Production Checklist

- `ENVIRONMENT=production` enforces a non-empty `SECRET_KEY` at startup.
- Secrets (`.env`, `SECRET_KEY`, API keys) are excluded from Git via `.gitignore` and `.dockerignore`.
- `CORS_ORIGINS` restricts cross-origin requests to authorized frontend origins only (wildcard `*` is stripped).
- User data (`watchlists`, `research_history`, `research_tasks`, `research_reports`) is strictly isolated per authenticated `user_id`.
- Automated CI (`.github/workflows/ci.yml`) runs `pytest backend/tests -v`, `npm run lint`, and `npm run build` on every push and pull request.

---

## 5. Live Deployment & Verification Evidence

### Deployed URLs
- **Live Application (Vercel):** https://market-team2-deploy.vercel.app
- **API Documentation (Render / Swagger):** https://market-research-backend-2a07.onrender.com/docs
- **Backend Readiness Check (Render + PostgreSQL):** https://market-research-backend-2a07.onrender.com/health/ready

> Note: Render free-tier instances sleep after inactivity and may take up to a minute to respond on the first request.

### Stack Summary
- **Frontend:** React + Vite hosted on Vercel (HTTPS, SPA routing via `vercel.json`)
- **Backend:** FastAPI + LangGraph hosted on Render (HTTPS, Docker via `Dockerfile.backend`)
- **Database:** Managed PostgreSQL (`pool_pre_ping=True`, `postgres://` URL normalization)
- **Security:** HTTPS, JWT authentication, strict origin-restricted CORS, per-user data isolation

### Live Production Checks (`2026-12-29`)
Non-destructive HTTP verification executed directly against the deployed services:

| Check | Target | Result |
| --- | --- | --- |
| Frontend availability | `GET https://market-team2-deploy.vercel.app` | `200 OK` (`323 ms`) |
| Backend status & modules | `GET /` | `200 OK` (`status: online`, Modules 1–8 active) |
| Database readiness | `GET /health/ready` | `200 OK` (`527 ms`, `{"status":"ready","database":"connected","environment":"production"}`) |
| OpenAPI / Swagger UI | `GET /docs` and `GET /openapi.json` | `200 OK` (`453 ms`), `76` paths registered incl. `/reports`, `/reports/{identifier}/download`, `/supervisor/tasks` |
| CORS allow-list | `OPTIONS /health` (`Origin: https://market-team2-deploy.vercel.app`) | `200 OK` (`Access-Control-Allow-Origin: https://market-team2-deploy.vercel.app`) |
| CORS rejection | `OPTIONS /health` (`Origin: https://evil.untrusted.example`) | `400` (no `Access-Control-Allow-Origin` header) |
| JWT auth enforcement | Unauthenticated `GET /reports`, `/watchlist`, `/supervisor/tasks` | `401 Unauthorized` on all 3 |

### Automated End-to-End Test Results (Local CI Suite)
Full isolated end-to-end verification (without polluting production PostgreSQL) is recorded in [EVALUATION.md](EVALUATION.md):
- `pytest backend/tests/test_module8_reports.py backend/tests/test_module10_integration_deployment.py -v` → **12 / 12 passed**, covering:
  - User registration, login, and JWT issuance (`User A` and `User B`)
  - Watchlist persistence and per-user isolation
  - LangGraph Supervisor multi-agent execution (`POST /api/research`) and task polling (`GET /api/research/{task_id}/status`)
  - Module 8 report assembly (`POST /api/reports/generate`), 4-chart PDF export (`%PDF-`), and Markdown export
  - Cross-user `403 Forbidden` enforcement on tasks, reports, and downloads
- Frontend production checks: `npm run build` passed (`3.18 s`); `npm run lint` (`oxlint`) reported **0 errors** (7 pre-existing React hook warnings).
