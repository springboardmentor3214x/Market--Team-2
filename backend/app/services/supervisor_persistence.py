import logging
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app.crud.crud_module3 import (
    bulk_save_source_documents,
    create_research_task,
    get_all_agent_results_for_task,
    get_research_task,
    update_task_status,
    upsert_agent_result,
)
from backend.app.models.research_models import (
    AgentName,
    AgentStatus,
    ResearchTask,
    SourceType,
    TaskStatus,
)
from backend.app.schemas.supervisor import ResearchTaskStatusResponse
from backend.app.services.news_agent import parse_published_datetime

logger = logging.getLogger(__name__)

AGENT_ENUM_MAP: Dict[str, AgentName] = {
    "fundamental": AgentName.FUNDAMENTAL,
    "technical": AgentName.TECHNICAL,
    "news": AgentName.NEWS,
    "risk": AgentName.RISK,
}


class TaskNotFoundError(Exception):
    """Raised when a requested research_tasks UUID does not exist."""


class TaskOwnershipError(Exception):
    """Raised when an authenticated user accesses another user's research task."""


class TaskConflictError(Exception):
    """Raised when an existing task_id conflicts with requested ticker/market/period."""


class PersistenceError(Exception):
    """Raised when a required database persistence operation fails."""


def _parse_task_uuid(task_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(task_id))
    except ValueError as exc:
        raise TaskNotFoundError(f"Invalid task_id format: {task_id}") from exc


def _bare_ticker(symbol: str) -> str:
    clean = symbol.strip().upper()
    for suffix in (".NS", ".BO", ".BSE", ".NSE"):
        if clean.endswith(suffix):
            return clean[: -len(suffix)]
    return clean.split(".")[0]


def ensure_task_for_user(
    db: Optional[Session],
    user_id: Optional[uuid.UUID],
    ticker_symbol: str,
    market: str,
    requested_period: str,
    task_id: Optional[str] = None,
    verify_metadata: bool = True,
    allow_pending_handoff: bool = False,
) -> Optional[str]:
    """
    Verifies ownership, ticker/market/period consistency (R09), and concurrency
    status (F05) if task_id is supplied, or creates a new ResearchTask owned by user.
    """
    if db is None or user_id is None:
        return task_id

    if task_id:
        task_uuid = _parse_task_uuid(task_id)
        task = get_research_task(db, task_uuid)
        if not task:
            raise TaskNotFoundError(f"Research task {task_id} was not found.")
        if str(task.user_id) != str(user_id):
            raise TaskOwnershipError("You do not have permission to access this research task.")
        if task.status == TaskStatus.RUNNING or (
            task.status == TaskStatus.PENDING and not allow_pending_handoff
        ):
            raise TaskConflictError(
                f"Research task {task_id} is currently {task.status.value} and cannot be run concurrently."
            )
        if verify_metadata:
            if _bare_ticker(task.ticker_symbol) != _bare_ticker(ticker_symbol):
                raise TaskConflictError(
                    f"Task {task_id} belongs to ticker '{task.ticker_symbol}', not '{ticker_symbol}'."
                )
            if market.upper() != "AUTO" and task.market.upper() != "AUTO" and task.market.upper() != market.upper():
                raise TaskConflictError(
                    f"Task {task_id} belongs to market '{task.market}', not '{market}'."
                )
            if requested_period and task.requested_period != requested_period:
                raise TaskConflictError(
                    f"Task {task_id} has period '{task.requested_period}', not '{requested_period}'."
                )
        return str(task.task_id)

    try:
        task = create_research_task(
            db=db,
            user_id=user_id,
            ticker_symbol=ticker_symbol,
            market=market,
            requested_period=requested_period,
        )
        return str(task.task_id)
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to create research task for ticker=%s", ticker_symbol)
        raise PersistenceError("Failed to create research task in database.") from exc


def mark_task_running(db: Optional[Session], task_id: Optional[str]) -> None:
    if db is None or not task_id:
        return
    try:
        task_uuid = _parse_task_uuid(task_id)
        update_task_status(db, task_uuid, TaskStatus.RUNNING)
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to mark task %s as RUNNING", task_id)
        raise PersistenceError(f"Failed to update task {task_id} to RUNNING.") from exc


