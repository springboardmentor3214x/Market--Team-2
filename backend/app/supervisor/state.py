from typing import Any, Dict, List, Optional, TypedDict


class SupervisorState(TypedDict, total=False):
    """
    Unified shared state passed between Module 7 LangGraph Supervisor nodes.

    Combines Mahveen's Supervisor report/result state fields with Prem's
    conditional routing, shared market context, validation, and handoff fields.
    """

    # Research task and symbol metadata
    task_id: Optional[str]
    ticker: str
    ticker_symbol: str
    yf_symbol: str
    company_name: Optional[str]
    market: str
    sector: Optional[str]
    period: str
    requested_period: str
    requested_agents: List[str]
    max_retries: int

    # Shared market data (single fetch reused across all agents)
    metadata: Dict[str, Any]
    shared_context: Dict[str, Any]
    historical_data: List[Dict[str, Any]]
    historical_prices: List[Dict[str, Any]]
    validation_report: Dict[str, Any]
    data_sources: List[str]
    retrieved_at: Optional[str]

    # LangGraph routing and per-agent execution tracking
    current_agent: Optional[str]
    next_agent: str
    execution_queue: List[str]
    agent_status: Dict[str, str]
    agent_statuses: Dict[str, Dict[str, Any]]
    retry_counts: Dict[str, int]
    raw_outputs: Dict[str, Any]
    last_errors: Dict[str, str]
    permanent_failures: Dict[str, bool]
    validated_outputs: Dict[str, Dict[str, Any]]

    # Individual validated agent outputs
    fundamental_result: Dict[str, Any]
    technical_result: Dict[str, Any]
    news_result: Dict[str, Any]
    risk_result: Dict[str, Any]

    # Validation, errors, conflicts, and limitations
    missing_data: List[str]
    warnings: List[str]
    errors: List[str]
    data_limitations: List[str]
    conflicts: List[str]
    conflicting_findings: List[str]
    execution_trace: List[str]

    # Final consolidated outputs and Module 8 report handoff
    final_report: Dict[str, Any]
    summary: str
    limitations: List[str]
    final_status: str
    workflow_status: str
    report_completeness: str
    ready_for_report: bool
    report_handoff_payload: Dict[str, Any]
