import logging
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from backend.app.core.deps import get_current_user
from backend.app.crud.crud_module3 import get_research_task
from backend.app.crud.crud_reports import (
    delete_report_for_user,
    get_report_and_task_by_identifier,
    list_reports_for_user,
)
from backend.app.db.session import get_db
from backend.app.models.user import User
from backend.app.schemas.report import (
    GenerateReportRequest,
    ReportDetailResponse,
    ReportSummaryItem,
)
from backend.app.schemas.supervisor import SupervisorResearchRequest
from backend.app.services.report_exporter import (
    build_download_filename,
    export_report_to_markdown,
    export_report_to_pdf,
)
from backend.app.services.report_generator import (
    build_report_from_task,
    hydrate_report_from_row,
    save_or_update_module8_report,
)
from backend.app.services.supervisor_agent import supervisor_agent
from backend.app.services.supervisor_persistence import (
    PersistenceError,
    TaskConflictError,
    TaskNotFoundError,
    TaskOwnershipError,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/reports",
    tags=["Module 8 - AI-Powered Research Reports"],
)


def _parse_uuid(value: str, label: str = "report_id") -> uuid.UUID:
    try:
        return uuid.UUID(str(value).strip())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Invalid {label} format: {value}",
        ) from exc


def _resolve_owned_report_and_task(
    db: Session,
    identifier: str,
    user: User,
):
    target_uuid = _parse_uuid(identifier, "report identifier")
    found = get_report_and_task_by_identifier(db, target_uuid)
    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research report '{identifier}' was not found.",
        )
    report_row, task_row = found
    if str(task_row.user_id) != str(user.user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this research report.",
        )
    return report_row, task_row


def _to_summary_item(db: Session, report_row, task_row) -> ReportSummaryItem:
    doc = hydrate_report_from_row(db, report_row, task_row)
    return ReportSummaryItem(
        report_id=str(report_row.report_id),
        task_id=str(task_row.task_id),
        ticker=doc.company_overview.ticker,
        company_name=doc.company_overview.company_name,
        market=doc.company_overview.market,
        period=doc.company_overview.analysis_period,
        workflow_status=doc.workflow_status,
        report_completeness=doc.report_completeness,
        fundamental_signal=doc.fundamental_analysis.signal if doc.fundamental_analysis.available else None,
        technical_signal=doc.technical_analysis.signal if doc.technical_analysis.available else None,
        news_sentiment=doc.news_and_sentiment.overall_sentiment if doc.news_and_sentiment.available else None,
        risk_level=doc.risk_assessment.risk_level if doc.risk_assessment.available else None,
        conflicts_count=doc.conflicting_findings.total_conflicts,
        missing_sections_count=len(doc.sources_and_limitations.missing_sections),
        narrative_engine=doc.narrative_engine,
        summary=report_row.summary or doc.executive_summary,
        created_at=report_row.created_at.isoformat() if report_row.created_at else None,
    )


@router.get(
    "",
    response_model=List[ReportSummaryItem],
    summary="List saved research reports for the authenticated user",
)
def list_user_reports(
    ticker: Optional[str] = Query(default=None, max_length=20, description="Optional ticker filter"),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns persisted Module 8 research reports owned by the current user."""
    rows = list_reports_for_user(db, current_user.user_id, ticker=ticker, limit=limit)
    return [_to_summary_item(db, rep, task) for rep, task in rows]


@router.post(
    "/generate",
    response_model=ReportDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate and save a complete Module 8 research report",
)
def generate_research_report(
    payload: GenerateReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Generates a comprehensive, structured research report (Sections A–G) and saves it
    to the research_reports table.

    Provide either:
      - `task_id`: builds/updates the report from an existing Supervisor ResearchTask you own.
      - `ticker` (with optional `market`, `period`, `agents`): runs the LangGraph Supervisor
        workflow first, then persists and returns the complete Module 8 report.
    """
    if not payload.task_id and not payload.ticker:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'task_id' or 'ticker' to generate a research report.",
        )

    if payload.task_id:
        task_uuid = _parse_uuid(payload.task_id, "task_id")
        task_row = get_research_task(db, task_uuid)
        if not task_row:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Research task '{payload.task_id}' was not found.",
            )
        if str(task_row.user_id) != str(current_user.user_id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to generate a report for this task.",
            )
        try:
            doc = build_report_from_task(db, task_row, use_llm=payload.use_llm)
            report_row = save_or_update_module8_report(db, task_row.task_id, doc)
            return ReportDetailResponse(
                report_id=str(report_row.report_id),
                task_id=str(task_row.task_id),
                created_at=report_row.created_at.isoformat() if report_row.created_at else None,
                summary=doc.executive_summary,
                report=doc,
            )
        except Exception:
            logger.exception("Failed to generate report from task_id=%s", payload.task_id)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to generate research report from the specified task.",
            )

    # Fresh Supervisor workflow run
    sup_request = SupervisorResearchRequest(
        ticker=payload.ticker or "",
        company_name=payload.company_name,
        market=payload.market,
        period=payload.period,
        agents=payload.agents,
        max_retries=payload.max_retries,
    )
    try:
        sup_resp = supervisor_agent.orchestrate(
            sup_request,
            db=db,
            user_id=current_user.user_id,
        )
        if not sup_resp.task_id:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Supervisor completed without creating a persisted task record.",
            )
        task_uuid = uuid.UUID(str(sup_resp.task_id))
        task_row = get_research_task(db, task_uuid)
        if not task_row:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Persisted research task could not be retrieved.",
            )
        # If LLM polishing is requested and a key is available, rebuild with use_llm=True
        doc = build_report_from_task(db, task_row, use_llm=payload.use_llm)
        report_row = save_or_update_module8_report(
            db,
            task_uuid,
            doc,
            base_report_content=sup_resp.report if isinstance(sup_resp.report, dict) else None,
        )
        return ReportDetailResponse(
            report_id=str(report_row.report_id),
            task_id=str(task_uuid),
            created_at=report_row.created_at.isoformat() if report_row.created_at else None,
            summary=doc.executive_summary,
            report=doc,
        )
    except HTTPException:
        raise
    except TaskNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except TaskOwnershipError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except TaskConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except PersistenceError:
        logger.exception("Report generation persistence error for user=%s", current_user.user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save generated research report to database.",
        )
    except Exception:
        logger.exception("Report generation failed for ticker=%s", payload.ticker)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Research report generation failed due to an internal error.",
        )


