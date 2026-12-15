import uuid
from typing import Any, Callable, Dict, List, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from backend.app.schemas.news import NewsAnalysisRequest
from backend.app.schemas.risk import RiskAnalysisRequest
from backend.app.schemas.supervisor import (
    AgentExecutionState,
    SupervisorResearchRequest,
    SupervisorResearchResponse,
)
from backend.app.schemas.technical import TechnicalAnalysisRequest
from backend.app.services.fundamental_agent import (
    _normalize_yf_symbol,
    run_fundamental_from_db,
)
from backend.app.services.news_agent import news_agent
from backend.app.services.risk_agent import (
    SECTOR_RISK_MAP,
    calculate_historical_volatility,
    calculate_maximum_drawdown,
    risk_agent,
)
from backend.app.services.technical_agent import technical_agent
from backend.app.validators.agent_output_validator import validate_agent_output

# Execution order ensures Fundamental, Technical, and News finish before Risk cross-checks them.
ORDERED_AGENTS: List[str] = ["fundamental", "technical", "news", "risk"]


class SupervisorState(TypedDict, total=False):
    ticker: str
    company_name: Optional[str]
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
    validated_outputs: Dict[str, Dict[str, Any]]

    historical_prices: List[Dict[str, Any]]
    conflicting_findings: List[str]
    warnings: List[str]
    data_limitations: List[str]
    execution_trace: List[str]

    workflow_status: str
    ready_for_report: bool
    report_handoff_payload: Dict[str, Any]


def _fetch_historical_ohlcv(db: Any, ticker: str, period: str) -> List[Dict[str, Any]]:
    """Retrieve historical OHLCV prices from DB first, falling back to yfinance."""
    clean_ticker = ticker.upper().strip()
    yf_symbol = _normalize_yf_symbol(clean_ticker)
    candidate_tickers = list(dict.fromkeys([clean_ticker, yf_symbol, clean_ticker.split(".")[0]]))

    records: List[Dict[str, Any]] = []
    if db is not None:
        try:
            from backend.app.models.market_data import HistoricalPrice

            rows = (
                db.query(HistoricalPrice)
                .filter(HistoricalPrice.ticker.in_(candidate_tickers))
                .order_by(HistoricalPrice.date.asc())
                .all()
            )
            records = [
                {
                    "date": str(r.date),
                    "open": float(r.open),
                    "high": float(r.high),
                    "low": float(r.low),
                    "close": float(r.close),
                    "volume": int(r.volume),
                }
                for r in rows
            ]
        except Exception:
            records = []

    if len(records) >= 20:
        return records

    try:
        import yfinance as yf

        hist_df = yf.Ticker(yf_symbol).history(period=period)
        if hist_df.empty and yf_symbol != clean_ticker:
            hist_df = yf.Ticker(clean_ticker).history(period=period)

        if not hist_df.empty:
            records = [
                {
                    "date": idx.strftime("%Y-%m-%d"),
                    "open": float(row["Open"]),
                    "high": float(row["High"]),
                    "low": float(row["Low"]),
                    "close": float(row["Close"]),
                    "volume": int(row["Volume"]),
                }
                for idx, row in hist_df.iterrows()
            ]
    except Exception:
        pass

    return records