def record_agent_state(
    db: Optional[Session],
    task_id: Optional[str],
    agent_name: str,
    workflow_agent_status: str,
    attempts: int = 0,
    output_json: Optional[Dict[str, Any]] = None,
    errors: Optional[List[str]] = None,
) -> None:
    """Persists live agent execution status and attempt metadata during the workflow (R10)."""
    if db is None or not task_id or agent_name not in AGENT_ENUM_MAP:
        return

    status_map = {
        "pending": AgentStatus.PENDING,
        "running": AgentStatus.RUNNING,
        "retrying": AgentStatus.RUNNING,
        "completed": AgentStatus.COMPLETED,
        "failed": AgentStatus.FAILED,
        "skipped": AgentStatus.SKIPPED,
    }
    db_status = status_map.get(workflow_agent_status, AgentStatus.FAILED)

    error_text = None
    if errors:
        error_text = f"[attempt {attempts}] " + "; ".join(errors)
    elif workflow_agent_status == "retrying":
        error_text = f"Retrying after attempt {attempts}"

    payload = dict(output_json) if output_json is not None else None
    if payload is not None:
        payload["_execution_meta"] = {"attempts": attempts, "status": workflow_agent_status}

    try:
        task_uuid = _parse_task_uuid(task_id)
        upsert_agent_result(
            db=db,
            task_id=task_uuid,
            agent_name=AGENT_ENUM_MAP[agent_name],
            status=db_status,
            output_json=payload,
            error_message=error_text,
        )
    except Exception as exc:
        db.rollback()
        logger.exception(
            "Failed to persist agent state task=%s agent=%s status=%s",
            task_id,
            agent_name,
            workflow_agent_status,
        )
        raise PersistenceError(f"Failed to persist {agent_name} agent status.") from exc


def record_news_sources(
    db: Optional[Session],
    task_id: Optional[str],
    news_output: Dict[str, Any],
) -> int:
    """Persists validated news article sources with actual publication timestamps (R01)."""
    if db is None or not task_id or not news_output:
        return 0

    articles = news_output.get("articles") or []
    source_records: List[Dict[str, Any]] = []
    for art in articles:
        url = (art.get("url") or "").strip()
        if not url:
            continue
        source_type = (
            SourceType.COMPANY_FILING.value
            if art.get("is_official")
            else SourceType.NEWS_ARTICLE.value
        )
        source_records.append(
            {
                "source_type": source_type,
                "source_url": url,
                "title": art.get("headline"),
                "published_at": parse_published_datetime(art.get("published_at")),
            }
        )

    if not source_records:
        return 0

    try:
        task_uuid = _parse_task_uuid(task_id)
        return bulk_save_source_documents(db, task_uuid, source_records)
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to persist source documents for task=%s", task_id)
        raise PersistenceError("Failed to persist news source documents.") from exc


def finalize_task(
    db: Optional[Session],
    task_id: Optional[str],
    workflow_status: str,
    error_message: Optional[str] = None,
) -> None:
    """Marks task terminal status so workflows never remain stuck in RUNNING (R10)."""
    if db is None or not task_id:
        return

    status_map = {
        "completed": TaskStatus.COMPLETED,
        "partial": TaskStatus.PARTIAL,
        "failed": TaskStatus.FAILED,
    }
    target_status = status_map.get(workflow_status, TaskStatus.FAILED)

    try:
        task_uuid = _parse_task_uuid(task_id)
        update_task_status(db, task_uuid, target_status, error_message=error_message)
    except Exception as exc:
        db.rollback()
        logger.exception("Failed to finalize task=%s status=%s", task_id, workflow_status)
        raise PersistenceError(f"Failed to finalize task {task_id}.") from exc


def get_task_status_for_user(
    db: Session,
    task_id: str,
    user_id: uuid.UUID,
) -> ResearchTaskStatusResponse:
    """Returns persisted task and per-agent statuses after verifying ownership."""
    task_uuid = _parse_task_uuid(task_id)
    task: Optional[ResearchTask] = get_research_task(db, task_uuid)
    if not task:
        raise TaskNotFoundError(f"Research task {task_id} was not found.")
    if str(task.user_id) != str(user_id):
        raise TaskOwnershipError("You do not have permission to view this research task.")

    agent_rows = get_all_agent_results_for_task(db, task_uuid)
    agents_summary = [
        {
            "agent_name": row.agent_name.value if hasattr(row.agent_name, "value") else str(row.agent_name),
            "status": row.status.value if hasattr(row.status, "value") else str(row.status),
            "error_message": row.error_message,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        }
        for row in agent_rows
    ]

    return ResearchTaskStatusResponse(
        task_id=str(task.task_id),
        ticker_symbol=task.ticker_symbol,
        market=task.market,
        requested_period=task.requested_period,
        status=task.status.value if hasattr(task.status, "value") else str(task.status),
        error_message=task.error_message,
        created_at=task.created_at.isoformat() if task.created_at else None,
        completed_at=task.completed_at.isoformat() if task.completed_at else None,
        agents=agents_summary,
    )
