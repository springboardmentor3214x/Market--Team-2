
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.deps import get_current_user
from backend.app.db.session import get_db
from backend.app.models.user import User

from backend.app.schemas.fundamental import (
    FundamentalAnalysisRequest,
    FundamentalAnalysisResponse,
)
from backend.app.schemas.technical import (
    TechnicalAnalysisRequest,
    TechnicalAnalysisResponse,
)
from backend.app.schemas.news import (
    NewsAnalysisRequest,
    NewsAnalysisResponse,
)
from backend.app.schemas.risk import (
    RiskAnalysisRequest,
    RiskAnalysisResponse,
)

from backend.app.services.fundamental_agent import fundamental_agent, run_fundamental_from_db
from backend.app.services.technical_agent import technical_agent
from backend.app.services.news_agent import news_agent
from backend.app.services.risk_agent import risk_agent, run_risk_from_db
from backend.app.services.supervisor_persistence import (
    PersistenceError,
    TaskConflictError,
    TaskNotFoundError,
    TaskOwnershipError,
    ensure_task_for_user,
)

from backend.app.services.market_data import market_service

from backend.app.validators.financial_validators import (
    validate_ohlcv_data,
    validate_financial_statement,
)

router = APIRouter(
    prefix="/analysis",
    tags=["Module 3 - Financial Analysis"]
)


@router.post(
    "/fundamental",
    response_model=FundamentalAnalysisResponse
)
def analyze_fundamentals(
    payload: FundamentalAnalysisRequest,
    current_user: User = Depends(get_current_user),
):
    """Run Fundamental Agent analysis."""

    financial_data = {
        "revenue": payload.revenue,
        "net_income": payload.net_income,
        "total_assets": payload.total_assets,
        "total_debt": payload.total_debt,
    }

    validation = validate_financial_statement(financial_data)

    if not validation["is_valid"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=validation["errors"]
        )

    return fundamental_agent.analyze(payload)

@router.get(
    "/fundamental/{ticker}",
    response_model=FundamentalAnalysisResponse,
    summary="Automatic DB-driven fundamental analysis"
)
def analyze_fundamentals_db(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Fully automatic fundamental analysis — just provide the ticker symbol.
    Fetches financial data from the database automatically.

    Example calls:
      GET /analysis/fundamental/INFY.NS
      GET /analysis/fundamental/TCS.NS
      GET /analysis/fundamental/RELIANCE.NS

    Prerequisites:
      Run POST /stocks/fetch/{ticker} first if data_limitations appear
      in the response — that call populates the database with market data.
    """
    try:
        return run_fundamental_from_db(db, ticker)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Fundamental analysis error: {str(e)}"
        )
@router.post(
    "/technical",
    response_model=TechnicalAnalysisResponse
)
def analyze_technical(
    payload: TechnicalAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Fetch Module 2 historical data and run Technical Agent."""

    try:
        stock_data = market_service.get_stock_data_and_cache(
            db,
            payload.ticker,
            period=payload.period
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve stock market data."
        ) from exc

    historical_data = stock_data.get("historical_data", [])

    if not historical_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No historical data found for {payload.ticker}."
        )

    validation = validate_ohlcv_data(historical_data)

    if not validation["is_valid"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=validation["errors"]
        )

    return technical_agent.analyze(
        payload,
        historical_data
    )


@router.post(
    "/news",
    response_model=NewsAnalysisResponse
)
def analyze_news(
    payload: NewsAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Run News and Sentiment Agent analysis on supplied articles or auto-fetch live news."""
    if payload.task_id:
        try:
            ensure_task_for_user(
                db=db,
                user_id=current_user.user_id,
                ticker_symbol=payload.ticker,
                market="AUTO",
                requested_period="",
                task_id=payload.task_id,
            )
        except TaskNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
        except TaskOwnershipError as exc:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
        except TaskConflictError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
        except PersistenceError:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database verification failed.",
            )

    return news_agent.analyze(payload, db=db)


@router.get(
    "/news/{ticker}",
    response_model=NewsAnalysisResponse,
    summary="Live financial news & sentiment analysis for a stock"
)
def get_live_news_analysis(
    ticker: str,
    company_name: Optional[str] = Query(default=None, description="Optional company name for broader search"),
    max_articles: int = Query(default=12, ge=1, le=30),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Fetch live financial news & official announcements and run sentiment analysis."""

    request = NewsAnalysisRequest(
        ticker=ticker,
        company_name=company_name,
        auto_fetch=True,
        max_articles=max_articles,
    )
    return news_agent.analyze(request, db=db)


@router.post(
    "/risk",
    response_model=RiskAnalysisResponse
)
def analyze_risk(
    payload: RiskAnalysisRequest,
    current_user: User = Depends(get_current_user),
):
    """Run Risk Agent analysis."""

    return risk_agent.analyze(payload)


@router.get(
    "/risk/{ticker}",
    response_model=RiskAnalysisResponse,
    summary="Automatic DB- and multi-agent-driven risk analysis"
)
def analyze_risk_db(
    ticker: str,
    period: str = Query(default="1y", description="Lookback period for volatility & drawdown (e.g. 3mo, 6mo, 1y)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Computes annualized historical volatility & maximum drawdown from historical prices,
    checks financial & sector risks, and identifies conflicts across Fundamental, Technical, and News agents.
    """
    try:
        return run_risk_from_db(db, ticker, period=period)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Risk analysis error: {str(e)}"
        )
