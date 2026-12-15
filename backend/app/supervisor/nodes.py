
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from backend.app.supervisor.state import SupervisorState
from backend.app.supervisor.validators import (
    validate_agent_output,
    extract_agent_warnings,
    is_incomplete_agent_output,
)

from backend.app.services.market_data import market_service
from backend.app.services.fundamental_agent import run_fundamental_from_db
from backend.app.services.technical_agent import technical_agent
from backend.app.services.news_agent import news_agent
from backend.app.services.risk_agent import (
    risk_agent,
    calculate_maximum_drawdown,
)

from backend.app.schemas.technical import TechnicalAnalysisRequest
from backend.app.schemas.news import NewsAnalysisRequest
from backend.app.schemas.risk import RiskAnalysisRequest

from backend.app.models.research_models import (
    AgentName,
    AgentStatus,
    TaskStatus,
)

from backend.app.crud.crud_module3 import (
    upsert_agent_result,
    update_task_status,
    get_report_by_task,
    save_research_report,
)


MAX_AGENT_RETRIES = 2


def create_supervisor_workflow(db):
    """
    Create the LangGraph Supervisor workflow.

    The database session is injected through this factory and is
    intentionally kept outside the shared graph state.
    """

    builder = StateGraph(SupervisorState)

    def load_market_data(state: SupervisorState) -> dict:
        ticker = state["ticker_symbol"].strip().upper()
        period = state.get("requested_period", "1y")

        retry_counts = dict(state.get("retry_counts", {}))
        warnings = list(state.get("warnings", []))
        errors = list(state.get("errors", []))

        for attempt in range(1, MAX_AGENT_RETRIES + 1):
            try:
                result = market_service.get_stock_data_and_cache(
                    db=db,
                    ticker=ticker,
                    period=period,
                )

                metadata = result.get("metadata") or {}
                historical_data = result.get("historical_data") or []
                validation_report = result.get("validation_report") or {}

                retry_counts["market_data"] = attempt - 1

                if validation_report.get("status") == "EMPTY":
                    warnings.append(
                        "Market data validation returned an empty dataset."
                    )

                if validation_report.get("missing_values_imputed", 0) > 0:
                    warnings.append(
                        "Market data contained missing values that were imputed."
                    )

                if validation_report.get("anomalies_detected", 0) > 0:
                    warnings.append(
                        "Market data contained OHLC anomalies that were corrected."
                    )

                if validation_report.get("duplicates_removed", 0) > 0:
                    warnings.append(
                        "Duplicate market-data dates were removed."
                    )

                if not historical_data:
                    warnings.append(
                        "No historical market data was available."
                    )

                return {
                    "metadata": metadata,
                    "historical_data": historical_data,
                    "validation_report": validation_report,
                    "company_name": metadata.get("name") or ticker,
                    "retry_counts": retry_counts,
                    "warnings": list(dict.fromkeys(warnings)),
                }

            except Exception as exc:
                retry_counts["market_data"] = attempt

                if attempt == MAX_AGENT_RETRIES:
                    errors.append(
                        "Market data retrieval failed after "
                        f"{MAX_AGENT_RETRIES} attempts: "
                        f"{type(exc).__name__}: {exc}"
                    )

        return {
            "metadata": {},
            "historical_data": [],
            "validation_report": {},
            "company_name": ticker,
            "retry_counts": retry_counts,
            "warnings": list(dict.fromkeys(warnings)),
            "errors": errors,
        }

    def run_fundamental_node(state: SupervisorState) -> dict:
        ticker = state["ticker_symbol"].strip().upper()

        retry_counts = dict(state.get("retry_counts", {}))
        agent_status = dict(state.get("agent_status", {}))
        warnings = list(state.get("warnings", []))
        errors = list(state.get("errors", []))
        missing_data = list(state.get("missing_data", []))

        task_id = UUID(state["task_id"])

        agent_status["fundamental"] = "RUNNING"

        upsert_agent_result(
            db=db,
            task_id=task_id,
            agent_name=AgentName.FUNDAMENTAL,
            status=AgentStatus.RUNNING,
        )

        for attempt in range(1, MAX_AGENT_RETRIES + 1):
            try:
                raw_output = run_fundamental_from_db(
                    db=db,
                    ticker=ticker,
                    auto_fetch=True,
                )

                output = validate_agent_output(
                    "fundamental",
                    raw_output,
                    ticker,
                )

                incomplete = is_incomplete_agent_output(
                    "fundamental",
                    output,
                )

                warnings.extend(extract_agent_warnings(output))

                if incomplete:
                    missing_data.append(
                        "Fundamental analysis contains insufficient financial data."
                    )

                retry_counts["fundamental"] = attempt - 1
                agent_status["fundamental"] = "COMPLETED"

                upsert_agent_result(
                    db=db,
                    task_id=task_id,
                    agent_name=AgentName.FUNDAMENTAL,
                    status=AgentStatus.COMPLETED,
                    output_json=output,
                )

                return {
                    "fundamental_result": output,
                    "agent_status": agent_status,
                    "retry_counts": retry_counts,
                    "warnings": list(dict.fromkeys(warnings)),
                    "missing_data": list(dict.fromkeys(missing_data)),
                }

            except ValueError as exc:
                message = f"Fundamental output validation failed: {exc}"
                errors.append(message)
                agent_status["fundamental"] = "FAILED"

                upsert_agent_result(
                    db=db,
                    task_id=task_id,
                    agent_name=AgentName.FUNDAMENTAL,
                    status=AgentStatus.FAILED,
                    error_message=message,
                )
                break

            except Exception as exc:
                retry_counts["fundamental"] = attempt

                if attempt == MAX_AGENT_RETRIES:
                    message = (
                        "Fundamental Agent failed after "
                        f"{MAX_AGENT_RETRIES} attempts: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    errors.append(message)
                    agent_status["fundamental"] = "FAILED"

                    upsert_agent_result(
                        db=db,
                        task_id=task_id,
                        agent_name=AgentName.FUNDAMENTAL,
                        status=AgentStatus.FAILED,
                        error_message=message,
                    )

        return {
            "agent_status": agent_status,
            "retry_counts": retry_counts,
            "errors": errors,
            "warnings": list(dict.fromkeys(warnings)),
            "missing_data": list(dict.fromkeys(missing_data)),
        }

    def run_technical_node(state: SupervisorState) -> dict:
        ticker = state["ticker_symbol"].strip().upper()
        period = state.get("requested_period", "1y")

        retry_counts = dict(state.get("retry_counts", {}))
        agent_status = dict(state.get("agent_status", {}))
        warnings = list(state.get("warnings", []))
        errors = list(state.get("errors", []))
        missing_data = list(state.get("missing_data", []))

        task_id = UUID(state["task_id"])
        historical_data = state.get("historical_data", [])

        agent_status["technical"] = "RUNNING"

        upsert_agent_result(
            db=db,
            task_id=task_id,
            agent_name=AgentName.TECHNICAL,
            status=AgentStatus.RUNNING,
        )

        for attempt in range(1, MAX_AGENT_RETRIES + 1):
            try:
                request = TechnicalAnalysisRequest(
                    ticker=ticker,
                    period=period,
                )

                raw_output = technical_agent.analyze(
                    request=request,
                    historical_data=historical_data,
                )

                output = validate_agent_output(
                    "technical",
                    raw_output,
                    ticker,
                )

                incomplete = is_incomplete_agent_output(
                    "technical",
                    output,
                )

                warnings.extend(extract_agent_warnings(output))

                if incomplete:
                    missing_data.append(
                        "Technical analysis has insufficient historical price data."
                    )

                retry_counts["technical"] = attempt - 1
                agent_status["technical"] = "COMPLETED"

                upsert_agent_result(
                    db=db,
                    task_id=task_id,
                    agent_name=AgentName.TECHNICAL,
                    status=AgentStatus.COMPLETED,
                    output_json=output,
                )

                return {
                    "technical_result": output,
                    "agent_status": agent_status,
                    "retry_counts": retry_counts,
                    "warnings": list(dict.fromkeys(warnings)),
                    "missing_data": list(dict.fromkeys(missing_data)),
                }

            except ValueError as exc:
                message = f"Technical output validation failed: {exc}"
                errors.append(message)
                agent_status["technical"] = "FAILED"

                upsert_agent_result(
                    db=db,
                    task_id=task_id,
                    agent_name=AgentName.TECHNICAL,
                    status=AgentStatus.FAILED,
                    error_message=message,
                )
                break

            except Exception as exc:
                retry_counts["technical"] = attempt

                if attempt == MAX_AGENT_RETRIES:
                    message = (
                        "Technical Agent failed after "
                        f"{MAX_AGENT_RETRIES} attempts: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    errors.append(message)
                    agent_status["technical"] = "FAILED"

                    upsert_agent_result(
                        db=db,
                        task_id=task_id,
                        agent_name=AgentName.TECHNICAL,
                        status=AgentStatus.FAILED,
                        error_message=message,
                    )

        return {
            "agent_status": agent_status,
            "retry_counts": retry_counts,
            "errors": errors,
            "warnings": list(dict.fromkeys(warnings)),
            "missing_data": list(dict.fromkeys(missing_data)),
        }

    def run_news_node(state: SupervisorState) -> dict:
        ticker = state["ticker_symbol"].strip().upper()
        company_name = state.get("company_name", ticker)

        retry_counts = dict(state.get("retry_counts", {}))
        agent_status = dict(state.get("agent_status", {}))
        warnings = list(state.get("warnings", []))
        errors = list(state.get("errors", []))
        missing_data = list(state.get("missing_data", []))
        conflicts = list(state.get("conflicts", []))

        task_id = UUID(state["task_id"])

        agent_status["news"] = "RUNNING"

        upsert_agent_result(
            db=db,
            task_id=task_id,
            agent_name=AgentName.NEWS,
            status=AgentStatus.RUNNING,
        )

        for attempt in range(1, MAX_AGENT_RETRIES + 1):
            try:
                request = NewsAnalysisRequest(
                    ticker=ticker,
                    company_name=company_name,
                    auto_fetch=True,
                    max_articles=12,
                    task_id=str(task_id),
                )

                raw_output = news_agent.analyze(
                    request=request,
                    db=db,
                )

                output = validate_agent_output(
                    "news",
                    raw_output,
                    ticker,
                )

                incomplete = is_incomplete_agent_output(
                    "news",
                    output,
                )

                warnings.extend(extract_agent_warnings(output))

                if incomplete:
                    missing_data.append(
                        "News analysis has insufficient available news articles."
                    )

                if output.get("conflicting_reports"):
                    conflicts.append(
                        "News Agent identified conflicting reports."
                    )

                retry_counts["news"] = attempt - 1
                agent_status["news"] = "COMPLETED"

                upsert_agent_result(
                    db=db,
                    task_id=task_id,
                    agent_name=AgentName.NEWS,
                    status=AgentStatus.COMPLETED,
                    output_json=output,
                )

                return {
                    "news_result": output,
                    "agent_status": agent_status,
                    "retry_counts": retry_counts,
                    "warnings": list(dict.fromkeys(warnings)),
                    "missing_data": list(dict.fromkeys(missing_data)),
                    "conflicts": list(dict.fromkeys(conflicts)),
                }

            except ValueError as exc:
                message = f"News output validation failed: {exc}"
                errors.append(message)
                agent_status["news"] = "FAILED"

                upsert_agent_result(
                    db=db,
                    task_id=task_id,
                    agent_name=AgentName.NEWS,
                    status=AgentStatus.FAILED,
                    error_message=message,
                )
                break

            except Exception as exc:
                retry_counts["news"] = attempt

                if attempt == MAX_AGENT_RETRIES:
                    message = (
                        "News Agent failed after "
                        f"{MAX_AGENT_RETRIES} attempts: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    errors.append(message)
                    agent_status["news"] = "FAILED"

                    upsert_agent_result(
                        db=db,
                        task_id=task_id,
                        agent_name=AgentName.NEWS,
                        status=AgentStatus.FAILED,
                        error_message=message,
                    )

        return {
            "agent_status": agent_status,
            "retry_counts": retry_counts,
            "errors": errors,
            "warnings": list(dict.fromkeys(warnings)),
            "missing_data": list(dict.fromkeys(missing_data)),
            "conflicts": list(dict.fromkeys(conflicts)),
        }

    def run_risk_node(state: SupervisorState) -> dict:
        ticker = state["ticker_symbol"].strip().upper()
        company_name = state.get("company_name", ticker)

        retry_counts = dict(state.get("retry_counts", {}))
        agent_status = dict(state.get("agent_status", {}))
        warnings = list(state.get("warnings", []))
        errors = list(state.get("errors", []))
        missing_data = list(state.get("missing_data", []))
        conflicts = list(state.get("conflicts", []))

        task_id = UUID(state["task_id"])

        technical_result = state.get("technical_result") or {}
        fundamental_result = state.get("fundamental_result") or {}
        historical_data = state.get("historical_data", [])

        agent_status["risk"] = "RUNNING"

        upsert_agent_result(
            db=db,
            task_id=task_id,
            agent_name=AgentName.RISK,
            status=AgentStatus.RUNNING,
        )

        close_prices = []

        for item in historical_data:
            try:
                close = float(item["close"])
                if close > 0:
                    close_prices.append(close)
            except (KeyError, TypeError, ValueError):
                continue

        historical_volatility = technical_result.get(
            "historical_volatility"
        )

        maximum_drawdown = (
            calculate_maximum_drawdown(close_prices)
            if close_prices
            else None
        )

        financial_risks = []

        for field in ("financial_stability", "profitability_summary"):
            finding = fundamental_result.get(field)

            if finding and str(finding).strip():
                financial_risks.append(str(finding))

        news_result = state.get("news_result") or {}

        technical_signal = str(
            technical_result.get("signal", "")
        ).strip().lower()

        fundamental_signal = str(
            fundamental_result.get("signal", "")
        ).strip().upper()

        news_sentiment = str(
            news_result.get("overall_sentiment", "")
        ).strip().lower()

        # Compare only clear directional signals.
        if technical_signal == "bullish" and news_sentiment == "negative":
            conflicts.append(
                "Technical Agent is bullish, but News Agent reports negative sentiment."
            )

        elif technical_signal == "bearish" and news_sentiment == "positive":
            conflicts.append(
                "Technical Agent is bearish, but News Agent reports positive sentiment."
            )

        if fundamental_signal == "STRONG":
            if technical_signal == "bearish":
                conflicts.append(
                    "Fundamental Agent reports strong financial health, "
                    "but Technical Agent indicates a bearish trend."
                )

            if news_sentiment == "negative":
                conflicts.append(
                    "Fundamental Agent reports strong financial health, "
                    "but News Agent reports negative sentiment."
                )

        elif fundamental_signal == "WEAK":
            if technical_signal == "bullish":
                conflicts.append(
                    "Fundamental Agent reports weak financial health, "
                    "but Technical Agent indicates a bullish trend."
                )

            if news_sentiment == "positive":
                conflicts.append(
                    "Fundamental Agent reports weak financial health, "
                    "but News Agent reports positive sentiment."
                )

        conflicts = list(dict.fromkeys(conflicts))

        request = RiskAnalysisRequest(
            ticker=ticker,
            historical_volatility=historical_volatility,
            maximum_drawdown=maximum_drawdown,
            financial_risks=financial_risks,
            agent_conflicts=conflicts,
            missing_data=missing_data,
        )

        for attempt in range(1, MAX_AGENT_RETRIES + 1):
            try:
                raw_output = risk_agent.analyze(
                    request=request,
                    company_name=company_name,
                    volatility_period=state.get("requested_period", "1y"),
                    observations_count=len(close_prices),
                )

                output = validate_agent_output(
                    "risk",
                    raw_output,
                    ticker,
                )

                incomplete = is_incomplete_agent_output(
                    "risk",
                    output,
                )

                warnings.extend(extract_agent_warnings(output))

                if incomplete:
                    missing_data.append(
                        "Risk assessment could not be determined from available data."
                    )

                retry_counts["risk"] = attempt - 1
                agent_status["risk"] = "COMPLETED"

                upsert_agent_result(
                    db=db,
                    task_id=task_id,
                    agent_name=AgentName.RISK,
                    status=AgentStatus.COMPLETED,
                    output_json=output,
                )

                return {
                    "risk_result": output,
                    "agent_status": agent_status,
                    "retry_counts": retry_counts,
                    "warnings": list(dict.fromkeys(warnings)),
                    "missing_data": list(dict.fromkeys(missing_data)),
                    "conflicts": conflicts,
                }

            except ValueError as exc:
                message = f"Risk output validation failed: {exc}"
                errors.append(message)
                agent_status["risk"] = "FAILED"

                upsert_agent_result(
                    db=db,
                    task_id=task_id,
                    agent_name=AgentName.RISK,
                    status=AgentStatus.FAILED,
                    error_message=message,
                )
                break

            except Exception as exc:
                retry_counts["risk"] = attempt

                if attempt == MAX_AGENT_RETRIES:
                    message = (
                        "Risk Agent failed after "
                        f"{MAX_AGENT_RETRIES} attempts: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    errors.append(message)
                    agent_status["risk"] = "FAILED"

                    upsert_agent_result(
                        db=db,
                        task_id=task_id,
                        agent_name=AgentName.RISK,
                        status=AgentStatus.FAILED,
                        error_message=message,
                    )

        return {
            "agent_status": agent_status,
            "retry_counts": retry_counts,
            "errors": errors,
            "warnings": list(dict.fromkeys(warnings)),
            "missing_data": list(dict.fromkeys(missing_data)),
            "conflicts": conflicts,
        }

    def finalize_supervisor_node(state: SupervisorState) -> dict:
        task_id = UUID(state["task_id"])
        ticker = state["ticker_symbol"].strip().upper()

        agent_status = dict(state.get("agent_status", {}))
        retry_counts = dict(state.get("retry_counts", {}))
        warnings = list(dict.fromkeys(state.get("warnings", [])))
        errors = list(dict.fromkeys(state.get("errors", [])))
        missing_data = list(dict.fromkeys(state.get("missing_data", [])))
        conflicts = list(dict.fromkeys(state.get("conflicts", [])))

        agent_names = ("fundamental", "technical", "news", "risk")

        completed_count = sum(
            agent_status.get(name) == "COMPLETED"
            for name in agent_names
        )

        failed_count = sum(
            agent_status.get(name) == "FAILED"
            for name in agent_names
        )

        if failed_count == len(agent_names):
            final_status = "FAILED"
        elif completed_count == len(agent_names) and not missing_data:
            final_status = "COMPLETED"
        else:
            final_status = "PARTIAL"

        limitations = list(dict.fromkeys(
            warnings + errors + missing_data
        ))

        # The database column is Text, so convert the list to a string.
        limitations_text = "\n".join(
            str(item) for item in limitations
        )

        summary = (
            f"Supervisor research for {ticker}: "
            f"{completed_count} of 4 agents completed, "
            f"{failed_count} failed. "
            f"Final status: {final_status}."
        )

        report_content = {
            "task_id": str(task_id),
            "ticker_symbol": ticker,
            "market": state.get("market"),
            "requested_period": state.get("requested_period", "1y"),
            "company_name": state.get("company_name", ticker),
            "metadata": state.get("metadata", {}),
            "validation_report": state.get("validation_report", {}),
            "agents": {
                "fundamental": state.get("fundamental_result"),
                "technical": state.get("technical_result"),
                "news": state.get("news_result"),
                "risk": state.get("risk_result"),
            },
            "agent_status": agent_status,
            "retry_counts": retry_counts,
            "warnings": warnings,
            "errors": errors,
            "missing_data": missing_data,
            "conflicts": conflicts,
            "final_status": final_status,
        }

        existing_report = get_report_by_task(db, task_id)

        if existing_report:
            existing_report.report_content = report_content
            existing_report.summary = summary
            existing_report.limitations = limitations_text
            db.commit()
        else:
            save_research_report(
                db=db,
                task_id=task_id,
                report_content=report_content,
                summary=summary,
                limitations=limitations_text,
            )

        task_status = {
            "COMPLETED": TaskStatus.COMPLETED,
            "PARTIAL": TaskStatus.PARTIAL,
            "FAILED": TaskStatus.FAILED,
        }[final_status]

        update_task_status(
            db=db,
            task_id=task_id,
            status=task_status,
            error_message="; ".join(errors) if errors else None,
        )

        return {
            "final_report": report_content,
            "summary": summary,
            "limitations": limitations,
            "final_status": final_status,
        }

    builder.add_node("load_market_data", load_market_data)
    builder.add_node("fundamental", run_fundamental_node)
    builder.add_node("technical", run_technical_node)
    builder.add_node("news", run_news_node)
    builder.add_node("risk", run_risk_node)
    builder.add_node("finalize", finalize_supervisor_node)

    builder.add_edge(START, "load_market_data")
    builder.add_edge("load_market_data", "fundamental")
    builder.add_edge("fundamental", "technical")
    builder.add_edge("technical", "news")
    builder.add_edge("news", "risk")
    builder.add_edge("risk", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile()
