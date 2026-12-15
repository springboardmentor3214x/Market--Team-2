import logging
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, TypedDict

import requests
from langgraph.graph import END, START, StateGraph

from backend.app.schemas.fundamental import FundamentalAnalysisRequest
from backend.app.schemas.news import NewsAnalysisRequest
from backend.app.schemas.risk import RiskAnalysisRequest
from backend.app.schemas.supervisor import (
    AgentExecutionState,
    SupervisorResearchRequest,
    SupervisorResearchResponse,
)
from backend.app.schemas.technical import TechnicalAnalysisRequest
from backend.app.services.fundamental_agent import run_fundamental_from_periods
from backend.app.services.news_agent import news_agent
from backend.app.services.risk_agent import (
    SECTOR_RISK_MAP,
    calculate_historical_volatility,
    calculate_maximum_drawdown,
    risk_agent,
)
from backend.app.services.supervisor_market_context import (
    SharedMarketContext,
    fetch_shared_market_context,
    resolve_ticker_and_market,
)
from backend.app.services.supervisor_persistence import (
    ensure_task_for_user,
    finalize_task,
    mark_task_running,
    record_agent_state,
    record_news_sources,
)
from backend.app.services.technical_agent import technical_agent
from backend.app.validators.agent_output_validator import (
    validate_agent_output,
    validate_supervisor_handoff,
)

logger = logging.getLogger(__name__)

# Execution order ensures Fundamental, Technical, and News finish before Risk cross-checks them.
ORDERED_AGENTS: List[str] = ["fundamental", "technical", "news", "risk"]


class PermanentAgentError(Exception):
    """Non-retryable agent failure (e.g. invalid input configuration)."""


class SupervisorState(TypedDict, total=False):
    ticker: str
    yf_symbol: str
    company_name: Optional[str]
    market: str
    sector: Optional[str]
    period: str
    requested_agents: List[str]
    max_retries: int
    task_id: Optional[str]

    current_agent: Optional[str]
    next_agent: str
    execution_queue: List[str]

    agent_statuses: Dict[str, Dict[str, Any]]
    retry_counts: Dict[str, int]
    raw_outputs: Dict[str, Any]
    last_errors: Dict[str, str]
    permanent_failures: Dict[str, bool]
    validated_outputs: Dict[str, Dict[str, Any]]

    shared_context: Dict[str, Any]
    historical_prices: List[Dict[str, Any]]
    data_sources: List[str]
    retrieved_at: Optional[str]
    conflicting_findings: List[str]
    warnings: List[str]
    data_limitations: List[str]
    execution_trace: List[str]

    workflow_status: str
    report_completeness: str
    ready_for_report: bool
    report_handoff_payload: Dict[str, Any]


def is_retryable_error(exc: Exception) -> bool:
    """Distinguishes transient network/rate-limit errors from permanent failures."""
    if isinstance(exc, (PermanentAgentError, ValueError, TypeError, KeyError)):
        return False
    if isinstance(exc, (TimeoutError, ConnectionError, OSError, requests.RequestException)):
        return True
    msg = str(exc).lower()
    transient_markers = ("timeout", "timed out", "rate limit", "429", "502", "503", "504", "temporarily")
    return any(marker in msg for marker in transient_markers)


def _compute_backoff_seconds(retry_attempt: int) -> float:
    """Bounded exponential backoff between retries (capped at 1.5s)."""
    return min(0.25 * (2 ** max(0, retry_attempt - 1)), 1.5)


