import logging
import uuid
from typing import Any, Callable, Dict, Optional

from backend.app.schemas.supervisor import (
    AgentExecutionState,
    SupervisorResearchRequest,
    SupervisorResearchResponse,
)
from backend.app.services.supervisor_market_context import (
    SharedMarketContext,
    resolve_ticker_and_market,
)
from backend.app.services.supervisor_persistence import (
    ensure_task_for_user,
    finalize_task,
    mark_task_running,
)
from backend.app.supervisor.nodes import (
    ORDERED_AGENTS,
    PermanentAgentError,
    _compute_backoff_seconds,
    _detect_cross_agent_conflicts,
    create_supervisor_workflow,
    is_retryable_error,
)
from backend.app.supervisor.state import SupervisorState

logger = logging.getLogger(__name__)


class SupervisorAgentService:
    """
    Module 7 - LangGraph Supervisor Agent & Multi-Agent Orchestration Service.

    Delegates graph construction and node orchestration to `backend.app.supervisor`
    while managing DB task lifecycle, ownership checks, and typed API responses.
    """

    @staticmethod
    def get_graph_metadata() -> Dict[str, Any]:
        """Returns the unified LangGraph topology (nodes, edges, conditional routes)."""
        return {
            "orchestrator": "LangGraph StateGraph",
            "nodes": [
                "load_market_data",
                "supervisor_plan",
                "run_fundamental",
                "run_technical",
                "run_news",
                "run_risk",
                "supervisor_validate_and_route",
                "supervisor_finalize",
            ],
            "edges": [
                {"from": "START", "to": "load_market_data"},
                {"from": "load_market_data", "to": "supervisor_plan"},
                {"from": "run_fundamental", "to": "supervisor_validate_and_route"},
                {"from": "run_technical", "to": "supervisor_validate_and_route"},
                {"from": "run_news", "to": "supervisor_validate_and_route"},
                {"from": "run_risk", "to": "supervisor_validate_and_route"},
                {"from": "supervisor_finalize", "to": "END"},
            ],
            "conditional_edges": {
                "supervisor_plan": [
                    "run_fundamental",
                    "run_technical",
                    "run_news",
                    "run_risk",
                    "supervisor_finalize",
                ],
                "supervisor_validate_and_route": [
                    "run_fundamental",
                    "run_technical",
                    "run_news",
                    "run_risk",
                    "supervisor_finalize",
                ],
            },
        }

    def build_graph(
        self,
        db: Any = None,
        agent_runners: Optional[Dict[str, Callable[[SupervisorState], Any]]] = None,
        shared_context_override: Optional[SharedMarketContext] = None,
    ):
        """Compiles and returns the unified LangGraph workflow from backend.app.supervisor."""
        return create_supervisor_workflow(
            db=db,
            agent_runners=agent_runners,
            shared_context_override=shared_context_override,
        )

    def orchestrate(
        self,
        request: SupervisorResearchRequest,
        db: Any = None,
        user_id: Optional[uuid.UUID] = None,
        agent_runners: Optional[Dict[str, Callable[[SupervisorState], Any]]] = None,
        shared_context_override: Optional[SharedMarketContext] = None,
        allow_pending_handoff: bool = False,
    ) -> SupervisorResearchResponse:
        """Executes the compiled LangGraph Supervisor workflow with task lifecycle tracking."""
        _, _, resolved_market = resolve_ticker_and_market(request.ticker, request.market)

        task_id = ensure_task_for_user(
            db=db,
            user_id=user_id,
            ticker_symbol=request.ticker.strip().upper(),
            market=resolved_market,
            requested_period=request.period,
            task_id=request.task_id,
            allow_pending_handoff=allow_pending_handoff,
        )
        mark_task_running(db, task_id)

        workflow = self.build_graph(
            db=db,
            agent_runners=agent_runners,
            shared_context_override=shared_context_override,
        )
        clean_ticker = request.ticker.strip().upper()
        initial_state: SupervisorState = {
            "ticker": clean_ticker,
            "ticker_symbol": clean_ticker,
            "company_name": request.company_name,
            "market": request.market,
            "period": request.period,
            "requested_period": request.period,
            "requested_agents": list(request.agents),
            "max_retries": request.max_retries,
            "task_id": task_id,
            "execution_trace": [],
        }

        recursion_limit = max(25, len(request.agents) * (request.max_retries + 2) * 3 + 15)
        final_wf_status = "failed"
        terminal_error: Optional[str] = None
        try:
            final_state = workflow.invoke(
                initial_state,
                config={"recursion_limit": recursion_limit},
            )
            final_wf_status = final_state.get("workflow_status", "failed")
            if final_wf_status == "failed":
                terminal_error = "; ".join(final_state.get("warnings", [])) or "All requested agents failed."
            elif final_wf_status == "partial":
                failed_agents = [
                    name
                    for name, info in final_state.get("agent_statuses", {}).items()
                    if info.get("status") == "failed"
                ]
                if failed_agents:
                    terminal_error = (
                        f"Partial completion; unavailable/failed agent(s): {', '.join(failed_agents)}."
                    )
        except Exception as exc:
            terminal_error = str(exc) or exc.__class__.__name__
            logger.exception("Unhandled Supervisor workflow error for ticker=%s", request.ticker)
            raise
        finally:
            finalize_task(db, task_id, final_wf_status, error_message=terminal_error)

        validated = final_state.get("validated_outputs", {})
        statuses = {
            name: AgentExecutionState(**info)
            for name, info in final_state.get("agent_statuses", {}).items()
        }

        return SupervisorResearchResponse(
            ticker=final_state["ticker"],
            company_name=final_state.get("company_name"),
            market=final_state.get("market", resolved_market),
            period=final_state["period"],
            workflow_status=final_state["workflow_status"],  # type: ignore[arg-type]
            final_status=final_state.get("final_status"),
            summary=final_state.get("summary"),
            report_completeness=final_state.get("report_completeness", "unavailable"),  # type: ignore[arg-type]
            requested_agents=final_state.get("requested_agents", []),
            execution_trace=final_state.get("execution_trace", []),
            agent_statuses=statuses,
            fundamental=validated.get("fundamental"),
            technical=validated.get("technical"),
            news=validated.get("news"),
            risk=validated.get("risk"),
            conflicting_findings=final_state.get("conflicting_findings", []),
            warnings=final_state.get("warnings", []),
            data_limitations=final_state.get("data_limitations", []),
            data_sources=final_state.get("data_sources", []),
            retrieved_at=final_state.get("retrieved_at"),
            ready_for_report=bool(final_state.get("ready_for_report", False)),
            report_handoff_payload=final_state.get("report_handoff_payload", {}),
            report=final_state.get("final_report", {}),
            task_id=task_id,
        )


supervisor_agent = SupervisorAgentService()

__all__ = [
    "ORDERED_AGENTS",
    "PermanentAgentError",
    "SupervisorAgentService",
    "SupervisorState",
    "_compute_backoff_seconds",
    "_detect_cross_agent_conflicts",
    "is_retryable_error",
    "supervisor_agent",
]
