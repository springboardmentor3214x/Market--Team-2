from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.schemas.supervisor import AgentNameLiteral, MarketLiteral

SectionStatus = Literal["available", "partial", "unavailable", "skipped", "failed"]


class CompanyOverviewSection(BaseModel):
    """Section A — Company Overview sourced from Module 2 profile & Supervisor context."""

    status: SectionStatus = "available"
    company_name: str
    ticker: str
    yf_symbol: Optional[str] = None
    exchange: Optional[str] = None
    market: str = "AUTO"
    sector: Optional[str] = None
    industry: Optional[str] = None
    description: Optional[str] = None
    website: Optional[str] = None
    currency: Optional[str] = None
    market_cap: Optional[float] = None
    report_generated_at: str
    analysis_period: str
    price_date_start: Optional[str] = None
    price_date_end: Optional[str] = None
    trading_days_count: Optional[int] = None


class FundamentalSection(BaseModel):
    """Section B — Fundamental Analysis (validated calculations only)."""

    available: bool = False
    status: SectionStatus = "unavailable"
    signal: Optional[str] = None

    revenue: Optional[float] = None
    net_income: Optional[float] = None
    total_assets: Optional[float] = None
    total_debt: Optional[float] = None
    shareholders_equity: Optional[float] = None

    pe_ratio: Optional[float] = None
    pb_ratio: Optional[float] = None
    roe: Optional[float] = None
    net_margin_pct: Optional[float] = None
    debt_to_assets: Optional[float] = None
    debt_to_equity: Optional[float] = None
    asset_turnover: Optional[float] = None
    revenue_growth_pct: Optional[float] = None
    earnings_growth_pct: Optional[float] = None

    reporting_period: Optional[str] = None
    currency: Optional[str] = None
    data_source: Optional[str] = None
    profitability_summary: Optional[str] = None
    financial_stability: Optional[str] = None
    historical_comparison: Optional[str] = None
    peer_comparison: Optional[str] = None
    threshold_basis: Optional[str] = None
    narrative: Optional[str] = None

    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)


class TechnicalTrendSummary(BaseModel):
    """Deterministic price-trend statistics derived strictly from OHLCV indicator series."""

    start_date: Optional[str] = None
    end_date: Optional[str] = None
    start_close: Optional[float] = None
    end_close: Optional[float] = None
    period_change_abs: Optional[float] = None
    period_change_pct: Optional[float] = None
    period_high: Optional[float] = None
    period_low: Optional[float] = None
    avg_volume: Optional[float] = None
    trading_days: int = 0
    price_vs_sma: Optional[str] = None
    price_vs_ema: Optional[str] = None
    rsi_zone: Optional[str] = None
    macd_relation: Optional[str] = None


class TechnicalSection(BaseModel):
    """Section C — Technical Analysis (historical price conditions & chart data)."""

    available: bool = False
    status: SectionStatus = "unavailable"
    signal: Optional[str] = None

    sma: Optional[float] = None
    sma_5: Optional[float] = None
    sma_50: Optional[float] = None
    ema: Optional[float] = None
    rsi: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None
    historical_volatility: Optional[float] = None

    trend_summary: Optional[TechnicalTrendSummary] = None
    series: List[Dict[str, Any]] = Field(default_factory=list)
    explanation: Optional[str] = None
    methodology: Optional[str] = None
    narrative: Optional[str] = None
    caveat: str = (
        "Technical indicators describe historical market conditions only and "
        "cannot guarantee future stock price movements."
    )

    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)


class ReportNewsArticle(BaseModel):
    headline: str
    source: str
    published_at: str
    url: Optional[str] = None
    source_type: str = "news_report"
    is_official: bool = False
    sentiment: Optional[str] = None
    sentiment_score: Optional[float] = None
    sentiment_reason: Optional[str] = None
    category: Optional[str] = None
    summary: Optional[str] = None


class ReportCorporateEvent(BaseModel):
    event_type: str
    headline: str
    source: str
    source_type: str = "news_report"
    is_official: bool = False
    published_at: str
    url: Optional[str] = None
    summary: Optional[str] = None
    relevance_explanation: Optional[str] = None
    sentiment: str = "neutral"
    importance: str = "medium"


class NewsSection(BaseModel):
    """Section D — News and Sentiment Summary."""

    available: bool = False
    status: SectionStatus = "unavailable"
    overall_sentiment: Optional[str] = None
    sentiment_score: Optional[float] = None

    total_articles: int = 0
    positive_count: int = 0
    negative_count: int = 0
    neutral_count: int = 0
    official_announcements_count: int = 0
    news_reports_count: int = 0

    key_events: List[str] = Field(default_factory=list)
    articles: List[ReportNewsArticle] = Field(default_factory=list)
    corporate_events: List[ReportCorporateEvent] = Field(default_factory=list)
    conflicting_reports: List[str] = Field(default_factory=list)
    conflict_details: List[Dict[str, Any]] = Field(default_factory=list)

    summary: Optional[str] = None
    narrative: Optional[str] = None
    disclaimer: str = (
        "News and sentiment summaries reflect retrieved third-party and official "
        "publications for informational purposes only and do not constitute investment advice."
    )

    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)