class SupervisorAgentService:
    """
    Module 7 - LangGraph Supervisor Agent & Multi-Agent Orchestrator.

    Coordinates Fundamental, Technical, News, and Risk agents through a compiled
    LangGraph StateGraph with shared market context, semantic output validation,
    bounded retries, conflict detection, DB status tracking, and Module 8 handoff.
    """

    @staticmethod
    def get_graph_metadata() -> Dict[str, Any]:
        """Returns the LangGraph topology (nodes, edges, conditional routes)."""
        return {
            "orchestrator": "LangGraph StateGraph",
            "nodes": [
                "supervisor_plan",
                "run_fundamental",
                "run_technical",
                "run_news",
                "run_risk",
                "supervisor_validate_and_route",
                "supervisor_finalize",
            ],
            "edges": [
                {"from": "START", "to": "supervisor_plan"},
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
        """Compiles and returns a LangGraph workflow for coordinating all 4 agents."""
        runners = agent_runners or {}

        def supervisor_plan(state: SupervisorState) -> Dict[str, Any]:
            raw_ticker = state["ticker"].strip().upper()
            req_market = state.get("market", "AUTO")
            requested = [a for a in ORDERED_AGENTS if a in state.get("requested_agents", ORDERED_AGENTS)]
            task_id = state.get("task_id")

            # Use injected context, or skip live fetch when all requested agents are mocked in tests
            if shared_context_override is not None:
                ctx = shared_context_override
            elif requested and all(a in runners for a in requested):
                bare, yf_sym, resolved_mkt = resolve_ticker_and_market(raw_ticker, req_market)
                ctx = SharedMarketContext(
                    requested_ticker=raw_ticker,
                    bare_ticker=bare,
                    yf_symbol=yf_sym,
                    market=resolved_mkt,
                    period=state["period"],
                    company_name=state.get("company_name") or bare,
                    data_sources=["MockRunner"],
                )
            else:
                ctx = fetch_shared_market_context(
                    db=db,
                    ticker=raw_ticker,
                    market=req_market,
                    period=state["period"],
                    company_name=state.get("company_name"),
                )

            statuses: Dict[str, Dict[str, Any]] = {}
            retry_counts: Dict[str, int] = {}
            for agent in ORDERED_AGENTS:
                is_requested = agent in requested
                ag_status = "pending" if is_requested else "skipped"
                statuses[agent] = AgentExecutionState(
                    agent=agent,
                    status=ag_status,  # type: ignore[arg-type]
                    attempts=0,
                    validation_status=None if is_requested else "skipped",
                ).model_dump()
                retry_counts[agent] = 0
                record_agent_state(db, task_id, agent, ag_status, attempts=0)

            first_agent = requested[0] if requested else "finalize"
            trace = list(state.get("execution_trace", []))
            trace.append(
                f"supervisor_plan: ticker={ctx.requested_ticker}, market={ctx.market}, "
                f"period={ctx.period}, queue={requested}, next={first_agent}"
            )
            plan_warnings = [ctx.staleness_warning] if ctx.staleness_warning else []
            plan_limitations = [ctx.staleness_warning] if ctx.staleness_warning else []

            return {
                "ticker": ctx.requested_ticker,
                "yf_symbol": ctx.yf_symbol,
                "company_name": state.get("company_name") or ctx.company_name,
                "market": ctx.market,
                "sector": ctx.sector,
                "requested_agents": requested,
                "execution_queue": requested,
                "agent_statuses": statuses,
                "retry_counts": retry_counts,
                "raw_outputs": {},
                "last_errors": {},
                "permanent_failures": {},
                "validated_outputs": {},
                "shared_context": {
                    "bare_ticker": ctx.bare_ticker,
                    "yf_symbol": ctx.yf_symbol,
                    "market": ctx.market,
                    "sector": ctx.sector,
                    "industry": ctx.industry,
                    "currency": ctx.currency,
                    "data_source": ctx.data_source,
                    "pe_ratio": ctx.pe_ratio,
                    "pb_ratio": ctx.pb_ratio,
                    "market_cap": ctx.market_cap,
                    "income_periods": ctx.income_periods,
                    "balance_periods": ctx.balance_periods,
                },
                "historical_prices": ctx.historical_prices,
                "data_sources": ctx.data_sources,
                "retrieved_at": ctx.retrieved_at,
                "conflicting_findings": [],
                "warnings": plan_warnings,
                "data_limitations": plan_limitations,
                "next_agent": first_agent,
                "current_agent": None,
                "execution_trace": trace,
            }

        def _execute_agent_node(
            state: SupervisorState,
            agent_name: str,
            default_fn: Callable[[SupervisorState], Dict[str, Any]],
        ) -> Dict[str, Any]:
            statuses = dict(state["agent_statuses"])
            entry = dict(statuses[agent_name])
            retry_num = state.get("retry_counts", {}).get(agent_name, 0)
            if retry_num > 0 and agent_name not in runners:
                time.sleep(_compute_backoff_seconds(retry_num))

            entry["attempts"] = entry.get("attempts", 0) + 1
            entry["status"] = "running"
            statuses[agent_name] = entry
            record_agent_state(
                db, state.get("task_id"), agent_name, "running", attempts=entry["attempts"]
            )

            raw_outputs = dict(state.get("raw_outputs", {}))
            last_errors = dict(state.get("last_errors", {}))
            permanent_failures = dict(state.get("permanent_failures", {}))
            last_errors.pop(agent_name, None)
            permanent_failures.pop(agent_name, None)

            trace = list(state.get("execution_trace", []))
            trace.append(f"run_{agent_name}: attempt={entry['attempts']}")

            extra_updates: Dict[str, Any] = {}
            try:
                if agent_name in runners:
                    raw_outputs[agent_name] = runners[agent_name](state)
                else:
                    result_bundle = default_fn(state)
                    raw_outputs[agent_name] = result_bundle["output"]
                    if result_bundle.get("company_name"):
                        extra_updates["company_name"] = result_bundle["company_name"]
            except Exception as exc:
                raw_outputs[agent_name] = None
                err_msg = str(exc) or exc.__class__.__name__
                last_errors[agent_name] = err_msg
                if not is_retryable_error(exc):
                    permanent_failures[agent_name] = True
                logger.warning("Agent %s failed on attempt %d: %s", agent_name, entry["attempts"], err_msg)
                trace.append(f"run_{agent_name}: error={err_msg}")

            return {
                "current_agent": agent_name,
                "agent_statuses": statuses,
                "raw_outputs": raw_outputs,
                "last_errors": last_errors,
                "permanent_failures": permanent_failures,
                "execution_trace": trace,
                **extra_updates,
            }

        def _default_fundamental(state: SupervisorState) -> Dict[str, Any]:
            ctx = state.get("shared_context", {})
            res = run_fundamental_from_periods(
                db=db,
                ticker=state["ticker"],
                company_name=state.get("company_name"),
                sector=ctx.get("sector"),
                currency=ctx.get("currency"),
                data_source=ctx.get("data_source"),
                pe_ratio=ctx.get("pe_ratio"),
                pb_ratio=ctx.get("pb_ratio"),
                market_cap=ctx.get("market_cap"),
                income_periods=ctx.get("income_periods") or [],
                balance_periods=ctx.get("balance_periods") or [],
                has_meta=bool(ctx.get("sector") or ctx.get("market_cap") or ctx.get("pe_ratio")),
            )
            return {"output": res, "company_name": res.company_name}

        def _default_technical(state: SupervisorState) -> Dict[str, Any]:
            prices = state.get("historical_prices") or []
            req = TechnicalAnalysisRequest(ticker=state["ticker"], period=state["period"])  # type: ignore[arg-type]
            res = technical_agent.analyze(req, prices)
            return {"output": res}

        def _default_news(state: SupervisorState) -> Dict[str, Any]:
            req = NewsAnalysisRequest(
                ticker=state["ticker"],
                company_name=state.get("company_name"),
                auto_fetch=True,
                task_id=None,  # Supervisor persistence manages task sources cleanly
            )
            res = news_agent.analyze(req, db=db)
            return {"output": res, "company_name": res.company_name}

        def _default_risk(state: SupervisorState) -> Dict[str, Any]:
            validated = state.get("validated_outputs", {})
            fund_data = validated.get("fundamental") or {}
            tech_data = validated.get("technical") or {}
            news_data = validated.get("news") or {}

            prices = state.get("historical_prices") or []
            close_prices = [float(p["close"]) for p in prices if p.get("close") is not None]
            vol = tech_data.get("historical_volatility")
            if vol is None and close_prices:
                vol = calculate_historical_volatility(close_prices, window=20)
            max_dd = calculate_maximum_drawdown(close_prices) if close_prices else None

            financial_risks: List[str] = []
            if fund_data.get("debt_to_assets") is not None and fund_data["debt_to_assets"] >= 0.6:
                financial_risks.append(
                    f"Elevated leverage: debt-to-assets ratio is {round(fund_data['debt_to_assets'] * 100, 1)}%."
                )
            if fund_data.get("net_margin_pct") is not None and fund_data["net_margin_pct"] < 5:
                financial_risks.append(
                    f"Tight or negative profitability: net margin is {fund_data['net_margin_pct']}%."
                )
            if fund_data.get("roe") is not None and fund_data["roe"] < 8:
                financial_risks.append(f"Subdued capital efficiency: ROE is {fund_data['roe']}%.")
            if fund_data.get("revenue_growth_pct") is not None and fund_data["revenue_growth_pct"] < 0:
                financial_risks.append(
                    f"Declining top-line performance: revenue contracted by {abs(fund_data['revenue_growth_pct'])}%."
                )
            if fund_data.get("earnings_growth_pct") is not None and fund_data["earnings_growth_pct"] < 0:
                financial_risks.append(
                    f"Declining earnings performance: net income dropped by {abs(fund_data['earnings_growth_pct'])}%."
                )

            missing_data: List[str] = []
            for ag in ("fundamental", "technical", "news"):
                ag_status = state.get("agent_statuses", {}).get(ag, {}).get("status")
                if ag_status == "skipped":
                    missing_data.append(
                        f"{ag.capitalize()} agent was intentionally skipped by user request."
                    )
                elif ag in state.get("requested_agents", []) and ag not in validated:
                    missing_data.append(
                        f"{ag.capitalize()} agent output unavailable for risk cross-check."
                    )

            conflicts = _detect_cross_agent_conflicts(fund_data, tech_data, news_data)
            actual_sector = state.get("sector") or state.get("shared_context", {}).get("sector") or ""
            sector_risks = list(
                SECTOR_RISK_MAP.get(
                    actual_sector,
                    [
                        f"Industry and macroeconomic sensitivity within the {actual_sector or 'operating'} sector.",
                        "Regulatory, competitive, and currency fluctuations affecting operating margins.",
                    ],
                )
            )
            res = risk_agent.analyze(
                RiskAnalysisRequest(
                    ticker=state["ticker"],
                    historical_volatility=vol,
                    maximum_drawdown=max_dd,
                    financial_risks=financial_risks,
                    sector_risks=sector_risks,
                    agent_conflicts=conflicts,
                    missing_data=missing_data,
                ),
                company_name=state.get("company_name") or fund_data.get("company_name"),
                volatility_period=f"20-day rolling annualized log-return within {state['period']} ({len(close_prices)} trading days)" if close_prices else state["period"],
                observations_count=len(close_prices),
            )
            return {"output": res}

        def run_fundamental(state: SupervisorState) -> Dict[str, Any]:
            return _execute_agent_node(state, "fundamental", _default_fundamental)

        def run_technical(state: SupervisorState) -> Dict[str, Any]:
            return _execute_agent_node(state, "technical", _default_technical)

        def run_news(state: SupervisorState) -> Dict[str, Any]:
            return _execute_agent_node(state, "news", _default_news)

        def run_risk(state: SupervisorState) -> Dict[str, Any]:
            return _execute_agent_node(state, "risk", _default_risk)

        def supervisor_validate_and_route(state: SupervisorState) -> Dict[str, Any]:
            agent = state.get("current_agent")
            statuses = dict(state["agent_statuses"])
            retry_counts = dict(state["retry_counts"])
            validated_outputs = dict(state.get("validated_outputs", {}))
            warnings = list(state.get("warnings", []))
            limitations = list(state.get("data_limitations", []))
            trace = list(state.get("execution_trace", []))
            task_id = state.get("task_id")

            if agent:
                entry = dict(statuses[agent])
                exec_err = state.get("last_errors", {}).get(agent)
                is_perm = state.get("permanent_failures", {}).get(agent, False)
                raw_out = state.get("raw_outputs", {}).get(agent)

                if exec_err:
                    is_ok = False
                    val_status = "error"
                    val_errors = [exec_err]
                    val_warnings: List[str] = []
                    val_limits: List[str] = []
                else:
                    validation = validate_agent_output(
                        agent,
                        raw_out,
                        expected_ticker=state["ticker"],
                        strict_semantic=True,
                    )
                    is_ok = validation.is_valid
                    val_status = validation.status
                    val_errors = validation.errors
                    val_warnings = validation.warnings
                    val_limits = validation.data_limitations
                    if is_ok and validation.data is not None:
                        validated_outputs[agent] = validation.data

                entry["validation_status"] = val_status
                entry["warnings"] = val_warnings
                entry["data_limitations"] = val_limits
                warnings.extend(val_warnings)
                limitations.extend(val_limits)

                if is_ok:
                    entry["status"] = "completed"
                    entry["errors"] = []
                    statuses[agent] = entry
                    record_agent_state(
                        db,
                        task_id,
                        agent,
                        "completed",
                        attempts=entry["attempts"],
                        output_json=validated_outputs.get(agent),
                    )
                    if agent == "news" and validated_outputs.get("news"):
                        record_news_sources(db, task_id, validated_outputs["news"])
                    trace.append(f"validate({agent}): valid -> completed")
                else:
                    max_retries = state.get("max_retries", 1)
                    can_retry = (not is_perm) and (retry_counts.get(agent, 0) < max_retries)
                    if can_retry:
                        retry_counts[agent] = retry_counts.get(agent, 0) + 1
                        entry["status"] = "retrying"
                        entry["errors"] = val_errors
                        statuses[agent] = entry
                        record_agent_state(
                            db,
                            task_id,
                            agent,
                            "retrying",
                            attempts=entry["attempts"],
                            errors=val_errors,
                        )
                        trace.append(
                            f"validate({agent}): {val_status} ({val_errors}) -> retry {retry_counts[agent]}/{max_retries}"
                        )
                        return {
                            "agent_statuses": statuses,
                            "retry_counts": retry_counts,
                            "validated_outputs": validated_outputs,
                            "warnings": warnings,
                            "data_limitations": limitations,
                            "next_agent": agent,
                            "execution_trace": trace,
                        }

                    entry["status"] = "failed"
                    entry["errors"] = val_errors
                    statuses[agent] = entry
                    record_agent_state(
                        db,
                        task_id,
                        agent,
                        "failed",
                        attempts=entry["attempts"],
                        errors=val_errors,
                    )
                    msg = f"{agent.capitalize()} agent {val_status} after {entry['attempts']} attempt(s): {'; '.join(val_errors)}"
                    warnings.append(msg)
                    limitations.append(
                        f"{agent.capitalize()} analysis unavailable; Supervisor did not fabricate missing data."
                    )
                    trace.append(f"validate({agent}): {val_status} -> failed")

            next_agent = "finalize"
            for candidate in state.get("execution_queue", []):
                if statuses.get(candidate, {}).get("status") == "pending":
                    next_agent = candidate
                    break

            trace.append(f"supervisor_route: next={next_agent}")
            return {
                "agent_statuses": statuses,
                "retry_counts": retry_counts,
                "validated_outputs": validated_outputs,
                "warnings": warnings,
                "data_limitations": limitations,
                "next_agent": next_agent,
                "execution_trace": trace,
            }

        def supervisor_finalize(state: SupervisorState) -> Dict[str, Any]:
            validated = state.get("validated_outputs", {})
            requested = state.get("requested_agents", [])
            statuses = state.get("agent_statuses", {})
            trace = list(state.get("execution_trace", []))

            fund_data = validated.get("fundamental")
            tech_data = validated.get("technical")
            news_data = validated.get("news")
            risk_data = validated.get("risk")

            conflicts = _detect_cross_agent_conflicts(
                fund_data or {}, tech_data or {}, news_data or {}
            )
            if risk_data and risk_data.get("agent_conflicts"):
                conflicts.extend(risk_data["agent_conflicts"])
            conflicts = list(dict.fromkeys(conflicts))

            agents_completed = [
                a for a in requested if statuses.get(a, {}).get("status") == "completed"
            ]
            agents_failed = [
                a for a in requested if statuses.get(a, {}).get("status") == "failed"
            ]
            agents_skipped = [
                a for a in ORDERED_AGENTS if statuses.get(a, {}).get("status") == "skipped"
            ]
            completed_count = len(agents_completed)
            if requested and completed_count == len(requested):
                wf_status = "completed"
                report_completeness = "complete_full" if len(agents_completed) == len(ORDERED_AGENTS) else "complete_selective"
            elif completed_count > 0:
                wf_status = "partial"
                report_completeness = "partial"
            else:
                wf_status = "failed"
                report_completeness = "unavailable"

            company_name = (
                state.get("company_name")
                or (fund_data or {}).get("company_name")
                or (news_data or {}).get("company_name")
                or (risk_data or {}).get("company_name")
                or state["ticker"]
            )

            warnings = list(dict.fromkeys(state.get("warnings", [])))
            limitations = list(dict.fromkeys(state.get("data_limitations", [])))
            if agents_skipped:
                limitations.append(
                    f"Selective research run: skipped agent(s) {', '.join(agents_skipped)}; not a full four-agent report."
                )
            if conflicts:
                warnings.append(
                    f"Supervisor identified {len(conflicts)} cross-agent conflict(s) to preserve in the final report."
                )

            handoff = {
                "ticker": state["ticker"],
                "company_name": company_name,
                "market": state.get("market", "AUTO"),
                "period": state["period"],
                "workflow_status": wf_status,
                "report_completeness": report_completeness,
                "agents_completed": agents_completed,
                "agents_failed": agents_failed,
                "agents_skipped": agents_skipped,
                "fundamental": fund_data,
                "technical": tech_data,
                "news": news_data,
                "risk": risk_data,
                "conflicting_findings": conflicts,
                "warnings": warnings,
                "data_limitations": limitations,
                "data_sources": state.get("data_sources", []),
                "retrieved_at": state.get("retrieved_at"),
            }
            handoff_check = validate_supervisor_handoff(handoff)
            ready = handoff_check.is_valid and completed_count > 0
            if not handoff_check.is_valid:
                warnings.extend(handoff_check.errors)

            trace.append(
                f"supervisor_finalize: status={wf_status}, completeness={report_completeness}, ready_for_report={ready}, conflicts={len(conflicts)}"
            )

            return {
                "company_name": company_name,
                "conflicting_findings": conflicts,
                "warnings": warnings,
                "data_limitations": limitations,
                "workflow_status": wf_status,
                "report_completeness": report_completeness,
                "ready_for_report": ready,
                "report_handoff_payload": handoff,
                "execution_trace": trace,
            }

        def _route_next_agent(state: SupervisorState) -> str:
            nxt = state.get("next_agent", "finalize")
            if nxt in {"fundamental", "technical", "news", "risk"}:
                return f"run_{nxt}"
            return "supervisor_finalize"

        graph = StateGraph(SupervisorState)
        graph.add_node("supervisor_plan", supervisor_plan)
        graph.add_node("run_fundamental", run_fundamental)
        graph.add_node("run_technical", run_technical)
        graph.add_node("run_news", run_news)
        graph.add_node("run_risk", run_risk)
        graph.add_node("supervisor_validate_and_route", supervisor_validate_and_route)
        graph.add_node("supervisor_finalize", supervisor_finalize)

        graph.add_edge(START, "supervisor_plan")
        route_map = {
            "run_fundamental": "run_fundamental",
            "run_technical": "run_technical",
            "run_news": "run_news",
            "run_risk": "run_risk",
            "supervisor_finalize": "supervisor_finalize",
        }
        graph.add_conditional_edges("supervisor_plan", _route_next_agent, route_map)
        for node_name in ("run_fundamental", "run_technical", "run_news", "run_risk"):
            graph.add_edge(node_name, "supervisor_validate_and_route")
        graph.add_conditional_edges(
            "supervisor_validate_and_route", _route_next_agent, route_map
        )
        graph.add_edge("supervisor_finalize", END)

        return graph.compile()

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
        initial_state: SupervisorState = {
            "ticker": request.ticker.strip().upper(),
            "company_name": request.company_name,
            "market": request.market,
            "period": request.period,
            "requested_agents": list(request.agents),
            "max_retries": request.max_retries,
            "task_id": task_id,
            "execution_trace": [],
        }

        recursion_limit = max(25, len(request.agents) * (request.max_retries + 2) * 3 + 10)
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
            task_id=task_id,
        )


def _detect_cross_agent_conflicts(
    fund_data: Dict[str, Any],
    tech_data: Dict[str, Any],
    news_data: Dict[str, Any],
) -> List[str]:
    """Identifies contradictions across Fundamental, Technical, and News outputs."""
    conflicts: List[str] = []
    tech_sig = str(tech_data.get("signal") or "").lower()
    fund_sig = str(fund_data.get("signal") or "").upper()
    news_sent = str(news_data.get("overall_sentiment") or "").lower()

    if tech_sig == "bullish" and fund_sig in {"WEAK", "MIXED"}:
        conflicts.append(
            f"Technical vs. Fundamental conflict: Technical signal is bullish, while Fundamental signal is {fund_sig}."
        )
    if tech_sig == "bearish" and fund_sig == "STRONG":
        conflicts.append(
            "Technical vs. Fundamental conflict: Technical signal is bearish despite STRONG fundamentals."
        )
    if tech_sig == "bullish" and news_sent in {"negative", "mixed"}:
        conflicts.append(
            f"Technical vs. News conflict: Price signal is bullish, while News sentiment is {news_sent}."
        )
    if fund_sig == "STRONG" and news_sent == "negative":
        conflicts.append(
            "Fundamental vs. News conflict: Fundamentals are STRONG, while News sentiment is negative."
        )
    if news_data.get("conflicting_reports"):
        conflicts.append(
            f"Internal News conflict: {len(news_data['conflicting_reports'])} conflicting or unconfirmed news report(s) detected."
        )

    return conflicts


supervisor_agent = SupervisorAgentService()
