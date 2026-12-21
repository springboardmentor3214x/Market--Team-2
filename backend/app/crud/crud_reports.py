"""Database helpers for Module 8 ResearchReport listing, lookup, and deletion."""

import uuid
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.app.models.research_models import ResearchReport, ResearchTask


def list_reports_for_user(
    db: Session,
    user_id: uuid.UUID,
    ticker: Optional[str] = None,
    limit: int = 50,
) -> List[Tuple[ResearchReport, ResearchTask]]:
    """Lists saved ResearchReports joined with their owning ResearchTask (newest first)."""
    query = (
        db.query(ResearchReport, ResearchTask)
        .join(ResearchTask, ResearchReport.task_id == ResearchTask.task_id)
        .filter(ResearchTask.user_id == user_id)
    )
    if ticker and ticker.strip():
        clean = ticker.strip().upper()
        bare = clean.split(".")[0]
        query = query.filter(
            (ResearchTask.ticker_symbol == clean)
            | (ResearchTask.ticker_symbol == bare)
            | (ResearchTask.ticker_symbol.like(f"{bare}.%"))
        )
    return query.order_by(ResearchReport.created_at.desc()).limit(max(1, min(limit, 100))).all()


def get_report_and_task_by_identifier(
    db: Session,
    identifier: uuid.UUID,
) -> Optional[Tuple[ResearchReport, ResearchTask]]:
    """
    Finds (ResearchReport, ResearchTask) matching either report_id or task_id.
    Caller must verify ResearchTask.user_id ownership before returning data.
    """
    row = (
        db.query(ResearchReport, ResearchTask)
        .join(ResearchTask, ResearchReport.task_id == ResearchTask.task_id)
        .filter(ResearchReport.report_id == identifier)
        .first()
    )
    if row:
        return row
    return (
        db.query(ResearchReport, ResearchTask)
        .join(ResearchTask, ResearchReport.task_id == ResearchTask.task_id)
        .filter(ResearchReport.task_id == identifier)
        .first()
    )


def delete_report_for_user(
    db: Session,
    report_row: ResearchReport,
) -> None:
    """Deletes the specified ResearchReport row (ownership already verified by caller)."""
    db.delete(report_row)
    db.commit()
