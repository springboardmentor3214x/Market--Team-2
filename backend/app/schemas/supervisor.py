
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


AgentNameLiteral = Literal["fundamental", "technical", "news", "risk"]
MarketLiteral = Literal["AUTO", "NSE", "BSE", "NYSE", "NASDAQ"]
AgentTaskStatus = Literal[
    "pending", "running", "completed", "failed", "retrying", "skipped"
]


class SupervisorResearchRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, populate_by_name=True)

    ticker: str = Field(..., min_length=1, max_length=20)
    company_name: Optional[str] = None
    market: MarketLiteral = "AUTO"
    period: Literal["1mo", "3mo", "6mo", "1y", "2y"] = "6mo"
    agents: List[AgentNameLiteral] = Field(
        default_factory=lambda: ["fundamental", "technical", "news", "risk"],
        min_length=1,
    )
    max_retries: int = Field(default=1, ge=0, le=3)
    task_id: Optional[str] = Field(
        default=None,
        description="Optional research_tasks UUID owned by the authenticated user",
    )

    @model_validator(mode="before")
    @classmethod
    def normalize_mahveen_field_aliases(cls, data: Any) -> Any:
        if isinstance(data, dict):
            normalized = dict(data)
            if "ticker" not in normalized and "ticker_symbol" in normalized:
                normalized["ticker"] = normalized.pop("ticker_symbol")
            if "period" not in normalized and "requested_period" in normalized:
                normalized["period"] = normalized.pop("requested_period")
            return normalized
        return data

    @field_validator("agents")
    @classmethod
    def ensure_unique_non_empty_agents(
        cls, value: List[AgentNameLiteral]
    ) -> List[AgentNameLiteral]:
        if not value:
            raise ValueError("At least one valid agent must be selected.")
        seen = set()
        deduped: List[AgentNameLiteral] = []
        for item in value:
            if item not in seen:
                seen.add(item)
                deduped.append(item)
        return deduped


class AgentExecutionState(BaseModel):
    agent: str
    status: AgentTaskStatus = "pending"
    attempts: int = Field(default=0, ge=0)
    validation_status: Optional[str] = None
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)


class SupervisorResearchResponse(BaseModel):
    ticker: str
    company_name: Optional[str] = None
    market: str = "AUTO"
    period: str

    workflow_status: Literal["completed", "partial", "failed"]
    final_status: Optional[str] = None
    summary: Optional[str] = None
    report_completeness: Literal[
        "complete_full", "complete_selective", "partial", "unavailable"
    ] = "unavailable"
    requested_agents: List[str] = Field(default_factory=list)
    execution_trace: List[str] = Field(default_factory=list)

    agent_statuses: Dict[str, AgentExecutionState] = Field(default_factory=dict)

    fundamental: Optional[Dict[str, Any]] = None
    technical: Optional[Dict[str, Any]] = None
    news: Optional[Dict[str, Any]] = None
    risk: Optional[Dict[str, Any]] = None

    conflicting_findings: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)
    data_sources: List[str] = Field(default_factory=list)
    retrieved_at: Optional[str] = None

    ready_for_report: bool = Field(
        default=False,
        description="True when validated agent outputs are ready for Module 8 report generation",
    )
    report_handoff_payload: Dict[str, Any] = Field(
        default_factory=dict,
        description="Structured validated bundle passed to Module 8 report generation",
    )
    report: Dict[str, Any] = Field(
        default_factory=dict,
        description="Consolidated research report bundle compatible with Module 7/8 UI",
    )
    task_id: Optional[str] = None


class ResearchTaskStatusResponse(BaseModel):
    task_id: str
    ticker_symbol: str
    market: str
    requested_period: str
    status: str
    error_message: Optional[str] = None
    created_at: Optional[str] = None
    completed_at: Optional[str] = None
    agents: List[Dict[str, Any]] = Field(default_factory=list)


# Module 9: Research task history response
class ResearchTaskHistoryItem(BaseModel):
    task_id: str
    ticker_symbol: str
    market: str
    requested_period: str
    status: str
    error_message: Optional[str] = None
    created_at: Optional[str] = None
    completed_at: Optional[str] = None


class AsyncResearchAcceptedResponse(BaseModel):
    task_id: str
    status: str = "PENDING"
    status_url: str
    message: str = "Research task accepted and queued for background execution."
