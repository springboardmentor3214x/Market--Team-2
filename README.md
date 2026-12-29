


# Market Research AI

## 🌐 Live Deployment

- [Live Application](https://market-team2-deploy.vercel.app)
- [API Documentation](https://market-research-backend-2a07.onrender.com/docs)
- [Backend Health Check](https://market-research-backend-2a07.onrender.com/health/ready)

### Deployment Stack

- **Frontend:** Vercel builds from a [separate private deployment copy](docs/DEPLOYMENT.md#how-the-team-publishes-the-demo). Frontend changes here require a manual sync.
- **Backend:** Render
- **Database:** PostgreSQL
- **Security:** HTTPS, JWT Authentication and CORS

> Note: The backend may take up to a minute to respond after inactivity due to free-tier hosting.

A multi-agent stock research app built with FastAPI, LangGraph, SQLAlchemy, and React (Vite). You can look up Indian (NSE/BSE) and US stocks, run fundamental, technical, news/sentiment, and risk analyses individually or all at once through a Supervisor workflow, and export the final research report as a PDF (with charts) or Markdown.

## From stock ticker to saved report



https://github.com/user-attachments/assets/5dfb3e77-b6a9-4d45-9cff-c6e90df26f69


[Download the 30-second walkthrough (MP4)](docs/market-research-demo.mp4?raw=true) · [Try the live app](https://market-team2-deploy.vercel.app)

Open **Full Market Research**, enter **INFY**, select **NSE (India)** and **6 Months**, then run all four agents. Choose **Open Full Report** to compare the results. In this example the fundamentals were strong while the technical signal was bearish. New runs may differ.

![INFY report with fundamental, technical, sentiment and risk findings and PDF and Markdown exports](docs/report.jpg)

<details>
<summary>View technical charts and the saved research dashboard</summary>

### Technical analysis

![INFY closing prices, moving averages, RSI, MACD and trading volume](docs/charts.jpg)

### Research dashboard

![Dashboard showing a completed INFY task and one saved report](docs/dashboard.jpg)

</details>

## What's inside

- **Auth & workspace** — registration, login, watchlist, preferences, and research history
- **Market data & analysis agents** — company profiles, OHLCV history, financials, technical indicators (SMA, EMA, RSI, MACD, volatility), live news & sentiment, and risk/conflict checks
- **Supervisor workflow** — LangGraph orchestration that runs the four agents together, validates outputs, retries transient errors, and flags conflicting signals
- **Research reports** — consolidated Sections A–G report saved to the database with interactive charts and downloadable PDF / Markdown files

## Before you start

Make sure you have these installed:

- Python 3.10 or newer
- Node.js 18 or newer (comes with `npm`)
- Git

## Running locally

You'll need two terminals — one for the backend and one for the frontend.

### 1. Backend

Clone the repo (or run `git checkout main && git pull origin main` if you already have it):

```powershell
git clone https://github.com/springboardmentor3214x/Market--Team-2.git
cd Market--Team-2

python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On macOS/Linux, activate the virtual environment with `source venv/bin/activate`.

If you already set up a venv earlier, re-run `pip install -r requirements.txt` so you pick up newer dependencies like `langgraph`, `reportlab`, and `matplotlib` (used for PDF reports and charts).

Now start the API:

```powershell
python main.py
```

The backend runs at `http://127.0.0.1:8000` (interactive docs at `http://127.0.0.1:8000/docs`). You don't need to set up a database first — it creates a local SQLite file (`stock_research_db.sqlite`) and all required tables automatically.

### 2. Frontend

Open a second terminal in the same project folder:

```powershell
npm install
npm run dev
```

Open `http://localhost:5173` in your browser, register an account, and log in. The frontend connects to `http://127.0.0.1:8000` by default (you can override this with `VITE_API_URL`).

## Optional `.env` setup

The app works without a `.env` file, but creating one makes day-to-day work smoother — especially setting a fixed `SECRET_KEY` so your login token doesn't reset every time the backend restarts.

Copy `.env.example` to `.env` in the project root and adjust whatever you need:

```env
ENVIRONMENT=development
DATABASE_URL=sqlite:///./stock_research_db.sqlite
SECRET_KEY=<generate a random value>
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

# Optional: primary US stock feed (yfinance fallback works without a key)
# ALPHA_VANTAGE_API_KEY=

# Optional: polish Module 8 report narratives with an LLM
# REPORT_LLM_PROVIDER=gemini   # or openai
# REPORT_LLM_MODEL=gemini-2.0-flash
# GEMINI_API_KEY=
# OPENAI_API_KEY=
```

To generate a `SECRET_KEY`, run:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

A few quick notes:

- Want PostgreSQL instead of SQLite? Just swap `DATABASE_URL` with your Postgres connection string.
- Don't have an Alpha Vantage key? No problem — the app falls back to Yahoo Finance (`yfinance`) automatically for both US and Indian (`.NS` / `.BO`) tickers.
- Don't have a Gemini or OpenAI key? Reports still generate normally using deterministic summaries grounded in the validated agent outputs.
- Never commit your `.env` file or paste real API keys into code (`.env` is already in `.gitignore`).

## Documentation

All detailed technical and milestone documentation lives in the [`docs/`](docs/) folder:

| Document | Contents |
| --- | --- |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | System diagram, LangGraph workflow, request flow, ER diagram, and frontend routes |
| [API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) | Endpoint reference, authentication, error codes, and `curl` examples |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | Docker Compose, Render/Vercel setup, and live verification evidence |
| [EVALUATION.md](docs/EVALUATION.md) | Test results, calculation accuracy, latency, cost, and security audit |
| [CONTRIBUTIONS.md](docs/CONTRIBUTIONS.md) | Team member contributions traced to commits and pull requests |
| [MILESTONE_1.md](docs/MILESTONE_1.md) | Modules 1–2: Auth, workspace & market data |
| [MILESTONE_2.md](docs/MILESTONE_2.md) | Modules 3–6: Analysis agents & validation |
| [MILESTONE_3.md](docs/MILESTONE_3.md) | Module 7: LangGraph Supervisor orchestration |
| [MILESTONE_4.md](docs/MILESTONE_4.md) | Modules 8–10: Research reports, dashboard, testing & deployment |

## Good to know

- Live prices, financials, and news require an internet connection.
- Each teammate's local SQLite DB starts empty, so register your own user account after starting the app.
- This project is for informational and educational research only — not investment advice.
