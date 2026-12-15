from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.schemas.supervisor import (
    SupervisorResearchRequest,
    SupervisorResearchResponse,
)
from backend.app.services.supervisor_agent import supervisor_agent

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
    summary="Run multi-agent LangGraph stock research workflow",
)
def run_supervised_research(
    payload: SupervisorResearchRequest,
    db: Session = Depends(get_db),
):
    """
    Coordinates Fundamental, Technical, News, and Risk agents via LangGraph,
    validates outputs with bounded retries, and prepares the Module 8 report bundle.
    """
    try:
        return supervisor_agent.orchestrate(payload, db=db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Supervisor orchestration failed: {exc}",
        )


@router.get(
    "/research/{ticker}",
    response_model=SupervisorResearchResponse,
    summary="Run multi-agent LangGraph research for a stock ticker",
)
def run_supervised_research_by_ticker(
    ticker: str,
    company_name: Optional[str] = Query(default=None),
    period: str = Query(default="6mo", pattern="^(1mo|3mo|6mo|1y|2y)$"),
    max_retries: int = Query(default=1, ge=0, le=3),
    db: Session = Depends(get_db),
):
    """Convenience GET endpoint to run all 4 agents via the LangGraph Supervisor."""
    request = SupervisorResearchRequest(
        ticker=ticker,
        company_name=company_name,
        period=period,  # type: ignore[arg-type]
        max_retries=max_retries,
    )
    try:
        return supervisor_agent.orchestrate(request, db=db)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Supervisor orchestration failed: {exc}",
        )
