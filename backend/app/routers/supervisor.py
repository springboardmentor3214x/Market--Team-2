import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.deps import get_current_user
from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.schemas.supervisor import (
    MarketLiteral,
    ResearchTaskStatusResponse,
    SupervisorResearchRequest,
    SupervisorResearchResponse,
)
from backend.app.services.supervisor_agent import supervisor_agent
from backend.app.services.supervisor_persistence import (
    TaskNotFoundError,
    TaskOwnershipError,
    get_task_status_for_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/supervisor",
    tags=["Module 7 - Supervisor & Multi-Agent Orchestration"],
)


@router.get(
    "/graph",
    summary="Inspect LangGraph Supervisor workflow topology",
)
def get_supervisor_graph():
    """Returns the compiled LangGraph nodes, edges, and conditional routes."""
    return supervisor_agent.get_graph_metadata()


@router.post(
    "/research",
    response_model=SupervisorResearchResponse,
    summary="Run authenticated multi-agent LangGraph stock research workflow",
)
def run_supervised_research(
    payload: SupervisorResearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Coordinates Fundamental, Technical, News, and Risk agents via LangGraph
    for the authenticated user, tracks DB task status, validates outputs with
    bounded retries, and prepares the Module 8 report bundle.
    """
    try:
        return supervisor_agent.orchestrate(
            payload,
            db=db,
            user_id=current_user.user_id,
        )
    except TaskNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except TaskOwnershipError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        logger.exception("Supervisor orchestration failed for user=%s", current_user.user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supervisor research workflow failed due to an internal error.",
        )


@router.get(
    "/research/{ticker}",
    response_model=SupervisorResearchResponse,
    summary="Run authenticated multi-agent LangGraph research for a stock ticker",
)
def run_supervised_research_by_ticker(
    ticker: str,
    company_name: Optional[str] = Query(default=None),
    market: MarketLiteral = Query(default="AUTO"),
    period: str = Query(default="6mo", pattern="^(1mo|3mo|6mo|1y|2y)$"),
    max_retries: int = Query(default=1, ge=0, le=3),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Convenience authenticated GET endpoint to run all 4 agents via LangGraph."""
    request = SupervisorResearchRequest(
        ticker=ticker,
        company_name=company_name,
        market=market,
        period=period,  # type: ignore[arg-type]
        max_retries=max_retries,
    )
    try:
        return supervisor_agent.orchestrate(
            request,
            db=db,
            user_id=current_user.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        logger.exception("Supervisor GET orchestration failed for ticker=%s", ticker)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supervisor research workflow failed due to an internal error.",
        )


@router.get(
    "/status/{task_id}",
    response_model=ResearchTaskStatusResponse,
    summary="Poll authenticated research task & per-agent execution status",
)
def get_supervised_task_status(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns persisted task status and individual agent statuses for frontend polling."""
    try:
        return get_task_status_for_user(db, task_id=task_id, user_id=current_user.user_id)
    except TaskNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except TaskOwnershipError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
