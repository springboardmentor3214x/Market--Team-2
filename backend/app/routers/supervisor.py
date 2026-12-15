from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.db.session import get_db
from backend.app.core.deps import get_current_user
from backend.app.models.user import User
from backend.app.models.research_models import TaskStatus
from backend.app.crud.crud_module3 import (
    create_research_task,
    update_task_status,
)
from backend.app.schemas.supervisor import SupervisorResearchRequest
from backend.app.supervisor.nodes import create_supervisor_workflow


router = APIRouter(
    prefix="/supervisor",
    tags=["Module 7 - Supervisor Agent"],
)


@router.post("/research")
def run_supervisor_research(
    payload: SupervisorResearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create and execute a complete multi-agent stock research task."""

    ticker = payload.ticker_symbol.strip().upper()
    market = payload.market.strip().upper()

    task = create_research_task(
        db=db,
        user_id=current_user.user_id,
        ticker_symbol=ticker,
        market=market,
        requested_period=payload.requested_period,
    )

    try:
        update_task_status(
            db=db,
            task_id=task.task_id,
            status=TaskStatus.RUNNING,
        )

        workflow = create_supervisor_workflow(db)

        initial_state = {
            "task_id": str(task.task_id),
            "ticker_symbol": ticker,
            "market": market,
            "requested_period": payload.requested_period,
            "agent_status": {},
            "retry_counts": {},
            "missing_data": [],
            "warnings": [],
            "errors": [],
            "conflicts": [],
        }

        result = workflow.invoke(initial_state)

        return {
            "task_id": str(task.task_id),
            "ticker_symbol": ticker,
            "final_status": result.get("final_status"),
            "summary": result.get("summary"),
            "agent_status": result.get("agent_status", {}),
            "retry_counts": result.get("retry_counts", {}),
            "report": result.get("final_report", {}),
            "warnings": result.get("warnings", []),
            "errors": result.get("errors", []),
            "missing_data": result.get("missing_data", []),
            "conflicts": result.get("conflicts", []),
        }


    except Exception as exc:
        import traceback

        print("\n========== SUPERVISOR EXECUTION ERROR ==========")
        traceback.print_exc()
        print("================================================\n")

        db.rollback()

        try:
            update_task_status(
                db=db,
                task_id=task.task_id,
                status=TaskStatus.FAILED,
                error_message=f"Supervisor execution failed: {type(exc).__name__}: {exc}",
            )
        except Exception:
            db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Supervisor research execution failed.",
        ) from exc
