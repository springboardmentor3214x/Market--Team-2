from typing import List, Optional, Literal
from pydantic import BaseModel, Field, ConfigDict


class NewsArticle(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    headline: str = Field(..., min_length=1, max_length=500)
    source: str = Field(..., min_length=1, max_length=200)
    published_at: str = Field(..., min_length=1)
    url: Optional[str] = None

    description: Optional[str] = Field(default=None, description="Original snippet or content from source")
    source_type: Literal["official_announcement", "news_report"] = Field(
        default="news_report",
        description="Distinguishes official company announcements/filings from third-party news reports"
    )
    is_official: bool = Field(
        default=False,
        description="True when published directly by the company, investor relations, or authorised exchange/regulator"
    )

    sentiment: Optional[Literal["positive", "negative", "neutral"]] = None
    sentiment_score: Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    sentiment_reason: Optional[str] = Field(
        default=None,
        description="Contextual explanation for the assigned sentiment"
    )
    category: Optional[str] = Field(
        default=None,
        description="Corporate event category e.g. Quarterly Financial Results, Partnerships & Contracts, M&A"
    )
    summary: Optional[str] = Field(
        default=None,
        description="Grounded summary of the article or announcement"
    )


class NewsAnalysisRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=20)
    company_name: Optional[str] = None
    articles: Optional[List[NewsArticle]] = None
    auto_fetch: bool = Field(
        default=False,
        description="If True or articles omitted, fetches live news and announcements from permitted sources"
    )
    max_articles: int = Field(default=12, ge=1, le=30)
    max_age_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Recency filter window in days for retrieved news articles"
    )
    task_id: Optional[str] = Field(
        default=None,
        description="Optional UUID of research_tasks to persist results and source_documents"
    )


class CorporateEvent(BaseModel):
    event_type: str = Field(
        ...,
        description="e.g. Quarterly Financial Results, Mergers & Acquisitions, Regulatory & Legal"
    )
    headline: str
    source: str
    source_type: Literal["official_announcement", "news_report"] = "news_report"
    is_official: bool = False
    published_at: str
    url: Optional[str] = None
    summary: Optional[str] = None
    relevance_explanation: Optional[str] = Field(
        default=None,
        description="Why this event may be relevant to the company's business"
    )
    sentiment: Literal["positive", "negative", "neutral"] = "neutral"
    importance: Literal["high", "medium", "low"] = "medium"


class ConflictSourceRef(BaseModel):
    source: str
    headline: str
    sentiment: Literal["positive", "negative", "neutral"]
    url: Optional[str] = None


class ConflictDetail(BaseModel):
    conflict_type: Literal["divergent_sentiment", "unconfirmed_report"]
    description: str
    sources: List[ConflictSourceRef] = Field(default_factory=list)


class NewsAnalysisResponse(BaseModel):
    ticker: str
    company_name: Optional[str] = None

    overall_sentiment: Literal[
        "positive", "negative", "neutral", "mixed", "insufficient_data"
    ]
    sentiment_score: float = Field(
        default=0.0,
        ge=-1.0,
        le=1.0,
        description="Normalized score from -1.0 (most negative) to +1.0 (most positive)"
    )

    total_articles: int = Field(ge=0)
    positive_count: int = Field(ge=0)
    negative_count: int = Field(ge=0)
    neutral_count: int = Field(ge=0)
    official_announcements_count: int = Field(default=0, ge=0)
    news_reports_count: int = Field(default=0, ge=0)

    key_events: List[str] = Field(default_factory=list)
    articles: List[NewsArticle] = Field(default_factory=list)
    corporate_events: List[CorporateEvent] = Field(default_factory=list)

    summary: Optional[str] = None
    conflicting_reports: List[str] = Field(default_factory=list)
    conflict_details: List[ConflictDetail] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    data_limitations: List[str] = Field(default_factory=list)
    disclaimer: str = Field(
        default=(
            "This analysis summarizes retrieved financial news and announcements for informational purposes only. "
            "It does not constitute stock price predictions or investment recommendations."
        )
    )
    sources_saved: int = Field(
        default=0,
        ge=0,
        description="Count of source documents persisted to DB if task_id provided"
    )
