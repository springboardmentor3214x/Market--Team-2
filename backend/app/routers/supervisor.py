
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.core.deps import get_current_user
from backend.app.crud import get_research_tasks_by_user
from backend.app.db.session import SessionLocal, get_db
from backend.app.models.user import User
from backend.app.schemas.supervisor import (
    AsyncResearchAcceptedResponse,
    MarketLiteral,
    ResearchTaskHistoryItem,
    ResearchTaskStatusResponse,
    SupervisorResearchRequest,
    SupervisorResearchResponse,
)
from backend.app.services.supervisor_agent import supervisor_agent
from backend.app.services.supervisor_market_context import resolve_ticker_and_market
from backend.app.services.supervisor_persistence import (
    PersistenceError,
    TaskConflictError,
    TaskNotFoundError,
    TaskOwnershipError,
    ensure_task_for_user,
    finalize_task,
    get_task_status_for_user,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/supervisor",
    tags=["Module 7 - Supervisor & Multi-Agent Orchestration"],
)


def _run_background_orchestration(
    request_data: dict,
    user_id: uuid.UUID,
    task_id: str,
) -> None:
    """Runs LangGraph Supervisor in a background task with guaranteed terminal status (F05, F06)."""
    db = SessionLocal()
    try:
        req = SupervisorResearchRequest(**request_data)
        req.task_id = task_id
        supervisor_agent.orchestrate(
            req,
            db=db,
            user_id=user_id,
            allow_pending_handoff=True,
        )
    except Exception as exc:
        logger.exception("Background Supervisor run failed for task_id=%s", task_id)
        try:
            finalize_task(
                db,
                task_id,
                "failed",
                error_message=str(exc) or exc.__class__.__name__,
            )
        except Exception:
            logger.exception("Failed to mark failed status for background task_id=%s", task_id)
    finally:
        db.close()


@router.get(
    "/graph",
    summary="Inspect LangGraph Supervisor workflow topology",
)
def get_supervisor_graph():
    """Returns the compiled LangGraph nodes, edges, and conditional routes."""
    return supervisor_agent.get_graph_metadata()


@router.post(
    "/research/async",
    response_model=AsyncResearchAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start asynchronous LangGraph research and return task_id immediately for polling",
)
def start_supervised_research_async(
    payload: SupervisorResearchRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Creates a ResearchTask immediately and executes the LangGraph workflow in the background (R12)."""
    try:
        _, _, resolved_market = resolve_ticker_and_market(payload.ticker, payload.market)
        task_id = ensure_task_for_user(
            db=db,
            user_id=current_user.user_id,
            ticker_symbol=payload.ticker.strip().upper(),
            market=resolved_market,
            requested_period=payload.period,
            task_id=payload.task_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except TaskNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except TaskOwnershipError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except TaskConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except PersistenceError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create research task.",
        )

    background_tasks.add_task(
        _run_background_orchestration,
        payload.model_dump(),
        current_user.user_id,
        str(task_id),
    )

    return AsyncResearchAcceptedResponse(
        task_id=str(task_id),
        status="PENDING",
        status_url=f"/supervisor/status/{task_id}",
    )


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
    except TaskConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PersistenceError:
        logger.exception("Supervisor DB persistence error for user=%s", current_user.user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supervisor research persistence failed due to a database error.",
        )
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
    except PersistenceError:
        logger.exception("Supervisor GET persistence error for ticker=%s", ticker)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supervisor research persistence failed due to a database error.",
        )
    except Exception:
        logger.exception("Supervisor GET orchestration failed for ticker=%s", ticker)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supervisor research workflow failed due to an internal error.",
        )


# Module 9: Authenticated research task history
@router.get(
    "/tasks",
    response_model=list[ResearchTaskHistoryItem],
    summary="Get authenticated user's research task history",
)
def get_supervised_task_history(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns the latest research tasks belonging to the authenticated user."""

    if not 1 <= limit <= 100:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Limit must be between 1 and 100",
        )

    tasks = get_research_tasks_by_user(
        db,
        user_id=current_user.user_id,
        limit=limit,
    )

    return [
        ResearchTaskHistoryItem(
            task_id=str(task.task_id),
            ticker_symbol=task.ticker_symbol,
            market=task.market,
            requested_period=task.requested_period,
            status=task.status.value,
            error_message=task.error_message,
            created_at=task.created_at.isoformat() if task.created_at else None,
            completed_at=task.completed_at.isoformat() if task.completed_at else None,
        )
        for task in tasks
    ]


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


# PDF Section 6 compatibility aliases: POST /api/research & GET /api/research/{task_id}/status
api_research_router = APIRouter(
    prefix="/api/research",
    tags=["Module 7 - Supervisor & Multi-Agent Orchestration"],
)

api_research_router.add_api_route(
    "",
    run_supervised_research,
    methods=["POST"],
    response_model=SupervisorResearchResponse,
    summary="Run authenticated multi-agent LangGraph stock research workflow (PDF Section 6 alias)",
)

api_research_router.add_api_route(
    "/async",
    start_supervised_research_async,
    methods=["POST"],
    response_model=AsyncResearchAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start asynchronous LangGraph research (PDF Section 6 alias)",
)

api_research_router.add_api_route(
    "/{task_id}/status",
    get_supervised_task_status,
    methods=["GET"],
    response_model=ResearchTaskStatusResponse,
    summary="Poll authenticated research task & per-agent status (PDF Section 6 alias)",
)
