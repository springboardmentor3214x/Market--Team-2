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
3. `vercel.json` rewrites client routes (`/dashboard`, `/supervisor-research`, `/research-reports`, etc.) to `/index.html`.
4. Vercel and Render automatically terminate TLS/HTTPS on deployed domains.

---

## 4. Security & Production Checklist

- `ENVIRONMENT=production` enforces a non-empty `SECRET_KEY` at startup.
- Secrets (`.env`, `SECRET_KEY`, API keys) are excluded from Git via `.gitignore` and `.dockerignore`.
- `CORS_ORIGINS` restricts cross-origin requests to authorized frontend origins only (wildcard `*` is stripped).
- User data (`watchlists`, `research_history`, `research_tasks`, `research_reports`) is strictly isolated per authenticated `user_id`.
- Automated CI (`.github/workflows/ci.yml`) runs `pytest backend/tests -v`, `npm run lint`, and `npm run build` on every push and pull request.