class SupervisorAgentService:
    """
    Module 7 - LangGraph Supervisor Agent & Multi-Agent Orchestrator.

    Coordinates Fundamental, Technical, News, and Risk agents through a compiled
    LangGraph StateGraph with output validation, bounded retries, conflict detection,
    and structured handoff for Module 8 report generation.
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
    ):
        """Compiles and returns a LangGraph workflow for coordinating all 4 agents."""
        runners = agent_runners or {}

        def supervisor_plan(state: SupervisorState) -> Dict[str, Any]:
            ticker = state["ticker"].strip().upper()
            requested = [a for a in ORDERED_AGENTS if a in state.get("requested_agents", ORDERED_AGENTS)]

            statuses: Dict[str, Dict[str, Any]] = {}
            retry_counts: Dict[str, int] = {}
            for agent in ORDERED_AGENTS:
                is_requested = agent in requested
                statuses[agent] = AgentExecutionState(
                    agent=agent,
                    status="pending" if is_requested else "skipped",
                    attempts=0,
                    validation_status=None if is_requested else "skipped",
                ).model_dump()
                retry_counts[agent] = 0

            first_agent = requested[0] if requested else "finalize"
            trace = list(state.get("execution_trace", []))
            trace.append(
                f"supervisor_plan: normalized ticker={ticker}, queue={requested}, next={first_agent}"
            )

            return {
                "ticker": ticker,
                "requested_agents": requested,
                "execution_queue": requested,
                "agent_statuses": statuses,
                "retry_counts": retry_counts,
                "raw_outputs": {},
                "last_errors": {},
                "validated_outputs": {},
                "historical_prices": list(state.get("historical_prices", [])),
                "conflicting_findings": [],
                "warnings": [],
                "data_limitations": [],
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
            entry["attempts"] = entry.get("attempts", 0) + 1
            entry["status"] = "running"
            statuses[agent_name] = entry

            raw_outputs = dict(state.get("raw_outputs", {}))
            last_errors = dict(state.get("last_errors", {}))
            last_errors.pop(agent_name, None)
            trace = list(state.get("execution_trace", []))
            trace.append(f"run_{agent_name}: attempt={entry['attempts']}")

            extra_updates: Dict[str, Any] = {}
            try:
                if agent_name in runners:
                    raw_outputs[agent_name] = runners[agent_name](state)
                else:
                    result_bundle = default_fn(state)
                    raw_outputs[agent_name] = result_bundle["output"]
                    if "historical_prices" in result_bundle:
                        extra_updates["historical_prices"] = result_bundle["historical_prices"]
                    if "company_name" in result_bundle and result_bundle["company_name"]:
                        extra_updates["company_name"] = result_bundle["company_name"]
            except Exception as exc:
                raw_outputs[agent_name] = None
                last_errors[agent_name] = str(exc) or exc.__class__.__name__
                trace.append(f"run_{agent_name}: error={last_errors[agent_name]}")

            return {
                "current_agent": agent_name,
                "agent_statuses": statuses,
                "raw_outputs": raw_outputs,
                "last_errors": last_errors,
                "execution_trace": trace,
                **extra_updates,
            }

        def _default_fundamental(state: SupervisorState) -> Dict[str, Any]:
            res = run_fundamental_from_db(db, state["ticker"])
            return {"output": res, "company_name": res.company_name}

        def _default_technical(state: SupervisorState) -> Dict[str, Any]:
            prices = state.get("historical_prices") or _fetch_historical_ohlcv(
                db, state["ticker"], state["period"]
            )
            req = TechnicalAnalysisRequest(ticker=state["ticker"], period=state["period"])
            res = technical_agent.analyze(req, prices)
            return {"output": res, "historical_prices": prices}

        def _default_news(state: SupervisorState) -> Dict[str, Any]:
            req = NewsAnalysisRequest(
                ticker=state["ticker"],
                company_name=state.get("company_name"),
                auto_fetch=True,
                task_id=state.get("task_id"),
            )
            res = news_agent.analyze(req, db=db)
            return {"output": res, "company_name": res.company_name}

        def _default_risk(state: SupervisorState) -> Dict[str, Any]:
            validated = state.get("validated_outputs", {})
            fund_data = validated.get("fundamental") or {}
            tech_data = validated.get("technical") or {}
            news_data = validated.get("news") or {}

            prices = state.get("historical_prices") or _fetch_historical_ohlcv(
                db, state["ticker"], state["period"]
            )
            close_prices = [float(p["close"]) for p in prices if p.get("close") is not None]
            vol = tech_data.get("historical_volatility")
            if vol is None and close_prices:
                vol = calculate_historical_volatility(close_prices)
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

            missing_data: List[str] = []
            for ag in ("fundamental", "technical", "news"):
                if ag in state.get("requested_agents", []) and ag not in validated:
                    missing_data.append(
                        f"{ag.capitalize()} agent output unavailable for risk cross-check."
                    )

            conflicts = _detect_cross_agent_conflicts(fund_data, tech_data, news_data)
            sector_risks = list(
                SECTOR_RISK_MAP.get(
                    "Information Technology" if state["ticker"] in {"INFY", "TCS", "IBM"} else "",
                    [
                        "General macroeconomic, interest-rate, and market cyclicality.",
                        "Industry competition and regulatory compliance developments.",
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
                volatility_period=f"{state['period']} ({len(close_prices)} trading days)" if close_prices else state["period"],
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

            if agent:
                entry = dict(statuses[agent])
                exec_err = state.get("last_errors", {}).get(agent)
                raw_out = state.get("raw_outputs", {}).get(agent)

                if exec_err:
                    is_ok = False
                    val_status = "error"
                    val_errors = [exec_err]
                    val_warnings: List[str] = []
                    val_limits: List[str] = []
                else:
                    validation = validate_agent_output(agent, raw_out)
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

                if is_ok:
                    entry["status"] = "completed"
                    entry["errors"] = []
                    warnings.extend(val_warnings)
                    limitations.extend(val_limits)
                    trace.append(f"validate({agent}): valid -> completed")
                else:
                    max_retries = state.get("max_retries", 1)
                    if retry_counts.get(agent, 0) < max_retries:
                        retry_counts[agent] = retry_counts.get(agent, 0) + 1
                        entry["status"] = "retrying"
                        entry["errors"] = val_errors
                        statuses[agent] = entry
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
                    msg = f"{agent.capitalize()} agent failed after {entry['attempts']} attempt(s): {'; '.join(val_errors)}"
                    warnings.append(msg)
                    limitations.append(
                        f"{agent.capitalize()} analysis unavailable; Supervisor did not fabricate missing data."
                    )
                    trace.append(f"validate({agent}): {val_status} -> failed (retries exhausted)")

                statuses[agent] = entry

            # Find next pending agent in queue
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

            completed_count = sum(
                1 for a in requested if statuses.get(a, {}).get("status") == "completed"
            )
            if requested and completed_count == len(requested):
                wf_status = "completed"
            elif completed_count > 0:
                wf_status = "partial"
            else:
                wf_status = "failed"

            ready = completed_count > 0
            company_name = (
                state.get("company_name")
                or (fund_data or {}).get("company_name")
                or (news_data or {}).get("company_name")
                or (risk_data or {}).get("company_name")
                or state["ticker"]
            )

            warnings = list(dict.fromkeys(state.get("warnings", [])))
            limitations = list(dict.fromkeys(state.get("data_limitations", [])))
            if conflicts:
                warnings.append(
                    f"Supervisor identified {len(conflicts)} cross-agent conflict(s) to preserve in the final report."
                )

            handoff = {
                "ticker": state["ticker"],
                "company_name": company_name,
                "period": state["period"],
                "workflow_status": wf_status,
                "agents_completed": [
                    a for a in requested if statuses.get(a, {}).get("status") == "completed"
                ],
                "agents_failed": [
                    a for a in requested if statuses.get(a, {}).get("status") == "failed"
                ],
                "fundamental": fund_data,
                "technical": tech_data,
                "news": news_data,
                "risk": risk_data,
                "conflicting_findings": conflicts,
                "warnings": warnings,
                "data_limitations": limitations,
            }
            trace.append(
                f"supervisor_finalize: status={wf_status}, ready_for_report={ready}, conflicts={len(conflicts)}"
            )

            return {
                "company_name": company_name,
                "conflicting_findings": conflicts,
                "warnings": warnings,
                "data_limitations": limitations,
                "workflow_status": wf_status,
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
        agent_runners: Optional[Dict[str, Callable[[SupervisorState], Any]]] = None,
    ) -> SupervisorResearchResponse:
        """Executes the compiled LangGraph Supervisor workflow for a stock research request."""
        workflow = self.build_graph(db=db, agent_runners=agent_runners)
        initial_state: SupervisorState = {
            "ticker": request.ticker.strip().upper(),
            "company_name": request.company_name,
            "period": request.period,
            "requested_agents": list(request.agents),
            "max_retries": request.max_retries,
            "task_id": request.task_id,
            "execution_trace": [],
        }

        final_state = workflow.invoke(initial_state)

        # Optional Module 3 DB persistence when task_id & db are provided
        if db is not None and request.task_id:
            self._persist_results(db, request.task_id, final_state)

        validated = final_state.get("validated_outputs", {})
        statuses = {
            name: AgentExecutionState(**info)
            for name, info in final_state.get("agent_statuses", {}).items()
        }

        return SupervisorResearchResponse(
            ticker=final_state["ticker"],
            company_name=final_state.get("company_name"),
            period=final_state["period"],
            workflow_status=final_state["workflow_status"],  # type: ignore[arg-type]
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
            ready_for_report=bool(final_state.get("ready_for_report", False)),
            report_handoff_payload=final_state.get("report_handoff_payload", {}),
            task_id=request.task_id,
        )

    @staticmethod
    def _persist_results(db: Any, task_id: str, final_state: SupervisorState) -> None:
        try:
            from backend.app.crud.crud_module3 import (
                update_task_status,
                upsert_agent_result,
            )
            from backend.app.models.research_models import AgentName, AgentStatus, TaskStatus

            task_uuid = uuid.UUID(str(task_id))
            agent_enum_map = {
                "fundamental": AgentName.FUNDAMENTAL,
                "technical": AgentName.TECHNICAL,
                "news": AgentName.NEWS,
                "risk": AgentName.RISK,
            }
            validated = final_state.get("validated_outputs", {})
            for name, info in final_state.get("agent_statuses", {}).items():
                if name not in agent_enum_map:
                    continue
                raw_status = info.get("status")
                db_status = (
                    AgentStatus.COMPLETED
                    if raw_status == "completed"
                    else AgentStatus.SKIPPED
                    if raw_status == "skipped"
                    else AgentStatus.FAILED
                )
                upsert_agent_result(
                    db=db,
                    task_id=task_uuid,
                    agent_name=agent_enum_map[name],
                    status=db_status,
                    output_json=validated.get(name),
                    error_message="; ".join(info.get("errors", [])) or None,
                )

            wf = final_state.get("workflow_status")
            task_status = (
                TaskStatus.COMPLETED
                if wf == "completed"
                else TaskStatus.PARTIAL
                if wf == "partial"
                else TaskStatus.FAILED
            )
            update_task_status(db, task_uuid, task_status)
        except Exception:
            pass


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