@router.get(
    "/{identifier}",
    response_model=ReportDetailResponse,
    summary="Fetch a complete structured research report by report_id or task_id",
)
def get_research_report(
    identifier: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns the full structured Module 8 research report (Sections A–G)."""
    report_row, task_row = _resolve_owned_report_and_task(db, identifier, current_user)
    doc = hydrate_report_from_row(db, report_row, task_row)
    return ReportDetailResponse(
        report_id=str(report_row.report_id),
        task_id=str(task_row.task_id),
        created_at=report_row.created_at.isoformat() if report_row.created_at else None,
        summary=doc.executive_summary,
        report=doc,
    )


@router.get(
    "/{identifier}/download",
    summary="Download a research report as PDF or Markdown",
)
def download_research_report(
    identifier: str,
    format: str = Query(
        default="pdf",
        pattern="^(pdf|markdown|md)$",
        description="Download format: 'pdf' or 'markdown' (alias: 'md')",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Streams the requested research report formatted as PDF (with charts) or Markdown."""
    report_row, task_row = _resolve_owned_report_and_task(db, identifier, current_user)
    doc = hydrate_report_from_row(db, report_row, task_row)

    norm_fmt = "pdf" if format.lower() == "pdf" else "markdown"
    filename = build_download_filename(doc, norm_fmt)

    try:
        if norm_fmt == "pdf":
            pdf_bytes = export_report_to_pdf(doc)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'},
            )
        md_content = export_report_to_markdown(doc)
        return Response(
            content=md_content.encode("utf-8"),
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception:
        logger.exception("Failed to export report %s as %s", identifier, norm_fmt)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to export research report as {norm_fmt.upper()}.",
        )


@router.delete(
    "/{identifier}",
    status_code=status.HTTP_200_OK,
    summary="Delete a saved research report owned by the authenticated user",
)
def delete_research_report(
    identifier: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Removes a persisted ResearchReport record owned by the current user."""
    report_row, _ = _resolve_owned_report_and_task(db, identifier, current_user)
    report_id_str = str(report_row.report_id)
    delete_report_for_user(db, report_row)
    return {"message": "Research report deleted.", "report_id": report_id_str}


# API alias matching /api/research pattern in supervisor.py
api_reports_router = APIRouter(
    prefix="/api/reports",
    tags=["Module 8 - AI-Powered Research Reports"],
)
api_reports_router.add_api_route("", list_user_reports, methods=["GET"], response_model=List[ReportSummaryItem])
api_reports_router.add_api_route("/generate", generate_research_report, methods=["POST"], response_model=ReportDetailResponse, status_code=status.HTTP_201_CREATED)
api_reports_router.add_api_route("/{identifier}", get_research_report, methods=["GET"], response_model=ReportDetailResponse)
api_reports_router.add_api_route("/{identifier}/download", download_research_report, methods=["GET"])
api_reports_router.add_api_route("/{identifier}", delete_research_report, methods=["DELETE"])