class RiskSection(BaseModel):
    """Section E — Risk Assessment."""

    available: bool = False
    status: SectionStatus = "unavailable"
    risk_level: Optional[str] = None
    historical_volatility: Optional[float] = None
    maximum_drawdown: Optional[float] = None
    maximum_drawdown_pct: Optional[float] = None
    volatility_period: Optional[str] = None
    observations_count: Optional[int] = None

    financial_risks: List[str] = Field(default_factory=list)
    sector_risks: List[str] = Field(default_factory=list)
    major_risks: List[str] = Field(default_factory=list)
    alternative_scenarios: List[str] = Field(default_factory=list)
    agent_conflicts: List[str] = Field(default_factory=list)

    explanation: Optional[str] = None
    risk_basis: Optional[str] = None
    narrative: Optional[str] = None

    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)


class ConflictingFindingsSection(BaseModel):
    """Section F — Transparent Cross-Agent & Internal Conflicting Findings."""

    status: SectionStatus = "available"
    has_conflicts: bool = False
    total_conflicts: int = 0
    checked_agents: List[str] = Field(default_factory=list)
    unavailable_agents: List[str] = Field(default_factory=list)
    signal_matrix: Dict[str, Optional[str]] = Field(default_factory=dict)
    cross_agent_conflicts: List[str] = Field(default_factory=list)
    news_conflicts: List[str] = Field(default_factory=list)
    explanation: str


class ReportSourceEntry(BaseModel):
    source_name: str
    source_type: str
    title: Optional[str] = None
    url: Optional[str] = None
    published_at: Optional[str] = None
    retrieved_at: Optional[str] = None


class SourcesAndLimitationsSection(BaseModel):
    """Section G — Sources, Timestamps, Missing Information & Limitations."""

    report_generated_at: str
    data_retrieved_at: Optional[str] = None
    analysis_period: str
    financial_reporting_period: Optional[str] = None
    price_date_range: Optional[str] = None
    sources: List[ReportSourceEntry] = Field(default_factory=list)
    missing_sections: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    uncertainty_notes: List[str] = Field(default_factory=list)
    disclaimer: str = (
        "This AI-assisted research report consolidates validated analytical outputs for "
        "informational and educational purposes only. It does not constitute financial, "
        "investment, tax, or legal advice. Financial figures originate from retrieved "
        "market data and deterministic calculations; historical trends and indicators do "
        "not guarantee future performance."
    )


class ResearchReportDocument(BaseModel):
    """Complete structured Module 8 Research Report combining Sections A–G."""

    schema_version: str = "1.0"
    report_id: Optional[str] = None
    task_id: Optional[str] = None
    narrative_engine: str = "deterministic"

    workflow_status: Literal["completed", "partial", "failed"] = "completed"
    report_completeness: Literal[
        "complete_full", "complete_selective", "partial", "unavailable"
    ] = "unavailable"
    ready_for_report: bool = False

    executive_summary: str
    agent_statuses: Dict[str, Dict[str, Any]] = Field(default_factory=dict)

    company_overview: CompanyOverviewSection
    fundamental_analysis: FundamentalSection
    technical_analysis: TechnicalSection
    news_and_sentiment: NewsSection
    risk_assessment: RiskSection
    conflicting_findings: ConflictingFindingsSection
    sources_and_limitations: SourcesAndLimitationsSection


class GenerateReportRequest(BaseModel):
    """Request payload for POST /reports/generate."""

    model_config = ConfigDict(str_strip_whitespace=True)

    task_id: Optional[str] = Field(
        default=None,
        description="Existing ResearchTask UUID owned by the authenticated user to generate a report from.",
    )
    ticker: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=20,
        description="Stock ticker to run through the Supervisor workflow when task_id is omitted.",
    )
    company_name: Optional[str] = None
    market: MarketLiteral = "AUTO"
    period: Literal["1mo", "3mo", "6mo", "1y", "2y"] = "6mo"
    agents: List[AgentNameLiteral] = Field(
        default_factory=lambda: ["fundamental", "technical", "news", "risk"],
        min_length=1,
    )
    max_retries: int = Field(default=1, ge=0, le=3)
    use_llm: bool = Field(
        default=True,
        description="If an LLM API key is configured, polish narrative explanations while keeping all numbers locked to validated calculations.",
    )

    @field_validator("agents")
    @classmethod
    def dedupe_agents(cls, value: List[AgentNameLiteral]) -> List[AgentNameLiteral]:
        seen = set()
        out: List[AgentNameLiteral] = []
        for item in value:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out


class ReportSummaryItem(BaseModel):
    """Lightweight report record returned by GET /reports."""

    report_id: str
    task_id: str
    ticker: str
    company_name: str
    market: str
    period: str
    workflow_status: str
    report_completeness: str
    fundamental_signal: Optional[str] = None
    technical_signal: Optional[str] = None
    news_sentiment: Optional[str] = None
    risk_level: Optional[str] = None
    conflicts_count: int = 0
    missing_sections_count: int = 0
    narrative_engine: str = "deterministic"
    summary: Optional[str] = None
    created_at: Optional[str] = None


class ReportDetailResponse(BaseModel):
    """Full structured report response returned by POST /reports/generate and GET /reports/{id}."""

    report_id: Optional[str] = None
    task_id: Optional[str] = None
    created_at: Optional[str] = None
    summary: str
    available_formats: List[str] = Field(default_factory=lambda: ["pdf", "markdown"])
    report: ResearchReportDocument
