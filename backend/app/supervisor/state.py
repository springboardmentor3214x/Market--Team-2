from typing import Any, TypedDict


class SupervisorState(TypedDict, total=False):
    """
    Shared state passed between Supervisor Agent workflow nodes.
    """

    # Research task information
    task_id: str
    ticker_symbol: str
    market: str
    requested_period: str
    company_name: str

    # Shared market data
    metadata: dict[str, Any]
    historical_data: list[dict[str, Any]]
    validation_report: dict[str, Any]

    # Individual agent outputs
    fundamental_result: dict[str, Any]
    technical_result: dict[str, Any]
    news_result: dict[str, Any]
    risk_result: dict[str, Any]

    # Agent execution tracking
    agent_status: dict[str, str]
    retry_counts: dict[str, int]

    # Validation and coordination
    missing_data: list[str]
    warnings: list[str]
    errors: list[str]
    conflicts: list[str]

    # Final consolidated output
    final_report: dict[str, Any]
    summary: str
    limitations: list[str]
    final_status: str
