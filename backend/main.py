
import logging
import sys
import os
import time

# Ensure project root is in sys.path regardless of execution directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

for p in [parent_dir, current_dir]:
    if p not in sys.path:
        sys.path.insert(0, p)


from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from backend.app.core.config import settings
from backend.app.db.session import engine, Base

# Register all database models
import backend.app.models

# Module 1 routers
from backend.app.routers.auth import router as auth_router
from backend.app.routers.preferences import router as preferences_router
from backend.app.routers.watchlist import router as watchlist_router
from backend.app.routers.research import router as research_router

# Module 2 router
from backend.app.routers.stocks import router as stocks_router

# Module 3 router
from backend.app.routers.analysis import router as analysis_router

# Module 4 router
from backend.app.routers.technical_analysis import router as technical_analysis_router

# Module 7 router
from backend.app.routers.supervisor import (
    api_research_router,
    router as supervisor_router,
)

# Module 8 router
from backend.app.routers.reports import (
    api_reports_router,
    router as reports_router,
)


# Configure structured operational logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("market_research.api")

# Create database tables if they do not exist
Base.metadata.create_all(bind=engine)


# Initialize FastAPI application
app = FastAPI(
    title="Market Research AI - Multi-Agent System",
    description=(
        "Stock Market Analysis & Multi-Agent Research Platform "
        "(FastAPI + PostgreSQL/SQLite + React)"
    ),
    version="1.2.0"
)


# Configure CORS Middleware for authorized frontend origins only
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.info("%s %s -> %s (%sms)", request.method, request.url.path, response.status_code, duration_ms)
        return response
    except Exception:
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        logger.exception("Unhandled error on %s %s (%sms)", request.method, request.url.path, duration_ms)
        raise


# --------------------------------------------------
# 1. Register routers directly at root
# --------------------------------------------------

app.include_router(auth_router)
app.include_router(preferences_router)
app.include_router(watchlist_router)
app.include_router(research_router)
app.include_router(stocks_router)
app.include_router(analysis_router)
app.include_router(technical_analysis_router)
app.include_router(supervisor_router)
app.include_router(api_research_router)
app.include_router(reports_router)
app.include_router(api_reports_router)


# --------------------------------------------------
# 2. Register routers under /api/v1
# --------------------------------------------------

app.include_router(auth_router, prefix="/api/v1")
app.include_router(preferences_router, prefix="/api/v1")
app.include_router(watchlist_router, prefix="/api/v1")
app.include_router(research_router, prefix="/api/v1")
app.include_router(stocks_router, prefix="/api/v1")
app.include_router(analysis_router, prefix="/api/v1")
app.include_router(technical_analysis_router, prefix="/api/v1")
app.include_router(supervisor_router, prefix="/api/v1")
app.include_router(reports_router, prefix="/api/v1")


# --------------------------------------------------
# 3. Authentication backward compatibility
# --------------------------------------------------

app.include_router(auth_router, prefix="/api/v1/auth")
app.include_router(auth_router, prefix="/api/auth")


# --------------------------------------------------
# 4. Health check endpoints
# --------------------------------------------------

@app.get("/", tags=["Health"])
def root():
    return {
        "status": "online",
        "modules": [
            "Module 1: User Authentication & Research Workspace",
            "Module 2: Stock Search and Market Data Collection",
            "Module 3: Fundamental & Risk Analysis Agents",
            "Module 4: Technical Analysis Agent",
            "Module 5: News and Sentiment Analysis Agent",
            "Module 6: Data & Agent Output Validation",
            "Module 7: Supervisor Agent & LangGraph Orchestration",
            "Module 8: AI-Powered Research Report Generation",
            "Module 9: Research Dashboard & History",
            "Module 10: Testing, Integration & Deployment",
        ],
        "docs_url": "/docs"
    }


def _check_database_ready() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.exception("Database readiness probe failed.")
        return False


@app.get("/health", tags=["Health"])
def health():
    db_ok = _check_database_ready()
    return {
        "status": "ok",
        "database": "connected" if db_ok else "unavailable",
        "environment": settings.ENVIRONMENT,
    }


@app.get("/health/ready", tags=["Health"])
def health_ready():
    if not _check_database_ready():
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unavailable", "database": "unavailable"},
        )
    return {
        "status": "ready",
        "database": "connected",
        "environment": settings.ENVIRONMENT,
    }
